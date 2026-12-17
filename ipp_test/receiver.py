"""Small loopback IPP test sink. No forwarding, rendering or saved documents."""
import struct
import time
import uuid
from threading import Lock

NAME = "InkYard Test"
PATH = "/ipp/print"
URI = "ipp://127.0.0.1:631" + PATH
URL = "http://127.0.0.1:631" + PATH
START = time.monotonic()
OPS = {2: "Print-Job", 4: "Validate-Job", 5: "Create-Job", 6: "Send-Document",
       8: "Cancel-Job", 9: "Get-Job-Attributes", 10: "Get-Jobs", 11: "Get-Printer-Attributes"}
INT, BOOL, ENUM, RES, RANGE = 0x21, 0x22, 0x23, 0x32, 0x33
TEXT, LABEL, KEY, LINK, CHAR, LANG, MIME = 0x41, 0x42, 0x44, 0x45, 0x47, 0x48, 0x49
FORMATS = ["application/pdf", "image/pwg-raster", "image/urf", "application/octet-stream"]
PAPER = "iso_a4_210x297mm"
DPI = struct.pack(">iiB", 300, 300, 3)


def uptime():
    return int(time.monotonic() - START) + 1


def field(data):
    return struct.pack(">H", len(data)) + data


def attr(tag, name, *values):
    out = bytearray()
    for value in values:
        if isinstance(value, str):
            value = value.encode()
        elif isinstance(value, int):
            value = struct.pack(">B" if tag == BOOL else ">i", value)
        # RFC 8010: begCollection has a zero-length value. The member
        # attributes, including any nested collections, follow it on the wire.
        out += bytes([tag]) + field(name.encode())
        out += (field(b"") + value) if tag == 0x34 else field(value)
        name = ""
    return bytes(out)


def collection(members):
    out = bytearray()
    for name, tag, val in members:
        out += attr(0x4a, "", name) + attr(tag, "", val)
    return bytes(out) + attr(0x37, "", b"")


def capabilities():
    size = collection([("x-dimension", INT, 21000), ("y-dimension", INT, 29700)])
    margins = ["media-" + side + "-margin" for side in ("top", "bottom", "left", "right")]
    media = collection([("media-size", 0x34, size)] + [(k, INT, 500) for k in margins])
    sides = ["one-sided", "two-sided-long-edge", "two-sided-short-edge"]
    return b"".join([
        attr(LINK, "printer-uri-supported", URI),
        attr(KEY, "uri-authentication-supported", "none"),
        attr(KEY, "uri-security-supported", "none"),
        attr(LABEL, "printer-name", NAME), attr(TEXT, "printer-info", NAME),
        attr(TEXT, "printer-make-and-model", NAME),
        attr(TEXT, "printer-location", "Local test only"),
        attr(TEXT, "printer-device-id", "MFG:InkYard;MDL:Test;CMD:PDF,PWGRaster,URF;CLS:PRINTER;"),
        attr(LINK, "printer-uuid", uuid.uuid5(uuid.NAMESPACE_URL, URI).urn),
        attr(ENUM, "printer-state", 3), attr(KEY, "printer-state-reasons", "none"),
        attr(TEXT, "printer-state-message", "Ready"), attr(BOOL, "printer-is-accepting-jobs", 1),
        attr(KEY, "ipp-versions-supported", "1.1", "2.0"),
        attr(ENUM, "operations-supported", *OPS),
        attr(CHAR, "charset-configured", "utf-8"), attr(CHAR, "charset-supported", "utf-8"),
        attr(LANG, "natural-language-configured", "en"),
        attr(LANG, "generated-natural-language-supported", "en"),
        attr(MIME, "document-format-default", "application/octet-stream"),
        attr(MIME, "document-format-supported", *FORMATS),
        attr(KEY, "compression-supported", "none"),
        attr(BOOL, "color-supported", 0), attr(BOOL, "multiple-document-jobs-supported", 0),
        attr(KEY, "print-color-mode-default", "monochrome"),
        attr(KEY, "print-color-mode-supported", "monochrome"),
        attr(KEY, "pwg-raster-document-type-supported", "sgray_8", "black_1"),
        attr(KEY, "pwg-raster-document-sheet-back", "normal"),
        attr(RES, "pwg-raster-document-resolution-supported", DPI),
        attr(KEY, "urf-supported", "V1.4", "W8", "RS300", "DM1"),
        attr(RES, "printer-resolution-default", DPI), attr(RES, "printer-resolution-supported", DPI),
        attr(ENUM, "print-quality-supported", 4), attr(ENUM, "print-quality-default", 4),
        attr(INT, "copies-default", 1), attr(RANGE, "copies-supported", struct.pack(">ii", 1, 99)),
        attr(INT, "number-up-supported", 1), attr(INT, "number-up-default", 1),
        attr(KEY, "sides-supported", *sides), attr(KEY, "sides-default", sides[0]),
        attr(KEY, "media-default", PAPER), attr(KEY, "media-supported", PAPER),
        attr(KEY, "media-ready", PAPER), attr(0x34, "media-size-supported", size),
        attr(KEY, "media-col-supported", "media-size", *margins),
        attr(0x34, "media-col-default", media), attr(0x34, "media-col-ready", media),
        attr(0x34, "media-col-database", media),
        *(attr(INT, k + "-supported", 500) for k in margins),
        attr(INT, "printer-config-change-time", 1), attr(INT, "printer-state-change-time", 1),
        attr(INT, "pages-per-minute", 10),
    ])


