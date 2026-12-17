"""Serve InkYard's browser engine and relay finished PDFs to one configured printer."""
from functools import lru_cache
import gzip
import hmac
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import threading
import time
from urllib.parse import unquote
import webbrowser

from flask import Flask, abort, jsonify, render_template, request
from pypdf import PdfReader

from core import telemetry
from core.printer_status import read_device_status
from core.printer_dispatcher import PrintRejected, check_printer_connectivity, dispatch_print_job
from setup_runtime import LOCK, RUNTIME, prepare

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=100 * 1024 * 1024,
    DATABASE=BASE_DIR / "logs" / "jobs.sqlite3",
    PRINTER_IP=os.getenv("INKYARD_PRINTER_IP", "").strip(),
    PROTOCOL=os.getenv("INKYARD_PROTOCOL", "auto"),
    TOKENS=tuple(t.strip() for t in os.getenv("INKYARD_PRINT_TOKENS", "").split(",") if t.strip()),
)
if any(not key.isascii() or not key.isprintable() for key in app.config["TOKENS"]):
    raise ValueError("Notice tokens must be printable ASCII")
if app.config["PRINTER_IP"]:
    ipaddress.IPv4Address(app.config["PRINTER_IP"])
if app.config["PROTOCOL"] not in ("auto", "lpd", "ipp", "cups", "socket"):
    raise ValueError("Unknown INKYARD_PROTOCOL")

_status_lock = threading.Lock()
_status_cache = {}
_relay_slots = threading.BoundedSemaphore(2)


def authorize_notice():
    value = request.headers.get("Authorization", "")
    if not value.startswith("Bearer ") or not value.isascii():
        abort(401)
    token = value[7:]
    if not any(hmac.compare_digest(token, key) for key in app.config["TOKENS"]):
        abort(403)


@lru_cache(maxsize=4)
def compressed_module(name):
    # Versioned module names are immutable. Compress each at most once per worker.
    return gzip.compress((RUNTIME / name).read_bytes(), compresslevel=6, mtime=0)


@app.get("/static/runtime/<path:name>")
def browser_asset(name):
    if name not in LOCK:
        abort(404)
    if name.endswith((".mjs", ".js")) and request.accept_encodings["gzip"] > 0:
        response = app.response_class(compressed_module(name), mimetype="text/javascript")
        response.headers["Content-Encoding"] = "gzip"
        response.add_etag()
        response.make_conditional(request)
    else:
        response = app.send_static_file("runtime/" + name)
    if name.endswith((".mjs", ".js")):
        response.vary.add("Accept-Encoding")
    return response


@app.after_request
def caching(response):
    # An optional, explicitly trusted static portal may use the gateway.
    if request.path in ("/api/print", "/api/printer_status"):
        origin = os.getenv("INKYARD_STATIC_ORIGIN", "").rstrip("/")
        if origin.startswith(("http://", "https://")) and request.headers.get("Origin") == origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-InkYard-Job"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.vary.add("Origin")
    if request.endpoint == "browser_asset" and response.status_code in (200, 206, 304):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def is_valid_lan_ip(ip: str) -> bool:
    """Check if an IPv4 address is a valid, reachable physical LAN address."""
    if not ip or not isinstance(ip, str):
        return False
    ip = ip.strip()
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit() or not (0 <= int(p) <= 255):
            return False
    # Avoid loopback, APIPA link-local, VPN/tunnel clash ranges, and zero IP
    if ip.startswith("127.") or ip.startswith("169.254.") or ip.startswith("198.18.") or ip.startswith("0."):
        return False
    return True


