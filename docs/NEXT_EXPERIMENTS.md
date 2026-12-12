# Experiments worth running next

These are proposals. The [paper](../report/paper/paper.pdf) contains no scores from the eight later cases or from a Llama graph. The existing data have already been inspected. Label analyses on them as exploratory.

## 1. Check the question rule in an entire later Court session

This is the first run to do. It costs no model tokens. The headline 247/263 used a fallback chosen after inspecting ten test dockets. The strongest check is to predict without another choice of fallback.

The [official transcript list](https://www.supremecourt.gov/oral_arguments/argument_transcript/2026) lists eight cases from November 30 through December 9, 2026. The [runner](../scripts/court_holdout.py) fixes all eight filenames. They have no docket overlap with the original 13. It uses the existing extraction, masking and eligibility functions, assigns every later case to evaluation and makes no calls to model services.

From the repository root, in the Python 3.12 environment described in [PAPER.md](PAPER.md), run

```bash
python scripts/court_holdout.py --download
python scripts/court_holdout.py
```

The first run downloads official PDFs to `sources/court_holdout/` and records their hashes, code hashes and parser version in `work/court_holdout/lock.json` before scoring. The second compares with the first using the local files. The output includes raw and masked excerpts, leakage counts, per-ID predictions, per-docket counts and paired estimates. Preserve the entire directory including the first lock. If a source changes, keep the first version and report the revision separately. Any missing case, flagged name in the evaluated text, or extraction failure needs to be documented before interpreting the result. Do not silently drop an inconvenient docket.

**Primary contrast.** Predict the speaker with more literal question marks, using the first speaker on ties. Subtract first-speaker accuracy on the same excerpts. Report both counts, the paired difference, corrections and new errors, and a 10,000-draw case bootstrap interval (seed 2026). Show all eight dockets. Secondary outcomes are word count with A ties, question ties and the fraction of word/question conflicts in which the question rule picks the Justice. Retain ambiguous and nonalternating exchanges under the existing eligibility rules. Case diversity is limited and Justices recur.

**Quality check.** Before relying on any new scores, have a second reader independently mark the role and turn boundaries in the first, middle and last eligible excerpt of each docket from the original PDF. Keep their labels, disagreements, exclusion reasons and adjudications. Record any protocol changes separately.

## 2. Separate the graph from the cost of generating arguments

For a claim about the effect of the graph on Llama, use the same checkpoint for every primary arm. The historical Llama-3.3-70B direct output came from a batch, so a new single-item graph needs a new single-item baseline. Compare transcript hashes and labels before comparing with another team's 147 examples. Matching sample sizes alone is insufficient.

1. Select the 147 two-person rebuilt meetings in [the dataset](../data/icsi_rebuilt_snippets.jsonl). Keep the other three as a separately reported diagnostic. Freeze a dated run manifest before collecting outputs. Use the same speaker letters, input text, power question, checkpoint and decoding settings in every arm. Hide meeting, role and original row identifiers from the model.
2. Ask for one direct answer. In another arm give the same model a second pass to reconsider its own answer. Give it the same total generation allowance as the argument arm, and log actual tokens, requests, latency and costs. A matched cap alone does not guarantee equal spending.
3. Generate one fixed argument set per item. Ask the same model to decide from that set in plain text. Score the identical arguments once, then compute R, R plus relations, R plus rebuttals, and full aggregation. The most informative comparison is **full graph versus plain-text judgment of the same arguments**. Also show full versus direct, full versus second pass, and the two component contrasts. Separate a fixed external scorer from self-scoring.
4. Keep paired outcomes per excerpt and resample meetings. Use absolute differences in percentage points, gains, losses and all ties. If comparing checkpoint sizes, choose both in advance and estimate the difference in their paired gains on common IDs. Run and disclose all planned checkpoints. Publish null findings, errors and incomplete arms too.

The [historical generator](../scripts/wu_pipeline.py) illustrates the multi-request prompts. Its 36 generation requests per item would require 5,292 requests for 147 items before direct answers or scoring. Start with a separate engineering pilot outside the target set. Never overwrite the historical result directories. A single-pass generator is a different experiment and should be labeled accordingly.

## 3. Measure edit effects above ordinary repeat variability

Use the same model snapshot for every condition. For each of 263 Court test items collect three unchanged and three label-swapped single-item judgments in randomized order, for 1,578 judgments before retries. Preserve the person represented by each letter and map swapped predictions back. Compare the mean of the nine cross-condition disagreement indicators per item with the mean of its six distinct within-condition pair indicators. Aggregate those differences by resampling cases, keeping all repetitions of each item together. Report missing pairs and first-attempt parse failures. This distinguishes instability under an edit from baseline variability. It does not imply why individual predictions changed.

## 4. Validate the attribution audit independently

Have someone who did not write the extraction code recover public participant IDs independently from the XML. Include all 23 failed mapping cases, plus a seeded sample of 30 matched cases. Blind the checker to the answer key and the reported error totals until the alignment is complete. Compare location, turn boundaries, mixed-turn status and the best-bijection word cost. Publish the full discrepancy log, including zero discrepancies. No language model is needed.

## Minimum record for every model call

Keep the exact model and provider revision, timestamps in UTC, prompt template and rendered prompt digest, input hash, opaque item ID, arm, repeat, decoding values, server fingerprint if available, request order, token usage, raw response, parsed choice, error and retry chain. Keep credentials out of the archive. Report both completion rate and accuracy with failures counted as incorrect, then paired complete-case accuracy as a sensitivity analysis. Use missing markers for unavailable metadata. Preserve dated plans alongside results.
