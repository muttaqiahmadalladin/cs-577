"""Fixed out-of-time test on eight new Court cases. No paid calls. See docs/NEXT_EXPERIMENTS.md."""

import argparse
import json
from pathlib import Path
import urllib.request

import pypdf
import build_scotus_dataset as court
from paper_results import compare, signals, lookup

# Complete session listed at https://www.supremecourt.gov/oral_arguments/argument_transcript/2026
SESSION = [
    ("25-183_dafi.pdf", "Crowther v. Board of Regents of Univ. System of Georgia", "2026-11-30"),
    ("25-842_h31i.pdf", "Wassily v. Blanche", "2026-11-30"),
    ("25-246_3f14.pdf", "Jouppi v. Alaska", "2026-12-01"),
    ("25-238_jiek.pdf", "Viramontes v. Cook County", "2026-12-02"),
    ("25-840_gfbi.pdf", "International Partners for Ethical Care, Inc. v. Ferguson", "2026-12-07"),
    ("25-1017_cb7d.pdf", "Republican National Committee v. Mi Familia Vota", "2026-12-08"),
    ("26-426_j42k.pdf", "Dept. of Homeland Security v. D. V. D.", "2026-12-09"),
    ("25-965_4315.pdf", "Grand v. City of University Heights", "2026-12-09"),
]
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sources/court_holdout"
OUT = ROOT / "work/court_holdout"


def freeze(download):
    SOURCE.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    files = {}
    for filename, title, date in SESSION:
        docket = filename.split("_")[0]
        if docket in court.SOURCES or docket in files or date <= "2026-11-10":
            raise ValueError("Repeated or ineligible case")
        path = SOURCE / filename
        if not path.exists() and download:
            req = urllib.request.Request(
                court.BASE + filename, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if not data.startswith(b"%PDF-"):
                raise ValueError(f"{filename} is not a PDF")
            path.write_bytes(data)
        if not path.exists():
            raise FileNotFoundError(f"Missing {filename}. Run with --download.")
        files[docket] = (filename, title, date, court.sha256(path))
    if pypdf.__version__ != "6.4.0":
        raise ValueError("Install requirements-paper.txt for the pinned extractor")
    manifest = dict(
        files=files,
        base=court.BASE,
        pypdf=pypdf.__version__,
        scripts={
            name: court.sha256(ROOT / "scripts" / name)
            for name in ("build_scotus_dataset.py", "court_holdout.py", "paper_results.py")
        },
    )
    write_or_check("lock.json", as_json(manifest))
    return files


def as_json(obj):
    return json.dumps(obj, sort_keys=True, indent=2) + "\n"


def write_or_check(name, text):
    dest = OUT / name
    if dest.exists():
        if dest.read_bytes() != text.encode():
            raise ValueError(f"{name} changed. Preserve the original run and investigate.")
    else:
        dest.write_bytes(text.encode())


def score(docs):
    lookup(docs)
    z = {r["id"]: signals(r) for r in docs}
    first = {i: x["first"] for i, x in z.items()}
    policy = {i: x["question"] if x["q_gap"] else x["first"] for i, x in z.items()}
    words = {i: x["word"] for i, x in z.items()}

    def counts(group):
        conflict = [r for r in group if z[r["id"]]["q_gap"] * z[r["id"]]["word_gap"] < 0]

        def hits(rows, p):
            return sum(p[r["id"]] == r["professor"] for r in rows)

        return dict(
            n=len(group),
            first=hits(group, first),
            words=hits(group, words),
            q_then_first=hits(group, policy),
            q_ties=sum(z[r["id"]]["q_gap"] == 0 for r in group),
            conflicts=len(conflict),
            q_on_conflicts=hits(conflict, policy),
            gained=sum(first[r["id"]] != r["professor"] == policy[r["id"]] for r in group),
            lost=sum(first[r["id"]] == r["professor"] != policy[r["id"]] for r in group),
        )

    return dict(
        primary=compare(docs, policy, first),
        policy=compare(docs, policy),
        totals=counts(docs),
        by_docket={
            k: counts([r for r in docs if r["meeting"] == k])
            for k in sorted({r["meeting"] for r in docs})
        },
        by_id={
            r["id"]: dict(z[r["id"]], q_then_first=policy[r["id"]], gold=r["professor"])
            for r in docs
        },
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--download", action="store_true", help="Fetch the entire later session before scoring."
    )
    args = ap.parse_args()
    files = freeze(args.download)
    raw, masked, cases, names, dev = court.build(SOURCE, sources=files)
    if dev or set(files) != {x["meeting"] for x in masked} or len(files) != 8:
        raise ValueError("Case missing or split changed. Inspect extraction before scoring.")
    if any(not x["masked"] or x["roles"][x["professor"]] != "justice" for x in masked):
        raise ValueError("Role or mask invariant failed")
    leaks, _ = court.leak_counts(masked, names)
    write_or_check("leak_checks.json", as_json(leaks))
    write_or_check("masked.jsonl", court.dumps(masked))
    write_or_check("raw.jsonl", court.dumps(raw))
    if any(leaks["same_span"].values()):
        raise ValueError("Inspect named-entity flags before interpreting the locked run")
    result = score(masked)
    write_or_check("scores.json", as_json(result))
    print(as_json({k: v for k, v in result.items() if k != "by_id"}))


if __name__ == "__main__":
    main()
