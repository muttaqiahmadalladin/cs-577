"""Read the Court's line-indexed PDF text, keeping the existing turn extractor.

Input is one JSON mapping of zero-based PDF page numbers to nonempty text
lines per docket, through the page containing the closing parenthetical.
This adapter is separate from the original pypdf extraction.
"""

from pathlib import Path
import json
import re
import build_scotus_dataset as court
from court_holdout import SESSION, ROOT
from court_holdout import score, as_json
from paper_results import signals
from hashlib import sha256
from collections import Counter
import argparse

DATA = ROOT / "data/court_followup"


# These PDFs use inline gutter numbers. The others place 1 through 25 together.
INLINE = {"25-183", "25-842", "25-840"}


def numbered(docket, page, lines):
    # Rejoin displaced text to numbered blanks using the official page image.
    if (docket, page) in {("25-183", 41), ("25-840", 18), ("25-840", 91)}:
        orphan = [x for x in lines if not re.match(r"^\d+(?: |$)", x)]
        entries = [x for x in lines if x not in orphan]
        if len(entries) != 25 or len(orphan) != sum(x.isdecimal() for x in entries):
            raise ValueError((docket, page, "changed layout"))
        lines = [x + " " + orphan.pop(0) if x.isdecimal() else x for x in entries]
    if (docket, page) == ("25-840", 137):
        if lines[20:22] != ["That's the answer", "-- which is just"]:
            raise ValueError("Changed page 137")
        lines[16] += " " + lines[20]
        lines[19] += " " + lines[21]
        del lines[20:22]
    if len(lines) != 25 or any(x.split()[0] != str(i) for i, x in enumerate(lines, 1)):
        raise ValueError((docket, page, "gutter", len(lines), lines[:1]))
    return [x.partition(" ")[2] for x in lines]


def indexed_lines(path):
    pages = json.loads(Path(str(path) + ".json").read_text())
    docket = path.name.split("_")[0]
    lines = []
    if list(map(int, pages)) != list(range(len(pages))):
        raise ValueError("Page gap in " + docket)
    for p in range(1, len(pages)):
        body = pages[str(p)]
        (a,) = [
            i for i, x in enumerate(body) if x.startswith("Official - Subject to Final Review")
        ]
        body = body[a + 1 :]
        if body and body[0] == str(p):
            body = body[1:]
        if body and body[-1].startswith("Heritage Reporting Corporation"):
            body = body[:-1]
        body = [x for line in body for x in line.replace("\x02", "-\n").split("\n")]
        if docket in INLINE:
            body = numbered(docket, p, body)
        lines.extend(x.strip() for x in body if x.strip())
    if not court.END.search("\n".join(lines)):
        raise ValueError("Missing closure in " + docket)
    return lines


def extract(later, pdf=False):
    files = (
        {f.split("_")[0]: (f, name, date, None) for f, name, date in SESSION}
        if later
        else court.SOURCES
    )
    src = (
        ROOT
        / "sources"
        / (("court_holdout" if later else "scotus_ot2026") if pdf else "court_lines")
    )
    digests = {}

    def read(path):
        lines = court.transcript_lines(path) if pdf else indexed_lines(path)
        digests[path.name] = sha256(("\n".join(lines) + "\n").encode()).hexdigest()
        return lines

    raw, masked, cases, names, dev = court.build(
        src, sources=files if later else None, read_lines=read
    )
    if set(files) != {r["meeting"] for r in masked} or (later and dev):
        raise ValueError("Missing cases or split changed")
    checks, _ = court.leak_counts(masked, names)
    if any(checks["same_span"].values()):
        raise ValueError(checks)
    return (
        raw,
        masked,
        dict(
            lines_sha256=digests,
            leaks=checks,
            files={
                k: dict(url=court.BASE + f, date=date) for k, (f, name, date, _) in files.items()
            },
        ),
    )


def stratum(gap):
    return (gap > 0) - (gap < 0)


def numeric(r):
    return dict(
        id=r["id"],
        meeting=r["meeting"],
        professor=r["professor"],
        turn_index=r["turn_index"],
        turns=[
            [t["speaker"], len(t["text"].split()), t["text"].count("?")]
            for t in r["turns_same_span"]
        ],
    )


