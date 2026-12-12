"""Build a local, anonymized review preview of the same manuscript.

No submission, account access or supplementary file upload. Review the output
and any separate supplementary material by hand before sending it for review.
"""

import argparse
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "report/paper"
PREVIEW = ROOT / "work/srw-short-review.pdf"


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
    s = replace_once(s, r"\\ifdefined\\reviewcopy", "")
    s = replace_once(s, r"\\else\s*\\section\*\{Acknowledgments\}.*?(?=\\clearpage)", "")
    (dest / "paper.tex").write_text(s)
    shutil.copyfile(SRC / "appendix.tex", dest / "appendix.tex")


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
        "srw-short",
        "goldwasser for suggesting",
        "acknowledgments",
        "??",
        "fixme",
        "tbd",
    ):
        if name in text:
            raise ValueError("Review identity or unresolved text: " + name)
    if not (
        len(pages) == 6
        and "Conclusion" in pages[3]
        and "Limitations" in pages[3]
        and "Offline replay" in unicodedata.normalize("NFKC", pages[3])
        and "10.7" in pages[3]
        and "12.6" in pages[3]
        and "References" not in "".join(pages[:4])
        and "References" in pages[4]
        and "Which arguments" in pages[5]
        and "Table 5:" in pages[5]
        and "228/241" in "".join(pages[:4])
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
