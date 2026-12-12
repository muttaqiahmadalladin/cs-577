# Replaying the speaker audit and role prediction experiments

Unzip the supplement and run these commands from its root. Use Python 3.12 and NumPy 1.26.4. Installing NumPy needs a local wheel or a package index. The analysis runs offline using CPU only.

```bash
python3.12 -m pip install -r requirements.txt
python3.12 scripts/paper_results.py
```

The program checks four computed files byte for byte and prints the matched meeting and later Court comparisons. It stops on a discrepancy. To check the entire extracted archive on macOS or Linux, run `shasum -a 256 -c SHA256SUMS`.

## Where to look

| Question | Data and implementation |
| --- | --- |
| Which turns contain multiple speakers? | `data/icsi_audit_inputs.jsonl` contains displayed letters, corpus participant IDs, word counts, ending speakers and projected scores from Wu et al. (2025). See `attribution` in `scripts/paper_checks.py` and the independent alignment record in `data/icsi_xml_check.jsonl`. |
| What changes for the same 128 items? | See `audit` and `compare` in `scripts/paper_results.py`. Restrict `data/released_vs_rebuilt.csv` to `letters=kept` before pairing old and rebuilt choices. ID 52 has no rebuilt counterpart. |
| Which cues transfer? | See `results/paper/meetings.csv` and `court.csv` for per-item predictions. Use the Court test split for the initial comparison. `data/icsi_transfer.csv` stores counts for three exclusion distances. `data/court_followup/cues.jsonl` supplies the independent eight-case evaluation. |
| Does each graph component change decisions? | `scripts/paper_graph.py` implements the binary optimizer. In `scripts/paper_checks.py`, `ablate` varies relation weights and rebuttal assignments. Inspect `ablations` in `results/paper/estimates.json`. |
| Where are the tables? | `report/paper/numbers.tex` holds the computed table rows and figure coordinates. `results/paper/estimates.json` has the detailed estimates. The CSV files record paired choices, including label swaps mapped back to the original letters. |

The unit is an excerpt. Paired bootstrap intervals resample whole meetings or cases, ordered by ID, using 10,000 draws and seed 2026. The historical field `professor` records the target letter, including the Justice in Court. In the turn records `w` counts whitespace-delimited words, `q` counts question marks, and `marker` flags a masking token. The `unchanged` flag compares standard and strict text before scoring. The `literal` flag records whether a trimmed response was exactly A or B.

## Scope of verification

The replay starts from numeric turn summaries, archived model choices and scores. It excludes transcript text, generated arguments, credentials and raw free-form responses. It verifies the calculations conditional on these inputs. It cannot regenerate hosted model calls, recover unavailable deployment details or independently establish when the follow-up rule was chosen.

The separate `extraction/scripts` folder documents how the original text was processed. It contains source URLs and checksums for the ICSI Meeting Corpus, the released benchmark, and the initial U.S. Supreme Court PDFs. The later sample uses line-indexed official PDF text. Its docket URLs, normalized line hashes and calibration results are in `data/court_followup/manifest.json`. Repeating extraction requires the external sources, the corresponding parser inputs and pypdf 6.4.0 for direct PDF parsing. The later direct PDF comparison remains open. The extraction programs are for reference and are never executed by the offline verifier.
