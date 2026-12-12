"""Reference optimizer for the pinned 98-variable rule file. No solver required.

Numbering inside this module follows the one-based rule file. The numeric
projection contains no original dialogue or generated argument text.
"""

from hashlib import sha256
from itertools import combinations, product
from math import exp, isclose
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE_SHA = "5a88f4a5298fcd1fc8d30736bdcb2fba30cb47cc0bafcb7f68c9d12aea3addde"
SUBSETS = [tuple(j for j in range(3) if bit[j]) for bit in product((0, 1), repeat=3) if any(bit)]


def pairing(variant=False):
    """Local (zero-based) indices for the three contradiction scores per side."""
    return {
        start: [(0, 1), (1, 2) if start == 3 and not variant else (0, 2), (1, 2)]
        for base in (3, 27, 51, 75)
        for start in (base, base + 3)
    }


def project(arguments, relations):
    """8 groups in aspect then A/B order. Each has 3 margins and 3 penalties."""
    weights = {
        a["variable"]
        + 1: (20 if a["kind"] == "reason" else 18) * round(exp(a["validity"] + a["grounding"]), 2)
        for a in arguments
    }
    scores = {r["variable"] + 1: r["score"] for r in relations}
    if len(weights) not in (24, 48) or len(scores) not in (0, 48):
        raise ValueError("Incomplete weighted graph")
    if any(not 0 <= v <= 1 for v in scores.values()):
        raise ValueError("Bad relation score")
    return [
        [round(weights[s + j] - weights.get(s + j + 6, 0), 8) for j in range(3)]
        + [scores.get(s + j + 18, 0) for j in range(3)]
        for s in pairing()
    ]


def margins(groups, variant=False):
    # Subtract the sum of all rebuttal and relation weights, a constant.
    # For a fixed winning speaker, a cross-speaker penalty cannot fire.
    # The four aspects separate, subject only to selecting at least one reason.
    if len(groups) != 8 or any(len(g) != 6 for g in groups):
        raise ValueError("Expected eight six-number groups")
    best = []
    for g, pairs in zip(groups, pairing(variant).values()):
        best.append(
            max(
                sum(g[j] for j in chosen)
                - sum(w for (j, k), w in zip(pairs, g[3:]) if j in chosen and k in chosen)
                for chosen in SUBSETS
            )
        )

    def constrained(x):
        return sum(max(0, v) for v in x) if max(x) > 0 else max(x)

    return constrained(best[::2]), constrained(best[1::2])


def choice(groups, variant=False):
    a, b = margins(groups, variant)
    if isclose(a, b, rel_tol=0, abs_tol=1e-9):
        raise ValueError("Exact tie. Record the tie convention before proceeding.")
    return "A" if a > b else "B"


def projection():
    """Rebuild an auditable numeric projection from the pinned external files."""
    from build_dataset import released_turns, load_corpus, load_education
    from get_sources import SOURCES, sha256 as digest

    src = ROOT / "sources"
    for name, (_, expected) in SOURCES.items():
        if digest(src / name) != expected:
            raise ValueError("Mismatch for " + name)
    rules = (src / "rules.txt").read_bytes()
    if sha256(rules).hexdigest() != RULE_SHA:
        raise ValueError("Unrecognized topology")
    for start, pairs in pairing().items():
        for j, (a, b) in enumerate(pairs):
            line = f"OR 3 -{start+a} -{start+b} -{start+18+j}"
            if line not in rules.decode().splitlines():
                raise ValueError(line)
    corpus = load_corpus(src)
    edu = load_education(src)
    rows = json.loads((ROOT / "work/rows.json").read_text())
    snippets = [json.loads(l) for l in (ROOT / "work/snippets.jsonl").read_text().splitlines()]
    with (src / "meeting.csv").open(newline="", encoding="utf-8") as f:
        original = list(csv.DictReader(f))
    if len(snippets) != 151 or len(rows) != 151 or len(original) != 151:
        raise ValueError("Incomplete source records")
    result = []
    for x, r, csvrow in zip(rows, snippets, original):
        if (x["id"], csvrow["conversation"], csvrow["power"]) != (
            r["id"],
            r["transcript"],
            r["label"],
        ):
            raise ValueError("Cache mismatch at " + x["id"])
        turns, lines = released_turns(r["transcript"])
        block = corpus[x["meeting"]][x["start"] : x["start"] + x["n"]]
        if lines != [s[2] for s in block]:
            raise ValueError("Alignment error at " + x["id"])
        # Each row is displayed letter, corpus participant ID, whitespace word count.
        seg = [[c, block[i][1], len(lines[i].split())] for c, indices in turns for i in indices]
        ends = [[c, block[idx[-1]][1]] for c, idx in turns if idx]
        result.append(
            dict(
                id=x["id"],
                label=r["label"],
                segments=seg,
                ends=ends,
                education={s: edu.get(s) for _, s, _ in seg},
                graph=project(r["arguments"], r["relations"]),
            )
        )
    return "".join(json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n" for x in result)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="replace the numeric input file")
    args = ap.parse_args()
    target = ROOT / "data/icsi_audit_inputs.jsonl"
    text = projection()
    if args.write:
        target.write_text(text)
    elif text != target.read_text():
        raise SystemExit("Numeric projection mismatch")
    print("Verified 151 source alignments, graph weights and rule topology.")
