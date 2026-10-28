"""The generator's labels must agree with rules/ by construction, and its
outputs must stay synthetic. These tests plan and label all 120 files (fast, no
rendering) plus render HTML for a few, but never launch a browser."""

import re
from collections import Counter
from datetime import timedelta
from fractions import Fraction

import numpy as np
import pytest
from PIL import Image

from agent.schemas import DocType, Route
from generator.build import build_dataset, pick_preview
from generator.degrade import degrade, skew_angle
from generator.inject import (
    expected_route,
    make_file,
    monthly_obligations,
    rule_outcomes,
    target_rules,
)
from generator.names import (
    DEVA,
    GROUPS,
    PersonName,
    district_of,
    group_by_key,
    legit_variant,
    make_name,
    material_mismatch,
    variant_kinds,
    village_pin,
)
from generator.plan import CODES, INCOMPATIBLE, make_plan
from generator.render import render_html

SEED = 42
FORBIDDEN_KEYS = {"gender", "sex", "religion", "community", "caste", "pool", "group", "meta"}


@pytest.fixture(scope="module")
def files():
    return build_dataset(SEED)


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


# --- the plan -------------------------------------------------------------------

def test_plan_mix():
    plan = make_plan(SEED)
    assert len(plan) == 120
    clean = [p for p in plan if not p.defects]
    assert len(clean) == 48
    assert sum(p.d2v for p in clean) == 17
    assert not any(p.d2v for p in plan if p.defects)
    assert Counter(len(p.defects) for p in plan if p.defects) == {1: 45, 2: 27}
    per_code = Counter(c for p in plan for c, _ in p.defects)
    assert set(per_code) == set(CODES)
    assert min(per_code.values()) >= 9
    levels = Counter(p.difficulty for p in plan)
    assert all(39 <= levels[l] <= 41 for l in ("easy", "medium", "hard"))


def test_plan_pairs_are_compatible():
    for p in make_plan(SEED):
        codes = [c for c, _ in p.defects]
        assert len(codes) == len(set(codes))
        assert frozenset(codes) not in INCOMPATIBLE


def test_every_code_spans_all_difficulties():
    plan = make_plan(SEED)
    for code in CODES:
        assert {p.difficulty for p in plan if code in {c for c, _ in p.defects}} == {"easy", "medium", "hard"}


def test_plan_is_deterministic():
    assert make_plan(SEED) == make_plan(SEED)
    assert make_plan(SEED) != make_plan(SEED + 1)


# --- labels agree with rules/ -----------------------------------------------------

def test_rule_outcomes_match_defects(files):
    for f in files:
        planned = [(d["code"], d["variant"]) for d in f.label["defects"]]
        failed = {r for r, ok in rule_outcomes(f.spec).items() if not ok}
        assert failed == target_rules(planned), f.spec.file_id
        assert f.label["rule_outcomes"] == rule_outcomes(f.spec)


def test_clean_files_pass_every_rule(files):
    clean = [f for f in files if not f.label["defects"]]
    assert len(clean) == 48
    for f in clean:
        assert all(f.label["rule_outcomes"].values()), f.spec.file_id
        assert f.label["expected_route"] == Route.READY


def test_expected_route_precedence(files):
    for f in files:
        codes = {d["code"] for d in f.label["defects"]}
        variants = {(d["code"], d["variant"]) for d in f.label["defects"]}
        escalate = codes & {"D2", "D8", "D10", "D11"} or ("D3", "dob_mismatch") in variants
        if escalate:
            assert f.label["expected_route"] == Route.ESCALATE
        elif codes:
            assert f.label["expected_route"] == Route.RETURN
    assert expected_route([("D9", None), ("D11", None)]) is Route.ESCALATE
    assert expected_route([("D3", "age_out_of_policy")]) is Route.RETURN
    assert expected_route([("D3", "dob_mismatch")]) is Route.ESCALATE
    assert expected_route([]) is Route.READY


