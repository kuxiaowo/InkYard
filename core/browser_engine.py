"""Entry points executed only inside the document worker's in-memory filesystem."""
import math
import zipfile
from pathlib import Path

import fitz
from PIL import Image
from core.converter import convert_to_pdf
from core.ink_saver import generate_page_preview, process_pdf_document

MAX_BYTES = 100 * 1024 * 1024
MAX_PAGES = 500
MAX_PIXELS = 12_000_000


def open_file(source, target):
    ext = Path(source).suffix
    if ext in (".docx", ".pptx", ".pages"):
        with zipfile.ZipFile(source) as archive:
            files = archive.infolist()
            if len(files) > 5000 or sum(item.file_size for item in files) > MAX_BYTES:
                raise ValueError("Archive too large. Export to PDF first.")
            if ext == ".pages" and not any(
                    f.filename.lower() in ("quicklook/preview.pdf", "preview.pdf")
                    or (f.filename.lower().startswith("quicklook/") and f.filename.lower().endswith(".pdf"))
                    for f in files):
                raise ValueError("No Pages PDF preview. Export this document as PDF first.")
    elif ext in (".jpg", ".jpeg", ".png", ".webp"):
        with Image.open(source) as image:
            if image.width * image.height > 32_000_000:
                raise ValueError("Resize the image to under 32 megapixels.")
    elif ext == ".txt" and Path(source).stat().st_size > 2_000_000:
        raise ValueError("Text file too large. Split it first.")
    if source != target:
        convert_to_pdf(source, target)
    size = Path(target).stat().st_size
    with fitz.open(target) as pdf:
        if pdf.needs_pass or not pdf.is_pdf:
            raise ValueError("Choose an unlocked PDF.")
        if size > MAX_BYTES or not 0 < len(pdf) <= MAX_PAGES:
            raise ValueError("Use a document up to 500 pages and 100 MiB.")
        for page in pdf:
            rect = page.rect
            w, h = math.ceil(rect.width * 2.5), math.ceil(rect.height * 2.5)
            if min(w, h) <= 0 or max(w, h) > 16000 or w * h > MAX_PIXELS:
                raise ValueError("Page dimensions too large. Resize pages before printing.")
        return {"total_pages": len(pdf), "size": size}


def thumbnail(path, number):
    with fitz.open(path) as pdf:
        page = pdf[number - 1]
        scale = 260 / max(page.rect.width, page.rect.height, 1)
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale)).tobytes("jpeg")


def preview(path, number, mode, invert):
    result = generate_page_preview(path, number - 1, mode, invert_color=invert, binary=True)
    result["original"] = result.pop("orig_b64")
    result["processed"] = result.pop("proc_b64")
    return result


def export_file(path, output, mode, pages, invert, nup, progress):
    metrics = process_pdf_document(path, output, mode, pages, invert_color=invert,
                                   nup=nup, progress=progress, max_bytes=MAX_BYTES)
    if Path(output).stat().st_size > MAX_BYTES:
        raise ValueError("Output too large. Select fewer pages.")
    return metrics
