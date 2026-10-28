"""Deskew on every scan, offline: angle applied, skew left afterwards, time taken.

    uv run python -m eval.whatif.deskew_check [--json]

Uses agent.preprocess on data/files only (no labels are read by the deskew
itself; difficulty is looked up afterwards to group the numbers). The time is
local CPU time per page on this machine, added before each request in v2.
"""

from __future__ import annotations

import argparse
import statistics
import time
from collections import defaultdict

from PIL import Image

from agent.orchestrator import DATA_DIR, load_file
from agent.preprocess import deskew, estimate_skew
from eval import all_file_ids, label
from eval.whatif import record


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.deskew_check", description=__doc__.splitlines()[0])
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)
    rows = defaultdict(list)  # difficulty -> (doc, |applied|, |residual|, seconds)
    for fid in all_file_ids():
        diff = label(fid)["difficulty"]
        for doc, path in load_file(fid, DATA_DIR).document_paths.items():
            with Image.open(path) as img:
                t0 = time.perf_counter()
                out, angle = deskew(img)
                secs = time.perf_counter() - t0
                rows[diff].append((doc.value, abs(angle), abs(estimate_skew(out)), secs))
    out = {}
    for diff in ("easy", "medium", "hard"):
        r = rows[diff]
        out[diff] = {"pages": len(r), "deskewed": sum(a > 0 for _, a, _, _ in r),
                     "applied_deg_median": round(statistics.median(a for _, a, _, _ in r), 2),
                     "applied_deg_max": round(max(a for _, a, _, _ in r), 2),
                     "residual_deg_median": round(statistics.median(x for _, _, x, _ in r), 2),
                     "residual_deg_max": round(max(x for _, _, x, _ in r), 2)}
    times = [s for r in rows.values() for *_, s in r]
    out["seconds_per_page"] = {"median": round(statistics.median(times), 3), "max": round(max(times), 3),
                               "pages": len(times)}
    print("| Difficulty | Pages | Deskewed | Angle applied, median / max (°) | Skew left after, median / max (°) |")
    print("|---|---|---|---|---|")
    for diff in ("easy", "medium", "hard"):
        d = out[diff]
        print(f"| {diff} | {d['pages']} | {d['deskewed']} | {d['applied_deg_median']} / {d['applied_deg_max']} | "
              f"{d['residual_deg_median']} / {d['residual_deg_max']} |")
    print(f"Deskew time per page: median {out['seconds_per_page']['median']}s, max {out['seconds_per_page']['max']}s")
    if args.json:
        record("deskew_check", out)


if __name__ == "__main__":
    main()
