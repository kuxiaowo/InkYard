"""Run with the inkyard-test Conda environment. Only listens on IPv4 loopback."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import threading
import logging

from flask import Flask, Response, abort, jsonify, request, render_template
from werkzeug.serving import make_server

from receiver import NAME, PATH, URL, Receiver

HOST = "127.0.0.1:631"
ORIGIN = "http://" + HOST
TOKEN = secrets.token_hex(24)
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
receiver = Receiver()
adding = threading.Lock()
ADD = f"Add-Printer -Name '{NAME}' -IppURL '{URL}' -ErrorAction Stop"
SHELL = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"

# The server remains unprivileged. Only this fixed, input-free Windows command
# asks for consent. Preserve the PrintManagement HRESULT across the UAC boundary.
INSTALL = r"""[Console]::OutputEncoding=[Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$command = @'
$env:PSModulePath = Join-Path $PSHOME 'Modules'
try {
    """ + ADD + r"""
} catch {
    if ($_.FullyQualifiedErrorId -match '0x([a-fA-F0-9]{8})') {
        exit ([Convert]::ToInt32($Matches[1], 16))
    }
    exit 1
}
'@
try {
    $arguments = '-NoProfile -NonInteractive -Command ' + [char]34 + $command + [char]34
    $process = Start-Process -FilePath "$PSHOME\powershell.exe" -Verb RunAs -WindowStyle Hidden -WorkingDirectory $PSHOME -ArgumentList $arguments -Wait -PassThru
    exit $process.ExitCode
} catch {
    if ($_.Exception.NativeErrorCode -eq 1223 -or $_.Exception.InnerException.NativeErrorCode -eq 1223) { exit 1223 }
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}"""


def installed():
    """Check the named local queue, independent of IPP queries or a command's exit code."""
    if os.name != "nt":
        return None

    class PrinterInfo4(c.Structure):
        _fields_ = [("name", w.LPWSTR), ("server", w.LPWSTR), ("attributes", w.DWORD)]

    enum = c.WinDLL("winspool.drv", use_last_error=True).EnumPrintersW
    needed, count = w.DWORD(), w.DWORD()
    enum(2, None, 4, None, 0, c.byref(needed), c.byref(count))
    if not needed.value:
        return False if not c.get_last_error() else None
    buf = c.create_string_buffer(needed.value)
    if not enum(2, None, 4, buf, len(buf), c.byref(needed), c.byref(count)):
        return None
    entries = c.cast(buf, c.POINTER(PrinterInfo4))
    return any(entries[i].name == NAME for i in range(count.value))


@app.before_request
def loopback_only():
    if request.remote_addr != "127.0.0.1" or request.host != HOST:
        abort(403)


@app.after_request
def private(response):
    response.headers.update({"Cache-Control": "no-store", "X-Frame-Options": "DENY",
                             "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; script-src 'nonce-" + TOKEN +
                             "'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    return response


@app.get("/")
def index():
    return render_template("index.html", token=TOKEN, url=URL, name=NAME, command=ADD)


@app.get("/state")
def state():
    with receiver.lock:
        summary = receiver.stats.copy()
    return jsonify(**summary, installed=installed(), busy=adding.locked())


def check_local_action():
    if (request.headers.get("Origin") != ORIGIN or not request.is_json
            or request.headers.get("X-InkYard-Token") != TOKEN):
        abort(403)


@app.post("/local/stop")
def stop():
    check_local_action()
    if adding.locked():
        return jsonify(error="正在添加打印机，请稍后再试。"), 409
    threading.Thread(target=app.config["STOP_SERVICE"], daemon=True).start()
    return jsonify(stopped=True)


@app.post("/local/add")
def add():
    check_local_action()
    if not adding.acquire(blocking=False):
        return jsonify(error="Windows 正在处理添加请求。"), 409
    try:
        current = installed()
        if current is None:
            return jsonify(error="无法读取本机打印队列。请检查 Windows 打印后台服务。"), 503
        if current:
            return jsonify(installed=True)
        try:
            result = subprocess.run([str(SHELL), "-NoProfile", "-NonInteractive", "-Command", INSTALL],
                                    capture_output=True, timeout=120, encoding="utf8", errors="replace",
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            return jsonify(error="Windows 响应超时，请先检查系统里的打印机列表。"), 504
        except OSError as exc:
            return jsonify(error=str(exc)), 503
        if installed():
            return jsonify(installed=True)
        code = result.returncode & 0xFFFFFFFF
        if code in (1223, 0x800704C7):
            return jsonify(error="已取消 Windows 授权。需要添加时可以再次点击。"), 409
        if code in (5, 0x80070005):
            return jsonify(error="Windows 仍拒绝访问（0x80070005）。请检查账户是否允许添加打印机，或使用系统设置手动添加。"), 403
        if code in (3012, 0x80070BC4):
            return jsonify(error="Windows 未识别打印机（0x80070BC4）。即使收到了 IPP 查询，系统仍可能无法识别设备。请检查打印地址和设备兼容性。"), 502
        error = result.stderr.strip() or result.stdout.strip()
        if code:
            return jsonify(error=f"添加失败（0x{code:08X}）。{error[:400]} 请检查下方 IPP 连接状态。"), 502
        return jsonify(error="还没检测到队列，请稍候或打开系统设置检查。"), 502
    finally:
        adding.release()


@app.get("/InkYard-Test.cmd")
def download():
    script = [
        "@echo off", "echo Add InkYard Test to Windows on this PC only.",
        "echo If access is denied, right-click this file and select Run as administrator.",
        "echo Receiver: " + URL,
        '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -NonInteractive -Command "if (Get-Printer -Name '
        + f"'{NAME}' -ErrorAction SilentlyContinue) {{ Write-Host 'Already installed.' }} "
        + "else { " + ADD + ' }"',
        "if errorlevel 1 (echo Could not add printer. Check the error above.) else (echo Check the InkYard test page.)",
        "pause", "",
    ]
    return Response("\r\n".join(script), content_type="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="InkYard-Test.cmd"'})


@app.post(PATH)
def ipp():
    if request.mimetype != "application/ipp":
        abort(415)
    try:
        answer = receiver.handle(request.get_data(cache=False))
    except (struct.error, ValueError):
        abort(400)
    return Response(answer, content_type="application/ipp")


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with make_server("127.0.0.1", 631, app, threaded=True) as server:
        app.config["STOP_SERVICE"] = server.shutdown
        print(ORIGIN, flush=True)
        if "--open" in sys.argv:
            import webbrowser
            webbrowser.open(ORIGIN)
        server.serve_forever()
