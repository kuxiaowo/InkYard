// PDF.js parses the queue in one shared worker. Only edited exports need pdf-lib.
const pdfRoot = new URL("../runtime/pdfjs-dist-6.5.438/", document.currentScript.src).href;
const exportWorkerURL = new URL("document-worker.js?v=20261216-pdf7", document.currentScript.src);
const maxPdfBytes = 100 * 1024 * 1024;

class DocumentQueue {
  constructor() {
    this.pending = [];
    this.urls = new Set();
    this.docs = new Map();
    this.serial = 0;
  }

  submit(task, progress) {
    return new Promise((resolve, reject) => {
      this.pending.push({task, progress, resolve, reject});
      this.next();
    });
  }

  async next() {
    if (this.active || !this.pending.length) return;
    const index = this.pending.findIndex(job => job.task.op !== "thumb");
    const [job] = this.pending.splice(Math.max(0, index), 1);
    this.active = job;
    try {
      job.resolve(await this.run(job.task, job.progress));
    } catch (error) {
      job.reject(error);
    } finally {
      this.active = null;
      this.next();
    }
  }

  async open(file) {
    if (!/\.pdf$/i.test(file.name)) throw Error("Only PDF files are supported.");
    let used = 0;
    for (const doc of this.docs.values()) used += doc.file.size;
    if (!file.size || used + file.size > maxPdfBytes || this.docs.size >= 20) {
      throw Error("Choose up to 20 nonempty files, 100 MiB combined.");
    }
    const data = new Uint8Array(await file.arrayBuffer());
    const decode = new TextDecoder();
    if (decode.decode(data.subarray(0, 5)) !== "%PDF-") throw Error("This file is not a PDF.");
    if (!decode.decode(data.subarray(-1024)).trimEnd().endsWith("%%EOF")) {
      throw Error("Incomplete PDF. Export it again.");
    }

    if (!this.parser) {
      try {
        this.lib = await import(pdfRoot + "legacy/build/pdf.min.mjs");
        this.lib.GlobalWorkerOptions.workerSrc = pdfRoot + "legacy/build/pdf.worker.min.mjs";
        this.parser = new this.lib.PDFWorker();
        await this.parser.promise;
      } catch {
        this.parser = null;
        throw Error("Document engine unavailable");
      }
    }

    // The parser takes ownership of data. Keep only the original File for export.
    const loading = this.lib.getDocument({
      data, worker: this.parser, cMapUrl: pdfRoot + "cmaps/", cMapPacked: true,
      standardFontDataUrl: pdfRoot + "standard_fonts/", wasmUrl: pdfRoot + "wasm/",
      iccUrl: pdfRoot + "iccs/", isEvalSupported: false
    });
    try {
      const pdf = await loading.promise;
      if (pdf.numPages < 1 || pdf.numPages > 500) throw Error("Use a PDF with 1 to 500 pages.");
      const {info} = await pdf.getMetadata();
      if (info.EncryptFilterName) throw Error("Choose an unlocked PDF.");

      // Validate every page, without rendering it. Bound outstanding worker requests.
      const boxes = [];
      for (let first = 1; first <= pdf.numPages; first += 16) {
        const count = Math.min(16, pdf.numPages - first + 1);
        const pages = await Promise.all(Array.from({length: count}, (_, i) => pdf.getPage(first + i)));
        for (const page of pages) {
          const {width, height} = page.getViewport({scale: 1});
          if (!(width > 0 && width <= 16000 && height > 0 && height <= 16000)) {
            throw Error("Page dimensions too large. Resize pages before printing.");
          }
          boxes.push({view: page.view, rotation: page.rotate, width, height});
        }
      }
      const id = String(++this.serial);
      this.docs.set(id, {file, pdf, boxes, loading});
      return {doc_id: id, total_pages: pdf.numPages, size: file.size};
    } catch (error) {
      await loading.destroy().catch(() => {});
      if (error.name === "PasswordException") throw Error("Choose an unlocked PDF.");
      if (error.constructor === Error) throw error;
      throw Error("Unable to open this PDF.");
    }
  }

