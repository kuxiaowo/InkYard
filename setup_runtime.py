"""Stage integrity-checked WebAssembly assets on the portal host."""
import hashlib
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "static" / "runtime"
LOCK = json.loads((ROOT / "runtime-lock.json").read_text(encoding="utf-8"))


def stage(name):
    target = RUNTIME / name
    entry = LOCK[name]
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == entry["sha256"]:
        return
    print(f"Preparing browser runtime: {name}", flush=True)
    with urlopen(entry["url"], timeout=120) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != entry["sha256"]:
        raise RuntimeError(f"Checksum mismatch for {name}")
    with tempfile.NamedTemporaryFile(dir=RUNTIME, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, target)


def prepare():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(stage, LOCK))


if __name__ == "__main__":
    prepare()
