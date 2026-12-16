// Single worker, with visible previews ahead of queued thumbnails.
class DocumentQueue {
  constructor() {
    this.pending = [];
    this.urls = new Set();
  }
  submit(task, progress) {
    return new Promise((resolve, reject) => {
      this.pending.push({task, progress, resolve, reject});
      this.next();
    });
  }
  next() {
    if (this.active || !this.pending.length) return;
    if (!this.worker) {
      this.worker = new Worker("./static/js/document-worker.js", {type: "module"});
      this.worker.onmessage = ({data}) => {
        if (data.progress) return this.active.progress?.(...data.progress);
        const job = this.active;
        this.active = null;
        if (data.error) job.reject(Error(data.error));
        else job.resolve(data.result);
        this.next();
      };
      this.worker.onerror = () => {
        const error = Error("Local engine unavailable. Reload and reopen your documents.");
        this.active?.reject(error);
        this.active = null;
        for (const job of this.pending.splice(0)) job.reject(error);
        this.worker.terminate();
        this.worker = null;
      };
    }
    const index = this.pending.findIndex(job => job.task.op !== "thumb");
    this.active = this.pending.splice(Math.max(0, index), 1)[0];
    this.worker.postMessage(this.active.task);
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
