# Reproducing the working paper

[Named PDF](../report/paper/paper.pdf) · [Anonymous PDF](../report/paper/review.pdf) · [Method and results](../report/paper/paper.tex) · [Complete estimates](../results/paper/estimates.json)

This revision starts from commit `f062e64`. The older [course report](../report/report.pdf) and [v1 draft](../report/v1/) remain unchanged for comparison. Their text, submission notes, and numerical summaries are historical. The Zenodo v1.0.0 DOI identifies an earlier snapshot. This branch carries no new archival DOI.

## 1. Check the paper offline

Use a fresh checkout on macOS or Linux with Python 3.12. Run from the project root. Creating the environment downloads dependencies unless the packages are already cached. The analysis itself uses no network, API keys or source files outside Git.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-paper.txt
python scripts/paper_results.py
python scripts/run_scotus_and_perturbations.py --score-only
python -m unittest discover -s tests -q
```

The first command after installation reads 204 inputs, reruns the analysis and compares five generated files byte for byte. The second independently verifies the batch summary, including A/B swaps, and stops on missing, invalid or duplicate predictions. The tests check the extraction constraints, repeat controls, optimizer, metric definitions and headline counts. There are 20 tests. A failing check should be investigated before any regeneration.

| Output | What it records |
| --- | --- |
| [meetings.csv](../results/paper/meetings.csv) | Answer key, cluster, rule and system choices, released comparisons and all graph decisions for retained meeting excerpts. |
| [court.csv](../results/paper/court.csv) | Case, split, key, signed cue gaps, predictions and both masking conditions. |
| [estimates.json](../results/paper/estimates.json) | Paired results, intervals, confusion metrics, leave-one-speaker-out counts, subgroup checks, perturbations and graph comparisons. |
| [inputs.sha256](../results/paper/inputs.sha256) | SHA-256 digests of analysis inputs. Use `shasum -a 256 -c results/paper/inputs.sha256` as a quick integrity check. |
| [numbers.tex](../report/paper/numbers.tex) | Every main and appendix results table, the cue figure coordinates and audit macros. The worked example and prose are manually typeset. |

The original letter in `released_gold` can have a different interpretation on reassigned rows. Restrict comparisons to `letters == kept` in [released_vs_rebuilt.csv](../data/released_vs_rebuilt.csv) and join by string ID. Row 52 has no rebuilt counterpart. The historical field `professor` denotes the higher-role letter in both corpora. In Court that is the Justice.

For a short independent check, run this from the root. A negative product excludes ties and selects exactly the rows with opposite cue directions.

```python
import csv
from pathlib import Path

