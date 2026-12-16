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
from core.browser_engine import open_file
from core.ink_saver import parse_page_range
from server import app, _status_cache


class RelayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        config = patch.dict(app.config, DATABASE=self.root / "test.db", TESTING=True,
                            PRINTER_IP="192.0.2.1", PROTOCOL="ipp",
                            DAILY_SHEETS=5, TOKENS=("test-access",))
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

    def submit(self, body=None, token="test-access", **changes):
        data = {**self.job, **changes}
        return app.test_client().post("/api/print", data=self.pdf if body is None else body,
            content_type="application/pdf", headers={"Authorization": "Bearer " + token,
                "X-InkYard-Job": quote(json.dumps(data))})

    def test_no_legacy_document_endpoints(self):
        for route in ("upload", "preview", "download", "batch_print", "thumbnail/id/1"):
            self.assertEqual(self.client.post("/api/" + route).status_code, 404)
        self.assertEqual(self.client.get("/engine/telemetry.py").status_code, 404)
        with self.client.get("/engine/ink_saver.py") as response:
            self.assertEqual(response.status_code, 200)

    def test_local_only_by_default(self):
        with patch.dict(app.config, PRINTER_IP=""):
            self.assertEqual(self.submit().status_code, 503)
        with patch.dict(app.config, TOKENS=()):
            self.assertEqual(self.submit().status_code, 403)
        self.assertEqual(self.submit(token="wrong").status_code, 403)
        self.send.assert_not_called()

    def test_untrusted_settings_and_pdf(self):
        for change in (dict(pages=4), dict(printer_ip="192.0.2.2"), dict(protocol="mock"),
                       dict(duplex="false"), dict(copies=-1), dict(job_name="bad\nlabel"),
                       dict(body=b"Not a PDF"), dict(nup=3), dict(saving=float("nan"))):
            self.assertEqual(self.submit(**change).status_code, 400)
        self.send.assert_not_called()

    def test_sheet_accounting_and_no_retained_files(self):
        result = self.submit()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["sheets"], 3)
        self.assertEqual(self.send.call_args.args[0], self.pdf)
        self.assertEqual(self.send.call_args.kwargs["printer_ip"], "192.0.2.1")
        stats = self.client.get("/api/stats").json
        self.assertEqual((stats["total_pages"], stats["total_sheets_saved"]), (24, 21))
        self.assertEqual(stats["total_ink_saved_ml"], .3)
        self.assertEqual([f.name for f in self.root.iterdir()], ["test.db"])
        self.assertNotIn(b"Student", (self.root / "test.db").read_bytes())

    def test_concurrent_duplicate_sent_once(self):
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _: self.submit().status_code, range(2)))
        self.assertEqual(sorted(codes), [200, 409])
        self.send.assert_called_once()

    def test_concurrent_quota(self):
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda n: self.submit(job_id=n * 32).status_code, "ab"))
        self.assertEqual(sorted(codes), [200, 429])
        self.send.assert_called_once()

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

    def test_chinese_text(self):
        text = self.root / "example.txt"
        text.write_text("中文测试", encoding="utf-8")
        target = self.root / "result.pdf"
        open_file(str(text), str(target))
        with pymupdf.open(target) as doc:
            self.assertIn("中文测试", doc[0].get_text())


class ProtocolTests(unittest.TestCase):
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
