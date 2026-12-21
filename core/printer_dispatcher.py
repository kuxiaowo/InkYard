"""
Printer Dispatcher for Printer InkSaver
Dispatches processed PDFs to Canon / Ricoh / Network printers via:
1. LPD (RFC 1179) over Port 515 with student name and job name in control file
2. PJL + Raw Socket over Port 9100
3. IPP (Internet Printing Protocol RFC 8010) over Port 631
4. Native CUPS `lp` command (macOS / Linux)
"""

import os
import re
import secrets
import socket
import struct
import subprocess
import time
import urllib.request
from urllib.parse import urlsplit


# IPP media-size dimensions in hundredths of a millimetre.
IPP_MEDIA = {"A4": (21000, 29700), "A3": (29700, 42000)}


class PrintRejected(RuntimeError):
    """A definite refusal before the printer accepted this job."""


def check_printer_connectivity(ip: str = "192.0.2.1", timeout: float = 1.2) -> dict:
    """
    Test printer reachability across common printing ports (515, 631, 9100).
    """
    routes = {631: "ipp", 515: "lpd", 9100: "socket"}
    results = {}
    is_online = False
    t_start = time.time()
    
    for port in routes:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect((ip, port))
            results[str(port)] = True
            is_online = True
        except Exception:
            results[str(port)] = False
        finally:
            s.close()
            
    latency_ms = round((time.time() - t_start) * 1000, 1)
    
    return {
        "online": is_online,
        "ip": ip,
        "ports": results,
        "latency_ms": latency_ms,
        "recommended_protocol": next((name for port, name in routes.items() if results[str(port)]), None),
    }


