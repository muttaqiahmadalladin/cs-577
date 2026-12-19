# Paper: "Who Said What? Auditing and Rebuilding a Conversational Power Benchmark"

One LaTeX source, two builds. It is separate from the course report in `report/report.tex`, which is unchanged.

| File | What it is |
| --- | --- |
| `note.tex` | The source. Builds the named preprint for arXiv (`note.pdf`). |
| `note_anonymous.tex` | Two-line wrapper that builds the anonymous review copy (`note_anonymous.pdf`): no names, no repository link, line numbers. |
| `numbers.tex` | Every result, written by `scripts/v1_numbers.py`. Do not edit. |
| `references.bib` | Entries checked against the ACL Anthology, a DOI record, an arXiv record, or the audited paper's own reference list. Still to check by hand: the venue name of Martins et al. (2011), whose authors, title and pages were confirmed. |

The earlier four-page note is kept at the git tag `v1-short-note`.

## Target

NAACL 2027 Student Research Workshop, research paper, long (up to 8 pages of content; Limitations, ethics, references and appendices do not count). Direct submission through OpenReview by 11 January 2027 (anywhere on earth). Review is double-blind; non-anonymous preprints are allowed.

## Whose text is where

The description of the audit step, the direct question, the grounded-labelling and QBAF method text with its equations, and the AI-use disclosure follow Jiwon Kim's hand-written revision of the course report (commit `bed9b33`, pull request 5), with these departures, which he should check:

- "Quantitative Bipolar Augmentation Framework" corrected to "argumentation framework".
- The prediction rule is "at least 0.5", as in the code, where his text had "> 0.5" in one place.
- Help with drafting added to the disclosure. His "Claude Fable" and "off-by-one" wording is kept; "off-by-one" describes the pattern, not a cause.
- The word-majority reading of the letters (Reading 2) is cut, as in his revision, and the audit uses his last-line matching wording.
- The self-debate judge, the 288-policy search and the Supreme Court material in his revision are outside this paper's scope.
- Grammar and sentence order edited throughout.
 The body is fitted to end on page 8 of the anonymous build; recheck that after any edit.

## Scope

ICSI only, and only model outputs already in `results/`. No new model calls.

- Audit of the released `meeting.csv` and exact reproduction of the published factor-graph number.
- The rebuilt 150 snippets.
- Released against rebuilt text, including the 128 snippets whose letters and labels are unchanged.
- Direct answers on the rebuilt snippets.
- Exploratory split by whether the professor says more or fewer words.
- Argument aggregation against direct answers, with bootstrap intervals.
- Which parts of the factor graph change any prediction, and whose answer it tracks.

Left out: the Supreme Court set, comma and noise perturbations, the typed-statement graph, the debate judge, the grounded policy search, the four-model vote, and any claim about model size.

## Numbers

No result is typed by hand. `scripts/v1_numbers.py` recomputes everything from the stored outputs and writes `numbers.tex` and `results/v1_numbers.json`.

```bash
python3 scripts/get_sources.py && python3 scripts/build_dataset.py && python3 scripts/convert_released_cache.py
python3 scripts/analyze.py --check
python3 scripts/qbaf.py
python3 scripts/v1_numbers.py --check
```

The last command fails if the committed `numbers.tex` would change.

## Build

```bash
cd report/v1 && tectonic note.tex && tectonic note_anonymous.tex
```

## Before posting or submitting

The PDFs print open items in red (`\todo{...}` in `note.tex`). Resolve and delete each one:

1. The exact Claude Haiku and Claude Sonnet versions and the model access dates, which the repository does not record (both builds).
2. The Zenodo DOI: confirm it is the all-versions DOI, and cut a release that includes this branch (named build only).

Also needed for the workshop submission:

- An anonymized copy of the code and data for the supplementary upload. The repository as it stands names the authors in `CITATION.cff`, `README.md`, `LICENSE`, the course report and the git history.
- The Responsible NLP checklist, including the AI-use disclosure, filled in on OpenReview.
- Proof of student status for the first author, uploaded separately from the paper.
- A decision on archival or non-archival; it cannot be changed after acceptance.

The paper states that one author of the released file was told by email on 17 November 2026 and two authors on 4 December 2026, and that the first author confirmed the speaker shift in a meeting on 11 December 2026 (personal communication). There is no written confirmation; Muttaqi chose on 19 December 2026 to report the meeting as confirmation.
