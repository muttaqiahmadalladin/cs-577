# Later Court session

The [official transcript list](https://www.supremecourt.gov/oral_arguments/argument_transcript/2026) identifies eight cases heard November 30 through December 9, 2026. All eight enter this analysis. Commit `7c8173e` recorded the dockets, eligibility rules, fallback, and primary comparison before scoring. The earlier ten test cases informed the choice of fallback. Treat the new result as a time-separated evaluation within the same Court. No formal preregistration, fresh model calls or independent human annotation were involved.

## Result

Predict the speaker with more literal question marks, choosing the first speaker on ties. The comparator always chooses the first speaker. We kept the original turn-selection and masking code. The initial masked and raw text scores for the primary contrast agree.

| Measure | Result |
| --- | ---: |
| Q then first | 228/241 (94.6%) |
| First | 200/241 (83.0%) |
| Corrections / new errors | 31 / 3 |
| Difference in percentage points | +11.6 [8.5, 14.7] |
| Dockets with a positive paired difference | 8/8 |
| Q correct where counts differ | 202/205 |
| First correct where Q ties | 26/36 |
| Q correct where question and word counts disagree | 110/111 |
| More words, A on ties | 107/241 |

The primary interval resamples eight whole cases with replacement 10,000 times using seed 2026, summing counts within each draw. Justices recur. The interval cannot account for dependence across dockets from common speakers. The exploratory leave-one-case-out gains range from 10.7 to 12.6 points. In 24 disagreements where the speaker with more questions also spoke second, that speaker was the Justice 23 times. The one incorrect cue-conflict choice was `scotus-25-840-0625`. The overlapping four-turn checks in Appendix F use the parent excerpt as their unit.

## Offline check

Install the [paper dependencies](../requirements-paper.txt). Run from the checkout root.

```bash
python scripts/paper_results.py
python -m unittest discover -s tests -q
```

[Per-turn counts](../data/court_followup/cues.jsonl) record each masked turn as speaker, whitespace word count and question-mark count. `turn_index` is a zero-based half-open interval in the original turn list. The historical schema uses `professor` for the Justice's letter. The script independently recomputes the decisions from these counts and checks against the [text scorer's record](../data/court_followup/locked_scores.json), including IDs, gold labels, ties, signed gaps, per-case summaries and paired intervals. [The manuscript results](../results/paper/estimates.json) include the leave-one-case-out estimates and all three window positions.

## Source extraction and deviations from the plan

Direct PDF downloads were unavailable in the execution environment. We retrieved the line-indexed text of the official PDF links instead. The [manifest](../data/court_followup/manifest.json) records each URL, date, SHA-256 digest of the cleaned input lines, and mask checks. These digests refer to text, not PDF bytes. The public package contains derived counts, not the full indexed transcript text.

We removed page furniture and line numbers and inspected displaced fragments against the page images. The adapter restores their reading order on PDF indices 41 and 76 of 25-183 and 18, 91 and 137 of 25-840. It also restores hyphens at encoded line breaks. We used the existing code for parsing turns, detecting roles, applying eligibility filters, assigning letters and masking. All six evaluated mask checks passed. Residual identity clues remain possible.

On the earlier 13 cases the alternate route recovered the same 333 IDs, turn boundaries, speakers and roles. Per-turn text matched after removing whitespace. Spacing differed on 112 excerpts. The signed word gap changed numerically on 107 excerpts, with no changes to word direction, ties or question-count gaps. Word-based secondary results for later cases may be sensitive to future PDF extraction changes.

For a reconstruction from the same indexed source, place each file in `sources/court_lines/<official filename>.json`. The JSON object maps consecutive zero-based PDF page indices, including the cover, to arrays of trimmed nonempty lines in reading order through the closing parenthetical. Keep the title line, printed page number, numbered gutter and reporter footer. Run `python scripts/court_indexed.py` to verify the three committed outputs. `--write` is reserved for an intentional regeneration.

## Cross-check using PDF bytes

The following separate path still needs network access and `pypdf==6.4.0`. It is also included in the repository's existing Court verification workflow. A passing offline replay does not establish that these PDF checks passed.

```bash
python scripts/court_holdout.py --download
python scripts/court_indexed.py --compare-pdf
```

The first command saves fresh PDF hashes and the extraction environment to `work/court_holdout/lock.json` before scoring. The second compares the PDF run to the indexed result, checking IDs, roles, choices, question gaps, word-count directions including ties, and totals. Record any discrepancy, including changes to the Court's provisional transcripts. Keep the original results intact.