def test_d5_normalisation_only_passes_the_shortcut(files):
    cases = [f for f in files if ("D5", "normalisation_only") in {(d["code"], d["variant"]) for d in f.label["defects"]}]
    assert cases
    for f in cases:
        income = Fraction(f.spec.shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"])
        assert monthly_obligations(f.spec, shortcut=True) <= income / 2 < monthly_obligations(f.spec)


def test_d10_tamper_is_recorded_and_shown(files):
    for f in files:
        if "D10" not in {d["code"] for d in f.label["defects"]}:
            continue
        t = f.spec.tamper
        assert t is not None and t.original_value != t.shown_value
        assert f.label["true_fields"][t.doc.value][t.field] == t.shown_value


def test_d1_drops_exactly_one_document(files):
    for f in files:
        dropped = [d for d in DocType if d.value not in f.label["documents_present"]]
        has_d1 = "D1" in {d["code"] for d in f.label["defects"]}
        assert len(dropped) == (1 if has_d1 else 0), f.spec.file_id


def test_d2v_traps_only_on_clean_files_and_differ(files):
    for f in files:
        for trap in f.label["traps"]:
            assert not f.label["defects"]
            assert trap["shown_value"] != trap["true_value"]


def test_true_fields_use_config_required_fields(files, cfg):
    for f in files:
        for doc, fields in f.label["true_fields"].items():
            assert set(fields) == set(cfg.required_fields[DocType(doc)]), (f.spec.file_id, doc)


def test_files_are_deterministic():
    a = make_file(5, "hard", [("D5", "normalisation_only")], False, SEED)
    b = make_file(5, "hard", [("D5", "normalisation_only")], False, SEED)
    assert a.label == b.label
    assert a.spec.model_dump() == b.spec.model_dump()


def test_preview_picks_the_three_showcase_files(files):
    a, b, c = pick_preview(files)
    assert a.label["d2v_trap"] and not a.label["defects"]
    assert ("D5", "normalisation_only") in {(d["code"], d["variant"]) for d in b.label["defects"]}
    assert {d["code"] for d in c.label["defects"]} == {"D10", "D11"} and c.label["difficulty"] == "hard"


# --- synthetic-only guarantees ------------------------------------------------

def test_id_numbers_are_synthetic(files):
    for f in files:
        assert re.fullmatch(r"SYN-\d{8}", f.spec.id_number)


def test_labels_carry_no_protected_attributes(files):
    for f in files:
        assert not FORBIDDEN_KEYS & set(_keys(f.label)), f.spec.file_id


def test_every_page_is_watermarked(files):
    """Footer line plus one or two faint diagonals: present, but off most of the data."""
    for f in files[:6]:
        for doc in f.spec.included:
            html = render_html(f.spec, doc, np.random.default_rng(0))
            assert "SYNTHETIC SPECIMEN · NOT A REAL DOCUMENT" in html, (f.spec.file_id, doc)
            assert 2 <= html.count("SYNTHETIC SPECIMEN") <= 3, (f.spec.file_id, doc)


def test_application_form_always_has_a_photo(files):
    for f in files[:6]:
        if DocType.APPLICATION_FORM in f.spec.included:
            html = render_html(f.spec, DocType.APPLICATION_FORM, np.random.default_rng(0))
            assert '<div class="photo">' in html and "<svg" in html.split('<div class="photo">')[1][:60]


# --- realism fixes ----------------------------------------------------------------

def test_household_names_are_unique(files):
    for f in files:
        names = [m.name for m in f.spec.members]
        assert len(names) == len(set(names)), (f.spec.file_id, names)
        assert f.spec.name not in names[1:]


def _given_pools(group, name: str) -> set[str]:
    """Which name pools the given name in `name` could come from."""
    pools = set()
    for tok in name.split():
        stem = tok.removesuffix("ben").removesuffix("bhai")
        if stem in group.given_a:
            pools.add("a")
        if stem in group.given_b:
            pools.add("b")
    return pools


def test_elder_pairs_are_one_from_each_pool(files):
    pairs = 0
    for f in files:
        group = group_by_key(f.spec.meta["group"])
        for rel in ("Parent", "Parent-in-law"):
            elders = [m for m in f.spec.members if m.relation == rel]
            assert len(elders) <= 2, f.spec.file_id
            if len(elders) == 2:
                pairs += 1
                a, b = (_given_pools(group, m.name) for m in elders)
                # Never both from the same exclusive pool (one mother, one father).
                assert not (a == b and len(a) == 1), (f.spec.file_id, [m.name for m in elders])
    assert pairs > 0


def test_in_laws_need_a_spouse_and_carry_their_surname(files):
    seen = 0
    for f in files:
        spouse = next((m for m in f.spec.members if m.relation == "Spouse"), None)
        in_laws = [m for m in f.spec.members if m.relation == "Parent-in-law"]
        if not in_laws:
            continue
        assert spouse is not None, f.spec.file_id
        group = group_by_key(f.spec.meta["group"])
        tokens = spouse.name.split()
        surname = next((t.rstrip(".") for t in tokens if t.rstrip(".") in group.surnames), None)
        if surname is None or surname in ("Kaur", "Singh"):  # pattern-word surnames
            continue
        seen += 1
        for m in in_laws:
            assert surname in [t.rstrip(".") for t in m.name.split()], (f.spec.file_id, spouse.name, m.name)
    assert seen > 0


def test_household_ages_are_coherent(files):
    for f in files:
        me = f.spec.members[0]
        for m in f.spec.members[1:]:
            if m.relation == "Parent":
                assert m.age >= me.age + 18, (f.spec.file_id, me.age, m.age)
            if m.relation == "Child":
                assert m.age <= me.age - 18, (f.spec.file_id, me.age, m.age)


def _pin_ok(addr: dict) -> bool:
    return (re.fullmatch(r"\d{6}", addr["pin"]) is not None
            and addr["pin"][:3] == district_of(addr["state"], addr["district"]).pin_prefix
            and addr["pin"] == village_pin(addr["state"], addr["district"], addr["village"]))


def test_pins_match_district_including_d11(files):
    d11 = 0
    for f in files:
        assert _pin_ok(f.spec.address), f.spec.address
        if "bill_address" in f.spec.meta:
            d11 += 1
            bill = f.spec.meta["bill_address"]
            assert _pin_ok(bill), bill
            assert bill["pin"] in f.label["true_fields"]["address_proof"]["address"]
    assert d11 == 9


def test_thumb_impressions_about_30_percent(files):
    modes = [f.spec.meta.get("signature_was", f.spec.signature) for f in files]
    assert 0.20 <= modes.count("thumb") / len(modes) <= 0.40


def test_bill_covers_a_full_previous_month(files):
    for f in files:
        b = f.spec.bill
        assert b["period_start"].day == 1
        assert (b["period_end"] + timedelta(days=1)).day == 1  # last day of its month
        assert b["period_end"] < b["bill_date"] < f.spec.application_date
        assert (b["period_end"] + timedelta(days=1)).month == b["bill_date"].month
        assert b["paid_on"] is None or b["paid_on"] < f.spec.application_date


def test_easy_scans_are_never_flat():
    rng = np.random.default_rng(4)
    angles = [skew_angle("easy", rng) for _ in range(200)]
    assert min(abs(a) for a in angles) >= 0.3 and max(abs(a) for a in angles) <= 0.8
    white = Image.new("RGB", (800, 1100), "white")
    out = np.asarray(degrade(white, "easy", np.random.default_rng(5)), dtype=float)
    assert out.std() > 2  # visible noise and lighting, not a clean page


# --- names --------------------------------------------------------------------

def _all_names():
    rng = np.random.default_rng(0)
    for g in GROUPS:
        for pool in ("a", "b"):
            for given in (g.given_a if pool == "a" else g.given_b):
                for _ in range(6):
                    yield g, make_name(g, pool, rng, given=given)


def test_hindi_belt_names_have_devanagari():
    for g, name in _all_names():
        if g.hindi_belt:
            assert all(t in DEVA for t in name.tokens), name.latin


def test_every_name_has_a_legitimate_variant():
    rng = np.random.default_rng(1)
    for _, name in _all_names():
        assert variant_kinds(name), name.latin
        kind, text = legit_variant(name, rng)
        assert text != name.latin


def test_material_mismatch_changes_the_given_name():
    rng = np.random.default_rng(2)
    for _, name in _all_names():
        other = material_mismatch(name, rng)
        assert other != name.latin
        assert PersonName(tuple(other.split()), name.given_index, name.group).given != name.given


# --- degradation ----------------------------------------------------------------

@pytest.mark.parametrize("level", ["easy", "medium", "hard"])
def test_degrade_is_deterministic_and_bounded(level):
    img = Image.new("RGB", (1100, 1560), "white")
    a = degrade(img, level, np.random.default_rng(3))
    b = degrade(img, level, np.random.default_rng(3))
    assert max(a.size) <= 1568
    assert np.array_equal(np.asarray(a), np.asarray(b))


def _lined_page(size):
    img = Image.new("RGB", size, "white")
    a = np.asarray(img).copy()
    for y in range(size[1] // 10, size[1] - size[1] // 10, max(size[1] // 40, 4)):
        a[y:y + max(size[1] // 400, 2), size[0] // 10: size[0] * 9 // 10] = 0
    return Image.fromarray(a)


def test_degrade_with_its_own_size_as_base_is_unchanged():
    img = _lined_page((760, 1080))
    a = degrade(img, "hard", np.random.default_rng(9))
    b = degrade(img, "hard", np.random.default_rng(9), base_size=img.size)
    assert np.array_equal(np.asarray(a), np.asarray(b))


def test_a_hires_render_gets_the_same_skew_as_its_base_render():
    from agent.preprocess import estimate_skew
    base, hires = _lined_page((1100, 1560)), _lined_page((1816, 2576))
    for seed in range(3):
        lo = degrade(base, "hard", np.random.default_rng(seed))
        hi = degrade(hires, "hard", np.random.default_rng(seed), max_long_edge=2576, base_size=base.size)
        assert max(hi.size) <= 2576 and max(hi.size) > 1568
        assert abs(estimate_skew(lo) - estimate_skew(hi)) <= 0.1
