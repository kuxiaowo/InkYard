"""Stage the pinned browser PDF libraries and their licenses from npm archives."""
import hashlib
import io
import json
import os
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "static" / "runtime"
PACKAGES = json.loads((ROOT / "runtime-lock.json").read_text(encoding="utf-8"))
LOCK = tuple(f"{folder}/{name}" for folder, package in PACKAGES.items() for name in package["files"])


def stage(folder):
    package = PACKAGES[folder]
    base = RUNTIME / folder
    missing = {name: digest for name, digest in package["files"].items()
               if not (base / name).is_file() or hashlib.sha256((base / name).read_bytes()).hexdigest() != digest}
    if not missing:
        return
    print(f"Preparing browser library: {folder}", flush=True)
    with urlopen(package["url"], timeout=120) as response:
        data = response.read()
    if hashlib.sha512(data).hexdigest() != package["sha512"]:
        raise RuntimeError(f"Checksum mismatch for {folder}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for name, digest in missing.items():
            member = archive.getmember("package/" + name)
            if not member.isfile():
                raise RuntimeError(f"Invalid file in {folder}: {name}")
            content = archive.extractfile(member).read()
            if hashlib.sha256(content).hexdigest() != digest:
                raise RuntimeError(f"Checksum mismatch for {name}")
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                tmp.write(content)
            os.replace(tmp.name, target)


def prepare():
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(stage, PACKAGES))


if __name__ == "__main__":
    prepare()