def build_pjl_payload(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> bytes:
    """
    Wrap PDF in standard PJL (Printer Job Language) header and trailer.
    PJL is recognized by Canon, HP, Ricoh, Brother, Xerox printers.
    Supports binding edge (LONGEDGE vs SHORTEDGE) and collate (ON vs OFF).
    """
    duplex_val = "ON" if duplex else "OFF"
    binding_val = "SHORTEDGE" if (duplex and str(binding).lower() == "short") else "LONGEDGE"
    collate_val = "ON" if collate else "OFF"
    # Allow letters, numbers, spaces, hyphens, underscores, and unicode characters
    clean_student = " ".join((student_name or "Student").split()).strip()
    clean_job = " ".join((job_name or "Document.pdf").split()).strip()
    
    if paper != "auto" and paper not in IPP_MEDIA:
        raise ValueError("Invalid paper size")
    paper_command = "" if paper == "auto" else f"@PJL SET PAPER = {paper}\r\n"
    pjl_header = (
        f"\x1b%-12345X@PJL\r\n"
        f'@PJL SET USERNAME = "{clean_student}"\r\n'
        f'@PJL SET JOBNAME = "{clean_job}"\r\n'
        f"@PJL SET COPIES = {copies}\r\n"
        f"@PJL SET QTY = {copies}\r\n"
        f"{paper_command}"
        f"@PJL SET DUPLEX = {duplex_val}\r\n"
        f"@PJL SET BINDING = {binding_val}\r\n"
        f"@PJL SET COLLATE = {collate_val}\r\n"
        f"@PJL SET HOLD = ON\r\n"
        f"@PJL SET HOLDTYPE = HOLD\r\n"
        f"@PJL ENTER LANGUAGE = PDF\r\n"
    ).encode("utf-8")
    
    pjl_footer = b"\r\n\x1b%-12345X@PJL EOJ\r\n\x1b%-12345X"
    
    return pjl_header + pdf_bytes + pjl_footer


def send_via_lpd(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    ip: str = "192.0.2.1",
    queue: str = "print",
    timeout: float = 10.0,
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> dict:
    """
    Send job via Line Printer Daemon (LPD) protocol RFC 1179.
    Places student_name in LPD control file ('P' and 'L' attributes)
    so Canon's Secure Print / Hold queue displays the user on its screen.
    Uses 'l' (binary raw mode) so PDF binary control characters are not escaped.
    """
    clean_user = " ".join((student_name or "Student").split()).strip()
    clean_job = " ".join((job_name or "Document.pdf").split()).strip()
    hostname = "localhost"
    job_id = f"{secrets.randbelow(1000):03d}"
    
    # Request duplex, binding, collate and hold when supported by the printer.
    payload = build_pjl_payload(pdf_bytes, student_name, job_name, duplex, copies, binding=binding, collate=collate, paper=paper)
    
    # Build LPD control file content (RFC 1179: 'l' for binary raw print stream)
    cf_lines = [
        f"H{hostname}",
        f"P{clean_user}",
        f"J{clean_job}",
        f"C{clean_user}",
        f"L{clean_user}",
        f"N{clean_job}",
        f"ldfA{job_id}{hostname}",
        f"UdfA{job_id}{hostname}",
    ]
    cf_data = ("\n".join(cf_lines) + "\n").encode("utf-8")
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    
    try:
        s.connect((ip, 515))
        
        # 1. Receive-a-printer-job command: \x02<queue>\n
        s.sendall(f"\x02{queue}\n".encode("ascii"))
        ack = s.recv(1)
        if ack != b"\x00":
            # Retry with empty or direct queue
            s.close()
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((ip, 515))
            s.sendall(b"\x02direct\n")
            ack = s.recv(1)
            if ack != b"\x00":
                raise PrintRejected(f"LPD queue rejected by printer: ack={ack!r}")
                
        # 2. Receive control file command: \x02<count> cfA<id><host>\n
        cf_cmd = f"\x02{len(cf_data)} cfA{job_id}{hostname}\n".encode("ascii")
        s.sendall(cf_cmd)
        ack = s.recv(1)
        if ack != b"\x00":
            raise PrintRejected(f"LPD control file cmd rejected: ack={ack!r}")
            
        # Send control file bytes + 0x00
        s.sendall(cf_data + b"\x00")
        ack = s.recv(1)
        if ack != b"\x00":
            raise PrintRejected(f"LPD control file data rejected: ack={ack!r}")
            
        # 3. Receive data file command: \x03<count> dfA<id><host>\n
        df_cmd = f"\x03{len(payload)} dfA{job_id}{hostname}\n".encode("ascii")
        s.sendall(df_cmd)
        ack = s.recv(1)
        if ack != b"\x00":
            raise PrintRejected(f"LPD data file cmd rejected: ack={ack!r}")
            
        # Send data file bytes + 0x00
        s.sendall(payload + b"\x00")
        ack = s.recv(1)
        if ack != b"\x00":
            raise RuntimeError(f"LPD data transfer rejected: ack={ack!r}")
            
        return {
            "success": True,
            "protocol": "LPD (RFC 1179)",
            "message": f"LPD data acknowledged for '{student_name}'.",
            "bytes_sent": len(payload)
        }
    finally:
        s.close()


def send_via_raw_socket(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    ip: str = "192.0.2.1",
    port: int = 9100,
    timeout: float = 10.0,
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> dict:
    """
    Send job via RAW JetDirect socket (Port 9100) with PJL header.
    """
    payload = build_pjl_payload(pdf_bytes, student_name, job_name, duplex, copies, binding=binding, collate=collate, paper=paper)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        s.sendall(payload)
        return {
            "success": True,
            "protocol": "RAW Socket (9100)",
            "message": f"Job streamed to Canon printer for '{student_name}'.",
            "bytes_sent": len(payload)
        }
    finally:
        s.close()


def send_via_cups_cli(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    printer_name: str = None,
    printer_ip: str = "192.0.2.1",
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> dict:
    """
    Send job via macOS / Linux CUPS CLI (`lp`).
    Searches lpstat -v for any printer device matching target IP.
    """
    devices = subprocess.run(["lpstat", "-v"], stdout=subprocess.PIPE, text=True, env={**os.environ, "LC_ALL": "C"},
                             timeout=3, check=True)
    queues = []
    for line in devices.stdout.splitlines():
        match = re.fullmatch(r"device for ([\w.-]+): (\S+)", line)
        if match and urlsplit(match[2]).hostname == printer_ip:
            queues.append(match[1])
    if not printer_name and len(queues) == 1:
        printer_name = queues[0]
    if printer_name not in queues:
        raise PrintRejected("No unique matching CUPS queue")

    if not duplex:
        sides_val = "one-sided"
    elif str(binding).lower() == "short":
        sides_val = "two-sided-short-edge"
    else:
        sides_val = "two-sided-long-edge"

    cmd = [
        "lp", "-d", printer_name,
        "-t", job_name,
        "-U", student_name,
        "-n", str(copies),
        "-o", f"sides={sides_val}",
        *(["-o", f"media={paper}"] if paper != "auto" else []),
        "-o", f"Collate={'True' if collate else 'False'}",
        "-"
    ]
    
    proc = subprocess.run(cmd, input=pdf_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
    if proc.returncode == 0:
        return {
            "success": True,
            "protocol": "CUPS",
            "job_id": proc.stdout.decode(errors="replace").strip()
        }
    else:
        raise PrintRejected("CUPS rejected the job")


def build_ipp_print_request(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    ip: str = "192.0.2.1",
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> bytes:
    """
    Construct binary IPP 2.0 Print-Job request (RFC 8010 / RFC 2910).
    """
    # IPP Header: version 2.0 (0x02, 0x00), operation Print-Job (0x0002), request-id (1)
    header = struct.pack(">BBHI", 2, 0, 0x0002, 1)
    
    # Operation attributes tag = 0x01
    body = b"\x01"
    
    def add_attr(tag, name, value):
        res = struct.pack(">B", tag)
        res += struct.pack(">H", len(name)) + name.encode("utf-8")
        if isinstance(value, str):
            val_bytes = value.encode("utf-8")
        elif isinstance(value, int):
            val_bytes = struct.pack(">i", value)
        elif isinstance(value, bytes):
            val_bytes = value
        else:
            val_bytes = str(value).encode("utf-8")
        res += struct.pack(">H", len(val_bytes)) + val_bytes
        return res

    # attributes-charset (0x47)
    body += add_attr(0x47, "attributes-charset", "utf-8")
    # attributes-natural-language (0x48)
    body += add_attr(0x48, "attributes-natural-language", "en")
    # printer-uri (0x45)
    body += add_attr(0x45, "printer-uri", f"ipp://{ip}:631/ipp/print")
    # requesting-user-name (0x42)
    body += add_attr(0x42, "requesting-user-name", student_name)
    # job-name (0x42)
    body += add_attr(0x42, "job-name", job_name)
    body += add_attr(0x22, "ipp-attribute-fidelity", b"\x01")
    # document-format (0x49)
    body += add_attr(0x49, "document-format", "application/pdf")
    
    if not duplex:
        sides_val = "one-sided"
    elif str(binding).lower() == "short":
        sides_val = "two-sided-short-edge"
    else:
        sides_val = "two-sided-long-edge"
    body += b"\x02"  # job-attributes-tag
    body += add_attr(0x44, "sides", sides_val)
    if paper != "auto":
        # Nested IPP collections use memberAttrName and unnamed values.
        # Leave media-source unset so the printer chooses a matching tray.
        width, height = IPP_MEDIA[paper]
        body += add_attr(0x34, "media-col", b"")
        body += add_attr(0x4A, "", "media-size")
        body += add_attr(0x34, "", b"")
        for key, dimension in (("x-dimension", width), ("y-dimension", height)):
            body += add_attr(0x4A, "", key)
            body += add_attr(0x21, "", dimension)
        body += add_attr(0x37, "", b"") * 2
    body += add_attr(0x21, "copies", copies)
    handling = "separate-documents-collated-copies" if collate else "separate-documents-uncollated-copies"
    body += add_attr(0x44, "multiple-document-handling", handling)
    
    # End-of-attributes tag = 0x03
    body += b"\x03"
    
    return header + body + pdf_bytes


def send_via_ipp(
    pdf_bytes: bytes,
    student_name: str,
    job_name: str,
    duplex: bool = True,
    copies: int = 1,
    ip: str = "192.0.2.1",
    timeout: float = 10.0,
    binding: str = "long",
    collate: bool = True,
    paper: str = "auto",
) -> dict:
    """
    Send job via Internet Printing Protocol (IPP) over HTTP port 631.
    """
    req_data = build_ipp_print_request(pdf_bytes, student_name, job_name, duplex, copies, ip, binding=binding, collate=collate, paper=paper)
    url = f"http://{ip}:631/ipp/print"
    
    req = urllib.request.Request(
        url,
        data=req_data,
        headers={
            "Content-Type": "application/ipp",
            "User-Agent": "InkYard/1.0"
        }
    )
    # Redirects must never forward a document to an unconfigured device.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as resp:
        header = resp.read(8)
        if len(header) != 8:
            raise RuntimeError("Truncated IPP response")
        major, minor, status, request_id = struct.unpack(">BBHI", header)
        if major not in (1, 2) or request_id != 1:
            raise RuntimeError("Unexpected IPP response")
        if status > 0xff:
            raise PrintRejected(f"IPP rejected job (0x{status:04x})")
        return {"success": True, "protocol": "IPP", "bytes_sent": len(req_data)}


def dispatch_print_job(pdf_bytes, student_name, job_name, duplex, copies, printer_ip,
                       preferred_protocol, binding, collate, paper="auto"):
    """Submit once. A timeout after transmission cannot safely be retried."""
    routes = {"lpd": send_via_lpd, "socket": send_via_raw_socket,
              "ipp": send_via_ipp, "cups": send_via_cups_cli}
    if paper != "auto" and paper not in IPP_MEDIA:
        raise ValueError("Invalid paper size")
    if preferred_protocol not in routes:
        raise ValueError("No supported print protocol selected")
    target = {"printer_ip" if preferred_protocol == "cups" else "ip": printer_ip}
    return routes[preferred_protocol](pdf_bytes, student_name, job_name, duplex, copies,
                                      binding=binding, collate=collate, paper=paper, **target)
