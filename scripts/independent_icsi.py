"""Second alignment using an XML tree and an inverted index. No model or network.

The alignment phase never uses released answers or the original alignment.
Only the comparison phase reads the existing projection and attribution file.
"""

import argparse
from collections import defaultdict
import csv
import json
from html import unescape
from itertools import groupby
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from get_sources import SOURCES, sha256

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sources"
OUT = ROOT / "data/icsi_xml_check.jsonl"


def align():
    for name in ("icsi_mrt.zip", "meeting.csv", "icsi_core_nxt.zip"):
        if sha256(SOURCE / name) != SOURCES[name][1]:
            raise ValueError("Unexpected bytes for " + name)
    meetings = {}
    inverted = defaultdict(list)
    with ZipFile(SOURCE / "icsi_mrt.zip") as archive:
        for name in archive.namelist():
            path = Path(name)
            if (
                path.parent.name != "transcripts"
                or path.suffix != ".mrt"
                or not path.stem.startswith("B")
            ):
                continue
            entries = meetings[path.stem] = []
            tree = ET.fromstring(archive.read(name))
            for element in tree.iter("Segment"):
                speaker = element.get("Participant")
                text = " ".join("".join(element.itertext()).split())
                if speaker and text:
                    inverted[text].append((path.stem, len(entries)))
                    entries.append((text, speaker, element.get("StartTime")))
    with ZipFile(SOURCE / "icsi_core_nxt.zip") as archive:
        speakers = ET.fromstring(archive.read("ICSI/speakers.xml"))
        professors = {
            p.get("tag")
            for p in speakers.iter("speaker")
            if p.findtext("education") == "Professor"
        }
    with (SOURCE / "meeting.csv").open(newline="", encoding="utf-8") as f:
        inputs = [row["conversation"] for row in csv.DictReader(f)]
    results = []
    for i, conv in enumerate(inputs):
        letters = []
        target = []
        turn = -1
        for raw in conv.splitlines():
            s = raw.strip()
            if s[:2] in ("A:", "B:"):
                turn += 1
                letter = s[0]
                s = s[2:]
            if s.strip():
                letters.append((turn, letter))
                target.append(" ".join(unescape(s).split()))
        # Anchor on the least frequent line. Require exactly one full match.
        anchor = min(range(len(target)), key=lambda j: len(inverted[target[j]]))
        candidates = []
        for m, k in inverted[target[anchor]]:
            start = k - anchor
            if start < 0:
                continue
            block = meetings[m][start : start + len(target)]
            if [x[0] for x in block] == target:
                candidates.append((m, start, block))
        if len(candidates) != 1:
            raise ValueError((i, len(candidates), anchor, target[anchor][:60]))
        meeting, start, block = candidates[0]
        parts = [
            [letter, person, len(text.split())]
            for (_, letter), (text, person, _) in zip(letters, block)
        ]
        turns = [
            [parts[j] for j, _ in seq]
            for _, seq in groupby(enumerate(letters), key=lambda x: x[1][0])
        ]
        ids = sorted({p[1] for p in parts})
        mixed = sum(len({x[1] for x in t}) > 1 for t in turns)
        costs = []
        if len(ids) == 2:
            for first in ids:
                costs.append(sum(n for c, p, n in parts if (p == first) != (c == "A")))
        results.append(
            dict(
                id=str(i),
                meeting=meeting,
                start=start,
                seconds=float(block[0][2]),
                segments=parts,
                ends=[t[-1][:2] for t in turns],
                mixed=mixed,
                best=min(costs) if costs else None,
                professors=sorted(set(ids) & professors),
            )
        )
    return results


def compare(records):
    original = {
        r["id"]: r
        for r in map(json.loads, (ROOT / "data/icsi_audit_inputs.jsonl").read_text().splitlines())
    }
    rebuilt = {
        r["id"]: r
        for r in map(
            json.loads, (ROOT / "data/icsi_rebuilt_snippets.jsonl").read_text().splitlines()
        )
    }
    with (ROOT / "data/released_vs_rebuilt.csv").open(newline="") as f:
        table = {r["id"]: r for r in csv.DictReader(f)}
    if len(records) != 151 or len(original) != 151:
        raise ValueError("Unexpected corpus size")
    output = []
    for rec in records:
        i = rec["id"]
        x = original[i]
        before = table[i]
        mismatch = []
        for key in ("segments", "ends"):
            if x[key] != rec[key]:
                mismatch.append(key)
        if (
            rec["meeting"] != before["meeting"]
            or abs(float(before["start"]) - rec["seconds"]) > 0.050001
        ):
            mismatch.append("location")
        if rec["professors"] != sorted(p for p, v in x["education"].items() if v == "Professor"):
            mismatch.append("role")
        if i in rebuilt:
            y = rebuilt[i]
            if rec["seconds"] != y["start_time"] or rec["professors"] != [
                y["speakers"][y["professor"]]
            ]:
                mismatch.append("rebuilt")
        output.append(
            dict(
                id=i,
                meeting=rec["meeting"],
                start=rec["start"],
                seconds=rec["seconds"],
                lines=len(rec["segments"]),
                displayed=len(rec["ends"]),
                mixed=rec["mixed"],
                words=sum(t[2] for t in rec["segments"]),
                best=rec["best"],
                discrepancies=mismatch,
            )
        )
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    results = compare(align())
    text = "".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in results)
    if a.write:
        OUT.write_text(text)
    elif OUT.read_text() != text:
        raise SystemExit("Changed verification log")
    print(
        "Located",
        len(results),
        "excerpts with",
        sum(r["lines"] for r in results),
        "source segments.",
    )
    print("Discrepancies:", [(r["id"], r["discrepancies"]) for r in results if r["discrepancies"]])
