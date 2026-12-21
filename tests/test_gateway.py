import gzip
import json
import struct
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import pymupdf
from core import printer_dispatcher as printer
from core.browser_engine import open_file, preview, export_file
from core.ink_saver import parse_page_range
from server import app, _status_cache


class RelayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        config = patch.dict(app.config, DATABASE=self.root / "test.db", TESTING=True,
                            PRINTER_IP="192.0.2.1", PROTOCOL="ipp", TOKENS=())
        config.start()
        self.addCleanup(config.stop)
        self.client = app.test_client()
        sender = patch("server.dispatch_print_job", return_value={"success": True})
        self.send = sender.start()
        self.addCleanup(sender.stop)
        self.job = dict(job_id="a" * 32, student_name="Student", job_name="Title",
                        pages=8, duplex=True, collate=True, nup=4, copies=3, binding="long", saving=25)
        with pymupdf.open() as doc:
            for i in range(2):
                doc.new_page().insert_text((10, 30), "Local test")
            self.pdf = doc.tobytes()

    def submit(self, body=None, **changes):
        data = {**self.job, **changes}
        return app.test_client().post("/api/print", data=self.pdf if body is None else body,
            content_type="application/pdf", headers={"X-InkYard-Job": quote(json.dumps(data))})

    def test_no_legacy_document_endpoints(self):
        for route in ("upload", "preview", "download", "batch_print", "thumbnail/id/1"):
            self.assertEqual(self.client.post("/api/" + route).status_code, 404)
        self.assertEqual(self.client.get("/engine/telemetry.py").status_code, 404)
        for module in ("ink_saver.py", "browser_engine.py"):
            self.assertEqual(self.client.get("/engine/" + module).status_code, 404)

    def test_versioned_browser_assets(self):
        name = "example-1/build/pdf.min.mjs"
        path = self.root / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"export const number = 1;")
        with patch("server.LOCK", (name,)), patch("server.RUNTIME", self.root):
            response = self.client.get("/static/runtime/" + name, headers={"Accept-Encoding": "gzip"})
            self.assertEqual(response.headers["Content-Encoding"], "gzip")
            self.assertIn("Accept-Encoding", response.vary)
            self.assertIn("immutable", response.headers["Cache-Control"])
            self.assertEqual(gzip.decompress(response.data), path.read_bytes())
        self.assertEqual(self.client.get("/static/runtime/pyodide.mjs").status_code, 404)

    def test_local_only_by_default(self):
        with patch.dict(app.config, PRINTER_IP=""):
            self.assertEqual(self.submit().status_code, 503)
        self.send.assert_not_called()

    def test_print_without_code_keeps_notice_writes_protected(self):
        with patch("server.printer_status", return_value={"ip":"192.0.2.1", "ports":{"631":True}}), \
                patch("server.read_device_status", return_value=None):
            self.assertTrue(self.client.get("/api/printer_status").json["enabled"])
        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.client.post("/api/ads", json={"title":"Example"}).status_code, 401)

    def test_untrusted_settings_and_pdf(self):
        for change in (dict(pages=4), dict(printer_ip="192.0.2.2"), dict(protocol="mock"),
                       dict(duplex="false"), dict(copies=-1), dict(job_name="bad\nlabel"),
                       dict(body=b"Not a PDF"), dict(nup=3), dict(saving=float("nan"))):
            self.assertEqual(self.submit(**change).status_code, 400)
        self.send.assert_not_called()

    def test_paper_sizes_and_legacy_jobs(self):
        for choice in ("A5", "A4\\n", [], None, 4):
            self.assertEqual(self.submit(paper=choice).status_code, 400)
        self.send.assert_not_called()
        for key, size in zip("abcd", ("auto", "A3", "A4", None)):
            values = {} if size is None else {"paper": size}
            self.assertEqual(self.submit(job_id=key * 32, **values).status_code, 200)
            self.assertEqual(self.send.call_args.kwargs["paper"], size or "auto")

    def test_sheet_accounting_and_no_retained_files(self):
        result = self.submit()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["sheets"], 3)
        self.assertEqual(self.send.call_args.args[0], self.pdf)
        self.assertEqual(self.send.call_args.kwargs["printer_ip"], "192.0.2.1")
        stats = self.client.get("/api/stats").json
        self.assertEqual((stats["total_pages"], stats["total_sheets_saved"]), (24, 21))
        self.assertEqual(stats["total_ink_saved_ml"], 0)
        self.assertEqual([f.name for f in self.root.iterdir()], ["test.db"])
        self.assertNotIn(b"Student", (self.root / "test.db").read_bytes())

    def test_concurrent_duplicate_sent_once(self):
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _: self.submit().status_code, range(2)))
        self.assertEqual(sorted(codes), [200, 409])
        self.send.assert_called_once()

    def test_daily_total_does_not_block_printing(self):
        # Each distinct job uses 100 sheets. Both should contribute to statistics.
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda n: self.submit(
                job_id=n * 32, duplex=False, copies=50).status_code, "ab"))
        self.assertEqual(codes, [200, 200])
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.client.get("/api/stats").json["total_sheets_used"], 200)

    def test_failures_and_timeouts_do_not_count(self):
        self.send.side_effect = [printer.PrintRejected(), TimeoutError()]
        for letter in "ab":
            self.assertEqual(self.submit(job_id=letter * 32).status_code, 502)
        self.assertEqual(self.client.get("/api/stats").json["total_jobs"], 0)
        self.assertEqual(self.send.call_count, 2)

    def test_cached_status_only_uses_configured_host(self):
        with patch.dict(_status_cache, clear=True), patch("server.check_printer_connectivity",
                return_value={"ip":"192.0.2.1", "ports":{"631":False}, "online":True}) as probe:
            for _ in range(3):
                self.assertFalse(self.client.get("/api/printer_status?ip=192.0.2.44").json["online"])
            probe.assert_called_once_with("192.0.2.1")

    def test_invalid_range_never_defaults_to_all(self):
        for value in ("", "999", "0", "2-1", "2,9", "3-10", "1.1", "abc"):
            with self.assertRaises(ValueError):
                parse_page_range(value, 8)

    def test_large_page_preview_does_not_rescale_print(self):
        source, target = self.root / "a2.pdf", self.root / "result.pdf"
        with pymupdf.open() as doc:
            for label in ("First", "Second"):
                doc.new_page(width=1191, height=1684).insert_text((100, 100), label)
            doc.save(source)
        self.assertEqual(open_file(source)["total_pages"], 2)
        image = pymupdf.Pixmap(preview(source, 2)["image"])
        self.assertLessEqual(max(image.width, image.height), 1601)
        export_file(source, target, "2", 1, None)
        with pymupdf.open(target) as doc:
            self.assertEqual(len(doc), 1)
            self.assertAlmostEqual(doc[0].rect.height, 1684)
            self.assertIn("Second", doc[0].get_text())
            self.assertFalse(doc[0].get_images())

    def test_only_valid_pdf_files(self):
        for name, data in (("file.docx", self.pdf), ("fake.pdf", b"not a pdf file"),
                           ("broken.pdf", self.pdf[:-10]), ("file.txt", b"sample")):
            path = self.root / name
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                open_file(path)
        self.assertEqual(self.client.get("/engine/converter.py").status_code, 404)

    def test_static_origin_is_explicit(self):
        with patch.dict("os.environ", INKYARD_STATIC_ORIGIN="https://print.example"):
            for origin in ("https://print.example", "https://other.example", "null"):
                res = self.client.options("/api/print", headers={"Origin": origin})
                self.assertEqual(res.headers.get("Access-Control-Allow-Origin"),
                                 origin if origin == "https://print.example" else None)


