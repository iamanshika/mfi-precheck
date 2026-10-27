"""eval.subsets: the file sets are fixed by seed and meet their stated composition."""

import json
from collections import Counter

import pytest

from eval import DEV_FILES, label, subsets


@pytest.fixture(scope="module")
def built():
    return subsets.build()


def codes(f):
    return {d["code"] for d in label(f)["defects"]}


def test_committed_subsets_regenerate_exactly_from_the_seed(built):
    committed = json.loads(subsets.SUBSETS_PATH.read_text(encoding="utf-8"))
    assert committed == {"seed": subsets.SEED, **built}
    assert subsets.build() == built  # deterministic


def test_subset40_covers_every_defect_in_the_full_sets_proportions(built):
    s40 = built["subset40"]
    assert len(s40) == len(set(s40)) == 40 and not set(s40) & DEV_FILES
    per_code = Counter(c for f in s40 for c in codes(f))
    assert all(per_code[c] >= subsets.SUBSET40_PER_DEFECT for c in subsets.DEFECT_CODES)
    assert sum(bool(codes(f)) for f in s40) == 24  # 72/120 of the full set are defective
    assert sum(label(f)["d2v_trap"] for f in s40 if not codes(f)) >= subsets.SUBSET40_TRAPS
    diff = Counter(label(f)["difficulty"] for f in s40)
    assert max(diff.values()) - min(diff.values()) <= 1
    hindi = sum(label(f)["language"] == "hi" for f in s40)
    assert abs(hindi - round(40 * 43 / 120)) <= 1  # 43 of 120 files are Hindi


def test_latency_sets(built):
    l12, s4 = built["latency12"], built["sonnet_latency4"]
    assert len(l12) == 12 and not set(l12) & DEV_FILES
    for d in subsets.DIFFICULTIES:
        group = [f for f in l12 if label(f)["difficulty"] == d]
        assert {(label(f)["language"], not codes(f)) for f in group} == {
            ("en", True), ("en", False), ("hi", True), ("hi", False)}
    assert len(s4) == 4 and set(s4) <= set(l12)
    english = [f for f in s4 if label(f)["language"] == "en"]
    assert sorted(label(f)["difficulty"] for f in english) == ["easy", "hard", "medium"]
    assert sum(label(f)["language"] == "hi" for f in s4) == 1


def test_get_and_describe():
    assert subsets.get("all") == sorted(subsets.get("all")) and len(subsets.get("all")) == 120
    with pytest.raises(KeyError, match="unknown file set"):
        subsets.get("seed")
    text = subsets.describe(subsets.get("sonnet_latency4"))
    assert text.startswith("4 files;") and "dev files none" in text
