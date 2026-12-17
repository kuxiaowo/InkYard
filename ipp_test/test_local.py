"""Run from ipp_test with python -m unittest test_local. No system queue is added."""
import struct
import unittest
from unittest.mock import patch

import app
from receiver import INT, NAME, PATH, Receiver, attr


class LocalTest(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        mock = patch.object(app, "receiver", Receiver())
        mock.start()
        self.addCleanup(mock.stop)
        self.headers = {"Origin": app.ORIGIN, "X-InkYard-Token": app.TOKEN}

    def request(self, op, attrs=b"", body=b""):
        rid = 901
        data = struct.pack(">HHI", 512, op, rid) + b"\x01" + attrs + b"\x03" + body
        r = self.client.post(PATH, base_url=app.ORIGIN, data=data, content_type="application/ipp")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[:8], struct.pack(">HHI", 512, 0, rid))
        return r.data

    def test_no_remote_or_implicit_install(self):
        with patch("app.subprocess.run") as run:
            self.assertEqual(self.client.get("/", base_url="http://untrusted.invalid:631").status_code, 403)
            for path in ("/local/add", "/local/stop"):
                for headers in ({}, {**self.headers, "Origin": "https://untrusted.invalid"}):
                    result = self.client.post(path, base_url=app.ORIGIN, headers=headers, json={})
                    self.assertEqual(result.status_code, 403)
            cmd = self.client.get("/InkYard-Test.cmd", base_url=app.ORIGIN)
            self.assertIn(app.ADD.encode(), cmd.data)
            run.assert_not_called()

    def test_install_is_fixed_and_idempotent(self):
        with patch("app.installed", side_effect=[False, True, True]), patch("app.subprocess.run") as run:
            for _ in range(2):
                resp = self.client.post("/local/add", base_url=app.ORIGIN, headers=self.headers, json={})
                self.assertTrue(resp.json["installed"])
            run.assert_called_once()
            self.assertIn(app.ADD, run.call_args.args[0][-1])
            self.assertIn("-Verb RunAs", run.call_args.args[0][-1])

    def test_consent_and_windows_errors(self):
        with patch("app.installed", return_value=False), patch("app.subprocess.run") as run:
            for rc, message in [(1223, "已取消"), (0x80070005, "仍拒绝"), (0x80070002, "0x80070002"),
                                (0x80070BC4, "未识别打印机")]:
                run.return_value.returncode = rc
                run.return_value.stderr = run.return_value.stdout = ""
                result = self.client.post("/local/add", base_url=app.ORIGIN, headers=self.headers, json={})
                self.assertIn(message, result.json["error"])
                self.assertFalse(app.adding.locked())

    def test_query_does_not_print(self):
        response = self.request(11)
        for v in (b"image/pwg-raster", NAME.encode(), b"application/pdf", b"media-col-database"):
            self.assertIn(v, response)
        self.assertEqual(app.receiver.stats["queries"], 1)
        self.assertEqual(app.receiver.stats["received"], 0)
        self.assertEqual(self.client.post(PATH, base_url=app.ORIGIN, data=b"bad",
                                         content_type="application/ipp").status_code, 400)

    def test_collection_wire_format(self):
        response = self.request(11)
        pos = 8
        depth = count = 0
        while pos < len(response):
            tag = response[pos]
            pos += 1
            if tag < 0x10:
                self.assertEqual(depth, 0)
                continue
            name_size = struct.unpack_from(">H", response, pos)[0]
            if depth:
                self.assertEqual(name_size, 0)
            pos += 2 + name_size
            size = struct.unpack_from(">H", response, pos)[0]
            if tag in (0x34, 0x37):
                self.assertEqual(size, 0)
                depth += 1 if tag == 0x34 else -1
                count += int(tag == 0x34)
                self.assertGreaterEqual(depth, 0)
            pos += 2 + size
        self.assertEqual((count, depth, pos), (7, 0, len(response)))
        self.assertIn(b"media-size\x34\0\0\0\0\x4a", response)

    def test_both_submission_modes_and_no_saved_data(self):
        self.request(2, body=b"%PDF-1.7 private")
        self.assertEqual(app.receiver.stats["format"], "PDF")
        self.request(5)
        self.request(6, attr(INT, "job-id", 2), b"RaS2private")
        self.assertEqual(app.receiver.stats["received"], 2)
        self.assertEqual(app.receiver.stats["format"], "PWG Raster")
        self.assertNotIn("private", repr(vars(app.receiver)))
        self.assertIn(attr(0x23, "job-state", 9), self.request(9, attr(INT, "job-id", 2)))
