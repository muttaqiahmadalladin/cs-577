"""Create a reproducible anonymous review ZIP from the checked paper inputs.

Run from the repository with the paper dependencies installed. No model calls.
Only publish a ZIP after replay from a clean extraction matches all four outputs.
"""

import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from run_scotus_direct import strict_text

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
TARGET = WORK / "review-supplement.zip"
FORBIDDEN = re.compile(
    r"muttaqi|alladin|krish|jiwon|purdue|7c8173e|cs[- ]?577|audit-replication|"
    r"zenodo|/Users/|/home/|[\w.+-]+@[\w.-]+\.\w+|(?:sk|ghp)[_-][a-zA-Z0-9]{15,}",
    re.I,
)


def load(path):
    return (ROOT / path).read_text(encoding="utf-8")


def fields(item, *names):
    return {k: item[k] for k in names}


def compact(item):
    return (
        json.dumps(item, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    )


def numeric(item):
    if isinstance(item, dict):
        return {k: numeric(v) for k, v in item.items()}
    if isinstance(item, list):
        return [numeric(v) for v in item]
    if type(item) not in (int, float):
        raise ValueError("Unexpected nonnumeric model score")
    return item


def project_document(row):
    d = fields(row, "id", "meeting", "speakers", "professor")
    turns = row["turns_same_span"]
    if "split" in row:
        d.update(fields(row, "roles", "split"))
        d["unchanged"] = all(strict_text(t["text"]) == t["text"] for t in turns)
    else:
        d.update(fields(row, "letters_from_released", "released_label"))
        for key in ("turns_pm15", "turns_pm60"):
            d[key] = [{"speaker": t["speaker"]} for t in row[key]]
    d["turns_same_span"] = [
        dict(
            speaker=t["speaker"],
            w=len(t["text"].split()),
            q=t["text"].count("?"),
            marker=bool(re.search(r"\[(?:ADDRESS|PERSON)\]|Speaker [AB]", t["text"])),
        )
        for t in turns
    ]
    return d


def project_prediction(path, row):
    if path.startswith("results/nous_eval/predictions/"):
        return fields(row, "id", "model", "prediction", "gold", "answer")
    if "jev" in path:
        if path.endswith("jev_arm4.jsonl") and row["cond"] != "fixed":
            return None
        result = {"id": row["id"], "answers": numeric(row["answers"])}
        if path.endswith("jev_arm4.jsonl"):
            result["cond"] = "fixed"
        return result
    if path.startswith("results/scotus_direct/glm_"):
        return dict(
            fields(row, "id", "prediction"), literal=row["output"].strip() in ("A", "B")
        )
    if path == "results/glm_run/zero_shot.jsonl":
        return fields(row, "id", "p_A")
    if path == "results/wu_graph_terra/zero_shot.jsonl":
        return fields(row, "id", "prediction")
    raise ValueError("Unexpected prediction file " + path)


def project_inputs():
    files = {}
    for line in load("results/paper/inputs.sha256").splitlines():
        digest, path = line.split("  ", 1)
        if sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise ValueError("Input changed " + path)
        if path in (
            "data/icsi_rebuilt_snippets.jsonl",
            "data/scotus_ot2026/snippets_masked.jsonl",
        ):
            files[path] = "".join(
                compact(project_document(json.loads(x)))
                for x in load(path).splitlines()
            )
        elif path in (
            "data/scotus_ot2026/snippets_raw.jsonl",
            "data/scotus_ot2026/manifest.json",
        ):
            continue
        elif path == "data/court_followup/manifest.json":
            data = json.loads(load(path))
            del data["design_commit"]
            files[path] = compact(data)
        elif path in {
            "data/icsi_audit_inputs.jsonl",
            "data/icsi_xml_check.jsonl",
            "data/icsi_transfer.csv",
            "data/released_vs_rebuilt.csv",
            "data/court_followup/cues.jsonl",
            "data/court_followup/locked_scores.json",
        }:
            files[path] = load(path)
        elif path.startswith("results/") and path.endswith(".jsonl"):
            rows = [
                project_prediction(path, json.loads(x)) for x in load(path).splitlines()
            ]
            files[path] = "".join(compact(x) for x in rows if x is not None)
        elif path.startswith("results/wu_graph_claude/scores/"):
            r = json.loads(load(path))
            files[path] = compact({"id": r["id"], "aspects": numeric(r["aspects"])})
        elif path.startswith("results/wu_graph_claude/zero_"):
            files[path] = compact(
                {k: fields(v, "answer") for k, v in json.loads(load(path)).items()}
            )
        elif path == "results/nous_eval/summary.json":
            data = json.loads(load(path))
            files[path] = compact(
                dict(
                    batch_size=data["batch_size"],
                    models={
                        k: fields(v, "model_id") for k, v in data["models"].items()
                    },
                )
            )
        else:
            raise ValueError("Unreviewed input " + path)
    return files


def functions(module, *names):
    source = load("scripts/" + module + ".py")
    definitions = {
        x.name: x for x in ast.parse(source).body if isinstance(x, ast.FunctionDef)
    }
    return (
        "\n\n\n".join(ast.get_source_segment(source, definitions[k]) for k in names)
        + "\n"
    )


def review_analysis():
    # Use the same statistics, scores and decision rules. Replace only operations
    # that require literal transcript/output text or raw file access.
    s = load("scripts/paper_results.py")
    s = s[: s.index("def solver_check(")] + s[s.index("def compute(") :]
    s = (
        s[: s.index('    manifest = json.loads(read(DATA / "scotus_ot2026')]
        + s[s.index("    si, pi = direct(") :]
    )
    s = (
        s[: s.index("    # Reconstruct both model inputs")]
        + '    same = {r["id"]: r["unchanged"] for r in S}\n'
        + s[s.index('    OUT["repeat"] =') :]
    )
    s = (
        s[: s.index('    files[out / "inputs.sha256"]')]
        + """    return files


if __name__ == "__main__":
    for path, expected in compute().items():
        require(path.read_bytes() == expected.encode(), "Result differs: " + path.name)
        print("Verified", path.name)
    print("Jev on matched items", OUT["paired"]["All matched"]["jev"])
    print("Later Court cases", OUT["followup"]["primary"])
"""
    )
    changes = {
        "    from perturb_and_metrics import perturb_snippet\n": "",
        'signals(perturb_snippet(r, "letter_swap"))': (
            'signals({"turns_same_span": [dict(t, speaker=swap_ab(t["speaker"])) '
            'for t in r["turns_same_span"]]})'
        ),
        "import argparse\n": "",
        "import hashlib\n": "",
        "import re\n": "",
        'len(x["text"].split())': 'x["w"]',
        'x["text"].count("?")': 'x["q"]',
        'len(t["text"].split())': 't["w"]',
        r're.search(r"\[(?:ADDRESS|PERSON)\]|Speaker [AB]", t["text"])': 't["marker"]',
        '"?" in t["text"]': 't["q"] > 0',
        'raw[d["id"]]["output"].strip() in ("A", "B")': 'raw[d["id"]]["literal"]',
        "def compute(solver=False)": "def compute()",
        "aggregate(I, pi, solver_check() if solver else None)": "aggregate(I, pi)",
    }
    for old, new in changes.items():
        if s.count(old) != 1:
            raise ValueError("Check review input adapter for " + old)
        s = s.replace(old, new)
    return s


def materials():
    files = project_inputs()
    files.update(
        {
            "README.md": load("docs/REVIEW_REPLAY.md"),
            "requirements.txt": "numpy==1.26.4\n",
            "scripts/paper_results.py": review_analysis(),
            "scripts/paper_checks.py": load("scripts/paper_checks.py"),
            "scripts/paper_graph.py": load("scripts/paper_graph.py").split(
                "def projection()"
            )[0],
            "scripts/grounded_extension.py": load(
                "scripts/grounded_extension.py"
            ).split("def mcnemar")[0],
            "scripts/perturb_and_metrics.py": "import math\n\n"
            + functions("perturb_and_metrics", "swap_ab", "classification_metrics"),
            "scripts/qbaf.py": "import numpy as np\nfrom grounded_extension import ASPECTS\n\n"
            + functions("qbaf", "dfquad", "qenergy", "claim_strength"),
            "scripts/v1_numbers.py": "import math\nfrom grounded_extension import ASPECTS\n\n"
            + functions("analyze", "L")
            + "\n"
            + functions("v1_numbers", "graph_rows"),
        }
    )
    for name in (
        "report/paper/numbers.tex",
        "results/paper/estimates.json",
        "results/paper/meetings.csv",
        "results/paper/court.csv",
    ):
        files[name] = load(name)
    # Keep source recovery separate from the offline analysis, which never
    # accesses transcripts, source websites, remote models or API credentials.
    for module in (
        "get_sources",
        "build_dataset",
        "icsi_transfer",
        "independent_icsi",
        "build_scotus_dataset",
        "court_holdout",
        "court_indexed",
    ):
        source = load("scripts/" + module + ".py")
        source = source.replace('        design_commit="7c8173e",\n', "")
        source = source.replace(" See docs/NEXT_EXPERIMENTS.md.", "")
        files["extraction/scripts/" + module + ".py"] = source
    files["extraction/scripts/paper_results.py"] = (
        "import numpy as np\nfrom collections import Counter\n\n"
        + functions(
            "paper_results", "require", "lookup", "a_or_b", "compare", "signals"
        )
    )
    files["extraction/scripts/masking.py"] = "import re\n\n" + functions(
        "run_scotus_direct", "strict_text"
    )
    for path, text in files.items():
        if FORBIDDEN.search(path + "\n" + text):
            raise ValueError("Inspect possible identifier in " + path)
        if path.endswith(".py"):
            compile(text, path, "exec")
    files["SHA256SUMS"] = "".join(
        sha256(raw.encode()).hexdigest() + "  " + path + "\n"
        for path, raw in sorted(files.items())
    )
    return files


def main():
    WORK.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "scripts/paper_results.py"], cwd=ROOT, check=True)
    files = materials()
    with TemporaryDirectory(dir=WORK) as temp:
        folder = Path(temp)
        path = folder / "candidate.zip"
        with ZipFile(path, "w") as archive:
            for name, text in sorted(files.items()):
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, text.encode("utf-8"), compress_type=ZIP_DEFLATED)
        with ZipFile(path) as archive:
            archive.extractall(folder)
        subprocess.run(
            [sys.executable, "-EBs", "scripts/paper_results.py"], cwd=folder, check=True
        )
        path.replace(TARGET)
    print(
        "Verified extracted review archive",
        TARGET,
        sha256(TARGET.read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    main()
