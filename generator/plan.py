"""The deterministic 120-file plan: which defects each file carries, its
difficulty, and whether it is a D2v trap. Built once from the seed, so a preview
of 3 files renders exactly what the full run renders for those files."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

from generator.inject import Defect
from generator.profiles import calibration
from generator.spec import Difficulty

CODES = ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11")
INCOMPATIBLE = {frozenset({"D4", "D5"})}
# Forced into the plan so the preview always has this combination.
FORCED_PAIR = ("D10", "D11")


@dataclass(frozen=True)
class PlannedFile:
    index: int
    difficulty: Difficulty
    defects: tuple[Defect, ...]
    d2v: bool

    @property
    def file_id(self) -> str:
        return f"SYN-F{self.index + 1:03d}"


def _compatible(a: str, b: str) -> bool:
    return a != b and frozenset({a, b}) not in INCOMPATIBLE


def _pairs(codes: list[str], rng: np.random.Generator) -> list[tuple[str, str]]:
    for _ in range(1000):
        order = list(rng.permutation(codes))
        pairs = [(str(order[i]), str(order[i + 1])) for i in range(0, len(order), 2)]
        if all(_compatible(a, b) for a, b in pairs):
            return pairs
    raise RuntimeError("could not pair defects compatibly")


def make_plan(seed: int) -> list[PlannedFile]:
    ds = calibration()["dataset"]
    rng = np.random.default_rng([seed, 999_999])
    n = ds["n_files"]
    n_clean = round(n * ds["clean_share"])
    n_d2v = round(n_clean * ds["d2v_share_of_clean"])
    n_bad = n - n_clean
    n_two = round(n_bad * ds["two_defect_share_of_defective"])
    n_one = n_bad - n_two
    slots = n_one + 2 * n_two
    per_code, extra = divmod(slots, len(CODES))

    pool = [c for c in CODES for _ in range(per_code)] + list(rng.choice(CODES, size=extra, replace=False))
    pool = [str(c) for c in rng.permutation(pool)]
    for c in FORCED_PAIR:
        pool.remove(c)
    singles, rest = pool[:n_one], pool[n_one:]
    pairs = [FORCED_PAIR, *_pairs(rest, rng)]
    defect_sets: list[list[str]] = [[c] for c in singles] + [list(p) for p in pairs]

    # Variants alternate so each is about half of its code.
    variant_cycle = {"D3": ["dob_mismatch", "age_out_of_policy"], "D5": ["normalisation_only", "clear"]}
    seen = {k: 0 for k in variant_cycle}
    defects: list[tuple[Defect, ...]] = []
    for codes in defect_sets:
        out = []
        for c in codes:
            v = None
            if c in variant_cycle:
                v = variant_cycle[c][seen[c] % 2]
                seen[c] += 1
            out.append((c, v))
        defects.append(tuple(out))

    entries: list[tuple[tuple[Defect, ...], bool]] = (
        [((), i < n_d2v) for i in range(n_clean)] + [(d, False) for d in defects]
    )

    # Difficulty: clean and D2v files cycle through the levels; defective files
    # are assigned greedily so every defect code (and variant) is spread evenly.
    levels: list[Difficulty] = ["easy", "medium", "hard"]
    difficulty: dict[int, Difficulty] = {}
    for trap in (False, True):
        idxs = [i for i, (d, t) in enumerate(entries) if not d and t is trap]
        offset = int(rng.integers(3))
        for j, i in enumerate(rng.permutation(idxs)):
            difficulty[int(i)] = levels[(j + offset) % 3]

    per_key: dict[str, Counter[str]] = {}
    total: Counter[str] = Counter()

    def assign(i: int, level: Difficulty) -> None:
        difficulty[i] = level
        total[level] += 1
        for c, v in entries[i][0]:
            per_key.setdefault(f"{c}:{v}", Counter())[level] += 1

    forced = n_clean + n_one  # the preview's D10 + D11 file is hard
    assign(forced, "hard")
    for i in rng.permutation([i for i, (d, _) in enumerate(entries) if d and i != forced]):
        keys = [f"{c}:{v}" for c, v in entries[int(i)][0]]
        tiebreak = {level: rng.random() for level in levels}
        best = min(levels, key=lambda L: (sum(per_key.get(k, Counter())[L] for k in keys), total[L], tiebreak[L]))
        assign(int(i), best)

    order = rng.permutation(len(entries))
    return [
        PlannedFile(index=new_index, difficulty=difficulty[int(old)],
                    defects=entries[int(old)][0], d2v=entries[int(old)][1])
        for new_index, old in enumerate(order)
    ]
