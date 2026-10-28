"""Check a --hires rendering against data/: same files, same ground truth, same skew.

    uv run python -m generator.hires_check data/files_hires

- labels, bureau.json and file.json must be byte-identical to data/labels and
  data/files (they are the ground truth and the structured inputs; only the
  scans may differ);
- each hi-res scan must have the same skew as its default-resolution scan
  (measured with agent.preprocess.estimate_skew on both, to within 0.1°), the
  sign that the page got the same random degradation.

Exits 1 on any difference.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

from agent.preprocess import estimate_skew
from generator.build import FILES_DIR, LABELS_DIR

SKEW_TOLERANCE_DEG = 0.1


def check(hires: Path) -> list[str]:
    problems = []
    folders = sorted(p for p in hires.iterdir() if (p / "file.json").exists())
    if not folders:
        return [f"no files in {hires}"]
    skews = []
    for folder in folders:
        fid = folder.name
        pairs = [(hires / "labels" / f"{fid}.json", LABELS_DIR / f"{fid}.json"),
                 (folder / "bureau.json", FILES_DIR / fid / "bureau.json"),
                 (folder / "file.json", FILES_DIR / fid / "file.json")]
        for new, old in pairs:
            if new.read_bytes() != old.read_bytes():
                problems.append(f"{fid}: {new.name} differs from {old}")
        for scan in sorted(folder.glob("*.png")):
            base = FILES_DIR / fid / scan.name
            with Image.open(scan) as hi, Image.open(base) as lo:
                a, b = estimate_skew(hi), estimate_skew(lo)
                skews.append(abs(a - b))
                if abs(a - b) > SKEW_TOLERANCE_DEG:
                    problems.append(f"{fid}/{scan.name}: skew {a:+.2f}° hi-res vs {b:+.2f}° default")
    print(f"{len(folders)} files: labels, bureau.json, file.json "
          f"{'byte-identical' if not any('differs' in p for p in problems) else 'DIFFER'}; "
          f"{len(skews)} scans, largest skew difference {max(skews, default=0):.2f}°")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    problems = check(Path(args[0]) if args else FILES_DIR.parent / "files_hires")
    for p in problems:
        print("  " + p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
