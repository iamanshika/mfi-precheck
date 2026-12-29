"""Prepare the demo's static assets and the vendored agent for the live function.

Run from the repo root before building or deploying:

    uv run python web/scripts/prepare_assets.py

1. For every file in web/samples.json, writes WebP copies of each scanned page to
   web/public/samples/<file_id>/<doc>.{thumb,view}.webp (committed; the originals
   are ~1.6 MB PNG each, too heavy for a phone).
2. Copies agent/, rules/, config/ and the sample files' originals into
   web/api/_vendor/ (gitignored), so the Python function wraps the same package.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
PUBLIC = WEB / "public" / "samples"
VENDOR = WEB / "api" / "_vendor"

SIZES = {"thumb": 320, "view": 1400}
PACKAGES = ["agent", "rules", "config"]


def sample_ids(live_only: bool = False) -> list[str]:
    """live_only leaves out replay-only files ("live": false), which keeps the function under Vercel's size limit."""
    samples = json.loads((WEB / "samples.json").read_text(encoding="utf-8"))
    return [s["file_id"] for s in samples if not live_only or s.get("live", True)]


def write_images(file_id: str) -> int:
    src = ROOT / "data" / "files" / file_id
    pngs = sorted(src.glob("*.png"))
    if not pngs:
        raise SystemExit(f"{file_id}: no scans in {src}; regenerate with generator.build")
    out = PUBLIC / file_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for png in pngs:
        with Image.open(png) as im:
            im = im.convert("RGB")
            for size, width in SIZES.items():
                copy = im.copy()
                if copy.width > width:
                    copy = copy.resize((width, round(copy.height * width / copy.width)), Image.LANCZOS)
                copy.save(out / f"{png.stem}.{size}.webp", "WEBP", quality=72 if size == "thumb" else 80)
    return len(pngs)


def vendor(ids: list[str]) -> None:
    if VENDOR.exists():
        shutil.rmtree(VENDOR)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for pkg in PACKAGES:
        shutil.copytree(ROOT / pkg, VENDOR / pkg, ignore=ignore)
    for file_id in ids:
        shutil.copytree(ROOT / "data" / "files" / file_id, VENDOR / "data" / "files" / file_id)


def main() -> None:
    for file_id in sample_ids():
        print(f"{file_id}: {write_images(file_id)} pages")
    ids = sample_ids(live_only=True)
    vendor(ids)
    size = sum(p.stat().st_size for p in VENDOR.rglob("*") if p.is_file())
    print(f"vendored {', '.join(PACKAGES)} + {len(ids)} files into {VENDOR.relative_to(ROOT)} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
