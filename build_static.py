"""Produce a PDF-only site for static hosting. The browser needs no Flask backend for IPP."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from jinja2 import Environment, FileSystemLoader
from setup_runtime import LOCK, ROOT, RUNTIME, prepare


def build(output, gateway="", ipp_uri="", *, direct_ipp_enabled=False):
    gateway = gateway.rstrip("/")
    if gateway:
        url = urlsplit(gateway)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                or url.path or url.query or url.fragment or "\\" in gateway):
            raise ValueError("Provide a gateway origin, e.g. https://print.example.edu")
    if ipp_uri:
        url = urlsplit(ipp_uri)
        if url.scheme not in ("ipp", "ipps") or not url.hostname or url.username is not None:
            raise ValueError("Provide an IPP printer URI without credentials.")
    prepare()
    template = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    signature = "static/images/signature.png"
    has_signature = (ROOT / signature).is_file()
    html = template.get_template("index.html").render(
        has_signature=has_signature,
        portal_url="", gateway_url=gateway, ipp_uri=ipp_uri, direct_ipp_enabled=direct_ipp_enabled,
    )
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as bundle:
        bundle.writestr("index.html", html)
        if has_signature:
            bundle.write(ROOT / signature, signature)
        bundle.write(ROOT / "static/css/apple_style.css", "static/css/apple_style.css")
        for name in ("qrcode.min.js", "i18n.js", "app.js", "documents.js", "document-worker.js", "poster.js", "ipp.js"):
            bundle.write(ROOT / "static/js" / name, "static/js/" + name)
        for name in LOCK:
            bundle.write(RUNTIME / name, "static/runtime/" + name)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="", help="Optional server origin (defaults to the portal directory)")
    parser.add_argument("--ipp-uri", default="", help="Optional initial printer URI")
    parser.add_argument("--output", default="InkYard-PDF.zip")
    args = parser.parse_args()
    print(build(args.output, args.gateway, args.ipp_uri).resolve())