def get_local_ip(target_hint: str = "192.0.2.1") -> str:
    """
    Retrieve machine's primary local IP for network devices (iPad, other laptops).
    Prioritizes real physical LAN adapters (Wi-Fi/Ethernet) and avoids virtual/VPN tunnel adapters.
    """
    import subprocess
    import re

    # 1. On macOS, query active physical Wi-Fi / Ethernet interface (en0, en1, en2, en3, en4)
    if sys.platform == "darwin":
        for iface in ["en0", "en1", "en2", "en3", "en4"]:
            try:
                res = subprocess.run(["ipconfig", "getifaddr", iface], stdout=subprocess.PIPE, text=True, timeout=1)
                ip = res.stdout.strip()
                if is_valid_lan_ip(ip):
                    return ip
            except Exception:
                pass

    # 2. On Windows, parse ipconfig for active Wi-Fi / Ethernet IPv4 address (English & Multilingual)
    if sys.platform == "win32":
        try:
            res = subprocess.run(["ipconfig"], stdout=subprocess.PIPE, timeout=2)
            # Safely decode with mbcs/gbk or fallback to utf-8, avoiding UnicodeDecodeError
            try:
                stdout_text = res.stdout.decode("mbcs", errors="replace")
            except Exception:
                stdout_text = res.stdout.decode("utf-8", errors="replace")
            # Matches both English ('IPv4 Address . . . : 192.168.x.x') and Chinese ('IPv4 地址 . . . : 192.168.x.x')
            matches = re.findall(r"(?:IPv4 Address|IPv4 地址|IPv4|IP Address)[^\r\n:]*:\s*([\d\.]+)", stdout_text, re.IGNORECASE)
            for cand in matches:
                cand = cand.strip()
                if is_valid_lan_ip(cand):
                    return cand
        except Exception:
            pass

    # 3. Inspect active network interfaces via socket route to printer target
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((target_hint, 80))
        ip = s.getsockname()[0]
        s.close()
        if is_valid_lan_ip(ip):
            return ip
    except Exception:
        pass

    # 4. Fallback to connecting towards common DNS / gateway routes
    for gateway_cand in ["8.8.8.8", "1.1.1.1", "192.168.1.1", "10.0.0.1", "172.16.0.1"]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((gateway_cand, 80))
            ip = s.getsockname()[0]
            s.close()
            if is_valid_lan_ip(ip):
                return ip
        except Exception:
            pass

    # 5. Hostname fallback / address enumeration
    try:
        host_ip = socket.gethostbyname(socket.gethostname())
        if is_valid_lan_ip(host_ip):
            return host_ip
    except Exception:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            cand = info[4][0]
            if is_valid_lan_ip(cand):
                return cand
    except Exception:
        pass

    return "127.0.0.1"


def portal_info():
    port = request.environ.get("SERVER_PORT", "5000")
    public_url = os.getenv("INKYARD_PORTAL_URL", "").rstrip("/")
    ip = get_local_ip(app.config["PRINTER_IP"] or "192.0.2.1") if not public_url else None
    return {"local_ip": ip, "port": port,
            "portal_url": public_url or f"http://{ip}:{port}",
            "localhost_url": f"http://localhost:{port}"}


@app.get("/")
def index():
    return render_template("index.html", ipp_uri=os.getenv("INKYARD_IPP_URI", ""),
                           portal_url=os.getenv("INKYARD_PORTAL_URL", "").strip(),
                           has_signature=(BASE_DIR / "static/images/signature.png").is_file())


@app.get("/api/network_info")
def network_info():
    return jsonify(portal_info())


def printer_status():
    ip = app.config["PRINTER_IP"]
    if not ip:
        return {"online": False, "ip": "", "recommended_protocol": None}
    with _status_lock:
        if _status_cache.get("ip") != ip or time.monotonic() >= _status_cache["until"]:
            status = check_printer_connectivity(ip)
            _status_cache.update(ip=ip, until=time.monotonic() + 15, status=status)
        return _status_cache["status"]


@app.get("/api/printer_status")
def status_endpoint():
    status = printer_status()
    port = {"lpd": "515", "ipp": "631", "socket": "9100"}.get(app.config["PROTOCOL"])
    online = status["ports"].get(port, False) if port and status["ip"] else status["online"]
    # IPP diagnostics are optional. Never wait for them when dispatching a PDF.
    device = read_device_status(status["ip"]) if status.get("ports", {}).get("631") else None
    return jsonify(ip=status["ip"], online=online, enabled=bool(status["ip"]), device=device)


@app.get("/api/stats")
def stats_endpoint():
    return jsonify(telemetry.stats(app.config["DATABASE"]))


@app.route("/api/ads", methods=["GET", "POST"])
def ads_endpoint():
    db = app.config["DATABASE"]
    if request.method == "GET":
        return jsonify(telemetry.notices(db))
    authorize_notice()
    if not request.content_length or request.content_length > 8192:
        abort(413)
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    item = {key: str(data.get(key, "")).strip()[:size] for key, size in
            (("title", 60), ("tagline", 80), ("desc", 200), ("contact", 50), ("badge", 20))}
    if not item["title"]:
        abort(400)
    return jsonify(telemetry.notices(db, item))


def validate_job(data, pdf):
    if not isinstance(data, dict) or data.get("paper", "auto") not in ("auto", "A4", "A3"):
        raise ValueError
    if set(data) - {"paper"} != {
        "job_id", "student_name", "job_name", "duplex", "collate", "binding",
        "copies", "nup", "pages", "saving",
    }:
        raise ValueError
    if not re.fullmatch("[a-f0-9]{32}", data["job_id"]):
        raise ValueError
    for key in ("student_name", "job_name"):
        value = data[key]
        if (not isinstance(value, str) or not value.strip() or len(value.encode()) > 160
                or not value.isprintable() or '"' in value or "\\" in value):
            raise ValueError
    if (type(data["pages"]) is not int or not 1 <= data["pages"] <= 500
            or type(data["copies"]) is not int or not 1 <= data["copies"] <= 50
            or type(data["nup"]) is not int or data["nup"] not in (1, 2, 4)
            or data["binding"] not in ("long", "short")
            or type(data["duplex"]) is not bool or type(data["collate"]) is not bool
            or type(data["saving"]) not in (int, float) or not 0 <= data["saving"] <= 100):
        raise ValueError
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError
    # Verify the number of imposed sides for print statistics. Never render on the host.
    reader = PdfReader(io.BytesIO(pdf), strict=True)
    if reader.is_encrypted or len(reader.pages) != math.ceil(data["pages"] / data["nup"]):
        raise ValueError
    return math.ceil(len(reader.pages) / (2 if data["duplex"] else 1)) * data["copies"]


