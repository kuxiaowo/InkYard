#!/usr/bin/env python3
"""
InkYard - Windows 10/11 Deployment Packaging Script
Bundles the server application and configuration scripts into a clean,
zero-friction zip package for idle classroom PCs.
"""

import json
import os
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_ZIP = BASE_DIR / "InkYard_Windows10.zip"

INCLUDE_FILES = [
    "server.py",
    "build_static.py",
    "setup_runtime.py",
    "runtime-lock.json",
    "requirements.txt",
    "run_server.bat",
    "run_server_windows.bat",
    "run_server_mac.sh",
    "install_python.bat",
    "deploy_seewo.bat",
    "setup_windows.ps1",
    "DEPLOYMENT_GUIDE.md",
    "README.md"
]

INCLUDE_DIRS = [
    "core",
    "templates",
    "static"
]


def _normalize_windows_script_bytes(file_path: Path) -> bytes:
    raw_bytes = file_path.read_bytes()
    text = raw_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text.replace("\n", "\r\n").encode("utf-8")


def create_windows_package():
    print("[*] Packaging InkYard for Windows 10/11 Classroom Server...")

    with zipfile.ZipFile(OUTPUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        # Add root files
        for filename in INCLUDE_FILES:
            file_path = BASE_DIR / filename
            if file_path.exists():
                arcname = f"InkYard/{filename}"
                if filename.endswith((".bat", ".cmd", ".ps1")):
                    zf.writestr(arcname, _normalize_windows_script_bytes(file_path))
                else:
                    zf.write(file_path, arcname)
                print(f"  + Added: {arcname}")

        # Older installations can still have several hundred MB of unused Office files.
        manifest = BASE_DIR / "runtime-lock.json"
        packages = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        assets = {f"{folder}/{name}" for folder, pkg in packages.items() for name in pkg["files"]}
        # Add directories
        for dirname in INCLUDE_DIRS:
            dir_path = BASE_DIR / dirname
            if dir_path.exists():
                for root, dirs, files in os.walk(dir_path):
                    dirs[:] = [d for d in dirs if d != "__pycache__"]
                    for file in files:
                        if file.endswith((".pyc", ".pyo", ".DS_Store")):
                            continue
                        full_path = Path(root) / file
                        rel_path = full_path.relative_to(BASE_DIR).as_posix()
                        if rel_path == "static/images/signature.png":
                            continue  # Private, deployment-specific artwork.
                        if rel_path.startswith("static/runtime/") and rel_path[len("static/runtime/"):] not in assets:
                            continue
                        arcname = f"InkYard/{rel_path}"
                        zf.write(full_path, arcname)
                        print(f"  + Added: {arcname}")

    size_mb = os.path.getsize(OUTPUT_ZIP) / (1024 * 1024)
    print("=" * 65)
    print(f"  [SUCCESS] Created Windows 10 Package ({size_mb:.2f} MB)")
    print(f"  Primary: {OUTPUT_ZIP}")
    print("  Copy this zip file onto a USB drive or classroom PC, unzip, and:")
    print("    1. Right-click setup_windows.ps1 -> Run with PowerShell (Admin)")
    print("    2. Double-click run_server_windows.bat (or run_server.bat) to start the server")
    print("=" * 65)

if __name__ == "__main__":
    create_windows_package()