def calibration(masked):
    previous = [
        json.loads(x)
        for x in (ROOT / "data/scotus_ot2026/snippets_masked.jsonl").read_text().splitlines()
    ]
    if len(previous) != len(masked):
        raise ValueError("Earlier excerpt count differs")
    counts = Counter()
    for a, b in zip(previous, masked):
        if any(
            a[k] != b[k] for k in ("id", "turn_index", "professor", "roles", "speakers", "split")
        ):
            raise ValueError(a["id"] + " ID or speakers changed")

        def normalized(r):
            return [(t["speaker"], "".join(t["text"].split())) for t in r["turns_same_span"]]

        if normalized(a) != normalized(b):
            raise ValueError(a["id"] + " nonspace content changed")
        x, y = signals(a), signals(b)
        if (
            x["q_gap"] != y["q_gap"]
            or stratum(x["word_gap"]) != stratum(y["word_gap"])
            or x["first"] != y["first"]
        ):
            raise ValueError(a["id"] + " cue direction changed")
        counts["matched"] += 1
        counts["spacing_differences"] += a["turns_same_span"] != b["turns_same_span"]
        counts["word_gap_differences"] += x["word_gap"] != y["word_gap"]
    return dict(counts)


def outputs():
    _, prior, source = extract(False)
    valid = calibration(prior)
    raw, masked, later = extract(True)
    summary = score(masked)
    if score(raw)["primary"] != summary["primary"]:
        raise ValueError("Masking changed the primary estimate")
    if any(r["roles"][r["professor"]] != "justice" or not r["masked"] for r in masked):
        raise ValueError("Invalid roles or input mask")
    manifest = dict(
        method="line-indexed PDF text",
        design_commit="7c8173e",
        earlier=source,
        calibration=valid,
        session=later,
        raw_primary=score(raw)["primary"],
    )
    return {
        DATA
        / "cues.jsonl": "".join(
            json.dumps(numeric(r), sort_keys=True, separators=(",", ":")) + "\n" for r in masked
        ),
        DATA / "manifest.json": as_json(manifest),
        DATA / "locked_scores.json": as_json(summary),
    }


def pdf_comparison():
    # Requires the original PDF download path. Compare outcomes separately from whitespace.
    import pypdf

    if pypdf.__version__ != "6.4.0":
        raise ValueError("Use the pinned PDF parser for this comparison")
    _, masked, _ = extract(True, pdf=True)
    target = json.loads((DATA / "locked_scores.json").read_text())
    got = score(masked)
    if set(got["by_id"]) != set(target["by_id"]):
        raise ValueError("PDF run ID differences")
    for i, x in target["by_id"].items():
        y = got["by_id"][i]
        if any(x[k] != y[k] for k in x if k != "word_gap") or stratum(x["word_gap"]) != stratum(
            y["word_gap"]
        ):
            raise ValueError("PDF comparison failed at " + i)
    if got["totals"] != target["totals"]:
        raise ValueError("Totals differ")
    print("PDF run matches all locked directions, ties and decisions.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    flags = ap.add_mutually_exclusive_group()
    flags.add_argument("--write", action="store_true")
    flags.add_argument("--compare-pdf", action="store_true")
    flags.add_argument(
        "--from-cache",
        action="store_true",
        help="Rescore indexed transcript excerpts in work/ without fetching anything.",
    )
    args = ap.parse_args()
    if args.compare_pdf:
        pdf_comparison()
    elif args.from_cache:
        saved = [json.loads(x) for x in (ROOT / "work/indexed_new.jsonl").read_text().splitlines()]
        if score(saved) != json.loads((DATA / "locked_scores.json").read_text()):
            raise ValueError("Cache mismatch")
        print("All cached indexed predictions match.")
    else:
        for path, body in outputs().items():
            if args.write:
                DATA.mkdir(exist_ok=True, parents=True)
                path.write_text(body)
            elif path.read_bytes() != body.encode():
                raise SystemExit("Difference in " + str(path))
        print("Verified historical calibration and follow-up scores.")