class ProtocolTests(unittest.TestCase):
    def test_auto_protocol_preference(self):
        for ports, expected in [({631, 515, 9100}, "ipp"), ({515, 9100}, "lpd"), ({9100}, "socket")]:
            def connect(address):
                if address[1] not in ports:
                    raise OSError()
            with patch.object(printer.socket, "socket") as sock:
                sock.return_value.connect.side_effect = connect
                self.assertEqual(printer.check_printer_connectivity()["recommended_protocol"], expected)

    def test_paper_selection_in_printer_protocols(self):
        args = (b"test", "user", "doc")
        self.assertNotIn(b"media", printer.build_ipp_print_request(*args))
        self.assertNotIn(b"SET PAPER", printer.build_pjl_payload(*args))
        for size, x, y in (("A3", 29700, 42000), ("A4", 21000, 29700)):
            request = printer.build_ipp_print_request(*args, paper=size)
            self.assertIn(b"ipp-attribute-fidelity\x00\x01\x01", request)
            self.assertNotIn(b"media-source", request)
            self.assertIn(b"\x34\x00\x09media-col\0\0\x4a\0\0\0\x0amedia-size\x34\0\0\0\0"
                          b"\x4a\0\0\0\x0bx-dimension\x21\0\0\0\x04" + struct.pack(">i", x) +
                          b"\x4a\0\0\0\x0by-dimension\x21\0\0\0\x04" + struct.pack(">i", y) +
                          b"\x37\0\0\0\0" * 2, request)
            self.assertIn(b"SET PAPER = " + size.encode(), printer.build_pjl_payload(*args, paper=size))
        with self.assertRaises(ValueError):
            printer.build_pjl_payload(*args, paper="A4\r\n")

    def test_ipp_attributes_and_errors(self):
        payload = printer.build_ipp_print_request(b"test", "test", "test")
        self.assertIn(b"application/pdf\x02\x44\x00\x05sides", payload)
        with patch.object(printer.urllib.request, "build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            for header in (struct.pack(">BBHI", 2, 0, 0x400, 1), b"short",
                           struct.pack(">BBHI", 2, 0, 0, 123)):
                response.read.return_value = header
                with self.assertRaises(RuntimeError):
                    printer.send_via_ipp(b"test", "user", "job")
            response.read.return_value = struct.pack(">BBHI", 2, 0, 0, 1)
            self.assertTrue(printer.send_via_ipp(b"test", "user", "job")["success"])

    def test_cups_never_uses_an_unrelated_default_device(self):
        with patch.object(printer.subprocess, "run") as run:
            run.return_value.stdout = "device for wrong: socket://192.0.2.10:9100"
            with self.assertRaises(RuntimeError):
                printer.send_via_cups_cli(b"test", "user", "job", printer_ip="192.0.2.1")
            run.assert_called_once()

    def test_print_ports_only(self):
        with patch.object(printer.socket, "socket") as sock:
            sock.return_value.connect.side_effect = OSError()
            result = printer.check_printer_connectivity("192.0.2.1")
            self.assertFalse(result["online"])
            self.assertIsNone(result["recommended_protocol"])
            self.assertEqual(set(result["ports"]), {"515","631","9100"})
