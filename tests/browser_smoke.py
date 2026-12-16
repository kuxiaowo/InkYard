"""Run explicitly with unittest discover -s tests -p browser_smoke.py and installed Chrome."""
import logging
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from docx import Document
from pptx import Presentation
from PIL import Image
import pymupdf
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from server import app
from setup_runtime import prepare


class BrowserSmoke(unittest.TestCase):
    def test_browser_to_gateway(self):
        prepare()
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            app.config, TESTING=True, DATABASE=Path(folder) / "jobs.sqlite3",
            TOKENS=("test-only",), PRINTER_IP="192.0.2.1", PROTOCOL="ipp", DAILY_SHEETS=50,
        ), patch("server.printer_status", return_value={"ip": "192.0.2.1", "ports": {"631": True}}), \
                patch("server.dispatch_print_job") as printer, sync_playwright() as pw:
            printer.side_effect = [{"success": True}, {"success": False}]
            server = make_server("127.0.0.1", 0, app, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            page.set_default_timeout(90000)
            errors, posts = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda r: posts.append(r.url) if r.method != "GET" else None)
            url = f"http://127.0.0.1:{server.server_port}"
            page.goto(url)
            with pymupdf.open() as pdf:
                for i in range(5):
                    pdf.new_page(width=280, height=350).insert_text((20, 40), f"Example {i}")
                original = pdf.tobytes()
            page.locator("#fileInput").set_input_files([
                {"name": "first.pdf", "mimeType": "application/pdf", "buffer": original},
                {"name": "second.txt", "mimeType": "text/plain", "buffer": "中文测试".encode()},
            ])
            expect(page.locator(".queue-item-name")).to_have_count(2, timeout=90000)
            expect(page.locator("#downloadBtn")).to_be_enabled(timeout=90000)
            page.wait_for_function("document.getElementById('procImg').naturalWidth > 0")
            # Exercise each original algorithm in the actual WASM worker.
            for mode in ("matrix", "slide_clean", "line_art", "normal"):
                previous = page.locator("#procImg").get_attribute("src")
                page.click(f'[data-mode="{mode}"]')
                page.wait_for_function("""src => {
                  const img = document.getElementById("procImg");
                  return img.src !== src && img.naturalWidth > 0;
                }""", arg=previous)
            page.fill("#studentName", "Test")
            page.fill("#accessCode", "test-only")
            page.click("#deselectAllPagesBtn")
            page.click("#batchPrintBtn")
            expect(page.locator("#toast")).to_contain_text("Select valid pages")
            page.locator(".queue-item-name").nth(1).click()
            page.locator(".queue-item-name").first.click()
            expect(page.locator("#downloadBtn")).to_be_disabled()
            page.fill("#pageRange", "1,999")
            expect(page.locator("#printBtn")).to_be_disabled()
            page.fill("#pageRange", "1-4")
            page.click("#advancedSettingsToggle")
            page.click('[data-nup="4"]')
            page.fill("#copiesInput", "2")
            page.evaluate("""() => {
              for (const mode of ['matrix','line_art','slide_clean','eco'])
                document.querySelector('[data-mode="'+mode+'"]').click();
              document.querySelectorAll('.page-thumb-paper')[2].click();
            }""")
            expect(page.locator("#pageStepperLabel")).to_have_text("Page 3 of 5", timeout=30000)
            with page.expect_download() as download:
                page.click("#downloadBtn")
            output = download.value.path().read_bytes()
            with pymupdf.open(stream=output, filetype="pdf") as pdf:
                self.assertEqual(len(pdf), 1)
            self.assertFalse(posts)
            page.click("#batchPrintBtn")
            expect(page.locator("#resultHeading")).to_have_text("1 of 2 sent", timeout=60000)
            self.assertEqual(posts, [url + "/api/print"] * 2)
            self.assertEqual(printer.call_args_list[0].args[0], output)
            self.assertEqual(page.request.get(url + "/api/stats").json()["total_sheets_used"], 2)
            page.click("#closeModalBtn")
            page.locator(".queue-item-name").nth(1).click()
            page.click('[data-mode="normal"]')
            page.click('[data-nup="1"]')
            with page.expect_download() as download:
                page.click("#downloadBtn")
            with pymupdf.open(download.value.path(), filetype="pdf") as pdf:
                self.assertIn("中文测试", pdf[0].get_text())
            files = []
            for ext in ("png", "docx", "pptx", "pages"):
                path = Path(folder) / ("sample." + ext)
                if ext == "png":
                    Image.new("RGB", (240, 320), "blue").save(path)
                if ext == "docx":
                    doc = Document()
                    doc.add_paragraph("Example")
                    doc.save(path)
                if ext == "pptx":
                    slides = Presentation()
                    slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text = "Example"
                    slides.save(path)
                if ext == "pages":
                    with zipfile.ZipFile(path, "w") as archive:
                        archive.writestr("QuickLook/Preview.pdf", original)
                files.append(path)
            page.locator("#fileInput").set_input_files(files)
            expect(page.locator(".queue-item-name")).to_have_count(6, timeout=60000)
            # Opening, rendering and saving must continue after the gateway goes away.
            page.context.set_offline(True)
            page.locator(".queue-item-name").nth(2).click()
            with page.expect_download() as download:
                page.click("#downloadBtn")
            with pymupdf.open(download.value.path(), filetype="pdf") as pdf:
                self.assertEqual(len(pdf), 1)
            for width in (390, 320, 768, 1024):
                page.set_viewport_size({"width": width, "height": 844})
                page.wait_for_timeout(350)
                overflow = page.evaluate("""() => Array.from(document.querySelectorAll("*"))
                  .filter(e => e.getBoundingClientRect().right > innerWidth+1)
                  .slice(0,8).map(e => e.className)""")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width, overflow)
            self.assertEqual(len(posts), 2)
            self.assertFalse(errors)
            browser.close()
