"""Named file sets for eval runs, chosen with a fixed seed and saved to
eval/subsets.json so every run and report uses the same files.

- all:             all 120 files
- latency12:       live latency run; 4 easy, 4 medium, 4 hard; English and Hindi,
                   clean and defective; no dev files
- sonnet_latency4: from latency12: one English file per difficulty plus one Hindi file
- subset40:        Sonnet comparison set; every defect D1-D11 at least 3 times,
                   at least 4 D2v traps, difficulty and language spread; no dev files
- medium_hard:     every medium and hard file: the v2 passbook preprocessing arms

python -m eval.subsets   (re)writes eval/subsets.json and prints the composition.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter

from eval import DEV_FILES, EVAL_DIR, all_file_ids, label

SUBSETS_PATH = EVAL_DIR / "subsets.json"
SEED = 4
DIFFICULTIES = ("easy", "medium", "hard")
DEFECT_CODES = tuple(f"D{i}" for i in range(1, 12))
SUBSET40_SIZE = 40
SUBSET40_PER_DEFECT = 3
SUBSET40_TRAPS = 4


def _codes(file_id: str) -> set[str]:
    return {d["code"] for d in label(file_id)["defects"]}


def latency12(rng: random.Random) -> list[str]:
    """Per difficulty: one each of English clean, English defective, Hindi clean, Hindi defective."""
    pool = [f for f in all_file_ids() if f not in DEV_FILES]
    chosen = []
    for difficulty in DIFFICULTIES:
        for lang in ("en", "hi"):
            for clean in (True, False):
                group = [f for f in pool if label(f)["difficulty"] == difficulty
                         and label(f)["language"] == lang and (not _codes(f)) == clean]
                chosen.append(rng.choice(group))
    return sorted(chosen)


def sonnet_latency4(latency: list[str], rng: random.Random) -> list[str]:
    """One English file per difficulty, plus one Hindi file."""
    english = [rng.choice([f for f in latency if label(f)["language"] == "en" and label(f)["difficulty"] == d])
               for d in DIFFICULTIES]
    hindi = rng.choice([f for f in latency if label(f)["language"] == "hi"])
    return sorted([*english, hindi])


def subset40(rng: random.Random) -> list[str]:
    """Defective vs clean, and language, in the full set's proportions; difficulty in thirds."""
    everyone = all_file_ids()
    pool = [f for f in everyone if f not in DEV_FILES]
    rng.shuffle(pool)
    lang_share = Counter(label(f)["language"] for f in everyone)
    n_defective = round(SUBSET40_SIZE * sum(bool(_codes(f)) for f in everyone) / len(everyone))
    chosen: list[str] = []

    def balance(f: str) -> tuple[float, float]:
        # how far the file's difficulty, then language, is already over its target share
        diff = sum(label(c)["difficulty"] == label(f)["difficulty"] for c in chosen) - len(chosen) / 3
        lang = label(f)["language"]
        over = sum(label(c)["language"] == lang for c in chosen) - len(chosen) * lang_share[lang] / len(everyone)
        return diff, over

    # defective files: greedily cover every code SUBSET40_PER_DEFECT times, then fill
    need = Counter({c: SUBSET40_PER_DEFECT for c in DEFECT_CODES})
    while +need:
        candidates = [f for f in pool if f not in chosen and _codes(f) & set(+need)]
        best = min(candidates, key=lambda f: (-len(_codes(f) & set(+need)), balance(f)))
        chosen.append(best)
        need.subtract(_codes(best) & set(need))
    defective = [f for f in pool if _codes(f)]
    while len(chosen) < n_defective:
        chosen.append(min((f for f in defective if f not in chosen), key=balance))
    # clean files: D2v traps first, then plain clean files, to SUBSET40_SIZE
    traps = [f for f in pool if not _codes(f) and label(f)["d2v_trap"]]
    for _ in range(SUBSET40_TRAPS):
        chosen.append(min((f for f in traps if f not in chosen), key=balance))
    clean = [f for f in pool if not _codes(f) and f not in chosen]
    while len(chosen) < SUBSET40_SIZE:
        chosen.append(min((f for f in clean if f not in chosen), key=balance))
    return sorted(chosen)


def build() -> dict[str, list[str]]:
    rng = random.Random(SEED)
    latency = latency12(rng)
    return {
        "all": all_file_ids(),
        "latency12": latency,
        "sonnet_latency4": sonnet_latency4(latency, rng),
        "subset40": subset40(rng),
        "medium_hard": medium_hard(),
    }


def medium_hard() -> list[str]:
    """Every medium and hard file (dev files included, as in the v1 passbook table). No RNG."""
    return [f for f in all_file_ids() if label(f)["difficulty"] in ("medium", "hard")]


def load() -> dict[str, list[str]]:
    if not SUBSETS_PATH.exists():
        write(build())
    return json.loads(SUBSETS_PATH.read_text(encoding="utf-8"))


def write(subsets: dict[str, list[str]]) -> None:
    SUBSETS_PATH.write_text(json.dumps({"seed": SEED, **subsets}, indent=2) + "\n", encoding="utf-8")


def get(name: str) -> list[str]:
    subsets = load()
    if name not in subsets or name == "seed":
        raise KeyError(f"unknown file set {name!r}; available: {[k for k in subsets if k != 'seed']}")
    return subsets[name]


def describe(file_ids: list[str]) -> str:
    labels = [label(f) for f in file_ids]
    codes = Counter(c for f in file_ids for c in _codes(f))
    return (
        f"{len(file_ids)} files; "
        f"difficulty {dict(Counter(lb['difficulty'] for lb in labels))}; "
        f"language {dict(Counter(lb['language'] for lb in labels))}; "
        f"clean {sum(not lb['defects'] for lb in labels)} (D2v traps {sum(lb['d2v_trap'] for lb in labels)}); "
        f"defects {dict(sorted(codes.items(), key=lambda kv: int(kv[0][1:])))}; "
        f"dev files {sorted(set(file_ids) & DEV_FILES) or 'none'}"
    )


def main() -> int:
    subsets = build()
    write(subsets)
    for name, ids in subsets.items():
        print(f"{name}: {describe(ids)}")
        if len(ids) <= 12:
            print("   ", ", ".join(ids))
    print(f"wrote {SUBSETS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
