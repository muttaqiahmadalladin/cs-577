# arXiv v1 note

`note.tex` is a short technical note for arXiv. It is separate from the course report in `report/report.tex`, which is unchanged.

## Scope

ICSI only, and only results already in `results/`. No new experiments.

In: the audit of the released `meeting.csv`, the rebuilt 150 snippets, direct answers on the rebuilt snippets, and argument aggregation (the Wu et al. factor graph, the preference-based grounded extension, gradual argumentation) against direct answers.

Out, kept for a later version: the Supreme Court set, comma and noise perturbations, the quiet-professor analysis, the typed-statement graph, the debate judge, the grounded policy search, and any claim about model size. The four-model vote is computed by the script but not reported in the note.

## Numbers

No result is typed by hand. `scripts/v1_numbers.py` recomputes everything from the stored model outputs and writes `numbers.tex` (LaTeX macros and table rows) and `results/v1_numbers.json`.

```bash
python3 scripts/get_sources.py && python3 scripts/build_dataset.py && python3 scripts/convert_released_cache.py
python3 scripts/analyze.py --check
python3 scripts/v1_numbers.py --check
```

The last command fails if the committed `numbers.tex` would change.

## Build

```bash
cd report/v1 && tectonic note.tex
```

The folder is self-contained (style file, bibliography, appendix table), so it can be uploaded to arXiv as is.

## Before posting

The PDF prints open items in red (`\todo{...}` in `note.tex`). Resolve and delete each one:

1. The Zenodo DOI: confirm it is the all-versions DOI, and cut a release that includes this branch.
2. The exact Claude Haiku and Claude Sonnet versions and the model access dates, which the repository does not record.

The note states that the authors were informed by email on 17 November and 4 December 2026 (the dates of the two emails). It says nothing about their response; add that only if they confirm in writing.

Also check the three references added for this note (Rago et al. 2016, Potyka 2018, Amgoud and Cayrol 2002) against the published versions; their page numbers are left out because they were not verified.
