"""Entry points executed only inside the document worker's in-memory filesystem."""
import math
from pathlib import Path

import fitz
from core.ink_saver import process_pdf_document

MAX_BYTES = 100 * 1024 * 1024
MAX_PAGES = 500
MAX_PAGE_POINTS = 16000


def open_file(source):
    path = Path(source)
    if path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")
    size = path.stat().st_size
    if not 8 <= size <= MAX_BYTES:
        raise ValueError("Choose a PDF up to 100 MiB.")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("This file is not a PDF.")
        stream.seek(max(0, size - 1024))
        if not stream.read().rstrip().endswith(b"%%EOF"):
            raise ValueError("Incomplete PDF. Export it again.")
    with fitz.open(source) as pdf:
        if pdf.needs_pass or pdf.is_encrypted or not pdf.is_pdf or pdf.xref_get_key(-1, "Encrypt")[0] != "null":
            raise ValueError("Choose an unlocked PDF.")
        if not 0 < len(pdf) <= MAX_PAGES:
            raise ValueError("Use a PDF with 1 to 500 pages.")
        for page in pdf:
            rect = page.rect
            w, h = math.ceil(rect.width), math.ceil(rect.height)
            if min(w, h) <= 0 or max(w, h) > MAX_PAGE_POINTS:
                raise ValueError("Page dimensions too large. Resize pages before printing.")
        return {"total_pages": len(pdf), "size": size}


def thumbnail(path, number):
    with fitz.open(path) as pdf:
        page = pdf[number - 1]
        scale = 260 / max(page.rect.width, page.rect.height, 1)
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale)).tobytes("jpeg")


def preview(path, number):
    with fitz.open(path) as pdf:
        page = pdf[number - 1]
        scale = min(3, 1600 / max(page.rect.width, page.rect.height))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        return {"page": number, "total_pages": len(pdf), "image": pix.tobytes("png")}


def export_file(path, output, pages, nup, progress):
    process_pdf_document(path, output, "normal", pages, invert_color=False,
                         nup=nup, progress=progress, max_bytes=MAX_BYTES)
    if Path(output).stat().st_size > MAX_BYTES:
        raise ValueError("Output too large. Select fewer pages.")
