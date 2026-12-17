import struct
import unittest
from unittest.mock import patch

from core import printer_status as status


def attribute(tag, key, value):
    def field(raw):
        return struct.pack(">H", len(raw)) + raw
    return bytes([tag]) + field(key.encode()) + field(value)


def drawer(level, code=0, size="A4"):
    dims = "mediafeed=29700;mediaxfeed=21000" if size == "A4" else "mediafeed=29700;mediaxfeed=42000"
    return f"name=Drawer;{dims};maxcapacity=550;level={level};status={code};"


class PrinterStatusTests(unittest.TestCase):
    def test_three_bars(self):
        for count, bars in ((1, 1), (183, 1), (184, 2), (367, 3), (550, 3),
                            (-2, None), (0, None), (551, None)):
            self.assertEqual(status._paper([drawer(count)]), {"A4": bars})
        self.assertEqual(status._paper([drawer(0, 19), drawer(-2, 8, "A3")]), {"A4": 0, "A3": 1})
        self.assertEqual(status._paper([drawer(0, 19), drawer(-2)]), {"A4": None})
        self.assertEqual(status._paper([drawer(0, 19), drawer(400)]), {"A4": 3})

    @patch("core.printer_status.http.client.HTTPConnection")
    def test_campus_readings_and_cache(self, http):
        packet = (
            struct.pack(">BBHIB", 1, 1, 0, 1, 4)
            + attribute(0x23, "printer-state", struct.pack(">i", 3))
            + attribute(0x22, "printer-is-accepting-jobs", b"\x01")
            + attribute(0x21, "queued-job-count", b"\x00" * 4)
            + attribute(0x44, "printer-state-reasons", b"media-empty-report")
            + attribute(0x30, "printer-input-tray", drawer(0).encode())
            + attribute(0x30, "", drawer(0, 3, "A3").encode())
            + attribute(0x30, "printer-supply", b"type=toner;colorantname=black;maxcapacity=100;level=100;")
            + b"\x03"
        )
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "application/ipp"
        response.read.return_value = packet
        with patch.dict(status._cache, clear=True):
            for _ in range(2):
                data = status.read_device_status("192.0.2.1")
        http.assert_called_once_with("192.0.2.1", 631, timeout=2)
        request = http.return_value.request.call_args.args[2]
        self.assertEqual(request[2:4], b"\x00\x0b")
        self.assertEqual(data["paper"], {"A4": None, "A3": None})
        self.assertEqual(data["alerts"], ["media-empty"])
        self.assertTrue(data["accepting"])
        self.assertEqual((data["state"], data["queued"], data["toner"]), ("idle", 0, 100))

    @patch("core.printer_status.http.client.HTTPConnection")
    def test_timeout_and_invalid_reply(self, http):
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "application/ipp"
        response.read.side_effect = [TimeoutError(), b"broken"]
        with patch.dict(status._cache, clear=True):
            self.assertIsNone(status.read_device_status("192.0.2.1"))
            self.assertIsNone(status.read_device_status("192.0.2.2"))
        self.assertEqual(http.return_value.close.call_count, 2)
