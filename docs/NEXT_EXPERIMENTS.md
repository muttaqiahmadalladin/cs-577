# Experiments worth running next

The model-free follow-up on the later Court session and the independent XML reconstruction are complete. The remaining model runs are proposals. No new model outputs have been collected. On previously examined data, label further analyses exploratory.

## Pending before main-conference review

The [NAACL 2027 call](https://2027.naacl.org/calls/main_conference_papers/) requires ARR reviews and a meta-review from October 2026 or earlier for the December 23 commitment. For a fresh submission the next target is [ACL 2027](https://2027.aclweb.org/calls/main/). ACL considers papers for Findings automatically. Check [ARR dates](https://aclrollingreview.org/dates) and [policies](https://aclrollingreview.org/cfp) before acting. Dates below are Anywhere on Earth.

- [ ] **Settle review coverage first.** Confirm a qualified service contributor, their consent, the two-submission limit and registration. A nonauthor familiar with the work can serve if they endorse it and agree to the duties. Papers without qualifying service coverage enter a capacity lottery. Have every author check their OpenReview profile and ORCID now.
- [ ] **Get coauthor approval** for the submission, venue, author order, disclosures and artifacts. Avoid simultaneous submission to an archival workshop during ARR review. The [NAACL Student Research Workshop](https://naacl27-srw.github.io/) is an alternative with a January 11, 2027 deadline and a student-status requirement.
- [ ] **Compare the original AD3 relaxation with exact binary optimization** on identical cached inputs. Record fractional solutions, solver settings, ties and per-ID disagreements. If the original solver cannot be reproduced, retain the binary scope of the proof. Matching 82/151 alone cannot establish agreement on individual decisions.
- [ ] **Repeat the later-session source check** with the pinned PDF extractor using [the instructions](COURT_FOLLOWUP.md). Preserve any discrepancy. The indexed-text analysis and historical calibration are complete.
- [ ] **Prepare an anonymous supplement.** Inspect paths, logs, metadata, citations and redistribution rights. The public repository ZIP and Git history identify the authors.
- [x] **Check manuscript layout.** Run `python scripts/build_arr_preview.py` from the root with Tectonic and the paper dependencies. The same manuscript builds to `work/acl-review.pdf` with line numbers, two-column appendix prose and full-width tables. The conclusion and limitations fit on page 8, with references on page 9. Recheck after revisions. The named paper stays unchanged.
- [ ] **If approved, submit to January ARR by January 4, 2027.** Finish the Responsible NLP checklist and applicable registration forms by January 6. After feedback, decide whether to commit to ACL by March 15 or revise for another cycle. The build commands submit nothing.

### Statistical claims for review

Lead with the speaker audit. On 128 matched excerpts, the Jev role prompt gains 21.1 points [9.7, 32.6]. The prompts differ and the six-turn subset is less precise. Across the four full-graph versus direct comparisons, estimates range from −4.0 to +2.0 points and all 95% paired intervals include zero. Practical equivalence requires a justified margin and adequate precision.

The [published human study](https://aclanthology.org/2025.naacl-short.72/) distinguishes adjudicated accuracy from inter-judge agreement. For a new comparison obtain permission, then match IDs, rendered transcript hashes, speaker letters, keys, question wording and response options. Record pseudonymous annotator IDs, votes and adjudication. Distinguish individual from panel accuracy. Compare model and panel answers on common items by resampling whole meetings in pairs. Account for repeated judges when generalizing over annotators. Without those data, omit the human comparison. It is optional for the audit.

One check on a broader claim of no differences is the saved Sonnet versus Llama contrast of 12.0 points [3.1, 21.3] on 150 rebuilt excerpts. This selected comparison is exploratory, unadjusted for multiplicity and confounded by prompt format. It cannot establish a model-family ranking. Recompute from the project root with

```bash
PYTHONPATH=scripts python - <<'PY'
import csv, json
from paper_results import compare
with open("data/icsi_rebuilt_snippets.jsonl") as f:
    docs = list(map(json.loads, f))
with open("results/paper/meetings.csv") as f:
    records = list(csv.DictReader(f))
def predictions(key):
    return {r["id"]: r[key] for r in records}
print(compare(docs, predictions("sonnet"), predictions("llama")))
PY
```

## 1. Completed model-free experiments

The question rule fixed in commit `7c8173e` got 228/241 in eight later Court cases, with a paired advantage of 11.6 percentage points over first speaker. The [follow-up record](COURT_FOLLOWUP.md) explains the indexed extraction, the unrun direct PDF parser check, and how to repeat both. The original plan is preserved at `git show 7c8173e:docs/NEXT_EXPERIMENTS.md`.

A second implementation reconstructed every original meeting excerpt. All 1,881 assignments matched the first parser. The [per-excerpt record](../data/icsi_xml_check.jsonl) includes failures of the turn-ending mapping as well as its successes.

A second human reader could independently inspect the first, middle and last eligible exchange in each later case, with predictions hidden. The available checks are computational. Keep any adjudication and disagreements separate from the fixed result.

## 2. Separate the graph from the cost of generating arguments

For a claim about the effect of the graph on Llama, use the same checkpoint for every primary arm. The historical Llama-3.3-70B direct output came from a batch, so a new single-item graph needs a new single-item baseline. Compare transcript hashes and labels before comparing with another team's 147 examples. Matching sample sizes alone is insufficient.

1. Select the 147 two-person rebuilt meetings in [the dataset](../data/icsi_rebuilt_snippets.jsonl). Keep the other three as a separately reported diagnostic. Freeze a dated run manifest before collecting outputs. Use the same speaker letters, input text, power question, checkpoint and decoding settings in every arm. Hide meeting, role and original row identifiers from the model.
2. Ask for one direct answer. In another arm give the same model a second pass to reconsider its own answer. Give it the same total generation allowance as the argument arm, and log actual tokens, requests, latency and costs. A matched cap alone does not guarantee equal spending.
3. Generate one fixed argument set per item. Ask the same model to decide from that set in plain text. Score the identical arguments once, then compute R, R plus relations, R plus rebuttals, and full aggregation. The most informative comparison is **full graph versus plain-text judgment of the same arguments**. Also show full versus direct, full versus second pass, and the two component contrasts. Separate a fixed external scorer from self-scoring.
4. Keep paired outcomes per excerpt and resample meetings. Use absolute differences in percentage points, gains, losses and all ties. If comparing checkpoint sizes, choose both in advance and estimate the difference in their paired gains on common IDs. Run and disclose all planned checkpoints. Publish null findings, errors and incomplete arms too.

The [historical generator](../scripts/wu_pipeline.py) illustrates the multi-request prompts. Its 36 generation requests per item would require 5,292 requests for 147 items before direct answers or scoring. Start with a separate engineering pilot outside the target set. Never overwrite the historical result directories. A single-pass generator is a different experiment and should be labeled accordingly.

## 3. Measure edit effects above ordinary repeat variability

Use the same model snapshot for every condition. For each of 263 Court test items collect three unchanged and three label-swapped single-item judgments in randomized order, for 1,578 judgments before retries. Preserve the person represented by each letter and map swapped predictions back. Compare the mean of the nine cross-condition disagreement indicators per item with the mean of its six distinct within-condition pair indicators. Aggregate those differences by resampling cases, keeping all repetitions of each item together. Report missing pairs and first-attempt parse failures. This distinguishes instability under an edit from baseline variability. It does not imply why individual predictions changed.

## 4. Obtain an independent human reading

Have someone who did not write the extraction code recover public participant IDs independently from the XML. Include all 23 failed mapping cases, plus a seeded sample of 30 matched cases. Blind the checker to the answer key and the reported error totals until the alignment is complete. Compare location, turn boundaries, mixed-turn status and the best-bijection word cost. Publish the full discrepancy log, including zero discrepancies. No language model is needed.

## Minimum record for every model call

Keep the exact model and provider revision, timestamps in UTC, prompt template and rendered prompt digest, input hash, opaque item ID, arm, repeat, decoding values, server fingerprint if available, request order, token usage, raw response, parsed choice, error and retry chain. Keep credentials out of the archive. Report both completion rate and accuracy with failures counted as incorrect, then paired complete-case accuracy as a sensitivity analysis. Use missing markers for unavailable metadata. Preserve dated plans alongside results.
