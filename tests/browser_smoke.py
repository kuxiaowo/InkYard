"""Run explicitly with unittest discover -s tests -p browser_smoke.py and installed Chrome."""
import logging
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import pymupdf
from playwright.sync_api import sync_playwright, expect
from werkzeug.exceptions import NotFound
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.serving import make_server

from server import app
from build_static import build
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
import struct
from setup_runtime import prepare


class BrowserSmoke(unittest.TestCase):
    def test_browser_to_gateway(self):
        prepare()
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            app.config, TESTING=True, DATABASE=Path(folder) / "jobs.sqlite3",
            TOKENS=(), PRINTER_IP="192.0.2.1", PROTOCOL="ipp",
        ), patch("server.printer_status", return_value={"ip": "192.0.2.1", "ports": {"631": True}}), \
                patch("server.read_device_status", return_value=dict(
                    model="Test printer", state="idle", accepting=True, toner=78, queued=0,
                    alerts=["media-empty", "media-low", "media-needed"])), \
                patch("server.dispatch_print_job") as printer, sync_playwright() as pw:
            printer.side_effect = [{"success": True}, {"success": False}]
            mount = "/print.example.edu"
            site = DispatcherMiddleware(NotFound(), {mount: app})
            server = make_server("127.0.0.1", 0, site, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            page.set_default_timeout(90000)
            errors, posts, urls = [], [], []
            page.on("request", lambda r: urls.append(r.url))
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda r: posts.append(r.url) if r.method != "GET" else None)
            url = f"http://127.0.0.1:{server.server_port}{mount}"
            with patch.dict(os.environ, INKYARD_PORTAL_URL=""):
                page.goto(url + "/?example=1#section")
            language = page.locator("#language")
            expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
            expect(page.locator("#printerStatusText")).to_have_text("状态")
            expect(page.locator("#openStatsBtn")).to_have_text("历史")
            page.click("#printerStatusPill")
            expect(page.locator("#deviceState")).to_have_text("空闲")
            expect(page.locator("#deviceToner")).to_have_text("78%")
            expect(page.locator("#deviceQueue")).to_have_text("0")
            expect(page.locator("#deviceAlerts")).to_be_hidden()
            for dot in ("#printerStatusDot", "#deviceSummary .status-dot"):
                expect(page.locator(dot)).to_have_css("background-color", "rgb(52, 199, 89)")
            page.keyboard.press("Escape")
            expect(page.locator("#statusDialog")).to_be_hidden()
            expect(page.locator("#serverRoute")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#accessCode")).to_have_count(0)
            language.select_option("en")
            expect(page.locator("#printerStatusText")).to_have_text("Status")
            expect(page.locator("#openStatsBtn")).to_have_text("History")
            page.click("#printerStatusPill")
            expect(page.locator("#statusDialog .paper-level, #statusDialog .device-note")).to_have_count(0)
            page.click("#closeStatus")
            for size in ("A4", "A3"):
                page.select_option("#paperSize", size)
                expect(page.locator("#paperSize")).to_have_value(size)
                expect(page.locator("#paperSize option[data-level], #selectedPaperLevel")).to_have_count(0)
            page.select_option("#paperSize", "auto")
            expect(page.locator("#selectedPaperLevel")).to_be_hidden()
            expect(page.locator("#directRoute")).to_be_disabled()
            expect(page.locator("#directRoute")).to_be_hidden()
            expect(page.locator("#routeLabel")).to_be_hidden()
            expect(page.locator("#networkBadge")).to_have_count(0)
            expect(page.locator("#gatewayInfo")).to_be_hidden()
            page.click("#openConnectBtn")
            expect(page.locator("#connectModalUrl")).to_have_text(url + "/")
            self.assertFalse(page.locator("#connectModalUrl").evaluate("el => el.isContentEditable"))
            expect(page.locator("#connectModal input")).to_have_count(0)
            expect(page.locator("#qrCanvasContainer canvas")).to_have_count(1)
            expect(page.locator("#copyUrlBtn")).to_have_text("Copy Link")
            page.click("#closeConnectModalBtn")
            expect(page.locator("#retryGateway")).to_be_hidden()
            expect(page.locator("#serverRoute")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#directPanel")).to_be_hidden()
            self.assertFalse(any("/js/ipp.js" in u for u in urls))
            public_url = "https://print.example.edu"
            with patch.dict(os.environ, INKYARD_PORTAL_URL=public_url):
                page.reload()
            expect(page.locator("#officialPortal")).to_have_text("print.example.edu")
            page.click("#openConnectBtn")
            expect(page.locator("#qrCanvasContainer")).to_have_attribute("title", public_url)
            expect(page.locator("#qrCanvasContainer canvas")).to_have_count(1)
            expect(page.locator("#connectModalUrl")).to_have_text(public_url)
            expect(page.locator("#campusUrl")).to_have_text(url + "/")
            expect(page.locator(".poster-heading h1")).to_have_text("Scan to print a PDF")
            page.click("#closeConnectModalBtn")
            language.select_option("zh-CN")
            page.click("#openConnectBtn")
            expect(page.locator(".campus-label-screen")).to_have_text("校内直达")
            page.emulate_media(media="print")
            expect(page.locator("#posterDomain")).to_have_text("inkyard.nethub.wiki")
            expect(page.locator("#campusUrl")).to_be_hidden()
            expect(page.locator("#posterCampus")).to_have_text("http://10.8.8.230/inkyard.nethub.wiki/")
            expect(page.locator("#copyUrlBtn")).to_be_hidden()
            poster = page.locator("#connectModal").inner_text()
            for label in ("Scan to print a PDF", "Campus link", "Join campus Wi-Fi", "Confirm and print"):
                self.assertIn(label, poster)
            self.assertNotRegex(poster, r"[一-鿿]")
            page.emulate_media(media="screen")
            expect(page.locator(".campus-label-screen")).to_be_visible()
            page.click("#closeConnectModalBtn")
            expect(language).to_have_value("zh-CN")
            language.select_option("en")
            expect(page.locator("#serverRoute")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#deviceState")).to_have_text("Idle")
            language.select_option("zh-CN")
            with pymupdf.open() as pdf:
                for i in range(5):
                    pdf.new_page(width=280, height=350).insert_text((20, 40), f"Example {i}")
                original = pdf.tobytes()
            self.assertFalse(any("/runtime/" in u for u in urls))
            page.locator("#fileInput").set_input_files([
                {"name": "first.pdf", "mimeType": "application/pdf", "buffer": original},
                {"name": "second.PDF", "mimeType": "application/pdf", "buffer": original},
            ])
            expect(page.locator(".queue-item-name")).to_have_count(2, timeout=90000)
            expect(page.locator("#downloadBtn")).to_be_enabled(timeout=90000)
            page.wait_for_function("document.getElementById('previewImg').naturalWidth > 0")
            self.assertEqual(page.locator("[data-mode], #invertColorToggle, #splitSlider, #metricInk").count(), 0)
            self.assertFalse(any("office-" in u or "opencv" in u or "numpy" in u for u in urls))
            with page.expect_download() as download:
                page.click("#downloadBtn")
            self.assertEqual(download.value.path().read_bytes(), original)
            self.assertTrue(any("/pdf.min.mjs" in u for u in urls))
            self.assertFalse(any("pdf-lib" in u or "pyodide" in u or "/engine/" in u for u in urls))
            self.assertEqual([u for u in urls if "/api/" in u], [url + "/api/printer_status"] * 2)
            expect(page.locator("#pageRange")).to_have_value("全部")
            page.fill("#studentName", "Test")
            page.click("#deselectAllPagesBtn")
            page.click("#batchPrintBtn")
            expect(page.locator("#toast")).to_contain_text("选择有效页码")
            page.locator(".queue-item-name").nth(1).click()
            page.locator(".queue-item-name").first.click()
            expect(page.locator("#downloadBtn")).to_be_disabled()
            page.fill("#pageRange", "1,999")
            expect(page.locator("#printBtn")).to_be_disabled()
            page.fill("#pageRange", "1，2-4")
            page.click("#advancedSettingsToggle")
            page.click('[data-nup="4"]')
            page.fill("#copiesInput", "2")
            page.locator(".page-thumb-paper").nth(2).click()
            expect(page.locator("#pageStepperLabel")).to_have_text("第 3 页，共 5 页", timeout=30000)
            expect(page.locator("#advancedSummary")).to_contain_text("每面 4 页")
            language.select_option("en")
            expect(page.locator("#pageStepperLabel")).to_have_text("Page 3 of 5")
            expect(page.locator("#advancedSummary")).to_contain_text("4-Up")
            expect(page.locator("#studentName")).to_have_value("Test")
            expect(page.locator("#pageRange")).to_have_value("1，2-4")
            expect(page.locator("#queueBadge")).to_contain_text("2 files")
            expect(page.locator("#sidebarPageCount")).to_have_text("4 of 5 selected")
            expect(page.locator("#copiesInput")).to_have_value("2")
            with page.expect_download() as download:
                page.click("#downloadBtn")
            output = download.value.path().read_bytes()
            with pymupdf.open(stream=output, filetype="pdf") as pdf:
                self.assertEqual(len(pdf), 1)
            self.assertTrue(any("pdf-lib" in u for u in urls))
            self.assertFalse(posts)
            language.select_option("zh-CN")
            page.click("#batchPrintBtn")
            expect(page.locator("#resultHeading")).to_have_text("已发送 1 / 2 个任务", timeout=60000)
            expect(page.locator("#resultDetails")).to_contain_text("已通过 IPP 发送")
            self.assertEqual(posts, [url + "/api/print"] * 2)
            self.assertEqual(printer.call_args_list[0].args[0], output)
            self.assertEqual(page.request.get(url + "/api/stats").json()["total_sheets_used"], 2)
            page.click("#closeModalBtn")
            for lang in ("en", "zh-CN"):
                language.select_option(lang)
                page.click("#openStatsBtn")
                expect(page.locator("#statsModal")).to_be_visible()
                page.click("#closeStatsBtn")
                expect(page.locator("#statsModal")).to_be_hidden()
            page.locator(".queue-item-name").nth(1).click()
            page.click('[data-nup="1"]')
            with page.expect_download() as download:
                page.click("#downloadBtn")
            self.assertEqual(download.value.path().read_bytes(), original)
            expect(page.locator("#directRoute")).to_be_disabled()
            expect(page.locator("#directRoute")).to_be_hidden()
            expect(page.locator("#printerIp, label[for=printerIp]")).to_have_count(0)
            expect(page.locator("#studentName:required")).to_be_visible()
            page.context.set_offline(True)
            page.locator(".queue-item-name").first.click()
            with page.expect_download() as download:
                page.click("#downloadBtn")
            with pymupdf.open(download.value.path(), filetype="pdf") as pdf:
                self.assertEqual(len(pdf), 4)
            for width in (390, 320, 768, 1024):
                page.set_viewport_size({"width": width, "height": 844})
                page.wait_for_timeout(350)
                overflow = page.evaluate("""() => Array.from(document.querySelectorAll("*"))
                  .filter(e => e.getBoundingClientRect().right > innerWidth+1)
                  .slice(0,8).map(e => e.className)""")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width, overflow)
            self.assertIn(url + "/api/stats", urls)
            self.assertEqual(len(posts), 2)
            self.assertFalse(errors)
            browser.close()

    def test_local_layout_and_validation(self):
        prepare()
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        with patch.dict(app.config, TESTING=True, PRINTER_IP=""), sync_playwright() as pw:
            server = make_server("127.0.0.1", 0, app, threaded=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_default_timeout(15000)
            posts = []
            page.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.select_option("#language", "en")

            def open_pdf(data):
                page.locator("#fileInput").set_input_files(
                    {"name": "样本.pdf", "mimeType": "application/pdf", "buffer": data})

            def export(nup, pages):
                page.fill("#pageRange", pages)
                page.click(f'[data-nup="{nup}"]')
                with page.expect_download() as download:
                    page.click("#downloadBtn")
                return pymupdf.open(download.value.path(), filetype="pdf")

            with pymupdf.open() as pdf:
                pdf.new_page(width=18000, height=350)
                open_pdf(pdf.tobytes())
                expect(page.locator("#localStatus")).to_contain_text("dimensions too large")
            with pymupdf.open() as pdf:
                for i in range(4):
                    p = pdf.new_page(width=320, height=430)
                    p.insert_text((42, 70), f"Page {i+1}", fontsize=18)
                    p.insert_text((42, 108), "中文测试", fontname="china-s", fontsize=18)
                    p.set_cropbox(pymupdf.Rect(25, 24, 286, 405))
                    p.set_rotation(i * 90)
                pdf.new_page()
                p = pdf.new_page(width=300, height=400)
                annotation = p.add_rect_annot(pymupdf.Rect(20, 25, 181, 85))
                annotation.set_flags(4)
                annotation.update()
                original = pdf.tobytes()
                locked = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                     owner_pw="example", user_pw="secret")
            open_pdf(locked)
            expect(page.locator("#localStatus")).to_contain_text("unlocked PDF")
            open_pdf(original[:-10])
            expect(page.locator("#localStatus")).to_contain_text("Incomplete PDF")
            open_pdf(original)
            expect(page.locator("#downloadBtn")).to_be_enabled()
            page.click("#advancedSettingsToggle")
            with export(4, "1-6") as result:
                self.assertEqual(len(result), 2)
                self.assertEqual(result[0].rect, pymupdf.Rect(0, 0, 595, 842))
                self.assertEqual(result[0].get_text().count("中文测试"), 4)
                for i in range(4):
                    rect, = result[0].search_for(f"Page {i+1}")
                    self.assertEqual(rect.x0 > 297, bool(i % 2))
                    self.assertEqual(rect.y0 > 421, i >= 2)
                # Blank page occupies the left slot, printable annotation the right.
                image, = result[1].get_image_info()
                self.assertGreater(image["bbox"][0], 297)
            with export(2, "2-4") as result:
                self.assertEqual(len(result), 2)
                self.assertEqual(result[0].rect, pymupdf.Rect(0, 0, 595, 842))
                self.assertLess(result[0].search_for("Page 2")[0].y0, 421)
                self.assertGreater(result[0].search_for("Page 3")[0].y0, 421)
                self.assertIn("Page 4", result[1].get_text())
            with export(1, "4, 2, 2") as result:
                self.assertEqual([p.rotation for p in result], [90, 270])
                self.assertEqual(result[0].rect.width, 381)
            page.select_option("#paperSize", "A3")
            with export(1, "1,2") as result:
                self.assertEqual(result[0].rect, pymupdf.Rect(0, 0, 842, 1191))
                self.assertEqual(result[1].rect, pymupdf.Rect(0, 0, 1191, 842))
                self.assertIn("Page 2", result[1].get_text())
            with export(4, "1-4") as result:
                self.assertEqual(result[0].rect, pymupdf.Rect(0, 0, 842, 1191))
                self.assertEqual(result[0].get_text().count("中文测试"), 4)
            page.select_option("#paperSize", "A4")
            with export(1, "1,2") as result:
                self.assertEqual(result[0].rect, pymupdf.Rect(0, 0, 595, 842))
                self.assertEqual(result[1].rect, pymupdf.Rect(0, 0, 842, 595))
            self.assertFalse(posts)
            browser.close()

    def test_poster_uses_gateway_without_an_upload(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            app.config, TESTING=True, DATABASE=Path(folder) / "jobs.sqlite3",
            PRINTER_IP="192.0.2.1", PROTOCOL="ipp",
        ), patch.dict(os.environ, INKYARD_PORTAL_URL="https://print.example.edu"), \
                patch("server.printer_status", return_value={"ip": "192.0.2.1", "ports": {"631": True}}), \
                patch("server.read_device_status", return_value=None), \
                patch("server.dispatch_print_job", return_value={"success": True}) as printer, \
                sync_playwright() as pw:
            server = make_server("127.0.0.1", 0, app, threaded=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.add_init_script("window.print = () => { window.usedPrintDialog = true; }")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.locator("#brandLogo").click(click_count=5)
            expect(page.locator("#easterEggModal")).to_be_visible()
            if (Path(app.static_folder) / "images/signature.png").is_file():
                page.locator(".easter-signature-img").evaluate("img => img.decode()")
            page.click("#closeEasterEggBtn")
            page.fill("#copiesInput", "4")
            for i, (paper, width) in enumerate([("A4", 595), ("A3", 842)]):
                if i:
                    page.select_option("#paperSize", paper)
                page.click("#openConnectBtn")
                expect(page.locator("#printPosterBtn")).to_be_enabled()
                with page.expect_download() as download:
                    page.click("#downloadPosterBtn")
                expect(page.locator("#posterQR")).to_have_attribute("title", "https://inkyard.nethub.wiki")
                self.assertEqual(printer.call_count, i)
                with pymupdf.open(download.value.path(), filetype="pdf") as poster:
                    self.assertEqual(len(poster), 1)
                    self.assertAlmostEqual(poster[0].rect.width, width, delta=1)
                    self.assertIn("NetHub", poster[0].get_text())
                    self.assertIn("http://10.8.8.230/inkyard.nethub.wiki/", poster[0].get_text())
                    self.assertNotIn("print.example.edu", poster[0].get_text())
                    domain = poster[0].search_for("inkyard.nethub.wiki")[0]
                    heading = poster[0].search_for("Scan to print")[0]
                    self.assertLess(domain.y1, heading.y0)
                    self.assertGreater(domain.height, heading.height)
                page.locator("#printPosterBtn").evaluate("btn => {btn.click(); btn.click()}")
                expect(page.locator("#successModal")).to_be_visible(timeout=15000)
                self.assertEqual(printer.call_count, i + 1)
                job = printer.call_args
                self.assertEqual(job.kwargs["paper"], paper)
                self.assertEqual(job.kwargs["copies"], 1)
                self.assertFalse(job.kwargs["duplex"])
                with pymupdf.open(stream=job.args[0], filetype="pdf") as pdf:
                    self.assertEqual(len(pdf), 1)
                    self.assertAlmostEqual(pdf[0].rect.width, width, delta=1)
                    self.assertIn("inkyard.nethub.wiki", pdf[0].get_text())
                    self.assertIn("http://10.8.8.230/inkyard.nethub.wiki/", pdf[0].get_text())
                    self.assertEqual(len(pdf[0].get_images()), 1)
                page.click("#closeModalBtn")
            self.assertFalse(page.evaluate("window.usedPrintDialog"))
            browser.close()

    def test_static_site_to_cross_origin_ipp(self):
        requests, preflights, errors = [], [], []

        class Printer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_OPTIONS(self):
                preflights.append(self.path)
                self.send_response(204)
                if self.path != "/blocked":
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Methods", "POST")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, dict(self.headers), body))
                op = struct.unpack(">H", body[2:4])[0]
                status = 0x040b if op == 2 and self.path == "/reject" else 0
                result = b"\x01\x01" + struct.pack(">H", status) + body[4:8] + b"\x01"
                if op == 11:
                    result += b"\x04\x49\x00\x19document-format-supported\x00\x0aimage/jpeg"
                    if self.path != "/no-pdf":
                        result += b"\x49\x00\x00\x00\x0fapplication/pdf"
                    result += b"\x23\x00\x14operations-supported\x00\x04\x00\x00\x00\x02"
                else:
                    result += b"\x02\x21\x00\x06job-id\x00\x04\x00\x00\x00\x17"
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Content-Type", "application/ipp")
                self.end_headers()
                self.wfile.write(result + b"\x03" if self.path != "/bad" or op != 2 else b"bad")

        class Site(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

        def serve(handler):
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            return server.server_port

        with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
            root = Path(folder)
            # Exercise the dormant route only with a simulated printer.
            archive = build(root / "static.zip", direct_ipp_enabled=True)
            with zipfile.ZipFile(archive) as bundle:
                self.assertFalse(any(name.endswith((".py", ".whl")) or "pyodide" in name for name in bundle.namelist()))
                bundle.extractall(root / "site")
            origin = "http://127.0.0.1:" + str(serve(partial(Site, directory=str(root))))
            printer = "ipp://127.0.0.1:" + str(serve(Printer))
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            urls = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: urls.append(r.url))
            page.goto(origin + "/site/?example=1#section")
            page.click("#printerStatusPill")
            expect(page.locator("#deviceState")).to_have_text("服务器不可用")
            expect(page.locator("#levelA4")).to_have_count(0)
            page.click("#closeStatus")
            page.click("#openConnectBtn")
            expect(page.locator("#connectModalUrl")).to_have_text(origin + "/site/")
            page.click("#closeConnectModalBtn")
            expect(page.locator("#retryGateway")).to_be_visible()
            page.click("#directRoute")
            expect(page.locator("#retryGateway")).to_be_hidden()
            page.select_option("#language", "en")
            expect(page.locator("#ippResult")).to_contain_text("Checks PDF support")
            expect(page.locator("#accessCode")).to_have_count(0)
            with pymupdf.open() as doc:
                doc.new_page().insert_text((50, 50), "Static PDF")
                pdf = doc.tobytes()
            upload = page.locator("#fileInput")
            upload.set_input_files({"name": "wrong.txt", "mimeType": "text/plain", "buffer": pdf})
            expect(page.locator("#localStatus")).to_contain_text("Only PDF")
            upload.set_input_files({"name": "fake.pdf", "mimeType": "application/pdf", "buffer": b"Invalid file."})
            expect(page.locator("#localStatus")).to_contain_text("not a PDF", timeout=60000)
            expect(page.locator(".queue-item-name")).to_have_count(0)
            upload.set_input_files({"name": "test.pdf", "mimeType": "application/pdf", "buffer": pdf})
            expect(page.locator("#downloadBtn")).to_be_enabled(timeout=20000)
            uri = page.locator("#ippUri")
            for path, message in (("/blocked", "Cannot verify"), ("/no-pdf", "did not confirm")):
                uri.fill(printer + path)
                page.click("#printBtn")
                expect(page.locator("#ippResult")).to_contain_text(message)
            self.assertEqual([r[2][3] for r in requests], [11])
            uri.fill(printer + "/ipp/print")
            page.click("#checkIpp")
            expect(page.locator("#ippResult")).to_contain_text("accepts PDF")
            self.assertNotIn(b"%PDF-", requests[-1][2])
            page.fill("#studentName", "测试")
            page.fill("#copiesInput", "2")
            for path, message in (("/ipp/print", "Job 23"), ("/reject", "0x040b"), ("/bad", "uncertain")):
                uri.fill(printer + path)
                page.click("#printBtn")
                expect(page.locator("#successModal.active #resultDetails")).to_contain_text(message, timeout=10000)
                page.click("#closeModalBtn")
                self.assertEqual(requests[-1][0], path)
                headers, body = requests[-1][1:]
                self.assertNotIn("Authorization", headers)
                self.assertEqual(headers["Content-Type"], "application/ipp")
                self.assertIn((printer + path).encode(), body)
                self.assertIn("测试".encode(), body)
                self.assertIn(b"two-sided-long-edge", body)
                self.assertIn(b"copies\x00\x04\x00\x00\x00\x02", body)
                self.assertTrue(body.endswith(b"\x03" + pdf))
            self.assertIn("/ipp/print", preflights)
            self.assertEqual([r[2][3] for r in requests], [11, 11, 11, 2, 11, 2, 11, 2])
            self.assertEqual([u for u in urls if "/api/" in u], [origin + "/site/api/printer_status"])
            self.assertFalse(errors)
            browser.close()
