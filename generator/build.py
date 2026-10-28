"""Generate the synthetic borrower files.

    uv run python -m generator.build --preview   # 3 contrasting files
    uv run python -m generator.build --all       # all 120
    uv run python -m generator.build --files SYN-F043,SYN-F107
    uv run python -m generator.build --all --hires data/files_hires --hires-docs passbook

The full plan is always built first from the seed, so a preview file is
identical to the same file in the full run.

--hires DIR renders the same files at the high-resolution vision tier's long
edge (2,576 px) into DIR (labels in DIR/labels), leaving data/ untouched. Each
page gets the same random degradation as its default-resolution scan (see
degrade's base_size), so only the capture resolution differs. --hires-docs
limits it to some document types; labels, bureau.json and file.json are always
written and must be byte-identical to data/ (checked by python -m generator.hires_check DIR).
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from agent.schemas import DocType
from generator.degrade import degrade
from generator.inject import GeneratedFile, make_file
from generator.plan import PlannedFile, make_plan
from generator.profiles import calibration, print_table
from generator.render import HIRES_LONG_EDGE, MAX_LONG_EDGE, render_html, render_pngs

ROOT = Path(__file__).resolve().parent.parent
FILES_DIR = ROOT / "data" / "files"
LABELS_DIR = ROOT / "data" / "labels"


def build_dataset(seed: int) -> list[GeneratedFile]:
    return [make_file(p.index, p.difficulty, list(p.defects), p.d2v, seed) for p in make_plan(seed)]


def pick_preview(files: list[GeneratedFile]) -> list[GeneratedFile]:
    """A clean Hindi D2v trap (easy), a normalisation-only D5 (medium), and the
    D10 + D11 file (hard), relaxing the criteria if a perfect match is missing."""

    def codes(f: GeneratedFile) -> set[tuple[str, str | None]]:
        return {(d["code"], d["variant"]) for d in f.label["defects"]}

    def first(*preds) -> GeneratedFile:
        for pred in preds:
            for f in files:
                if pred(f):
                    return f
        raise LookupError("no file matches")

    l = lambda f: f.label  # noqa: E731
    return [
        first(lambda f: l(f)["d2v_trap"] and l(f)["language"] == "hi" and l(f)["difficulty"] == "easy",
              lambda f: l(f)["d2v_trap"] and l(f)["language"] == "hi",
              lambda f: l(f)["d2v_trap"]),
        first(lambda f: codes(f) == {("D5", "normalisation_only")} and l(f)["difficulty"] == "medium",
              lambda f: ("D5", "normalisation_only") in codes(f) and l(f)["difficulty"] == "medium",
              lambda f: ("D5", "normalisation_only") in codes(f)),
        first(lambda f: {c for c, _ in codes(f)} == {"D10", "D11"} and l(f)["difficulty"] == "hard",
              lambda f: {c for c, _ in codes(f)} == {"D10", "D11"}),
    ]


def write_file(f: GeneratedFile, seed: int, tmp: Path, files_dir: Path = FILES_DIR,
               labels_dir: Path = LABELS_DIR) -> list[tuple[str, DocType, Path]]:
    """Write label and structured inputs; return the render jobs for the scans."""
    spec = f.spec
    out = files_dir / spec.file_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    labels_dir.mkdir(parents=True, exist_ok=True)
    (labels_dir / f"{spec.file_id}.json").write_text(
        json.dumps(f.label, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "bureau.json").write_text(spec.bureau.model_dump_json(indent=2) + "\n", encoding="utf-8")
    (out / "file.json").write_text(json.dumps({
        "file_id": spec.file_id,
        "application_date": spec.application_date.isoformat(),
        "proposed_loan": spec.proposed_loan.model_dump(mode="json"),
    }, indent=2) + "\n", encoding="utf-8")
    rng = np.random.default_rng([seed, spec.index, 1])
    return [(render_html(spec, doc, rng), doc, tmp / spec.file_id / f"{doc.value}.png")
            for doc in DocType if doc in spec.included]


def render_files(files: list[GeneratedFile], seed: int, files_dir: Path = FILES_DIR, labels_dir: Path = LABELS_DIR,
                 long_edge: int = MAX_LONG_EDGE, docs: set[DocType] | None = None) -> None:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        jobs = [job for f in files for job in write_file(f, seed, tmp, files_dir, labels_dir)
                if docs is None or job[1] in docs]
        render_pngs(jobs, long_edge)
        base_size: dict[Path, tuple[int, int]] = {}
        if long_edge != MAX_LONG_EDGE:  # the default-resolution render, for its size only
            base_jobs = [(html, doc, tmp / "base" / p.relative_to(tmp)) for html, doc, p in jobs]
            render_pngs(base_jobs)
            for (_, _, p), (_, _, b) in zip(jobs, base_jobs, strict=True):
                with Image.open(b) as img:
                    base_size[p] = img.size
        by_id = {f.spec.file_id: f for f in files}
        for _, doc, clean_path in jobs:
            f = by_id[clean_path.parent.name]
            rng = np.random.default_rng([seed, f.spec.index, 2, list(DocType).index(doc)])
            scan = degrade(Image.open(clean_path), f.spec.difficulty, rng, max_long_edge=long_edge,
                           base_size=base_size.get(clean_path))
            scan.save(files_dir / f.spec.file_id / f"{doc.value}.png", optimize=True)


def summary(files: list[GeneratedFile]) -> None:
    labels = [f.label for f in files]
    n = len(labels)
    clean = [l for l in labels if not l["defects"]]
    print(f"\n{n} files · {len(clean)} clean ({sum(l['d2v_trap'] for l in clean)} with D2v traps) · "
          f"{sum(len(l['defects']) == 1 for l in labels)} with 1 defect · "
          f"{sum(len(l['defects']) == 2 for l in labels)} with 2 defects\n")

    per_code: Counter[str] = Counter()
    for l in labels:
        for d in l["defects"]:
            per_code[d["code"] + (f" ({d['variant']})" if d["variant"] else "")] += 1
    per_code["D2v trap (clean)"] = sum(len(l["traps"]) > 0 for l in labels)
    order = lambda k: (int(k.split()[0][1:].rstrip("v")) if k[1:2].isdigit() else 99, k)  # noqa: E731
    rows = []
    for k in sorted(per_code, key=order):
        by_level = Counter(l["difficulty"] for l in labels
                           if any(d["code"] + (f" ({d['variant']})" if d["variant"] else "") == k for d in l["defects"])
                           or (k.startswith("D2v") and l["traps"]))
        rows.append((k, per_code[k], by_level["easy"], by_level["medium"], by_level["hard"]))
    print_table(rows, ("Defect", "Files", "Easy", "Medium", "Hard"))

    print()
    routes = Counter(l["expected_route"] for l in labels)
    levels = Counter(l["difficulty"] for l in labels)
    langs = Counter(l["language"] for l in labels)
    print_table(
        [("Route " + k, v, f"{v / n:.0%}") for k, v in sorted(routes.items())]
        + [("Difficulty " + k, levels[k], f"{levels[k] / n:.0%}") for k in ("easy", "medium", "hard")]
        + [("Forms in " + {"en": "English", "hi": "Hindi"}[k], v, f"{v / n:.0%}") for k, v in sorted(langs.items())],
        ("Split", "Files", "Share"),
    )
    attempts = [f.attempts for f in files]
    print(f"\nRejection sampling: median {int(np.median(attempts))} draws per file, max {max(attempts)}.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="render 3 contrasting files")
    mode.add_argument("--all", action="store_true", help="render every file in the plan")
    mode.add_argument("--files", help="comma-separated file IDs to render, e.g. SYN-F043,SYN-F107")
    mode.add_argument("--labels-only", action="store_true", help="plan and label, no rendering")
    ap.add_argument("--seed", type=int, default=calibration()["seed"])
    ap.add_argument("--hires", type=Path, metavar="DIR",
                    help=f"render at {HIRES_LONG_EDGE} px into DIR (labels in DIR/labels); data/ is untouched")
    ap.add_argument("--hires-docs", help="with --hires: only these document types, comma-separated (default all)")
    args = ap.parse_args()
    if args.hires_docs and not args.hires:
        ap.error("--hires-docs needs --hires")
    if args.hires and args.hires.resolve() in (FILES_DIR, LABELS_DIR, FILES_DIR.parent):
        ap.error("--hires must be a separate directory")
    if args.hires and args.labels_only:
        ap.error("--hires renders scans; drop --labels-only")

    files = build_dataset(args.seed)
    if args.files:
        wanted = [x.strip() for x in args.files.split(",")]
        by_id = {f.spec.file_id: f for f in files}
        missing = [x for x in wanted if x not in by_id]
        if missing:
            ap.error(f"unknown file IDs: {', '.join(missing)}")
        chosen = [by_id[x] for x in wanted]
    else:
        chosen = pick_preview(files) if args.preview else files
    if args.hires:
        docs = {DocType(d) for d in args.hires_docs.split(",")} if args.hires_docs else None
        render_files(chosen, args.seed, files_dir=args.hires, labels_dir=args.hires / "labels",
                     long_edge=HIRES_LONG_EDGE, docs=docs)
    elif not args.labels_only:
        render_files(chosen, args.seed)
    for f in chosen:
        print(f"{f.spec.file_id}  {f.label['difficulty']:<6}  {f.label['language']}  "
              f"{f.label['expected_route']:<20}  {[d['code'] for d in f.label['defects']] or 'clean'}"
              f"{'  +D2v' if f.label['d2v_trap'] else ''}")
    summary(files)


if __name__ == "__main__":
    main()
