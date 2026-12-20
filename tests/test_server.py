import os
import io
import unittest
import fitz
from pathlib import Path
from server import app

class TestServerAPI(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = patch.dict(app.config, DATABASE=Path(folder.name) / "test.db",
                            TOKENS=("test-code",), PRINTER_IP="")
        config.start()
        self.addCleanup(config.stop)
        self.client = app.test_client()

    def test_index_route(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"InkYard", res.data)
        self.assertIn(b"easterEggModal", res.data)
        self.assertNotIn(b"Marquant Vahram", res.data)
        self.assertIn("设计与开发</p>".encode(), res.data)
        self.assertIn(b"qrcode.min.js", res.data)
        self.assertIn(b"Double-Sided", res.data)

    def test_printer_status_endpoint(self):
        res = self.client.get("/api/printer_status?ip=127.0.0.1")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("online", data)

    def test_stats_endpoint(self):
        res = self.client.get("/api/stats")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("total_jobs", data)
        self.assertIn("total_sheets_saved", data)

    def test_ads_endpoints(self):
        # GET ads
        res = self.client.get("/api/ads")
        self.assertEqual(res.status_code, 200)
        ads = res.get_json()
        self.assertIsInstance(ads, list)

        # POST new ad
        new_ad = {
            "title": "Debate Club",
            "tagline": "Speak up",
            "desc": "Join us on Wednesdays",
            "contact": "@debate",
            "badge": "Club"
        }
        res_post = self.client.post("/api/ads", json=new_ad, headers={"Authorization": "Bearer test-code"})
        self.assertEqual(res_post.status_code, 200)
        created = res_post.get_json()
        self.assertEqual(created["title"], "Debate Club")

    def test_network_info_endpoint(self):
        res = self.client.get("/api/network_info")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("local_ip", data)
        self.assertIn("portal_url", data)
        self.assertTrue(data["portal_url"].startswith("http://"))

    def test_lan_ip_validator(self):
        from server import is_valid_lan_ip
        self.assertFalse(is_valid_lan_ip("127.0.0.1"))
        self.assertFalse(is_valid_lan_ip("198.18.0.1"))
        self.assertFalse(is_valid_lan_ip("169.254.1.1"))
        self.assertFalse(is_valid_lan_ip("0.0.0.0"))
        self.assertFalse(is_valid_lan_ip(""))
        self.assertFalse(is_valid_lan_ip(None))
        self.assertFalse(is_valid_lan_ip("abc.def.ghi.jkl"))
        self.assertFalse(is_valid_lan_ip("192.168.1.999"))
        self.assertFalse(is_valid_lan_ip("192.168.1"))
        self.assertTrue(is_valid_lan_ip("192.168.1.100"))
        self.assertTrue(is_valid_lan_ip("172.16.4.50"))
        self.assertTrue(is_valid_lan_ip("10.0.0.25"))

    def test_qr_css_quiet_zone_and_no_forced_block(self):
        css_path = Path(__file__).resolve().parent.parent / "static" / "css" / "apple_style.css"
        css_text = css_path.read_text(encoding="utf-8")
        # Ensure display: block !important is NOT present on .qr-canvas-box canvas/img (which causes dual-render bug)
        self.assertNotIn(".qr-canvas-box canvas, .qr-canvas-box img {\n  display: block !important;", css_text)
        # Ensure display none rule exists for hidden canvas or img
        self.assertIn('.qr-canvas-box canvas[style*="none"]', css_text)
        # Ensure pure white background on qr-wrapper and qr-canvas-box for quiet zone
        self.assertIn(".qr-wrapper {", css_text)
        self.assertIn(".qr-canvas-box {", css_text)

    def test_windows_package_exists(self):
        from pathlib import Path
        import zipfile
        import shutil
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import package_for_windows as package

        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        base_dir = Path(workspace.name)
        for name in package.INCLUDE_FILES:
            shutil.copyfile(package.BASE_DIR / name, base_dir / name)
        for name in package.INCLUDE_DIRS:
            shutil.copytree(package.BASE_DIR / name, base_dir / name, ignore=shutil.ignore_patterns("runtime", "__pycache__"))
        with patch.multiple(package, BASE_DIR=base_dir,
                            OUTPUT_ZIP=base_dir / "InkYard_Windows10.zip"):
            package.create_windows_package()

        for pkg_name in ["InkYard_Windows10.zip"]:
            pkg_path = base_dir / pkg_name
            self.assertTrue(pkg_path.exists(), f"Missing package: {pkg_name}")
            with zipfile.ZipFile(pkg_path, "r") as zf:
                names = zf.namelist()
                self.assertIn("InkYard/server.py", names)
                self.assertIn("InkYard/run_server.bat", names)
                self.assertIn("InkYard/run_server_windows.bat", names)
                self.assertIn("InkYard/install_python.bat", names)
                self.assertIn("InkYard/deploy_seewo.bat", names)
                self.assertIn("InkYard/setup_windows.ps1", names)
                self.assertIn("InkYard/static/js/qrcode.min.js", names)
                self.assertIn("InkYard/static/js/app.js", names)
                self.assertIn("InkYard/static/js/document-worker.js", names)
                self.assertIn("InkYard/setup_runtime.py", names)
                self.assertIn("InkYard/runtime-lock.json", names)
                self.assertFalse(any(n.startswith(("InkYard/spool/", "InkYard/logs/")) for n in names))

                # Ensure Windows scripts inside the zip have CRLF and are pure ASCII
                for script_name in [
                    "InkYard/run_server.bat",
                    "InkYard/run_server_windows.bat",
                    "InkYard/install_python.bat",
                    "InkYard/deploy_seewo.bat",
                    "InkYard/setup_windows.ps1"
                ]:
                    content = zf.read(script_name)
                    self.assertTrue(b"\r\n" in content, f"{script_name} must contain CRLF in {pkg_name}")
                    self.assertEqual(
                        content.replace(b"\r\n", b"").count(b"\n"),
                        0,
                        f"{script_name} contains bare LF line endings in {pkg_name}"
                    )
                    self.assertTrue(content.isascii(), f"{script_name} must be pure ASCII in {pkg_name}")

    def test_windows_batch_scripts_crlf_and_ascii(self):
        """Verify on-disk Windows scripts strictly adhere to pure ASCII and Windows CRLF."""
        from pathlib import Path
        base_dir = Path(__file__).resolve().parent.parent
        scripts = [
            "run_server.bat",
            "run_server_windows.bat",
            "install_python.bat",
            "deploy_seewo.bat",
            "setup_windows.ps1"
        ]

        for s in scripts:
            p = base_dir / s
            self.assertTrue(p.exists(), f"File {s} does not exist")
            raw = p.read_bytes()
            # 1. Pure ASCII (cmd.exe in Chinese Windows GBK mode corrupts on multi-byte UTF-8)
            self.assertTrue(raw.isascii(), f"{s} contains non-ASCII characters or emojis")
            # 2. Windows CRLF (\r\n) line endings (Unix LF causes cmd.exe seek desynchronization)
            self.assertTrue(b"\r\n" in raw, f"{s} must contain CRLF")
            self.assertEqual(raw.replace(b"\r\n", b"").count(b"\n"), 0, f"{s} has bare LF line endings")

    def test_windows_batch_script_robustness(self):
        """Verify Windows batch scripts use proper cmd syntax, avoid negative errorlevel bugs, and pin safe versions."""
        from pathlib import Path
        base_dir = Path(__file__).resolve().parent.parent
        run_bat = (base_dir / "run_server_windows.bat").read_text(encoding="ascii")
        run_simple_bat = (base_dir / "run_server.bat").read_text(encoding="ascii")
        install_bat = (base_dir / "install_python.bat").read_text(encoding="ascii")
        deploy_bat = (base_dir / "deploy_seewo.bat").read_text(encoding="ascii")
        reqs = (base_dir / "requirements-dev.txt").read_text(encoding="utf-8")

        # 1. Must set UTF-8 code page (chcp 65001) and delayed expansion
        for bat_name, bat_text in [
            ("run_server.bat", run_simple_bat),
            ("run_server_windows.bat", run_bat),
            ("install_python.bat", install_bat),
            ("deploy_seewo.bat", deploy_bat),
        ]:
            self.assertIn("@chcp 65001 >nul", bat_text, f"{bat_name} missing chcp 65001")
            self.assertIn("setlocal enabledelayedexpansion", bat_text, f"{bat_name} missing enabledelayedexpansion")
            # Must NEVER use 'errorlevel 1' which fails on negative NTSTATUS crash codes (-1073741795 / 0xC000001D)
            self.assertNotIn("errorlevel 1", bat_text.lower(), f"{bat_name} contains unsafe 'errorlevel 1' check")
            self.assertIn("!errorlevel!", bat_text, f"{bat_name} must check !errorlevel!")

        # 2. Must set UTF-8 environment variables for Python
        self.assertIn('set "PYTHONIOENCODING=utf-8"', run_bat)
        self.assertIn('set "PYTHONUTF8=1"', run_bat)

        # 3. Must use for /d for directory iteration (never dir /b /ad with wildcards which enters directories)
        self.assertNotIn('dir /b /ad', run_bat)
        self.assertIn('for /d %%D in ("%LOCALAPPDATA%\\Programs\\Python\\Python3*")', run_bat)
        self.assertIn('for /d %%D in ("%ProgramFiles%\\Python3*")', run_bat)
        self.assertIn('for /d %%D in ("C:\\Python3*")', run_bat)

        # 4. Must include domestic mirror options and size validation in install_python.bat
        self.assertIn("huaweicloud.com", install_bat)
        self.assertIn("npmmirror.com", install_bat)
        self.assertIn("15000000", install_bat)  # >15MB size check to prevent corrupt installer execution

        # 5. install_python.bat must support --from-launcher parameter
        self.assertIn("--from-launcher", install_bat)

        # 6. requirements.txt must pin numpy<2.0.0 for older classroom CPU compatibility (<3.13) and support >=3.13
        self.assertIn("numpy>=1.24.0,<2.0.0", reqs)
        self.assertIn('python_version < "3.13"', reqs)
        self.assertIn('python_version >= "3.13"', reqs)

        # 7. deploy_seewo.bat must not have unescaped nested quotes around && in cmd /k
        self.assertNotIn('cmd /k "chcp 65001 >nul && "', deploy_bat)
        self.assertIn('start "InkYard Server" cmd /k ""!RUN_PY!" -u "%BASE%server.py""', deploy_bat)

        # 8. install_python.bat must pass InstallLauncherAllUsers=0 so non-admin install doesn't trigger UAC
        self.assertIn("InstallLauncherAllUsers=0", install_bat)

    def test_find_available_port_windows_vs_unix(self):
        """Verify find_available_port avoids SO_REUSEADDR on win32 and sets it on Unix."""
        from unittest.mock import patch, MagicMock
        import socket
        from server import find_available_port

        # 1. On Windows (win32), SO_REUSEADDR must NOT be called
        mock_sock = MagicMock()
        mock_sock.__enter__.return_value = mock_sock
        with patch("server.sys.platform", "win32"), patch("server.socket.socket", return_value=mock_sock):
            port = find_available_port(5000)
            self.assertEqual(port, 5000)
            for call in mock_sock.setsockopt.call_args_list:
                self.assertNotEqual(call[0][1], socket.SO_REUSEADDR)

        # 2. On macOS/Unix (darwin), SO_REUSEADDR is called and fallback port works when 5000 is busy
        mock_sock_unix = MagicMock()
        mock_sock_unix.__enter__.return_value = mock_sock_unix
        mock_sock_unix.bind.side_effect = [OSError("Port 5000 busy"), None]
        with patch("server.sys.platform", "darwin"), patch("server.socket.socket", return_value=mock_sock_unix):
            port = find_available_port(5000)
            self.assertEqual(port, 5050)
            mock_sock_unix.setsockopt.assert_called_with(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
