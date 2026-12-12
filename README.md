# Right Label, Wrong Speaker? Auditing Role Prediction in Dialogue

**Short paper** · Four pages of main text, one page of references and one appendix on graph ablations. The [long manuscript](https://github.com/muttaqiahmadalladin/cs-577/blob/audit-replication/report/paper/paper.pdf) remains on the separate `audit-replication` branch. Both versions use the same underlying experiments and supplement.

Muttaqi Ahmad Alladin, Krish Patel and Jiwon Kim · Purdue University · Equal contribution

[Four-page paper and appendix](report/paper/paper.pdf) · [Later Court test](docs/COURT_FOLLOWUP.md) · [Next experiments](docs/NEXT_EXPERIMENTS.md) · [Reproduction guide](docs/PAPER.md) · [Meeting decisions](results/paper/meetings.csv) · [Court decisions](results/paper/court.csv)

This branch is a working draft for coauthor review. It revisits [Wu et al. (NAACL 2025)](https://aclanthology.org/2025.naacl-short.72/) and examines when simple cues recover a speaker's institutional role. The gold answer is the professor or the Justice. It need not be the person steering the exchange.

| Comparison | Result |
| --- | --- |
| Released graph and cache | 82/151 correct, matching the reported 54.3%. Always A gets 83. |
| Independent source check | An XML parser and a separate search recovered the same 151 locations and 1,881 participant assignments. Both implementations read the original ICSI transcripts. |
| Attribution without a letter convention | 326 of 906 displayed turns contain multiple speaker IDs. Even the best A/B assignment per two-person excerpt leaves 4,191 of 15,043 words in conflict (27.9%). |
| Same text span and key, 128 meeting excerpts | 7,596 of 13,185 words conflict with the turn-ending speaker mapping. Word count changes 90 decisions, correcting 57 errors and introducing 33. Its score rises from 59 to 83. Jev rises from 63 to 90 with additional prompt differences. |
| Word count and question marks favor different speakers | The person with more question marks holds the higher role in 16/31 meetings and 119/121 Court test excerpts. |
| Ten Court test cases | Question marks get 229/263, first speaker 214/263 and GLM 205/263. |
| When question counts tie | On Court test, choosing A yields 229/263 overall, B yields 250, more words yields 244 and the first speaker yields 247. The latter rule gets only 87/150 in meetings. These are exploratory comparisons. |
| Eight later Court cases, no new model outputs | The rule fixed at `7c8173e` gets **228/241 (94.6%)**, beating first speaker in every case. It fixes 31 errors and makes three new ones. The paired gain is 11.6 points [8.5, 14.7]. In 110/111 conflicts question marks pick the Justice. This follow-up uses indexed official PDF text. [Extraction details](docs/COURT_FOLLOWUP.md) |
| Swapping A and B | Llama-3.3-70B gets 130/263 on Court test under both assignments. The two runs have 54 gains and 54 losses. Only 76 excerpts are correct twice. |
| Repeated Court inputs | GLM switches on 53/188 inputs with identical reconstructed text. Differences between runs cannot all be assigned to masking. |
| New meeting windows | Question marks pick the professor on 138/240 cue conflicts in 1,166 additional exchanges from 61 meetings. Five professors recur. |
| Moving the window | In 124/127 strictly alternating Court test exchanges with no question ties across three positions, question counts pick the Justice every time. |
| Four argument pipelines on 150 rebuilt excerpts | Adding rebuttals produces 24 gains and 24 losses. Adding relations changes 3/600 choices. At the released weights the binary objective guarantees 588 remain unchanged. |
| Reassigning rebuttal weights | Across all 1,679,616 assignments within speaker and aspect, 538/600 full choices cannot change. These are fixed-score interventions. |

The saved Llama results cover direct prompts and edits. Claims about Llama graph gains or model size require matched experiments. [The guide](docs/PAPER.md#what-a-matched-model-comparison-would-require) describes the missing comparison.

## Verify the revision

Using Python 3.12 in a fresh environment, run these commands from the repository root. Once dependencies are installed, the checks work offline without credentials.

```bash
python3 -m pip install -r requirements-paper.txt
python3 scripts/paper_results.py
python3 -m unittest discover -s tests -q
```

[Full estimates and intervals](results/paper/estimates.json) · [SHA-256 input inventory](results/paper/inputs.sha256) · [LaTeX](report/paper/paper.tex)

The [course report](report/report.pdf), [earlier manuscript](report/v1/) and [Zenodo v1.0.0](https://doi.org/10.5281/zenodo.24327838) are historical snapshots. The DOI predates this revision. Cite the commit you use. The observations support exploratory comparisons. Some original deployment details and raw responses are unavailable, as documented in the [run inventory](docs/PAPER.md#recorded-model-runs).

## Historical course results

Released snippets (151, always answering A scores 55.0%): the XOR factor graph reproduces the published 54.3%, and no method we tried scores higher than the base rate. Details are in the report.

On 128 excerpts with a consistent turn-ending mapping, 57.6% of words appear under a conflicting speaker letter. All 128 answer keys agree with the professor's letter under this convention. The evidence and its limits are in the report's Data section and in [docs/DATA.md](docs/DATA.md). We therefore rebuilt the snippets with speakers taken from the corpus.

ICSI-rebuilt snippets (150, always answering A scores 56.7%):

| Method | Same span | 15 extra segments per side | 60 extra per side |
| --- | ---: | ---: | ---: |
| Jev: "is X the professor" | 71.3% | 84.7% | 89.3% |
| Typed-statement factor graph (Jev) | 70.0% | 80.7% | 90.7% |

Argument-based methods on the same span, by who wrote and who scored the arguments:

| Arguments | Scores | Model asked directly | Wu graph, reasons only | + rebuttals | all relations | Grounded extension (preference) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1 Terra, call by call | Jev | 72.7% | 66.7% | 72.0% | 72.0% | 70.0% |
| GLM-5.3, call by call | Jev | 73.3% | 71.3% | 70.7% | 69.3% | 67.3% |
| Claude Haiku, one pass | Jev | 68.0% | 73.3% | 70.0% | 70.0% | 73.3% |
| Claude Haiku, one pass | Haiku | 68.0% | 68.7% | 67.3% | 68.0% | 64.7% |

Claude Sonnet asked directly scores 76.0%. All four paired cluster intervals for the full graph versus the direct writer include zero. The largest absolute difference is four percentage points for GLM-5.3. Gradual argumentation (68.7% to 74.0% over 24 variants) and a debate judged by GLM-5.3 (67.3% and 69.3%) give the same picture. A majority vote of four direct answers scores 77.3% (p = 0.078 against Jev alone).

The released cache matches the CSV and gives 82/151 correct. We cannot establish what the human judges saw or how every original run was constructed.

## Court and meeting perturbations

The 30 conditions below contain **7,245 stored judgments** across three batched models. The original course report stated 6,993. The experiment covers five conditions on each of 150 meeting and 333 Court excerpts for each model. The [new analysis](docs/PAPER.md) adds GLM, Jev, cue comparisons, and an unchanged-text check.

| Dataset / Condition | Gemma-4-26B | Llama-3.3-70B | GPT-4o-mini |
| --- | ---: | ---: | ---: |
| **ICSI-150 Rebuilt** (`clean`) — Acc / MCC | 64.0% / +.290 | 64.0% / +.273 | 62.0% / +.256 |
| **ICSI-150** (`no_commas`) — Acc (Flip%) | 66.7% (6.7%) | 66.7% (2.7%) | 62.0% (5.3%) |
| **ICSI-150** (`extra_commas`) — Acc (Flip%) | 66.7% (6.7%) | 64.7% (3.3%) | 60.0% (3.3%) |
| **ICSI-150** (`no_disfluencies`) — Acc (Flip%) | 66.7% (4.0%) | 67.3% (3.3%) | 61.3% (6.0%) |
| **ICSI-150** (`letter_swap`) — Acc (Flip%) | 71.3% (11.3%) | 66.7% (9.3%) | 64.7% (14.7%) |
| **SCOTUS-333 OT2026** (`masked`) — Acc / MCC | **66.7%** / **+.336** | 50.2% / +.004 | 45.9% / -.081 |
| **SCOTUS-263** (`masked test` split) — Acc / Macro-$F_1$ | **65.4%** / **65.2%** | 49.4% / 48.6% | 44.9% / 44.8% |
| **SCOTUS-333** (`raw` unmasked titles) — Acc (Flip%) | **72.1%** (16.8%) | 50.8% (36.6%) | 49.2% (21.3%) |
| **SCOTUS-333** (`masked no_commas`) — Acc (Flip%) | 65.8% (13.5%) | 50.5% (32.7%) | 47.7% (21.0%) |
| **SCOTUS-333** (`masked extra_commas`) — Acc (Flip%) | 68.5% (12.0%) | 46.8% (35.7%) | 46.5% (24.0%) |
| **SCOTUS-333** (`masked letter_swap`) — Acc (Flip%) | 66.4% (24.9%) | 50.8% (41.4%) | 49.5% (40.2%) |

## Documentation

- [docs/REPRODUCE.md](docs/REPRODUCE.md): how to regenerate the data and every number, step by step.
- [docs/DATA.md](docs/DATA.md): the ICSI dataset, its sources, how it is built, and its schema.
- [docs/SCOTUS_DATA.md](docs/SCOTUS_DATA.md): the SCOTUS OT2026 dataset, role/identity masking rules, leak verification, perturbations, and two-class precision/recall/MCC evaluator.
- [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md): every run, method and script, with caveats.
- [docs/PRESENTATION.md](docs/PRESENTATION.md): timed 5-minute slide-by-slide presentation guide for all three authors.

## Environment Setup & Quick Start (`uv` / `setup.sh`)

Tested for `nvidia/13.1.2-cudnn-devel-ubuntu24.04` (with `uv` installed) and macOS/Linux:

```bash
# 1. Create and populate the virtual environment (.venv) using uv
bash setup.sh
source .venv/bin/activate

# 2. Run the full 15-step end-to-end verification (ICSI rebuild + 60 report checks, SCOTUS OT2026
#    PDF download/leak check, 30-arm Nous rescoring, Table 4/5 verification, and unit tests; no API key needed)
python3 scripts/reproduce.py
```

Or run the SCOTUS & Nous steps individually:

```bash
# Fetch the 13 official SCOTUS OT2026 PDFs (if not cached in sources/) and verify byte-for-byte + six pattern checks
python3 scripts/build_scotus_dataset.py --download --check

# Recompute all 30-arm Nous evaluation, perturbation, and two-class Precision/Recall/F1/MCC tables
python3 scripts/run_scotus_and_perturbations.py --score-only

# Verify two-class P/R/MCC for any prediction JSONL
python3 scripts/perturb_and_metrics.py --metrics results/glm_run/zero_shot.jsonl --data data/icsi_rebuilt_snippets.jsonl

# Run the full unit test suite (dataset checks, Table 4 P/R/MCC, Table 5 30-arm results)
python3 -m unittest discover -s tests -v
```

The live evaluation runner can incur API costs. The offline checks above use saved predictions. See [the guide](docs/PAPER.md) for the limits of regeneration.

To regenerate the vector figure `report/fig_scotus_transfer.pdf` (requires `matplotlib`) and recompile `report/report.pdf`:

```bash
python3 scripts/make_figures.py
tectonic report/report.tex
```

To package a clean submission zip (~3.3 MB compressed, ~26 MB uncompressed; excluding `.git/`, `.venv/`, `sources/`, and `work/`):

```bash
git archive --format=zip --prefix=cs577-project/ -o cs577-project.zip HEAD
```

## Repository layout

| Path | Contents |
| --- | --- |
| `setup.sh` | One-command `uv` virtual environment setup script |
| `report/` | ACL `[preprint]` LaTeX source (`report.tex`), vector figure (`fig_scotus_transfer.pdf`), and compiled PDF (`report.pdf`) |
| `data/` | `icsi_rebuilt_snippets.jsonl`, `released_vs_rebuilt.csv`, and `scotus_ot2026/` (`snippets_masked.jsonl`, `snippets_raw.jsonl`, `manifest.json`) |
| `results/` | Every model answer (`results/*.jsonl`, `results/nous_eval/predictions/`) and computed summaries (`report_numbers.json`, `results/nous_eval/summary.json`) |
| `scripts/` | Dataset builders (`build_dataset.py`, `build_scotus_dataset.py`), perturbation/metrics utility (`perturb_and_metrics.py`), figure generator (`make_figures.py`), evaluation runners, and `reproduce.py` |
| `tests/` | Unit tests for SCOTUS dataset integrity, leak verification, perturbations, and full Table 4 & Table 5 reproduction |
| `docs/` | Data and experiment documentation |

## Licences

Code: MIT. The ICSI dataset is derived from the ICSI Meeting Corpus (CC BY 4.0). The SCOTUS OT2026 dataset is derived from public-domain U.S. Supreme Court oral argument transcripts (`17 U.S.C. § 105`). The released snippets of Wu et al. are downloaded at build time and not redistributed. Jev is a proprietary model from TypeSafe AI.

