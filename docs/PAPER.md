# Reproducing the working paper

[Short paper and appendix](../report/paper/paper.pdf) · [Method and results](../report/paper/paper.tex) · [Complete estimates](../results/paper/estimates.json)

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

The first command after installation reads 209 inputs, reruns the analysis and compares five generated files byte for byte. The second independently verifies the batch summary, including A/B swaps, and stops on missing, invalid or duplicate predictions. The tests check the extraction constraints, repeat controls, optimizer, metric definitions and headline counts. The tests include checks on the compiled PDF, paired swaps, tie policies, graph ablations, speaker attribution and the separate follow-up scorer. A failing check should be investigated before any regeneration.

| Output | What it records |
| --- | --- |
| [meetings.csv](../results/paper/meetings.csv) | Answer key, cluster, rule and system choices, released comparisons and all graph decisions for retained meeting excerpts. |
| [court.csv](../results/paper/court.csv) | Case, split, key, signed cue gaps, predictions and both masking conditions. |
| [estimates.json](../results/paper/estimates.json) | Paired results, intervals, confusion metrics, leave-one-speaker-out counts, subgroup checks, perturbations and graph comparisons. |
| [inputs.sha256](../results/paper/inputs.sha256) | SHA-256 digests of analysis inputs. Use `shasum -a 256 -c results/paper/inputs.sha256` as a quick integrity check. |
| [numbers.tex](../report/paper/numbers.tex) | Main results tables, appendix tables, cue figure coordinates and audit macros. The worked example, mapping bound and graph summary are typeset in the short paper. |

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
python scripts/icsi_transfer.py
python scripts/independent_icsi.py
python scripts/paper_results.py --solver
python scripts/analyze.py --check
```

The [source list](../scripts/get_sources.py) pins the original study to `fed11b69765b4a398ce4a985adedfb65ec3098ab` plus the ICSI MRT and metadata archives. The builder locates each excerpt by normalized text and creates the local `work/` records. Use the provided restricted cache converter only with the verified input. The projection check compares the original cache with the CSV, checks the topology and regenerates [the numeric audit input](../data/icsi_audit_inputs.jsonl). Each row holds a label, segment-level displayed letter, participant ID, word count, turn-ending mapping, education metadata and eight graph groups. Each group stores three weighted margins and three relation penalties.

The solver check compares the enumerator against PuLP/CBC separately for 151 original decisions and 150 rebuilt excerpts × 4 pipelines × 4 combinations of rebuttals and relations. All 2,551 must agree. The solver check excludes the extra penalty scales and reassignment tests. The published AD3 method uses a relaxation, so the binary comparison verifies our implementation only. The repeated-edge variant is a sensitivity analysis. The final command checks 60 legacy results. [Meeting data notes](DATA.md) describe the original corpus, transformations and attribution.

The second [ICSI source check](../scripts/independent_icsi.py) reads XML with ElementTree and locates each excerpt via its rarest line. It compares speaker assignments and locations only after the independent search. The [151-row log](../data/icsi_xml_check.jsonl) records every row, including the dropped monologue. Use `--write` only to regenerate it intentionally. This checks software agreement, without another human annotator.

### Court

The first 13 cases and the later eight are distinct samples. Follow [the later-session instructions](COURT_FOLLOWUP.md) for the 241 additional excerpts and the optional PDF-parser comparison. The command below covers only the first 13.

```bash
python scripts/build_scotus_dataset.py --download --check
```

This compares the two JSONL files and manifest against a reconstruction from the 13 official PDFs. It requires `pypdf==6.4.0` for exact extraction. For a machine without download access, prepopulate `sources/scotus_ot2026/` with files named as in the [manifest](../data/scotus_ot2026/manifest.json), then omit `--download`. The script checks each digest, six classes of masking patterns and byte equality. A clean pattern scan cannot exclude all identifying or procedural cues.

The offline analysis checks the stored raw and masked data digests even without those PDFs. It rerenders the strict variant from the saved script and checks equality of the GLM prompts. This tests the reconstructed input text. It cannot establish identical server state, model deployments or hidden instructions.

## 3. Rebuild the paper

Use Tectonic 0.16.9 from the paper directory with access to its TeX bundle on first use. To intentionally refresh generated results after a reviewed change, first run `python scripts/paper_results.py --write` at the root. Inspect the Git diff and run the default check again. The optional `python scripts/paper_graph.py --write` refreshes the source projection only after Step 2.

```bash
cd report/paper
tectonic paper.tex
```

This branch contains the short version. Four pages of main text are followed by the references on page 5 and a one-page graph appendix on page 6. See the [NAACL 2027 SRW rules](https://naacl27-srw.github.io/). Build the anonymous version from the same source using `python scripts/build_arr_preview.py` in the repository root. This writes `work/srw-short-review.pdf`, checks author anonymization and verifies pagination. Run `python scripts/package_review.py` for the offline replay ZIP. Both lengths share the full analysis, including additional diagnostics beyond the short paper. See the [submission checklist](NEXT_EXPERIMENTS.md#naacl-2027-student-research-workshop). PDF bytes can vary between TeX installations. Tests check the PDF contents and layout separately from the byte checks on numeric files.

## Where to check each finding

All keys below refer to [estimates.json](../results/paper/estimates.json). The analysis is exploratory. The ten cases labeled test have been inspected. The original direct prompts and predictions are unchanged.

| Paper result | Audit path |
| --- | --- |
| Figure 1 and Table 1 | `audit`, `original_window` and `paired`. The turn-ending mapping is inferred from the text before checking the answer. The Jev comparison has 42 gains and 15 losses. |
| Figure 2 | `contrasts` → `conflict` counts **choices** for the person with more question marks. `cue_diagnostics` → `conflict` counts **correct answers**. The distinction matters for both exceptions on Court test. |
| Table 2 | `scores` includes per-class precision and recall, macro F1, balanced accuracy, MCC, and the dev partition. `word_split` gives direct results for professors who speak more or less. |
| Table 3 | `cue_diagnostics` → `tie_rules` reports all four fallbacks and paired contrasts. `by_cluster` and `conflict_by_cluster` give the individual docket and meeting counts. |
| Tables 4 and 5 | `arms` covers all 30 conditions. `cue_diagnostics` → `swap` splits each comparison into correct twice, gained, lost and wrong twice. Each CSV column ending in `_swap` already maps the answer back to the original speaker. |
| Table 6 | `repeat` separates identical from changed reconstructed inputs. `strict_glm` restricts to literal A or B outputs. |
| Table 7 | `graphs` includes all four writer and scorer pairs. `word_strata` contains graph and direct accuracy differences by professor speaking volume. `direct_to_full` and `rr_to_full` report gains and losses. |
| Tables 8–10 | `attribution` gives per-excerpt costs under each mapping. `positions` keeps the three overlapping four-turn windows under each parent ID. `transfer` includes the 60-segment analysis, alternate buffers, professor breakdown and meetings missing from the original benchmark. |
| Tables 11–16 | `contrasts`, `scores`, `word_split`, `cue_diagnostics` and `repeat` contain class-level and docket-level checks. |
| Tables 17–20 | `ablations` contains the factorial comparison, penalty scales, all per-ID certificates and exact extrema for reassigned rebuttal weights. The three decisions at scale 1 are tested by ID and margin. |
| Table 21 | `gradual` gives all 24 alternate updates in column order. |

The [later-session cue counts](../data/court_followup/cues.jsonl) reproduce Table 22 under `followup`. The offline script recomputes results from individual turns and verifies every answer and score against the locked text scorer. The raw extraction comparison, role audit and details of the second alignment are in Appendix F. The key `xml_check` records aggregate agreement with the separate XML implementation.

### New sensitivity analyses

[The plan](SENSITIVITY.md) records which checks followed inspection of the main results. Commit `bcfb0d9` recorded the initial analyses. Commit `6a4e8ca` added the score reassignment analysis after the scale sweep. Both are exploratory. The [implementation](../scripts/paper_checks.py) evaluates every condition. The [later Court session](COURT_FOLLOWUP.md) uses a policy chosen after inspection of the earlier sample. The protocol and cases were recorded before computing the later scores.

For each pipeline, `_reasons`, `_reasons_rel`, `_rr` and the bare pipeline name in the [meeting file](../results/paper/meetings.csv) encode the four binary graph cells. The `_scale2` through `_scale20` columns change only contradiction weights. The zero and unit baselines are `_rr` and the bare name. Under `ablations` → pipeline → `details` → ID, `cost` is the old winning solution's penalty, `gap` is always absolute, and `matching` stores signed A-minus-B extrema. All ties use a tolerance of 1e-9. A tie in the main binary cells would require review. Only the fivefold sweep encounters a tie. The guaranteed stability count at the original scale is 588 of 600. All 600 include the same 150 excerpts four times.

[The supplemental meeting file](../data/icsi_transfer.csv) contains no transcript text. Compare the entire file to the original source with `python scripts/icsi_transfer.py`. The optional `--write` flag replaces it. Each interval has zero-based start and exclusive end in the ordered nonempty segment list. The validator checks source hashes and requires unique alignment for every released span. Changing the buffer triggers a new greedy scan. Never add counts across buffers.

### Tie checks

For question ties the row-level fields `q_then_A`, `q_then_B`, `q_then_word` and `q_then_first` use the indicated fallback. The word fallback chooses A for an additional tie. The analysis renders the swapped version of every input and verifies that the first-speaker fallback selects the same person under either assignment. On Court test, 26 of 31 question ties have B as the key. Selecting the higher-scoring letter after seeing results would exploit that imbalance.

### Additional aggregation results

The `gradual` array records a writer name followed by eight correct counts per writer. The first four use DF-QuAD, the next four use quadratic energy. Within each block the order is flat with prior 0.5, flat with Jev prior, grouped by aspect with prior 0.5, grouped with Jev prior. See [the formulas](../scripts/qbaf.py) and [all 24 runs](../results/qbaf_results.json). The direct Jev prior is the A score divided by the sum of the two professor scores.

### What a matched model comparison would require

The saved Llama-3.3-70B answers cover direct prediction and edits. There is no corresponding Llama graph run in this revision. Restricting to 147 meeting dyads does not establish that two reconstructions contain the same inputs. Compare ordered transcript hashes and ID-level labels before comparing scores.

For a future experiment, record the full checkpoint list, data hashes, text rendering, exact prompts, decoding settings, rules, seed, repeat count, budget and failure policy before looking at scores. Use each checkpoint for both direct and graph conditions on the same IDs. Hold the scoring protocol constant within a comparison or label changes explicitly. Preserve errors and retries and publish a row for every planned condition, including incomplete runs. Report direct and graph scores, paired gains and losses, uncertainty by meeting, and the difference between graph gains for different checkpoints. A size effect cannot be inferred from one positive result and one inconclusive result.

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
