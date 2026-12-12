# Additional sensitivity analyses

These are exploratory checks designed after inspection of the main results. They are not registered tests. No new model responses will be collected. Keep every condition.

1. For two-person excerpts, minimize the number of misplaced words over the two possible global letter assignments, even if a swap invalidates the key. For all 151 excerpts count mixed turns and the minimum cost of assigning one participant per displayed turn independently.
2. Shift the start in all three adjacent four-turn windows of strictly alternating six-turn dyads. Show coverage, accuracy and the intersection with no question ties across all three windows. The windows overlap, so treat the parent as the observation.
3. Outside the benchmark, merge consecutive equal speaker IDs into turns in each ICSI meeting. Greedily take earliest disjoint runs of six consecutive turns with two known participants, exactly one professor, and at least 40 whitespace tokens. Exclude any segment in the 151 released spans with 60 extra segments on each side. As sensitivity checks, independently repeat at 0 and 15 extra segments. Count words and question marks, give ties half credit, and report disagreements. Participants and meetings may recur. This is a check within the same source corpus.
4. Within each writer and scorer pair, compare reasons alone, reasons with relations, reasons with rebuttals, and the full model. Multiply contradiction penalties by 0, 1, 2, 5, 10 and 20 with all other scores held fixed. Retain every setting. For a new exact tie keep the unpenalized winner and disclose the tie. Report newly correct and newly wrong answers. Certify stability when the unpenalized winner's lead exceeds the cost of keeping its current solution. Check the certificate against enumeration.


## Follow-up after the four checks

The penalty sweep showed that most decisions were insensitive to contradictions. To ask whether the pairing of evidence matters, permute the three existing rebuttal weights among the three reasons for each speaker and aspect, independently across the eight groups. Hold reason weights, within-reason-pair penalties and text fixed. Evaluate both the full model and the model with no relations. Compute the exact minimum and maximum winning margins over the Cartesian product and distinguish a possible flip from a possible tie. This tests numerical dependence on the pairing of scores. It does not rescore new reason/rebuttal texts or establish their semantic quality. This analysis was added after the sweep, before computing these extrema.
