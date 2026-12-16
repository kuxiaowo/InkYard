// Only same-origin engine assets cross the network. Files live in the worker's MEMFS.
import { loadPyodide } from "/static/runtime/pyodide.mjs";

const root = new URL("/static/runtime/", self.location).href;
let py, engine, office;
const docs = new Map();
const limit = 100 * 1024 * 1024;
let serial = 0;

async function start() {
  py = await loadPyodide({ indexURL: root });
  await py.loadPackage(["pymupdf", "numpy", "opencv-python", "pillow"]);
  py.FS.mkdirTree("core");
  for (const file of ["converter.py", "ink_saver.py", "browser_engine.py"]) {
    const res = await fetch("/engine/" + file);
    if (!res.ok) throw Error("Document engine unavailable");
    py.FS.writeFile("core/" + file, await res.text());
  }
  py.runPython("import cv2, numpy, fitz, PIL");
  engine = py.pyimport("core.browser_engine");
}

async function loadOffice() {
  if (office) return;
  await py.loadPackage(["lxml", "charset-normalizer"]);
  const names = await (await fetch("/engine/office")).json();
  await py.loadPackage(names.map(name => root + name));
  py.runPython("import docx, pptx, reportlab");
  office = true;
}

function unpack(obj) {
  try { return obj.toJs({ dict_converter: Object.fromEntries }); }
  finally { obj.destroy(); }
}

function remove(path) {
  if (py.FS.analyzePath(path).exists) py.FS.unlink(path);
}

async function run(job) {
  if (!engine) await start();
  const { op, id, page, mode, invert, pages, nup } = job;
  if (op === "open") {
    const file = job.file;
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["pdf","pages","docx","pptx","txt","jpg","jpeg","webp","png"].includes(ext)) {
      throw Error("Please export this format to PDF first.");
    }
    if (["docx","pptx"].includes(ext)) await loadOffice();
    const used = Array.from(docs.values()).reduce((n, d) => n + d.size, 0);
    if (!file.size || used + file.size > limit || docs.size >= 20) {
      throw Error("Choose up to 20 nonempty files, 100 MiB combined.");
    }
    const key = String(++serial);
    const src = "/tmp/" + key + "." + ext;
    const target = "/tmp/" + key + ".pdf";
    try {
      py.FS.writeFile(src, new Uint8Array(await file.arrayBuffer()), {canOwn: true});
      const info = unpack(engine.open_file(src, target));
      if (used + info.size > limit) throw Error("Converted queue exceeds 100 MiB.");
      docs.set(key, { path: target, size: info.size });
      return { ...info, doc_id: key };
    } finally {
      if (src !== target) remove(src);
      if (!docs.has(key)) remove(target);
    }
  }
  const doc = docs.get(id);
  if (!doc) throw Error("Document closed");
  if (op === "close") {
    remove(doc.path);
    docs.delete(id);
    return {};
  }
  if (op === "thumb") return new Blob([unpack(engine.thumbnail(doc.path, page))], {type:"image/jpeg"});
  if (op === "preview") {
    const data = unpack(engine.preview(doc.path, page, mode, invert));
    const {original, processed, ...info} = data;
    return { ...info, original: new Blob([original], {type:"image/jpeg"}),
      processed: new Blob([processed], {type:"image/jpeg"}) };
  }
  if (op !== "export") throw Error("Invalid operation");
  const dest = "/tmp/result.pdf";
  try {
    const progress = (current, total) => self.postMessage({ progress: [current, total] });
    const metrics = unpack(engine.export_file(doc.path, dest, mode, pages, invert, nup, progress));
    return { metrics, blob: new Blob([py.FS.readFile(dest)], {type:"application/pdf"}) };
  } finally { remove(dest); }
}

// The main thread sends one operation at a time, including during async imports.
self.onmessage = async ({data}) => {
  try { self.postMessage({result: await run(data)}); }
  catch (error) {
    const reason = error.message.split("\n").filter(Boolean).pop();
    self.postMessage({error: reason || "Unable to process this file locally."});
  }
};
