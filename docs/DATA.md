# Data: the ICSI-rebuilt snippet set

`data/icsi_rebuilt_snippets.jsonl` holds 150 short professor and non-professor exchanges from the ICSI Meeting Corpus, each at three context lengths. It is built by `scripts/build_dataset.py` from public sources only, and the build is deterministic: `python3 scripts/build_dataset.py --check` rebuilds it and compares it byte for byte with the committed file.

## Sources

| File | What it provides | Where it comes from |
| --- | --- | --- |
| `meeting.csv` | The 151 released snippets (`conversation`) and their labels (`power`) | [kandicew/social-reasoning](https://github.com/kandicew/social-reasoning), commit `fed11b69765b4a398ce4a985adedfb65ec3098ab`, `data/meeting.csv` |
| `icsi_mrt.zip` | Original MRT transcripts: one `<Segment>` per utterance with start time, participant ID and text | [ICSI_original_transcripts.zip](https://groups.inf.ed.ac.uk/ami/ICSICorpusAnnotations/ICSI_original_transcripts.zip) |
| `icsi_core_nxt.zip` | `ICSI/speakers.xml`: education level of each participant | [ICSI_core_NXT.zip](https://groups.inf.ed.ac.uk/ami/ICSICorpusAnnotations/ICSI_core_NXT.zip) |

`python3 scripts/get_sources.py` fetches these (and the two other released files used by the analysis) into `sources/`, which is ignored by git, and verifies each by SHA-256.

## How the two sources are combined

1. **Parse the corpus.** Every MRT transcript (75 meetings) is read in file order. A segment is kept if it has a participant ID and at least one word after markup such as `<VocalSound/>`, `<Comment/>` and `<Pause/>` is removed and whitespace is collapsed. This gives 108,975 segments.
2. **Locate each released snippet.** The non-empty lines of a released snippet, with the `A:` / `B:` prefixes removed, must equal a run of consecutive segment texts in one meeting. All 151 snippets are found, each in exactly one place. This step uses only the released text, never its labels.
3. **Speakers and labels.** Speakers are the participant IDs of the located segments. The professor is the participant whose `education` field in `speakers.xml` is `Professor`. A snippet is kept if it has exactly one professor and at least two speakers; this drops one snippet, leaving 150.
4. **Letters.** Where the released file's letters map one-to-one onto the two participants (reading each letter as the speaker of the last line of its turns), that mapping is kept, so labels remain comparable with the released file: 128 snippets. For the other 22, the first of the two speakers to talk is A. Any further participant is C, D, and so on (three snippets have a third speaker).
5. **Turns and context.** Consecutive segments by the same participant are merged into one turn. Each snippet is rendered at three windows: its own segments, and 15 or 60 additional corpus segments on each side (clipped at meeting boundaries).

## How the released text relates to the corpus

Step 2 gives, for every line of every released snippet, the ICSI participant who said it. Comparing that with the letters the lines are displayed under:

- **No assignment needed.** In 139 of the 151 released excerpts, at least one displayed turn contains lines from multiple corpus participant IDs. Overall 326/906 displayed turns are mixed. Even allowing the participant to change every turn leaves 903 of 15,655 words in conflict.
- **Best possible letter assignment.** For 147 two-person excerpts, sum the smaller word cost of the two bijections in each excerpt. At least 4,191/15,043 words (27.9%) conflict. This mapping is allowed to invalidate the key.
- **Turn endings.** For 128 excerpts the people speaking at the ends of A and B turns identify two consistent, different participants. The key selects the professor in 128/128. Under that assignment 7,596 of 13,185 words (57.6%) conflict, with at least one conflict in 121/128. This set includes three excerpts with a third speaker. Of the 23 remaining excerpts, one is a monologue and 22 require reassignment.

The released cache contains the same conversation and key as each of the 151 CSV rows. Exact binary optimization on that cache recovers 82 correct (54.3%). This cannot establish what human judges saw or verify individual historical outputs under the original relaxed solver. We cannot identify the process that produced the mismatches.

Run `python scripts/paper_results.py` for the [bounds and individual counts](../results/paper/estimates.json) and `python scripts/check_against_released.py --show 0` after obtaining the pinned sources to inspect the Bro025 example. The rebuilt set uses turn endings where possible. Overall 142/150 labels retain the released letter.

The [extra ICSI windows](../data/icsi_transfer.csv) use buffer sizes of 0, 15 and 60 nonempty corpus segments around every original span. The [source script](../scripts/icsi_transfer.py) greedily scans eligible six-turn exchanges at each buffer independently. Differences are professor minus other participant. Within each buffer accepted windows never overlap. The 60-segment sample is the main sensitivity check. It has 1,166 windows in 61 meetings with just five professors. Of these, 220 windows come from 16 meetings outside the released set.

### Independent reconstruction

A second search using an XML tree and a rare-line index finds all 151 locations uniquely. The two methods agree on all 1,881 distinct segment assignments and recover 326 mixed displayed turns. Run `python scripts/independent_icsi.py` after downloading the source archives to verify [the record of all comparisons](../data/icsi_xml_check.jsonl). The search uses neither the answer key nor the previous alignment. This check depends on the same corpus annotations.

### Per-snippet differences

`data/released_vs_rebuilt.csv` (written by `scripts/data_differences.py`, and printed as the report's appendix) has one row per released snippet:

| Column | Meaning |
| --- | --- |
| `id` | Row index in the released `meeting.csv` |
| `meeting`, `start` | ICSI meeting ID and start time in seconds of the first corpus segment |
| `segments`, `words` | Corpus segments and words in the snippet |
| `speakers` | Distinct corpus participants in the snippet |
| `misplaced` | Words displayed under the other participant's letter under reading 1; empty when the letters do not map one-to-one |
| `released` | The released label |
| `rebuilt` | The professor's letter in the rebuilt set; empty if the snippet was dropped |
| `letters` | `kept` or `reassigned` (step 4) |
| `note` | Why a snippet was reassigned or dropped |

Totals: 150 of 151 snippets are in the rebuilt set; letters are kept in 128 and reassigned in 22; the label differs from the released one in 8; one snippet has a single participant and is dropped. Of the 128 with a one-to-one mapping, 121 have at least one misplaced word and 7 have none; the median share of misplaced words is 55%.

## Schema

One JSON object per line:

| Field | Meaning |
| --- | --- |
| `id` | Row index of the snippet in the released `meeting.csv` (as a string) |
| `meeting` | ICSI meeting ID, for example `Bro025` |
| `start_time` | Start time in seconds of the first segment, as given in the MRT file |
| `n_segments` | Number of corpus segments the snippet spans |
| `speakers` | Letter to ICSI participant ID, for example `{"A": "mn007", "B": "me013"}` |
| `professor` | The gold label: the letter of the professor |
| `released_label` | The `power` value for this row in the released file |
| `letters_from_released` | `true` if the letters follow the released mapping (step 4) |
| `turns_same_span` | Turns over the snippet's own segments: `[{"speaker": "B", "text": "..."}, ...]` |
| `turns_pm15`, `turns_pm60` | Turns with 15 or 60 extra segments on each side |

## Counts

- 150 snippets from 45 meetings; the professor is A in 85 (56.7%).
- 142 labels equal the released label; 8 differ.
- Four professors appear; one is the professor in 110 snippets.
- The other focal speaker's education in `speakers.xml` is PhD in 117 snippets, Grad in 30 and Postdoc in 3.

## Licence

The ICSI Meeting Corpus and its annotations are distributed under CC BY 4.0. The rebuilt snippets are derived from that corpus (Janin et al., 2003, *The ICSI Meeting Corpus*, ICASSP). The released `meeting.csv` belongs to its authors and is downloaded at build time, not redistributed here.

## Checking a snippet by hand

`python3 scripts/check_against_released.py --show 0` prints a released snippet line by line next to the corpus participant and role for each line, with the meeting ID and the line number in the `.mrt` file, so any row can be checked against the raw transcript.
