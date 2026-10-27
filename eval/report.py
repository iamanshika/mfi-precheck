"""Write eval/report.json (the single source for every published number) and
eval/report.md from saved eval runs. Pure code, no API.

    python -m eval.report --version v1 \\
        --haiku-batch eval/results/claude-haiku-5-5_batch_all \\
        --haiku-live eval/results/claude-haiku-5-5_live_latency12 \\
        --sonnet-batch eval/results/claude-sonnet-5-5_batch_subset40 \\
        --sonnet-live eval/results/claude-sonnet-5-5_live_sonnet_latency4

    python -m eval.report --snapshot v1   # copy report.* to report_v1.*; never overwrites
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from agent.cost import load_pricing
from agent.orchestrator import RunResult
from eval import (
    DEV_FILES,
    EVAL_DIR,
    calibration,
    failures,
    load_results,
    metrics,
    subsets,
)
from rules.config import load_policy_config

REPORT_JSON = EVAL_DIR / "report.json"
REPORT_MD = EVAL_DIR / "report.md"


def _run_meta(path: Path, results: list[RunResult]) -> dict:
    return {"dir": str(path.relative_to(EVAL_DIR.parent)) if path.is_absolute() else str(path),
            "models": sorted({r.model for r in results}), "files": len(results),
            "batch": all(r.batch for r in results), "prompt_versions": sorted({r.prompt_version for r in results}),
            "efforts": sorted({r.effort for r in results})}


def build(haiku_batch: Path, haiku_live: Path | None, sonnet_batch: Path | None, sonnet_live: Path | None,
          version: str) -> dict:
    hb = load_results(haiku_batch)
    if not hb:
        raise SystemExit(f"no results in {haiku_batch}")
    runs = {"haiku_batch": _run_meta(haiku_batch, hb)}
    pricing = load_pricing()
    cfg = load_policy_config()
    cal = calibration.calibrate(hb, cfg)
    report: dict = {
        "version": version,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dev_files": sorted(DEV_FILES),
        "pricing": {"as_of": str(pricing["as_of"]), "usd_inr": pricing["fx"]["usd_inr"],
                    "fx_as_of": str(pricing["fx"]["as_of"])},
        "config": {"profile": cfg.profile, "confidence_threshold": cfg.confidence_threshold},
        "runs": runs,
        "haiku": {"headline": metrics.headline(hb), "per_file": metrics.per_file(hb)},
        "calibration": {k: v for k, v in cal.items() if k != "scores"},
        "failures": {"haiku": failures.analyse(hb, cfg)},
    }
    if haiku_live:
        hl = load_results(haiku_live)
        runs["haiku_live"] = _run_meta(haiku_live, hl)
        report["haiku"]["latency"] = metrics.latency(hl)
    if sonnet_batch:
        sb = load_results(sonnet_batch)
        runs["sonnet_batch"] = _run_meta(sonnet_batch, sb)
        same = {r.file_id for r in sb}
        report["comparison"] = {
            "files": sorted(same),
            "is_subset40": sorted(same) == sorted(subsets.get("subset40")),
            "haiku": metrics.summarise([r for r in hb if r.file_id in same]),
            "sonnet": metrics.summarise(sb),
        }
        report["failures"]["sonnet"] = failures.analyse(sb, cfg)
    if sonnet_live:
        sl = load_results(sonnet_live)
        runs["sonnet_live"] = _run_meta(sonnet_live, sl)
        report.setdefault("comparison", {})["sonnet_latency"] = {
            **(metrics.latency(sl) or {}), "note": f"indicative only (n={len(sl)})"}
    return report


# --- markdown -----------------------------------------------------------------------

def _pct(r: dict) -> str:
    return metrics.fmt(r)


def render_md(rep: dict) -> str:
    h = rep["haiku"]["headline"]
    out = [f"# Eval report ({rep['version']})", "",
           f"Generated {rep['generated_at']} from saved runs; every number here is in `eval/report.json`. "
           f"Prices as of {rep['pricing']['as_of']}, ₹{rep['pricing']['usd_inr']}/USD. Rule profile "
           f"`{rep['config']['profile']}`, confidence threshold {rep['config']['confidence_threshold']}.", "",
           "Runs: " + "; ".join(f"`{k}` {v['models'][0]} {v['files']} files "
                                f"({'batch' if v['batch'] else 'live'}, {', '.join(v['prompt_versions'])})"
                                for k, v in rep["runs"].items()), "",
           f"Development files (used to tune the Stage 3 agent, marked †): {', '.join(rep['dev_files'])}. "
           "Headline metrics are shown with and without them.", "",
           "## Haiku: headline", "", metrics.render(h["all"], "claude-haiku-5-5, all files")]
    if h["dev_files_in_run"]:
        out += ["", metrics.render(h["excl_dev"], "claude-haiku-5-5, excluding dev files")]
    if lat := rep["haiku"].get("latency"):
        out += ["", f"**Latency** (live run, {lat['n']} files, one file at a time): median {lat['median_s']}s, "
                    f"p90 {lat['p90_s']}s, max {lat['max_s']}s."]
    if comp := rep.get("comparison"):
        if "haiku" in comp:
            out += ["", f"## Haiku vs Sonnet on the same {len(comp['files'])} files", "",
                    "| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |", "|---|---|---|"]
            rows = [("Route accuracy", "route_accuracy"), ("Defect recall", "defect_recall_overall"),
                    ("Escalation rate", "escalation_rate")]
            for name, key in rows:
                out.append(f"| {name} | {_pct(comp['haiku'][key])} | {_pct(comp['sonnet'][key])} |")
            out.append(f"| Clean files not routed READY | {_pct(comp['haiku']['clean_files']['not_routed_ready'])} | "
                       f"{_pct(comp['sonnet']['clean_files']['not_routed_ready'])} |")
            out.append(f"| Return precision (strict) | {_pct(comp['haiku']['return_precision']['strict'])} | "
                       f"{_pct(comp['sonnet']['return_precision']['strict'])} |")
            hc, sc = comp["haiku"]["cost"], comp["sonnet"]["cost"]
            out.append(f"| ₹ per file (batch, mean) | {hc['inr_per_file']['mean']} | {sc['inr_per_file']['mean']} |")
        if sl := comp.get("sonnet_latency"):
            out += ["", f"Sonnet latency, {sl['note']}: median {sl.get('median_s')}s, p90 {sl.get('p90_s')}s."]
    out += ["", "## Confidence calibration", "", calibration.render(rep["calibration"])]
    for model, a in rep["failures"].items():
        out += ["", f"## Failure analysis: {model}", "", failures.render(a)]
    out += ["", "## Per file (Haiku)", "",
            "| File | Lang / difficulty | Expected | Agent | Expected defects | Flags | ₹ |", "|---|---|---|---|---|---|---|"]
    for row in rep["haiku"]["per_file"]:
        mark = "✓" if row["correct"] else "✗"
        defects = ", ".join(row["expected_defects"]) + (" (D2v trap)" if row["d2v_trap"] else "")
        out.append(f"| {row['file_id']}{' †' if row['dev'] else ''} | {row['language']} / {row['difficulty']} | "
                   f"{row['expected']} | {row['agent']} {mark} | {defects or 'none'} | "
                   f"{', '.join(row['flags']) or 'none'} | {row['cost_inr']:.3f} |")
    return "\n".join(out) + "\n"


def snapshot(version: str) -> None:
    targets = [EVAL_DIR / f"report_{version}.json", EVAL_DIR / f"report_{version}.md"]
    if any(t.exists() for t in targets):
        raise SystemExit(f"refusing: {[t.name for t in targets if t.exists()]} already exist and are never overwritten")
    for src, dst in zip((REPORT_JSON, REPORT_MD), targets):
        if not src.exists():
            raise SystemExit(f"{src} does not exist; build the report first")
    for src, dst in zip((REPORT_JSON, REPORT_MD), targets):
        shutil.copy2(src, dst)
        print(f"copied {src.name} → {dst.name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.report", description=__doc__.splitlines()[0])
    parser.add_argument("--version", default="v1")
    parser.add_argument("--haiku-batch", type=Path)
    parser.add_argument("--haiku-live", type=Path)
    parser.add_argument("--sonnet-batch", type=Path)
    parser.add_argument("--sonnet-live", type=Path)
    parser.add_argument("--snapshot", metavar="VERSION", help="copy report.* to report_<VERSION>.* and exit")
    args = parser.parse_args(argv)
    if args.snapshot:
        snapshot(args.snapshot)
        return 0
    if not args.haiku_batch:
        parser.error("--haiku-batch is required")
    rep = build(args.haiku_batch, args.haiku_live, args.sonnet_batch, args.sonnet_live, args.version)
    REPORT_JSON.write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_md(rep), encoding="utf-8")
    print(f"wrote {REPORT_JSON} and {REPORT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
