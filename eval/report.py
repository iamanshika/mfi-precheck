"""Write eval/report.json (the single source for every published number) and
eval/report.md from saved eval runs. Pure code, no API.

    python -m eval.report --version v1 \\
        --haiku-batch eval/results/claude-haiku-5-5_batch_all \\
        --haiku-live eval/results/claude-haiku-5-5_live_latency12 \\
        --sonnet-batch eval/results/claude-sonnet-5-5_batch_subset40 \\
        --sonnet-live eval/results/claude-sonnet-5-5_live_sonnet_latency4

    python -m eval.report --version v2 --haiku-batch eval/results/claude-haiku-5-5_batch_all_v2 \\
        --v1-batch eval/results/claude-haiku-5-5_batch_all ...   # adds v1 vs v2

    python -m eval.report --snapshot v1   # copy report.* to report_v1.*; never overwrites

The offline analyses in eval/whatif/options.json (option what-ifs, the passbook
ablation, the token split, the deskew check) are copied into report.json, so
every published number has one source.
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
    compare,
    failures,
    load_results,
    metrics,
    subsets,
)
from eval.whatif import load_options
from rules.config import load_policy_config

REPORT_JSON = EVAL_DIR / "report.json"
REPORT_MD = EVAL_DIR / "report.md"


def _run_meta(path: Path, results: list[RunResult]) -> dict:
    return {"dir": str(path.relative_to(EVAL_DIR.parent)) if path.is_absolute() else str(path),
            "models": sorted({r.model for r in results}), "files": len(results),
            "batch": all(r.batch for r in results), "prompt_versions": sorted({r.prompt_version for r in results}),
            "efforts": sorted({r.effort for r in results}),
            "preprocess": sorted({r.preprocess or "none" for r in results})}


def _docs_limited(run_dir: Path) -> list[str] | None:
    state = Path(run_dir) / "state.json"
    return json.loads(state.read_text(encoding="utf-8")).get("docs") if state.exists() else None


def build(haiku_batch: Path, haiku_live: Path | None, sonnet_batch: Path | None, sonnet_live: Path | None,
          version: str, v1_batch: Path | None = None, v2_batch: Path | None = None) -> dict:
    if docs := _docs_limited(haiku_batch):
        raise SystemExit(f"refusing: {haiku_batch} read only {docs}; its routes are not file-level metrics")
    hb = load_results(haiku_batch)
    if not hb:
        raise SystemExit(f"no results in {haiku_batch}")
    runs = {"haiku_batch": _run_meta(haiku_batch, hb)}
    pricing = load_pricing()
    cfg = load_policy_config()
    cal = calibration.calibrate(hb, cfg)
    cal["decision"]["version"] = version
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
        "offline": load_options(),
    }
    if v1_batch:
        v1 = load_results(v1_batch)
        runs["v1_haiku_batch"] = _run_meta(v1_batch, v1)
        v2 = hb
        if v2_batch:  # the headline is a later version: v1 → v2 from the v2 run, then v2 → headline
            v2 = load_results(v2_batch)
            runs["v2_haiku_batch"] = _run_meta(v2_batch, v2)
            report["v2_vs_head"] = compare.compare(v2, hb)
        report["v1_vs_v2"] = compare.compare(v1, v2)
    hl: list[RunResult] = []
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
        ids = {r.file_id for r in sl}
        note = f"indicative only (n={len(sl)})"
        comp = report.setdefault("comparison", {})
        comp["sonnet_latency"] = {**(metrics.latency(sl) or {}), "note": note}
        # The same few files side by side: Haiku from its batch run (routes) and
        # its live run (latency), Sonnet from its live run.
        comp["live_files"] = {
            "files": sorted(ids), "note": note,
            "haiku": metrics.summarise([r for r in hb if r.file_id in ids]),
            "sonnet": metrics.summarise(sl),
            "haiku_latency": metrics.latency([r for r in hl if r.file_id in ids]),
            "per_file": [{"file_id": f, "expected": metrics.SHORT[metrics.expected_route(f)],
                          "haiku": h["agent"], "sonnet": s_["agent"],
                          "haiku_low_conf_only": h["low_conf_only"], "sonnet_low_conf_only": s_["low_conf_only"],
                          "haiku_latency_s": next((r.latency_s for r in hl if r.file_id == f), None),
                          "sonnet_latency_s": s_["latency_s"]}
                         for f in sorted(ids)
                         for h in [_file_row(hb, f)] for s_ in [_file_row(sl, f)]],
        }
    return report


def _file_row(results: list[RunResult], file_id: str) -> dict:
    r = next(r for r in results if r.file_id == file_id)
    return {"agent": metrics.SHORT[r.decision.route], "low_conf_only": metrics.low_conf_only_escalation(r),
            "latency_s": None if r.batch else r.latency_s}


# --- markdown -----------------------------------------------------------------------

def _secs(x: float | None) -> str:
    return "–" if x is None else f"{x:.1f}s"


def _low_conf_rows(h: dict, s: dict) -> list[str]:
    hb, sb = h["low_conf_breakdown"], s["low_conf_breakdown"]
    return [f"| Low-confidence-only escalations | {_pct(h['escalation_low_conf_only'])} | "
            f"{_pct(s['escalation_low_conf_only'])} |",
            f"| Low-confidence triggers (files) | {metrics._counts(hb['by_trigger']) or 'none'} | "
            f"{metrics._counts(sb['by_trigger']) or 'none'} |"]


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
    if h["all"]["low_conf_breakdown"]["files"]:
        out += ["", "### What drives the low-confidence escalations", "",
                "The summary is under each headline table above; one row per trigger:", "",
                metrics.render_low_conf(h["all"]["low_conf_breakdown"], rows=True, summary=False)]
    if lat := rep["haiku"].get("latency"):
        out += ["", f"**Latency** (live run, {lat['n']} files, one file at a time): median {lat['median_s']}s, "
                    f"p90 {lat['p90_s']}s, max {lat['max_s']}s."]
        live_pre = rep["runs"].get("haiku_live", {}).get("preprocess", [])
        if (dc := rep["offline"].get("deskew_check")) and "none" in live_pre:
            out.append(f"The live run predates deskew. v2 adds a local deskew of median "
                       f"{dc['seconds_per_page']['median']}s per page (max {dc['seconds_per_page']['max']}s, "
                       f"{dc['seconds_per_page']['pages']} pages); a file's pages are extracted in parallel. "
                       "No new live run was made.")
    if "v2_vs_head" in rep:
        out += render_v2_head(rep)
    if "v1_vs_v2" in rep:
        out += render_v1_v2(rep)
    if comp := rep.get("comparison"):
        if "haiku" in comp:
            sonnet_pre = rep["runs"].get("sonnet_batch", {}).get("preprocess", [])
            haiku_pre = rep["runs"]["haiku_batch"]["preprocess"]
            note = (f" (Haiku {', '.join(haiku_pre)}; Sonnet {', '.join(sonnet_pre)})"
                    if sonnet_pre != haiku_pre else "")
            out += ["", f"## Haiku vs Sonnet on the same {len(comp['files'])} files{note}", "",
                    "The question: once the input is fixed, does Sonnet still add value at its cost?", "",
                    "| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |", "|---|---|---|"]
            rows = [("Route accuracy", "route_accuracy"), ("Defect recall", "defect_recall_overall"),
                    ("Escalation rate", "escalation_rate")]
            for name, key in rows:
                out.append(f"| {name} | {_pct(comp['haiku'][key])} | {_pct(comp['sonnet'][key])} |")
            out += _low_conf_rows(comp["haiku"], comp["sonnet"])
            out.append(f"| Clean files not routed READY | {_pct(comp['haiku']['clean_files']['not_routed_ready'])} | "
                       f"{_pct(comp['sonnet']['clean_files']['not_routed_ready'])} |")
            out.append(f"| Return precision (strict) | {_pct(comp['haiku']['return_precision']['strict'])} | "
                       f"{_pct(comp['sonnet']['return_precision']['strict'])} |")
            hc, sc = comp["haiku"]["cost"], comp["sonnet"]["cost"]
            out.append(f"| ₹ per file (batch, mean) | {hc['inr_per_file']['mean']} | {sc['inr_per_file']['mean']} |")
            ha, sa = comp["haiku"]["route_accuracy"], comp["sonnet"]["route_accuracy"]
            he, se = comp["haiku"]["escalation_rate"], comp["sonnet"]["escalation_rate"]
            times = sc["inr_per_file"]["mean"] / hc["inr_per_file"]["mean"]
            framing = "" if not note else "Different preprocessing, so not a like-for-like model comparison: "
            out += ["", f"{framing}Sonnet routes {sa['k']}/{sa['n']} files right against Haiku's {ha['k']}/{ha['n']} "
                        f"({sa['k'] - ha['k']:+d} files) and escalates {se['k']} against {he['k']}, at "
                        f"{times:.1f}× Haiku's cost per file."]
            out += ["", "### Passbook monthly inflows on these files", "",
                    "Counts are passbooks (files missing the passbook are left out). \"Failed reconciliation\": the "
                    "running balance did not add up or a deposit could not be placed in a month, so code set "
                    "confidence 0. \"Dates one row off\": a wrong series that comes out exactly right when the dates "
                    "are moved one row against the amounts.", "",
                    metrics.render_passbooks({"claude-haiku-5-5": comp["haiku"]["passbook_reading"],
                                              "claude-sonnet-5-5": comp["sonnet"]["passbook_reading"]})]
        if lf := comp.get("live_files"):
            out += ["", f"## Haiku vs Sonnet on the {len(lf['files'])} live files: {lf['note']}", "",
                    "Haiku routes come from its batch run and its latency from the live run; Sonnet's both come "
                    "from its live run.", "",
                    "| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |", "|---|---|---|",
                    f"| Route accuracy | {_pct(lf['haiku']['route_accuracy'])} | {_pct(lf['sonnet']['route_accuracy'])} |",
                    f"| Escalation rate | {_pct(lf['haiku']['escalation_rate'])} | "
                    f"{_pct(lf['sonnet']['escalation_rate'])} |"]
            out += _low_conf_rows(lf["haiku"], lf["sonnet"])
            hl_, sl_ = lf["haiku_latency"] or {}, comp["sonnet_latency"]
            out += [f"| Latency median / max | {hl_.get('median_s')}s / {hl_.get('max_s')}s | "
                    f"{sl_.get('median_s')}s / {sl_.get('max_s')}s |",
                    f"| ₹ per file (live, mean) | {lf['haiku']['cost']['live_equivalent_inr_per_file_mean']} | "
                    f"{lf['sonnet']['cost']['inr_per_file']['mean']} |",
                    "", "| File | Expected | Haiku | Sonnet | Haiku latency | Sonnet latency |",
                    "|---|---|---|---|---|---|"]
            for row in lf["per_file"]:
                def cell(model: str) -> str:
                    lc = " (low confidence only)" if row[f"{model}_low_conf_only"] else ""
                    return f"{row[model]}{' ✓' if row[model] == row['expected'] else ' ✗'}{lc}"
                out.append(f"| {row['file_id']} | {row['expected']} | {cell('haiku')} | {cell('sonnet')} | "
                           f"{_secs(row['haiku_latency_s'])} | {_secs(row['sonnet_latency_s'])} |")
    out += render_options(rep["offline"])
    out += ["", "## Confidence calibration", "", calibration.render(rep["calibration"])]
    for model, a in rep["failures"].items():
        out += ["", f"## Failure analysis: {model}", "", failures.render(a)]
        if model == "haiku" and "v1_vs_v2" in rep:
            out += ["", "### Wrong in both v1 and v2", "",
                    compare.render_persistent(rep["v1_vs_v2"]["persistent_failures"])]
    out += render_limitations(rep)
    out += ["", "## Per file (Haiku)", "",
            "| File | Lang / difficulty | Expected | Agent | Expected defects | Flags | ₹ |", "|---|---|---|---|---|---|---|"]
    for row in rep["haiku"]["per_file"]:
        mark = "✓" if row["correct"] else "✗"
        defects = ", ".join(row["expected_defects"]) + (" (D2v trap)" if row["d2v_trap"] else "")
        out.append(f"| {row['file_id']}{' †' if row['dev'] else ''} | {row['language']} / {row['difficulty']} | "
                   f"{row['expected']} | {row['agent']} {mark} | {defects or 'none'} | "
                   f"{', '.join(row['flags']) or 'none'} | {row['cost_inr']:.3f} |")
    return "\n".join(out) + "\n"


def render_v2_head(rep: dict) -> list[str]:
    c, head = rep["v2_vs_head"], rep["version"]
    v2, hd = rep["runs"]["v2_haiku_batch"], rep["runs"]["haiku_batch"]
    rr = rep["offline"].get("reread_regressions") or {}
    out = ["", f"## v2 → {head}: deskew the passbook only", "",
           f"v2: `{v2['dir']}` (preprocess {', '.join(v2['preprocess'])}). {head}: `{hd['dir']}` (preprocess "
           f"{', '.join(hd['preprocess'])}). This choice is informed by eval results.", ""]
    if rr:
        n = rr["reads_per_arm"]
        same = rr.get("v2_1_same_request_as_scanned", {})
        out += [f"- **Deskew softened handwriting on some forms.** On the {len(rr['pages'])} pages where a field "
                f"went right → wrong in v2, re-reads were right {rr['right']['as scanned (v1)']}/{n} times as "
                f"scanned and {rr['right']['deskewed (v2)']}/{n} deskewed. Those pages were selected because v2 got "
                "them wrong, so this overstates the general effect (see the v1 → v2 field table).",
                f"- **{head} limits deskew to the passbook**, where row drift occurs; every other page is sent as "
                "scanned.",
                f"- **No re-read was needed for {head}:** its request for each of those pages is byte-identical to "
                f"the as-scanned request ({sum(same.values())}/{len(same)} pages, checked offline), so a re-read "
                "would only resample the as-scanned arm."]
    fl = c["route_flips"]
    v1v2 = rep.get("v1_vs_v2", {}).get("route_flips", {})
    fixed_by_deskew = {x["file_id"] for x in v1v2.get("wrong_to_right", [])}

    def files(xs):
        return ", ".join(f"{x['file_id']} ({x['language']}/{x['difficulty']}, expected {x['expected']})" for x in xs)
    if fl["wrong_to_right"] or fl["right_to_wrong"]:
        lost = [x for x in fl["right_to_wrong"] if x["file_id"] in fixed_by_deskew]
        out += ["", f"**Routes that changed, v2 → {head}.** Fixed: {files(fl['wrong_to_right']) or 'none'}. "
                    f"Broken: {files(fl['right_to_wrong']) or 'none'}."
                + (f" {len(lost)} of the broken files were wrong in v1 too and right in v2: deskewing their forms "
                   f"had fixed them, and {head} sends those forms as scanned again. So deskewing the forms helps some "
                   "pages and hurts others; the re-read (v1 → v2 section, below) tested only pages it hurt."
                   if lost else "")]
    out += ["", compare.render(c, "v2", head)]
    return out


def render_v1_v2(rep: dict) -> list[str]:
    c = rep["v1_vs_v2"]
    v1, v2 = rep["runs"]["v1_haiku_batch"], rep["runs"].get("v2_haiku_batch", rep["runs"]["haiku_batch"])
    out = ["", f"## v1 → v2: Haiku, {c['files']} files", "",
           f"v1: `{v1['dir']}` (preprocess {', '.join(v1['preprocess'])}). "
           f"v2: `{v2['dir']}` (preprocess {', '.join(v2['preprocess'])}). Same prompt, model, effort and rules; "
           "the only change is that every page is deskewed before extraction.", "",
           compare.render(c), "",
           "### Passbook monthly inflows, v1 vs v2", "",
           metrics.render_passbooks({"v1": c["all"]["passbook_reading"]["v1"],
                                     "v2": c["all"]["passbook_reading"]["v2"]})]
    if dc := rep["offline"].get("deskew_check"):
        out += ["", "### Deskew applied (all pages, offline check)", "",
                "| Difficulty | Pages | Deskewed | Angle applied, median / max (°) | Skew left after, median / max (°) |",
                "|---|---|---|---|---|"]
        for diff in ("easy", "medium", "hard"):
            d = dc[diff]
            out.append(f"| {diff} | {d['pages']} | {d['deskewed']} | {d['applied_deg_median']} / "
                       f"{d['applied_deg_max']} | {d['residual_deg_median']} / {d['residual_deg_max']} |")
        out += ["", "The skew left after deskewing is measured with the same estimator, so this shows it "
                    "converges, not that it is right; the passbook ablation below is the test that it is."]
    if rr := rep["offline"].get("reread_regressions"):
        arms = list(rr["right"])
        out += ["", "### Regressed fields: deskew effect or run-to-run variation?", "",
                f"Each page with a field that went right → wrong is re-read {rr['pages'][0]['reads_per_arm']} times "
                "as scanned and as deskewed (live, same prompt, model and effort), each read scored against the "
                "label (`eval/whatif/reread.py`).", "",
                "| File | Field | " + " | ".join(f"{a}: right" for a in arms) + " |",
                "|---|---|" + "---|" * len(arms)]
        for p in rr["pages"]:
            out.append(f"| {p['file_id']} | {p['field']} | "
                       + " | ".join(f"{p[a]}/{p['reads_per_arm']}" for a in arms) + " |")
        out.append("| **total** | | " + " | ".join(f"**{rr['right'][a]}/{rr['reads_per_arm']}**" for a in arms) + " |")
        if verdict := rr.get("verdict"):
            out += ["", verdict]
    if pn := rep["offline"].get("pin_normalisation"):
        b, a = pn["before"], pn["after"]
        out += ["", "### PIN look-alike normalisation (a separate change from deskew)", "",
                "Found on this eval's data: in v2, SYN-F033's application form PIN was read as \"S91035\". "
                "`agent.crosscheck.pin_code` now reads look-alike letters inside a PIN-shaped token as digits "
                "(S→5, O→0, I/l→1, B→8; at least 4 real digits; nothing else in the address is touched). "
                "The headline above is v2 as run; this is v2's extractions re-decided offline with the change.", "",
                f"- Route accuracy {b['route_correct']}/{b['files']} → {a['route_correct']}/{a['files']}, escalation "
                f"{b['escalated']}/{b['files']} → {a['escalated']}/{a['files']}.",
                f"- Addresses whose PIN is read only after normalisation: {len(pn['addresses_normalised'])} ("
                + ", ".join(f"{x['file_id']} {x['doc']}" for x in pn["addresses_normalised"]) + ").",
                f"- Routes changed: {len(pn['routes_changed'])}"
                + (" (" + ", ".join(f"{c['file_id']} {c['v2']} → {c['v2_pin']}, expected {c['expected']}"
                                    for c in pn["routes_changed"]) + ")." if pn["routes_changed"] else
                   ". Without a PIN the check fell back to comparing place names, which matched anyway; the "
                   "change keeps a misread PIN from dropping to that weaker check.")]
    return out


def render_options(o: dict) -> list[str]:
    out: list[str] = []
    if ts := o.get("passbook_token_split"):
        m = ts["means"]
        out += ["", "## Why deskewed passbook requests cost less", "",
                "Same 79 medium and hard passbooks, mean tokens per request. Haiku 5.5 thinks adaptively; the "
                "thinking text is not returned but its tokens are billed as output. " + ts["method"] + ".", "",
                "| Difficulty | Run | Input | Output | of which JSON | of which thinking |", "|---|---|---|---|---|---|"]
        for diff, runs in m.items():
            for name, r in runs.items():
                out.append(f"| {diff} | {name} | {r['input']:,} | {r['output']:,} | {r['json']:,} | {r['thinking']:,} |")
        a = m["all"]
        out += ["", f"Input is unchanged (the levelled page has the same size). The visible JSON is about the same "
                    f"({a['v1']['json']:,} → {a['deskew']['json']:,}); the saving is thinking "
                    f"({a['v1']['thinking']:,} → {a['deskew']['thinking']:,} tokens): the model reasons less "
                    "over a page whose rows line up."]
    if pa := o.get("passbook_arms"):
        r, s, t = pa["passbook_reading"], pa["spliced_routes"], pa["tokens_per_passbook_request"]
        out += ["", f"## Passbook ablation: {len(pa['files'])} medium and hard files", "",
                "Passbook-only reruns (Haiku, batch). High-res renders the same pages at 2,576 px (Haiku 5.5's "
                "high-resolution tier) with the same random degradation. Noise sigma and JPEG quality are per "
                "pixel, so the high-res pages are also effectively less degraded, as a better phone photo would "
                "be: the high-res arms are not a pure resolution effect.", "",
                metrics.render_passbooks(r), "",
                "| Arm | Route accuracy (spliced estimate) | Escalation | Input / output tokens per passbook | "
                "₹ per passbook (batch) |", "|---|---|---|---|---|"]
        for name in r:
            out.append(f"| {name} | {s[name]['route_correct']}/{s[name]['files']} | "
                       f"{s[name]['escalated']}/{s[name]['files']} | {t[name]['input']:,} / {t[name]['output']:,} | "
                       f"{pa['inr_per_passbook_request'][name]:.3f} |")
        hard = {n: x["by_difficulty"]["hard"] for n, x in r.items()}
        out += ["", "Spliced estimate: v1's other documents with each arm's passbook, re-decided offline.", "",
                f"**Deskew fixes the drift; high resolution alone does not.** Hard passbooks read right: "
                + ", ".join(f"{n} {h['right']}/{h['passbooks']}" for n, h in hard.items())
                + ". Rows that drift are not fixed by more pixels, which confirms skew as the root cause. "
                "v2 ships deskew only."]
    out += ["", "## Options evaluated, not shipped", ""]
    rr = o.get("reread_regressions") or {}
    if (g := rr.get("right", {}).get("gentle deskew (option ii)")) is not None:
        n = rr["reads_per_arm"]
        out.append(f"- **Gentler re-sampling for deskew (option ii: rotate at 2×, scale back with LANCZOS).** On the "
                   f"{len(rr['pages'])} regressed pages: right {g}/{n} against {rr['right']['deskewed (v2)']}/{n} "
                   f"with plain deskew and {rr['right']['as scanned (v1)']}/{n} as scanned. Softer, but the harm to "
                   "handwriting remains, so deskew is scoped to the passbook instead.")
    if pa := o.get("passbook_arms"):
        tot, t = pa["passbook_reading"], pa["tokens_per_passbook_request"]
        hr, dk = tot["high-res + deskew"]["total"], tot["deskew only"]["total"]
        out.append(f"- **High-res + deskew.** {hr['right']}/{hr['passbooks']} passbooks read right vs "
                   f"{dk['right']}/{dk['passbooks']} for deskew only, a one-passbook difference, for "
                   f"{t['high-res + deskew']['input']:,} vs {t['deskew only']['input']:,} input tokens per passbook "
                   "request, and it assumes lenders capture pages at 2,576 px or more.")
    if a := o.get("a_balance_derived"):
        out.append(f"- **(a) Deposits from balance changes.** Route accuracy {a['before']['route_correct']}/"
                   f"{a['before']['files']} → {a['after']['route_correct']}/{a['after']['files']} on v1: in "
                   f"{a['arithmetic_adds_up']} of {a['wrong_series']} wrong passbook series the amounts and balances "
                   "already add up wherever readable, so there is nothing to repair; the rows are misaligned.")
    if d := o.get("d_realign"):
        h = d.get("claude-haiku-5-5_batch_all")
        if h:
            out.append(f"- **(d) Realign rows from the particulars.** Route accuracy {h['before']['route_correct']}/"
                       f"{h['before']['files']} → {h['after']['route_correct']}/{h['after']['files']} on v1, wrong "
                       f"and passing {h['wrong_and_passing']['before']} → {h['wrong_and_passing']['after']}. Not "
                       "shipped: it was designed on the same eval data it is scored on, so the gain is optimistic, "
                       "and it depends on the generator's small fixed set of particulars.")
    if c := o.get("c_hybrid"):
        cs, cd, sa = c["c_sonnet_passbook"], c["c_plus_d"], c["sonnet_all_documents"]
        out.append(f"- **(c) Sonnet for the passbook only (reserve).** {cs['route_correct']}/{cs['files']} at "
                   f"₹{cs['inr_per_file']} per file (batch); with (d) {cd['route_correct']}/{cd['files']}; Sonnet "
                   f"on every document {sa['route_correct']}/{sa['files']} at ₹{sa['inr_per_file']}. Kept in reserve "
                   "in case real scans defeat deskew.")
    return out


def render_limitations(rep: dict) -> list[str]:
    rr = rep["offline"].get("reread_regressions")
    resample = ([f"- **Deskew re-samples the page, and that costs some handwriting-style fields.** On the "
                 f"{len(rr['pages'])} pages that regressed in v2, re-reads were right "
                 f"{rr['right']['as scanned (v1)']}/{rr['reads_per_arm']} times as scanned and "
                 f"{rr['right']['deskewed (v2)']}/{rr['reads_per_arm']} deskewed (selected pages, so an "
                 "overstatement of the general effect)."] if rr else [])
    return ["", "## Limitations", "",
            "- **Synthetic skew is pure in-plane rotation of a flat page.** Real phone photos add perspective, "
            "curled pages and uneven focus, which deskew does not correct, so these deskew results are likely "
            "better than they would be on real photos.",
            *resample,
            "- **The high-res arms assume 2,576 px capture**, and their pages were also effectively less degraded "
            "(noise and JPEG are per pixel).",
            "- **All documents are synthetic**, from one generator with a fixed vocabulary and layouts; "
            "Hindi is the only non-English language. Real portfolios need Tamil, Bengali and Odia.",
            "- **Development files** (marked †) were used to tune the Stage 3 agent; headline metrics are "
            "shown with and without them."]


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
    parser.add_argument("--v1-batch", type=Path, help="the v1 Haiku batch run, for v1 vs v2")
    parser.add_argument("--v2-batch", type=Path,
                        help="the v2 Haiku batch run, when the headline is a later version (adds v2 → headline)")
    parser.add_argument("--snapshot", metavar="VERSION", help="copy report.* to report_<VERSION>.* and exit")
    args = parser.parse_args(argv)
    if args.snapshot:
        snapshot(args.snapshot)
        return 0
    if not args.haiku_batch:
        parser.error("--haiku-batch is required")
    rep = build(args.haiku_batch, args.haiku_live, args.sonnet_batch, args.sonnet_live, args.version,
                v1_batch=args.v1_batch, v2_batch=args.v2_batch)
    REPORT_JSON.write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_md(rep), encoding="utf-8")
    print(f"wrote {REPORT_JSON} and {REPORT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