  async render(doc, number, kind) {
    const page = await doc.pdf.getPage(number);
    const {width, height} = doc.boxes[number - 1];
    const thumb = kind === "thumb", print = kind === "print";
    const edge = thumb ? 260 : print ? 2400 : 1600;
    const scale = Math.min(print ? 5 : 3, edge / Math.max(width, height));
    const viewport = page.getViewport({scale});
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    try {
      await page.render({canvas, viewport, intent: print ? "print" : "display"}).promise;
      const image = await new Promise(resolve => canvas.toBlob(resolve, thumb ? "image/jpeg" : "image/png"));
      if (!image) throw Error();
      return image;
    } catch {
      throw Error("Unable to render this page.");
    } finally {
      canvas.width = canvas.height = 0;
      page.cleanup();
    }
  }

  async run({op, file, id, page, pages, nup, paper = "auto"}, progress) {
    if (op === "open") return this.open(file);
    const doc = this.docs.get(id);
    if (!doc) throw Error("Document closed");
    if (op === "close") {
      this.docs.delete(id);
      await doc.loading.destroy();
      if (!this.docs.size) {
        this.parser.destroy();
        this.parser = null;
        this.editor?.terminate();
        this.editor = null;
      }
      return {};
    }
    if (op === "thumb") return this.render(doc, page, op);
    if (op === "preview") {
      const image = await this.render(doc, page, op);
      return {image, page, total_pages: doc.pdf.numPages};
    }
    const selected = [...selectedRange(pages, doc.pdf.numPages)].sort((a, b) => a - b);
    if (!selected.length || ![1, 2, 4].includes(nup)) throw Error("Unable to export this PDF.");
    if (nup === 1 && paper === "auto" && selected.length === doc.pdf.numPages) {
      return {blob: doc.file.slice(0, doc.file.size, "application/pdf")};
    }
    return this.edit(doc, selected, nup, paper, progress);
  }

  edit(doc, selected, nup, paper, progress) {
    return new Promise((resolve, reject) => {
      const editor = this.editor ??= new Worker(exportWorkerURL, {type: "module"});
      const fail = message => {
        editor.terminate();
        this.editor = null;
        reject(Error(message));
      };
      editor.onerror = () => fail("Document engine unavailable");
      editor.onmessage = async ({data}) => {
        if (data.progress) return progress?.(...data.progress);
        if (data.raster) {
          try {
            const image = await this.render(doc, data.raster, "print");
            editor.postMessage({image});
          } catch {
            fail("Unable to render this page.");
          }
          return;
        }
        editor.onerror = editor.onmessage = null;
        if (data.error) reject(Error(data.error));
        else resolve({blob: data.blob});
      };
      editor.postMessage({file: doc.file, boxes: doc.boxes, selected, nup, paper, maxPdfBytes});
    });
  }

  cancel(op) {
    this.pending = this.pending.filter(job => {
      if (job.task.op !== op) return true;
      job.reject(new DOMException("Superseded", "AbortError"));
      return false;
    });
  }
  url(blob) {
    const url = URL.createObjectURL(blob);
    this.urls.add(url);
    return url;
  }
  clearThumbnails() {
    this.cancel("thumb");
    this.urls.forEach(url => URL.revokeObjectURL(url));
    this.urls.clear();
  }
  close(id) {
    if (this.cache?.id === id) this.cache = null;
    return this.submit({op: "close", id});
  }
  export(task, progress) {
    const key = JSON.stringify(task);
    if (this.cache?.key === key) return this.cache.promise;
    const promise = this.submit({...task, op: "export"}, progress);
    this.cache = {key, id: task.id, promise};
    promise.catch(() => { if (this.cache?.promise === promise) this.cache = null; });
    return promise;
  }
}

function selectedRange(input, total) {
  const text = input.trim().toLowerCase();
  if (text === "all" || text === "*") return new Set(Array.from({length: total}, (_, i) => i + 1));
  const selected = new Set();
  for (const part of text.split(",")) {
    const m = /^(\d+)(?:\s*-\s*(\d+))?$/.exec(part.trim());
    if (!m) return new Set();
    const first = Number(m[1]), last = Number(m[2] || m[1]);
    if (first < 1 || last > total || first > last) return new Set();
    for (let i = first; i <= last; i++) selected.add(i);
  }
  return selected;
}