for name in ("meetings", "court"):
    with Path(f"results/paper/{name}.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] in ("all", "test")]
    conflict = [r for r in rows if int(r["word_gap_A_minus_B"]) *
                int(r["question_gap_A_minus_B"]) < 0]
    print(name, sum(r["question"] == r["gold"] for r in conflict), len(conflict))
# meetings 16 31
# court 119 121
```

The unit of accuracy is an excerpt. For each interval, the code orders cluster IDs lexically, resets NumPy's default generator to 2026 and resamples the observed number of meetings or dockets with replacement 10,000 times. Numerators and denominators are summed over sampled clusters. Paired differences share draws. The intervals do not adjust for exploratory selection, overlap across systems or recurring speakers.

## 2. Independently recover the source data

These steps require network access on the first run. Subsequent runs reuse verified files under `sources/`. External downloads are checked by content hash. A changed source should be reviewed before changing a digest.

### Meetings

```bash
python scripts/get_sources.py
python scripts/build_dataset.py --check
python scripts/build_dataset.py
python scripts/convert_released_cache.py
python scripts/paper_graph.py
python scripts/paper_results.py --solver
python scripts/analyze.py --check
```

The [source list](../scripts/get_sources.py) pins the original study to `fed11b69765b4a398ce4a985adedfb65ec3098ab` plus the ICSI MRT and metadata archives. The builder locates each excerpt by normalized text and creates the local `work/` records. Use the provided restricted cache converter only with the verified input. The projection check compares the original cache with the CSV, checks the topology and regenerates [the numeric audit input](../data/icsi_audit_inputs.jsonl). Each row holds a label, segment-level displayed letter, participant ID, word count, turn-ending mapping, education metadata and eight graph groups. Each group stores three weighted margins and three relation penalties.

The solver check compares the enumerator against PuLP/CBC separately for 151 original decisions and 150 rebuilt excerpts × 4 pipelines × 3 graph stages. All 1,951 must agree. The repeated-edge variant is a sensitivity analysis. The final command checks 60 legacy results. [Meeting data notes](DATA.md) describe the original corpus, transformations and attribution.

### Court

```bash
python scripts/build_scotus_dataset.py --download --check
```

This compares the two JSONL files and manifest against a reconstruction from the 13 official PDFs. It requires `pypdf==6.4.0` for exact extraction. For a machine without download access, prepopulate `sources/scotus_ot2026/` with files named as in the [manifest](../data/scotus_ot2026/manifest.json), then omit `--download`. The script checks each digest, six classes of masking patterns and byte equality. A clean pattern scan cannot exclude all identifying or procedural cues.

The offline analysis checks the stored raw and masked data digests even without those PDFs. It rerenders the strict variant from the saved script and checks equality of the GLM prompts. This tests the reconstructed input text. It cannot establish identical server state, model deployments or hidden instructions.

## 3. Rebuild the manuscripts

Use Tectonic 0.16.9 from the paper directory with access to its TeX bundle on first use. Both builds share one source. To intentionally refresh generated results after a reviewed change, first run `python scripts/paper_results.py --write` at the root. Inspect the Git diff and run the default check again. The optional `python scripts/paper_graph.py --write` refreshes the source projection only after Step 2.

```bash
cd report/paper
tectonic paper.tex
tectonic review.tex
```

The second wrapper enables review style and omits the authors, acknowledgments and project links. Only the review PDF is anonymized. The project repository, source files and commit history identify authors. PDF metadata and fonts may vary between TeX installations. The byte checks apply to the analysis outputs, not compiled PDFs.

## Recorded model runs

| Run | Recoverable settings and evidence | Remaining uncertainty |
| --- | --- | --- |
| Meeting Jev | `jev-1.14.0`, `results/jev_arm1.jsonl` and `results/jev_arm4.jsonl`, fixed window for the latter. Compare the professor scores for A and B. | Companion questions and rendering differ between runs. |
| Court Jev | `jev-1.14.0`, role and power scores for each side, standard and strict masks in `results/scotus_direct/`. | No service-side execution trace. |
| GLM | `glm-5.3`, meeting `p_A` threshold 0.5 and Court parsed prediction. Court code specifies single prompts, temperature 0 and low reasoning effort. Stored Court outputs permit a literal A/B check. | Environment overrides or serving changes cannot be reconstructed from code defaults. |
| Three batched models | `google/gemma-4-26b-a4b-it`, `meta-llama/llama-3.3-70b-instruct` and `openai/gpt-4o-mini` via Nous, batch size 15 in the summary. Runner requests temperature 0. See `scripts/run_scotus_and_perturbations.py` and `results/nous_eval/`, added in `56c337d`. | Full request and response logs and individual fallback flags are unavailable. A failed single-item parse could default to A. Do not interpret the stored probabilities as calibrated estimates. |
| Meeting Terra and Claude | Saved decisions and graph scores under `results/wu_graph_terra/` and `results/wu_graph_claude/`. Terra is identified as GPT-6.1 Terra. The Claude results in `47eb574` are labeled Haiku and Sonnet. | Exact Claude deployment IDs, per-call dates and decoding details are unresolved. A Git date is not a call timestamp. |

There are 3 × 5 × (150 + 333) = **7,245 stored batch judgments**, including baselines. The previous report's count of 6,993 was incorrect. Request counts can differ from judgment counts. Replaying from predictions cannot reproduce a vendor's response generation. Live requests may incur charges and are separate from all commands above. Preserve the recorded outputs when conducting any new run. Save model IDs, provider, UTC timestamps, full prompt configuration, per-attempt responses, retry status and parsing decisions with secrets removed.

## Review status

This is a working draft. Before external submission, the authors should review the credit line, acknowledgments, methods, model provenance and AI disclosure. The data support institutional role prediction in two samples. They cannot determine which inputs earlier human evaluators saw, establish a training cutoff for every system or measure a person's general influence.
