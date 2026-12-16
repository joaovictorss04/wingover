"""Download the local models Wingover uses, from official sources only.

* Silero VAD (MIT) — pinned release tag of snakers4/silero-vad on GitHub,
  verified with a pinned SHA-256 before it is installed.
* faster-whisper models (optional, ``--whisper small``) — the Systran
  conversions on Hugging Face, fetched through faster-whisper itself.

Files go to ``<data dir>/models`` (``%LOCALAPPDATA%\\Wingover\\models``, or
``$WINGOVER_HOME/data/models`` when ``WINGOVER_HOME`` is set).

Usage:  python scripts/fetch_models.py [--whisper small] [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wingover.core.config import data_dir

SILERO_TAG = "v6.3"
SILERO_URL = (
    f"https://raw.githubusercontent.com/snakers4/silero-vad/{SILERO_TAG}/src/silero_vad/data/silero_vad.onnx"
)
SILERO_SHA256 = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"
SILERO_SIZE = 2_204_103


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_silero(models: Path, force: bool = False) -> Path:
    target = models / "silero_vad.onnx"
    if target.exists() and not force and sha256(target) == SILERO_SHA256:
        print(f"silero_vad.onnx already present ({target.stat().st_size} bytes, hash ok)")
        return target
    models.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=models, suffix=".part", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        print(f"downloading Silero VAD {SILERO_TAG} from github.com/snakers4/silero-vad ...")
        with urllib.request.urlopen(SILERO_URL, timeout=60) as resp, tmp_path.open("wb") as out:
            out.write(resp.read(SILERO_SIZE + 1))
        digest = sha256(tmp_path)
        if digest != SILERO_SHA256:
            raise SystemExit(f"SHA-256 mismatch for silero_vad.onnx: got {digest}, expected {SILERO_SHA256}")
        tmp_path.replace(target)
        print(f"silero_vad.onnx OK ({target.stat().st_size} bytes, sha256 {digest[:16]}...)")
        return target
    finally:
        tmp_path.unlink(missing_ok=True)


def fetch_whisper(models: Path, size: str) -> None:
    from faster_whisper import download_model

    root = models / "faster-whisper"
    root.mkdir(parents=True, exist_ok=True)
    print(f"downloading faster-whisper '{size}' (Systran on Hugging Face) ...")
    path = Path(download_model(size, cache_dir=str(root)))
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    print(f"faster-whisper '{size}' ready ({total / 1e6:.0f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--whisper", metavar="SIZE", help="also fetch a faster-whisper model (tiny/base/small/...)"
    )
    ap.add_argument("--force", action="store_true", help="re-download even if present")
    args = ap.parse_args()
    models = data_dir() / "models"
    fetch_silero(models, args.force)
    if args.whisper:
        fetch_whisper(models, args.whisper)


if __name__ == "__main__":
    main()
