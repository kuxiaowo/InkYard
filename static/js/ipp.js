// IPP/1.1 over HTTP(S), RFC 8010 / 8011. No gateway credentials or automatic retries.
const DirectIPP = (() => {
  const encode = new TextEncoder();
  const decode = new TextDecoder();
  const u16 = n => [n >>> 8, n & 255];
  const u32 = n => [n >>> 24, (n >>> 16) & 255, ...u16(n & 65535)];
  let sequence = 0;

  function endpoint(value) {
    let uri;
    try { uri = new URL(value.trim()); } catch {}
    if (!uri || !["ipp:", "ipps:"].includes(uri.protocol) || !uri.hostname ||
        uri.username || uri.password || uri.search || uri.hash || !uri.pathname || uri.port === "0") {
      throw Error("Enter the full printer URI, e.g. ipp://printer.local:631/ipp/print");
    }
    const protocol = uri.protocol === "ipps:" ? "https:" : "http:";
    const url = new URL(protocol + "//" + uri.hostname + ":" + (uri.port || 631) + uri.pathname);
    if (url.username || url.password || url.hostname !== uri.hostname.toLowerCase()) {
      throw Error("Invalid printer hostname.");
    }
    return {uri: uri.href, url: url.href};
  }

  function packet(target, id, job, pdf) {
    const bytes = [1, 1, 0, job ? 2 : 11, ...u32(id), 1];
    function attr(tag, key, value) {
      const name = encode.encode(key);
      const data = typeof value === "string" ? encode.encode(value) : value;
      if (data.length > 1023 || (tag === 0x42 && data.length > 255)) {
        throw Error("Shorten the document title, printer URI or name.");
      }
      bytes.push(tag, ...u16(name.length), ...name, ...u16(data.length), ...data);
    }
    attr(0x47, "attributes-charset", "utf-8");
    attr(0x48, "attributes-natural-language", "en");
    attr(0x45, "printer-uri", target.uri);
    if (!job) {
      attr(0x44, "requested-attributes", "document-format-supported");
      attr(0x44, "", "operations-supported");
      attr(0x44, "", "printer-is-accepting-jobs");
    } else {
      attr(0x42, "requesting-user-name", job.student_name || "InkYard");
      attr(0x42, "job-name", job.job_name || "Document");
      attr(0x49, "document-format", "application/pdf");
      bytes.push(2);
      attr(0x21, "copies", u32(job.copies));
      if (job.paper === "A4") attr(0x44, "media", "iso_a4_210x297mm");
      if (job.paper === "A3") attr(0x44, "media", "iso_a3_297x420mm");
      attr(0x44, "sides", !job.duplex ? "one-sided" :
        job.binding === "short" ? "two-sided-short-edge" : "two-sided-long-edge");
      if (job.copies > 1) attr(0x44, "multiple-document-handling",
        job.collate ? "separate-documents-collated-copies" : "separate-documents-uncollated-copies");
    }
    bytes.push(3);
    const parts = [Uint8Array.from(bytes)];
    if (pdf) parts.push(pdf);
    return new Blob(parts, {type: "application/ipp"});
  }

  function parse(buffer, id) {
    const data = new DataView(buffer);
    const invalid = () => { throw Error("Invalid IPP reply."); };
    if (buffer.byteLength < 9 || ![1, 2].includes(data.getUint8(0)) || data.getUint32(4) !== id) invalid();
    const status = data.getUint16(2);
    const attributes = new Map();
    let pos = 8, name = "", group = 0;
    function field() {
      if (pos + 2 > buffer.byteLength) invalid();
      const len = data.getUint16(pos);
      pos += 2;
      if (pos + len > buffer.byteLength) invalid();
      const slice = new Uint8Array(buffer, pos, len);
      pos += len;
      return slice;
    }
    while (pos < buffer.byteLength) {
      const tag = data.getUint8(pos++);
      if (tag === 3) return {status, attributes};
      if (tag < 16) { group = tag; name = ""; continue; }
      const key = field();
      if (key.length) name = decode.decode(key);
      const value = field();
      if (group !== 4 && group !== 2) continue;
      if (!attributes.has(name)) attributes.set(name, []);
      if ((tag === 0x21 || tag === 0x23) && value.length === 4) {
        attributes.get(name).push(data.getUint32(value.byteOffset));
      } else if (tag === 0x22 && value.length === 1) {
        attributes.get(name).push(Boolean(value[0]));
      } else if (tag === 0x49) attributes.get(name).push(decode.decode(value).toLowerCase());
    }
    invalid();
  }

  async function send(target, job, pdf) {
    const id = ++sequence;
    const body = packet(target, id, job, pdf);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), job ? 120000 : 10000);
    let reply;
    try {
      const response = await fetch(target.url, {method: "POST", body, mode: "cors",
        credentials: "omit", redirect: "error", referrerPolicy: "no-referrer",
        headers: {"Content-Type": "application/ipp"}, signal: controller.signal});
      if (!response.ok || response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase() !== "application/ipp") {
        throw Error("Not an IPP response");
      }
      reply = parse(await response.arrayBuffer(), id);
    } catch {
      throw Error(job ? "Delivery uncertain. Check the printer queue before retrying or switching." :
        "Cannot verify IPP. Check the URI, network access and browser permissions (CORS / HTTPS), or select Server. No PDF sent.");
    } finally { clearTimeout(timer); }
    if (reply.status > 0xff) throw Error("Printer rejected " + (job ? "the job" : "the check") +
      " (IPP 0x" + reply.status.toString(16).padStart(4, "0") + ").");
    return reply;
  }

  async function check(value) {
    const target = endpoint(value);
    const {attributes} = await send(target);
    if (attributes.get("printer-is-accepting-jobs")?.includes(false)) throw Error("Printer is not accepting jobs.");
    if (attributes.has("operations-supported") && !attributes.get("operations-supported").includes(2)) {
      throw Error("This device does not advertise IPP Print-Job. Select Server.");
    }
    if (!attributes.get("document-format-supported")?.includes("application/pdf")) {
      throw Error("The printer did not confirm PDF support over IPP. Select Server.");
    }
    return target;
  }

  async function print(target, job, pdf) {
    const {status, attributes} = await send(target, job, pdf);
    const number = attributes.get("job-id")?.[0];
    return "Accepted via IPP" + (number ? " · Job " + number : "") +
      (status ? " · Some options may have changed" : "");
  }
  return {check, print};
})();
