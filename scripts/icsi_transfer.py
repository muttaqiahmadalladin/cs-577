"""Recover unshared source segments for the rule-only ICSI sensitivity analysis.

Run after scripts/get_sources.py. Writes no transcript text. Segment indices are
zero-based in the sequence of nonempty segments, with an exclusive right end.
"""

import argparse
import csv
from collections import defaultdict
import io
from itertools import groupby
from pathlib import Path
from build_dataset import load_corpus, load_education, released_turns, locate
from get_sources import SOURCES, sha256

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data/icsi_transfer.csv"
GAPS = (0, 15, 60)


def sample(meeting, segments, education, spans, gap):
    """Earliest eligible start, skipping all six turns on acceptance."""
    turns = []
    for person, group in groupby(enumerate(segments), key=lambda item: item[1][1]):
        block = list(group)
        turns.append(
            (
                person,
                block[0][0],
                block[-1][0] + 1,
                sum(len(x[2].split()) for _, x in block),
                sum(x[2].count("?") for _, x in block),
            )
        )
    j = 0
    while j + 6 <= len(turns):
        window = turns[j : j + 6]
        j += 1
        lo, hi = window[0][1], window[-1][2]
        if any(lo < b + gap and hi > a - gap for a, b in spans):
            continue
        speakers = {t[0] for t in window}
        if len(speakers) != 2 or not all(education.get(p) for p in speakers):
            continue
        profs = [p for p in speakers if education[p] == "Professor"]
        if len(profs) != 1 or sum(t[3] for t in window) < 40:
            continue
        prof = profs[0]

        def difference(k):
            return sum(t[k] if t[0] == prof else -t[k] for t in window)

        j += 5
        yield (
            gap,
            meeting,
            lo,
            hi,
            prof,
            int(window[0][0] == prof),
            sum(t[3] for t in window),
            difference(3),
            difference(4),
        )


def build():
    src = ROOT / "sources"
    for f in ("meeting.csv", "icsi_mrt.zip", "icsi_core_nxt.zip"):
        if sha256(src / f) != SOURCES[f][1]:
            raise ValueError("Changed source " + f)
    corpus, edu = load_corpus(src), load_education(src)
    spans = defaultdict(list)
    with (src / "meeting.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            _, lines = released_turns(r["conversation"])
            [(meeting, start)] = locate(lines, corpus)
            spans[meeting].append((start, start + len(lines)))
    if sum(map(len, spans.values())) != 151:
        raise ValueError("Expected 151 located spans")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "gap",
            "meeting",
            "start",
            "end",
            "professor_id",
            "professor_first",
            "tokens",
            "word_diff",
            "question_diff",
        ]
    )
    for gap in GAPS:
        for name, segments in sorted(corpus.items()):
            w.writerows(sample(name, segments, edu, spans[name], gap))
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update numeric records.")
    args = parser.parse_args()
    text = build()
    if args.write:
        TARGET.write_bytes(text.encode())
    elif text.encode() != TARGET.read_bytes():
        raise SystemExit("Source reconstruction differs from data/icsi_transfer.csv")
    print("Verified ICSI exclusions and six-turn counts for three buffer sizes.")
