// Only same-origin engine assets cross the network. Files live in the worker's MEMFS.
import { loadPyodide } from "../runtime/pyodide.mjs";

const root = new URL("../runtime/", import.meta.url).href;
let py, engine;
const docs = new Map();
const limit = 100 * 1024 * 1024;
let serial = 0;

async function start() {
  py = await loadPyodide({ indexURL: root });
  await py.loadPackage(["pymupdf", "pillow"]);
  py.FS.mkdirTree("core");
  for (const file of ["ink_saver.py", "browser_engine.py"]) {
    const res = await fetch(new URL("../../engine/" + file, import.meta.url));
    if (!res.ok) throw Error("Document engine unavailable");
    py.FS.writeFile("core/" + file, await res.text());
  }
  engine = py.pyimport("core.browser_engine");
}

function unpack(obj) {
  try { return obj.toJs({ dict_converter: Object.fromEntries }); }
  finally { obj.destroy(); }
}

function remove(path) {
  if (py.FS.analyzePath(path).exists) py.FS.unlink(path);
}

async function run(job) {
  if (job.op === "open" && !/\.pdf$/i.test(job.file.name)) throw Error("Only PDF files are supported.");
  if (!engine) await start();
  const { op, id, page, pages, nup } = job;
  if (op === "open") {
    const file = job.file;
    const used = Array.from(docs.values()).reduce((n, d) => n + d.size, 0);
    if (!file.size || used + file.size > limit || docs.size >= 20) {
      throw Error("Choose up to 20 nonempty files, 100 MiB combined.");
    }
    const key = String(++serial);
    const target = "/tmp/" + key + ".pdf";
    try {
      py.FS.writeFile(target, new Uint8Array(await file.arrayBuffer()), {canOwn: true});
      const info = unpack(engine.open_file(target));
      docs.set(key, { path: target, size: info.size });
      return { ...info, doc_id: key };
    } finally {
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
    const {image, ...info} = unpack(engine.preview(doc.path, page));
    return {...info, image: new Blob([image], {type:"image/png"})};
  }
  if (op !== "export") throw Error("Invalid operation");
  // No rewrite for full-document export: preserve page boxes, fonts and vector content.
  if (nup === 1 && ["all", "*"].includes(pages.trim().toLowerCase())) {
    return {blob: new Blob([py.FS.readFile(doc.path)], {type:"application/pdf"})};
  }
  const dest = "/tmp/result.pdf";
  try {
    const progress = (current, total) => self.postMessage({ progress: [current, total] });
    engine.export_file(doc.path, dest, pages, nup, progress);
    return { blob: new Blob([py.FS.readFile(dest)], {type:"application/pdf"}) };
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