@app.post("/api/print")
def relay():
    if not app.config["PRINTER_IP"]:
        return jsonify(error="Printing is not configured."), 503
    if request.mimetype != "application/pdf" or not request.content_length:
        abort(415)
    if not _relay_slots.acquire(blocking=False):
        return jsonify(error="Printer busy. Try again later."), 503
    try:
        return submit(request.get_data(cache=False))
    finally:
        _relay_slots.release()


def submit(pdf):
    try:
        data = json.loads(unquote(request.headers["X-InkYard-Job"]))
        sheets = validate_job(data, pdf)
    except Exception:
        return jsonify(error="Check the PDF, title, name and print settings."), 400
    protocol = app.config["PROTOCOL"]
    if protocol == "auto":
        protocol = printer_status()["recommended_protocol"]
        if not protocol:
            return jsonify(error="No printer port is available."), 503

    job_id = data["job_id"]
    db = app.config["DATABASE"]
    pages = data["pages"] * data["copies"]
    if not telemetry.reserve(db, job_id, pages, sheets, data["duplex"], 0.0):
        return jsonify(error="Already submitted. Check the printer queue before retrying."), 409
    options = {key: data[key] for key in
               ("student_name", "job_name", "duplex", "copies", "binding", "collate")}
    try:
        result = dispatch_print_job(pdf, printer_ip=app.config["PRINTER_IP"],
                                    preferred_protocol=protocol, paper=data.get("paper", "auto"), **options)
    except PrintRejected:
        result = {"success": False}
    except Exception as exc:
        # An interruption may occur after acceptance. Do not submit to a second route.
        app.logger.warning("Dispatch interrupted (%s)", type(exc).__name__)
        telemetry.finish(db, job_id, "unknown")
        return jsonify(error="Delivery uncertain. Check the printer queue before retrying."), 502
    if not result.get("success"):
        telemetry.finish(db, job_id, "failed")
        return jsonify(error="Printer rejected the job."), 502
    telemetry.finish(db, job_id, "submitted")
    return jsonify(success=True, job_id=job_id, protocol=protocol, sheets=sheets)


def find_available_port(preferred_port: int = 5000) -> int:
    """
    Find an open port, gracefully handling macOS AirPlay Receiver on port 5000
    and avoiding Windows SO_REUSEADDR port-hijacking conflicts.
    """
    raw_candidates = [preferred_port, 5000, 5050, 8080, 8000, 3000]
    candidates = []
    for c in raw_candidates:
        if c not in candidates:
            candidates.append(c)

    for p in candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if sys.platform == "win32":
                excl_opt = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
                if excl_opt is not None:
                    try:
                        s.setsockopt(socket.SOL_SOCKET, excl_opt, 1)
                    except OSError:
                        pass
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", p))
                return p
            except OSError:
                continue
    return preferred_port


def start_server(host="0.0.0.0", port=None):
    """Entrypoint to run the server."""
    prepare()
    if port is None:
        env_port = os.environ.get("PORT")
        if env_port:
            port = int(env_port)
        else:
            port = find_available_port(5000)
    os.environ["PORT"] = str(port)

    local_ip = get_local_ip(app.config["PRINTER_IP"] or "192.0.2.1")
    print("=" * 65, flush=True)
    print("  [InkYard - Apple Style Local Print Portal]", flush=True)
    print(f"  * Local access:    http://localhost:{port}", flush=True)
    print(f"  * Network access:  http://{local_ip}:{port} (iPad / Phone / Laptops)", flush=True)
    print(f"  * NOTE: Always include ':{port}' in browser URL (not bare 'localhost')", flush=True)
    print(f"  * Default Printer: {app.config['PRINTER_IP'] or 'local processing only'}", flush=True)
    print("=" * 65, flush=True)

    if sys.platform == "win32" and os.environ.get("INKYARD_NO_BROWSER") != "1":
        def _open_portal():
            try:
                webbrowser.open(f"http://localhost:{port}")
            except Exception:
                pass
        timer = threading.Timer(1.5, _open_portal)
        timer.daemon = True
        timer.start()

    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    try:
        start_server(host="0.0.0.0")
    except Exception as e:
        print(f"\n[CRITICAL ERROR] 服务启动异常 / Server failed to start: {e}", flush=True)
        try:
            input("按任意键退出 / Press Enter to exit...")
        except Exception:
            pass
        sys.exit(1)

