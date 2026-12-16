// Loaded only when exporting selected pages or fitting pages onto a sheet.
import { PDFDocument, PDFName, PDFNumber } from "../runtime/pdf-lib-1.17.1/dist/pdf-lib.esm.min.js";

function layout(first, nup, paper) {
  const landscape = first.width > first.height;
  const wide = nup === 2 ? !landscape : landscape;
  const size = paper === "A3" ? [842, 1191] : [595, 842];
  const [width, height] = wide ? size.reverse() : size;
  const cols = nup === 1 ? 1 : wide || nup === 4 ? 2 : 1;
  const rows = nup / cols;
  const margin = 16, gap = nup === 2 ? 12 : 10;
  const w = (width - 2 * margin - gap * (cols - 1)) / cols;
  const h = (height - 2 * margin - gap * (rows - 1)) / rows;
  return {
    size: [width, height],
    slot(i, box) {
      const scale = Math.min(w / box.width, h / box.height);
      const dx = (i % cols) * (w + gap), dy = Math.floor(i / cols) * (h + gap);
      return {
        x: margin + dx + (w - box.width * scale) / 2,
        y: height - margin - dy - (h + box.height * scale) / 2,
        width: box.width * scale, height: box.height * scale
      };
    }
  };
}

// Form XObjects do not inherit page rotation or crop offsets. Map the visible
// box to a bottom-left origin, then position it inside the sheet's slot.
function geometry({view, rotation}) {
  const [left, bottom, right, top] = view;
  const matrix = {
    0: [1, 0, 0, 1, -left, -bottom],
    90: [0, -1, 1, 0, -bottom, right],
    180: [-1, 0, 0, -1, right, top],
    270: [0, 1, -1, 0, top, -left]
  }[rotation];
  const w = right - left, h = top - bottom;
  return {bounds: {left, bottom, right, top}, matrix,
    width: rotation % 180 ? h : w, height: rotation % 180 ? w : h};
}

function printableAnnotations(page) {
  const annots = page.node.Annots();
  for (let i = 0; i < (annots?.size() ?? 0); i++) {
    const annot = annots.lookup(i);
    const flags = annot.lookupMaybe(PDFName.of("F"), PDFNumber)?.asNumber() ?? 0;
    if ((flags & 4) && !(flags & 3)) return true;
  }
  return false;
}

async function printImage(number) {
  // Embedded pages omit annotations. Ask PDF.js to paint just these pages
  // with print appearances (including filled form fields).
  const response = new Promise(resolve => self.addEventListener("message", resolve, {once: true}));
  self.postMessage({raster: number});
  return (await response).data.image;
}

async function impose(output, source, indices, boxes, nup, paper, report, maxBytes) {
  let sheet;
  const vector = [], forms = new Map(), raster = new Set();
  for (const index of indices) {
    const page = source.getPage(index);
    if (printableAnnotations(page)) raster.add(index);
    else if (page.node.Contents()) vector.push({index, page, ...geometry(boxes[index])});
  }
  // One copy context shares fonts and images across all embedded pages.
  if (vector.length) {
    const embedded = await output.embedPages(vector.map(v => v.page),
      vector.map(v => v.bounds), vector.map(v => v.matrix));
    vector.forEach((v, i) => forms.set(v.index, {...v, form: embedded[i]}));
  }
  let target, imageBytes = 0;
  for (const [i, index] of indices.entries()) {
    report(i + 1);
    if (i % nup === 0) {
      // Single pages keep their individual orientation. N-up sheets stay consistent.
      if (!sheet || nup === 1) sheet = layout(boxes[index], nup, paper);
      target = output.addPage(sheet.size);
    }
    const slot = sheet.slot(i % nup, boxes[index]);
    const item = forms.get(index);
    if (item) {
      target.drawPage(item.form, {x: slot.x, y: slot.y,
        xScale: slot.width / item.width, yScale: slot.height / item.height});
    } else if (raster.has(index)) {
      const image = await printImage(index + 1);
      imageBytes += image.size;
      if (imageBytes > maxBytes) throw Error("Output too large. Select fewer pages.");
      target.drawImage(await output.embedPng(await image.arrayBuffer()), slot);
    }
    // Empty pages intentionally consume a slot.
  }
}

async function exportPdf({file, selected, boxes, nup, paper, maxPdfBytes}) {
  const source = await PDFDocument.load(await file.arrayBuffer(), {updateMetadata: false});
  if (source.getPageCount() !== boxes.length) throw Error("Page count mismatch");
  const output = await PDFDocument.create();
  const indices = selected.map(number => number - 1);
  const report = i => self.postMessage({progress: [i, selected.length]});
  if (nup === 1 && paper === "auto") {
    const pages = await output.copyPages(source, indices);
    pages.forEach((page, i) => {
      output.addPage(page);
      report(i + 1);
    });
  } else {
    await impose(output, source, indices, boxes, nup, paper, report, maxPdfBytes);
  }
  const bytes = await output.save({useObjectStreams: false, updateFieldAppearances: false});
  if (bytes.length > maxPdfBytes) throw Error("Output too large. Select fewer pages.");
  return new Blob([bytes], {type: "application/pdf"});
}

self.onmessage = async ({data}) => {
  if (data.image) return;
  try {
    self.postMessage({blob: await exportPdf(data)});
  } catch (error) {
    const message = error.message === "Output too large. Select fewer pages."
      ? error.message : "Unable to export this PDF.";
    self.postMessage({error: message});
  }
};
