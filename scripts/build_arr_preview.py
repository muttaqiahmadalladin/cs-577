"""Build a local, anonymized review preview of the same manuscript.

No submission, account access or supplementary file upload. Review the output
and any separate supplementary material by hand before sending it for review.
"""

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "report/paper"
PREVIEW = ROOT / "work/acl-review.pdf"


def replace_once(s, pattern, new):
    out, n = re.subn(pattern, lambda _: new, s, flags=re.S)
    if n != 1:
        raise ValueError(f"Check source before preparing review copy ({pattern}, {n} matches)")
    return out


def prepare(dest):
    for name in ("acl.sty", "acl_natbib.bst", "numbers.tex", "references.bib"):
        shutil.copyfile(SRC / name, dest / name)
    s = (SRC / "paper.tex").read_text()
    s = replace_once(s, r"\\usepackage\[preprint\]\{acl\}", r"\usepackage[review]{acl}")
    s = replace_once(
        s, r"\\author\{.*?(?=\\begin\{document\})", "\\author{Anonymous submission}\n"
    )
    s = replace_once(s, r"\\section\*\{Acknowledgments\}.*?(?=\\clearpage)", "")
    s = replace_once(
        s, r"\\footnote\{\\url\{https://github.com/muttaqi.*?(?= All results tables)", ""
    )
    s = s.replace("We shared the attribution discrepancy with the original research team. ", "")
    s = s.replace("The companion repository provides", "The reproducibility materials include")
    (dest / "paper.tex").write_text(s)
    a = (SRC / "appendix.tex").read_text()
    a = replace_once(a, r"in commit \\texttt\{[a-f0-9]+\}", "in a dated analysis plan")
    a = replace_once(
        a,
        "A separate offline computation checks the five derived files, including the table entries and paired predictions.",
        "The supplement recomputes table entries, estimates and two prediction files offline from numeric inputs.",
    )
    a = replace_once(a, r"\\onecolumn", r"\clearpage")
    a = a.replace("\n\\clearpage\n\\section", "\n\\section")
    a = a.replace(r"\begin{table}[!htbp]", r"\begin{table*}[!t]")
    a = a.replace(r"\end{table}", r"\end{table*}")
    a = a.replace("The first row charges", r"The first row of Table~\ref{tab:bounds} charges")
    (dest / "appendix.tex").write_text(a)


def check(pdf):
    reader = PdfReader(pdf)
    pages = [p.extract_text() for p in reader.pages]
    uris = [
        str(link.get_object().get("/A", {}).get("/URI", ""))
        for page in reader.pages
        for link in page.get("/Annots", [])
    ]
    text = "\n".join(pages + uris + [str(reader.metadata)]).casefold()
    for name in (
        "muttaqi",
        "alladin",
        "purdue",
        "krish patel",
        "jiwon kim",
        "7c8173e",
        "audit-replication",
        "acknowledgments",
        "??",
        "fixme",
        "tbd",
    ):
        if name in text:
            raise ValueError("Review identity or unresolved text: " + name)
    if not (
        "Conclusion" in "".join(pages[:8])
        and "Limitations" in pages[7]
        and "References" not in "".join(pages[:8])
        and "What survives" in pages[9]
        and "References" in pages[8]
        and "Table 22:" in text.title()
    ):
        raise ValueError("Check pagination, references and tables")
    return len(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="Optional local Tectonic bundle")
    args = parser.parse_args()
    PREVIEW.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PREVIEW.parent) as tmp:
        folder = Path(tmp)
        prepare(folder)
        cmd = ["tectonic"]
        if args.bundle:
            cmd += ["-b", str(args.bundle.resolve()), "--only-cached"]
        subprocess.run(cmd + ["paper.tex"], cwd=folder, check=True)
        n = check(folder / "paper.pdf")
        shutil.copyfile(folder / "paper.pdf", PREVIEW)
        print(f"Checked {n} pages. Preview: {PREVIEW}")


if __name__ == "__main__":
    main()