CAPS = capabilities()


def parse(body):
    version, operation, reqid = struct.unpack_from(">2sHI", body)
    pos, values = 8, {}
    while pos < min(len(body), 65536):
        tag = body[pos]
        pos += 1
        if tag == 3:
            return version, operation, reqid, values, memoryview(body)[pos:]
        if tag < 0x10:
            continue
        n = struct.unpack_from(">H", body, pos)[0]
        name = body[pos+2:pos+2+n]
        pos += 2 + n
        n = struct.unpack_from(">H", body, pos)[0]
        if name in (b"job-id", b"job-uri", b"document-format"):
            values[name] = body[pos+2:pos+2+n]
        pos += 2 + n
    raise ValueError("invalid IPP attributes")


def identify(doc, values):
    for magic, label in [(b"%PDF-", "PDF"), (b"RaS2", "PWG Raster"), (b"UNIRAST", "Apple Raster")]:
        if doc[:len(magic)] == magic:
            return label
    mime = values.get(b"document-format", b"").decode("ascii", "ignore")
    return (mime + " (声明)") if mime in FORMATS else "未识别"


def job_group(jid, state):
    reason = {3: "job-incoming", 7: "job-canceled-by-user", 9: "job-completed-successfully"}
    return (b"\x02" + attr(LINK, "job-uri", URI + "/" + str(jid)) + attr(INT, "job-id", jid)
            + attr(ENUM, "job-state", state) + attr(KEY, "job-state-reasons", reason[state])
            + attr(LINK, "job-printer-uri", URI) + attr(INT, "job-printer-up-time", uptime()))


class Receiver:
    def __init__(self):
        self.lock = Lock()
        self.jobs = {}
        self.serial = 0
        self.stats = dict(queries=0, received=0, last="", size=0, format="", at="")

    def handle(self, body):
        version, op, reqid, vals, doc = parse(body)
        common = b"\x01" + attr(CHAR, "attributes-charset", "utf-8") + attr(LANG, "attributes-natural-language", "en")

        def reply(status=0, data=b""):
            return struct.pack(">2sHI", version, status, reqid) + common + data + b"\x03"

        with self.lock:
            self.stats["last"] = OPS.get(op, hex(op))
            if op == 11:
                self.stats["queries"] += 1
                pending = sum(state == 3 for state in self.jobs.values())
                return reply(data=b"\x04" + CAPS + attr(INT, "printer-up-time", uptime())
                             + attr(INT, "queued-job-count", pending))
            if op == 4:
                return reply()
            if op == 10:
                return reply(data=b"".join(job_group(j, s) for j, s in self.jobs.items() if s == 3))
            if op not in OPS:
                return reply(0x0501)
            if op in (2, 6) and not doc:
                return reply(0x0400)
            if op in (2, 5):
                self.serial += 1
                jid = self.serial
                if len(self.jobs) >= 64:
                    del self.jobs[next(iter(self.jobs))]
                self.jobs[jid] = 3
            else:
                jid = int.from_bytes(vals.get(b"job-id", b"")[:4], "big")
                if not jid and b"job-uri" in vals:
                    jid = int(vals[b"job-uri"].rsplit(b"/", 1)[-1])
                if jid not in self.jobs:
                    return reply(0x0406)
                if op in (6, 8) and self.jobs[jid] != 3:
                    return reply(0x0404)
            if op in (2, 6):
                self.jobs[jid] = 9
                self.stats.update(received=self.stats["received"] + 1, size=len(doc),
                                  format=identify(doc, vals), at=time.strftime("%H:%M:%S"))
            if op == 8:
                self.jobs[jid] = 7
            return reply(data=job_group(jid, self.jobs[jid]) if op in (2, 5, 9) else b"")
