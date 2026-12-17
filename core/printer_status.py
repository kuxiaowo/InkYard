"""Read-only IPP diagnostics for the configured printer. No job attributes."""
from collections import defaultdict
import http.client
import struct
import threading
import time


_ATTRIBUTES = (
    "printer-make-and-model", "printer-state", "printer-state-reasons",
    "printer-is-accepting-jobs", "queued-job-count", "printer-input-tray", "printer-supply",
)
_MAX_BYTES = 65536
_lock = threading.Lock()
_cache = {}


def _request(ip):
    def field(value):
        data = value.encode("ascii")
        return struct.pack(">H", len(data)) + data

    # Get-Printer-Attributes (0x000b), request ID 1, operation attributes.
    packet = bytearray(struct.pack(">BBHIB", 1, 1, 0x000b, 1, 1))
    packet += b"\x47" + field("attributes-charset") + field("utf-8")
    packet += b"\x48" + field("attributes-natural-language") + field("en")
    packet += b"\x45" + field("printer-uri") + field(f"ipp://{ip}:631/ipp/print")
    for i, name in enumerate(_ATTRIBUTES):
        packet += b"\x44" + field("" if i else "requested-attributes") + field(name)
    return bytes(packet) + b"\x03"


def _parse(packet):
    code, request_id = struct.unpack_from(">HI", packet, 2)
    if len(packet) > _MAX_BYTES or code >= 0x100 or request_id != 1:
        raise ValueError("IPP request failed")
    attrs = defaultdict(list)
    offset = 8

    def field():
        nonlocal offset
        size, = struct.unpack_from(">H", packet, offset)
        offset += 2 + size
        if offset > len(packet):
            raise ValueError("Truncated IPP value")
        return packet[offset - size:offset]

    group, name = 0, ""
    while offset < len(packet):
        tag = packet[offset]
        offset += 1
        if tag == 3:
            return attrs
        if tag < 16:
            group, name = tag, ""
            continue
        name = field().decode("ascii") or name
        value = field()
        if group != 4 or name not in _ATTRIBUTES:
            continue
        if tag in (0x21, 0x23):
            value, = struct.unpack(">i", value)
        elif tag == 0x22 and value in (b"\x00", b"\x01"):
            value = bool(value[0])
        elif tag in (0x30, 0x41, 0x42, 0x44):
            value = value.decode("utf-8", "replace")
        else:
            continue
        attrs[name].append(value)
    raise ValueError("Missing end of IPP attributes")


def _fields(record):
    return dict(item.split("=", 1) for item in record.split(";") if "=" in item)


def _number(record, key):
    try:
        return int(record[key])
    except (KeyError, ValueError):
        return -2


def _paper(trays):
    levels = {}
    for record in trays:
        tray = _fields(record)
        if tray.get("name", "").lower() == "auto":
            continue
        # PWG input dimensions are in hundredths of a millimetre, in either orientation.
        dims = tuple(sorted((_number(tray, "mediafeed"), _number(tray, "mediaxfeed"))))
        size = {(21000, 29700): "A4", (29700, 42000): "A3"}.get(dims)
        if not size:
            continue
        level, capacity = _number(tray, "level"), _number(tray, "maxcapacity")
        status = _number(tray, "status")
        # RFC 8011 reports 19 for empty, 8 for low. A bare 0 from Canon
        # can appear even for an available tray. Don't infer empty from it.
        bars = None
        if status == 19 and level <= 0:
            bars = 0
        elif status == 8:
            bars = 1
        elif 0 < level <= capacity:
            # Approximate thirds for the website, not hardware sensor thresholds.
            bars = (3 * level + capacity - 1) // capacity
        levels.setdefault(size, []).append(bars)
    # With several trays of one size, show the fullest known tray. An
    # unmeasured second source prevents declaring the entire size empty.
    result = {}
    for size, values in levels.items():
        best = max((v for v in values if v is not None), default=None)
        result[size] = None if best == 0 and None in values else best
    return result


def _diagnostics(attrs):
    def first(key):
        return next(iter(attrs.get(key, ())), None)

    toner = None
    for record in attrs.get("printer-supply", ()):
        supply = _fields(record)
        if supply.get("type") != "toner" or supply.get("colorantname") != "black":
            continue
        level, capacity = _number(supply, "level"), _number(supply, "maxcapacity")
        if capacity > 0 and 0 <= level <= capacity:
            toner = round(100 * level / capacity)
    reasons = [reason.removesuffix("-report").removesuffix("-warning").removesuffix("-error")
               for reason in attrs.get("printer-state-reasons", ()) if reason != "none"]
    return {
        "model": first("printer-make-and-model"),
        "state": {3: "idle", 4: "printing", 5: "stopped"}.get(first("printer-state")),
        "accepting": first("printer-is-accepting-jobs"),
        "queued": first("queued-job-count"),
        "toner": toner,
        "paper": _paper(attrs.get("printer-input-tray", ())),
        "alerts": list(dict.fromkeys(reasons)),
    }


def read_device_status(ip):
    """Cache errors as well as successes so a slow printer is not polled per visitor."""
    with _lock:
        if _cache.get("ip") == ip and time.monotonic() < _cache["until"]:
            return _cache["device"]
        device = None
        connection = http.client.HTTPConnection(ip, 631, timeout=2)
        try:
            connection.request("POST", "/ipp/print", _request(ip), {"Content-Type": "application/ipp"})
            response = connection.getresponse()
            if response.status == 200 and response.headers.get_content_type() == "application/ipp":
                attrs = _parse(response.read(_MAX_BYTES + 1))
                if attrs:
                    device = _diagnostics(attrs)
        except (OSError, http.client.HTTPException, struct.error, ValueError, AttributeError, TypeError):
            pass
        finally:
            connection.close()
        _cache.update(ip=ip, until=time.monotonic() + 15, device=device)
        return device
