"""Tests for the working paper. No source downloads, credentials, or live inference."""

from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from paper_graph import choice, margins
from paper_checks import ablate, pairing_bounds
from icsi_transfer import sample
from paper_results import compare, compute, lookup, signals


class TestSemantics(unittest.TestCase):
    def test_weak_winner_still_needs_one_reason(self):
        groups = [[-1, -3, -2, 0, 0, 0], [-5, -4, -2, 0, 0, 0]] * 4
        self.assertEqual(margins(groups), (-1, -2))
        self.assertEqual(choice(groups), "A")

    def test_duplicate_pair_changes_optimum(self):
        groups = [[-5, -5, -5, 0, 0, 0] for _ in range(8)]
        groups[0] = [2, -3, 2, 0, 1, 0]
        groups[1] = [3.5, -3, -3, 0, 0, 0]
        self.assertEqual(choice(groups), "A")
        self.assertEqual(choice(groups, variant=True), "B")

    def test_reassignment_matches_cartesian_search(self):
        from itertools import permutations, product

        r = [[8.25, 4, 2, 0, 0, 0], [7, 4, 3, 0, 0, 0]] + [[1, 1, 1, 0, 0, 0] for _ in range(6)]
        attacks = [[1, 5, 4], [0, 6, 3]] + [[2, 2, 2] for _ in range(6)]

        def graph(assignment, rel):
            return [
                [v[j] - a[j] for j in range(3)] + ([0.2, 0.3, 0.6] if rel else [0] * 3)
                for v, a in zip(r, assignment)
            ]

        for rel in (False, True):
            expected = []
            for x, y in product(*[permutations(v) for v in attacks[:2]]):
                a, b = margins(graph([x, y] + attacks[2:], rel))
                expected.append(a - b)
            bound = pairing_bounds(r, graph(attacks, True), rel)
            self.assertAlmostEqual(bound["min_gap"], min(expected))
            self.assertAlmostEqual(bound["max_gap"], max(expected))

    def test_stability_certificate_and_boundary(self):
        base = [[1, 1, 0, 0, 0, 0], [1.5, 0, 0, 0, 0, 0]] + [[0] * 6 for _ in range(6)]
        full = [x.copy() for x in base]
        full[0][3] = 0.25
        z = ablate(base, full)["scales"]
        self.assertTrue(z["1"]["certified"])
        self.assertFalse(z["2"]["certified"])
        self.assertTrue(z["2"]["tie"])
        self.assertEqual(z["2"]["winner"], "A")
        self.assertEqual(z["5"]["winner"], "B")

    def test_buffer_excludes_both_sides(self):
        data = [(j, "AB"[j % 2], "a b c d e f g?") for j in range(20)]
        edu = {"A": "Professor", "B": "Grad"}
        windows = list(sample("demo", data, edu, [(8, 10)], 2))
        self.assertEqual([(x[2], x[3]) for x in windows], [(0, 6), (12, 18)])
        self.assertEqual(windows[0][-2:], (0, 0))
        self.assertEqual(list(sample("demo", data, {"A": "Professor"}, [], 0)), [])

    def test_full_tie_raises(self):
        with self.assertRaisesRegex(ValueError, "tie"):
            choice([[1, 2, 3, 0, 0, 0]] * 8)

    def test_id_checks(self):
        with self.assertRaises(ValueError):
            lookup([{"id": "0"}, {"id": "0"}])
        with self.assertRaises(ValueError):
            lookup([{"id": "0"}], {"1"})

    def test_first_focal_and_literal_question_marks(self):
        z = signals(
            {
                "turns_same_span": [
                    {"speaker": "C", "text": "Who, what, when???"},
                    {"speaker": "B", "text": "What??"},
                    {"speaker": "A", "text": "Why?"},
                ]
            }
        )
        self.assertEqual((z["first"], z["question"], z["word"], z["q_gap"]), ("B", "B", "A", -1))

    def test_paired_cluster_draws(self):
        d = [{"id": i, "meeting": i // 2, "professor": "A"} for i in range(4)]
        z = {0: "A", 1: "B", 2: "A", 3: "B"}
        self.assertEqual(compare(d, z)["ci"], [50, 50])
        self.assertEqual(compare(d, z, z)["ci"], [0, 0])


class TestPaper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = compute()
        cls.results = json.loads(cls.files[ROOT / "results/paper/estimates.json"])

    def test_cached_files_match(self):
        for path, text in self.files.items():
            with self.subTest(path=path.name):
                self.assertTrue(path.read_bytes() == text.encode("utf-8"), path.name)

    def test_audit(self):
        a = self.results["audit"]
        self.assertEqual((a["misplaced"], a["words"], a["any_misplaced"]), (7596, 13185, 121))
        self.assertEqual((a["released"], a["alternative"], a["changed_rule_ids"]), (82, 81, ["2"]))
        p = self.results["paired"]["All matched"]
        self.assertEqual((p["jev"]["n"], p["jev"]["base_hits"], p["jev"]["hits"]), (128, 63, 90))
        self.assertEqual(p["role_changes"], {"gained": 42, "lost": 15})

    def test_cues_and_splits(self):
        for title, expected in [("Meetings", (16, 31)), ("Court test", (119, 121))]:
            s = self.results["contrasts"][title]["conflict"]
            self.assertEqual((s["gold_question"], s["n"]), expected)
        s = self.results["scores"]["test"]["question"]["summary"]
        self.assertEqual((s["hits"], s["n"], s["clusters"]), (229, 263, 10))
        self.assertEqual(self.results["repeat"]["Identical text"]["glm"], 53)

    def test_all_arms_and_ablation(self):
        arms = self.results["arms"]
        self.assertEqual((len(arms), sum(a["n"] for a in arms.values())), (30, 7245))
        self.assertEqual(sum(x["changes"][1] for x in self.results["graphs"].values()), 3)

    def test_ties_and_position(self):
        d = self.results["cue_diagnostics"]["Court test"]
        self.assertEqual(d["tied"]["n"], 31)
        self.assertEqual(
            [d["tie_rules"][k]["score"]["hits"] for k in ("A", "B", "word", "first")],
            [229, 250, 244, 247],
        )
        self.assertEqual(d["tie_rules"]["first"]["paired_glm"]["ci"], [9.623, 22.14])
        for key, expected in [("Meetings", (11, 20)), ("Court test", (29, 31))]:
            group = self.results["cue_diagnostics"][key]["second_fewer_words_more_questions"]
            self.assertEqual((group["question"], group["n"]), expected)
        self.assertEqual(len(d["by_cluster"]), 10)
        self.assertTrue(all(z["q_first"] >= z["glm"] for z in d["by_cluster"].values()))
        self.assertEqual(min(z["n"] for z in d["conflict_by_cluster"].values()), 6)

    def test_swap_pairs(self):
        d = self.results["cue_diagnostics"]["Court test"]["swap"]
        self.assertEqual(
            d["llama"],
            dict(
                n=263,
                original=130,
                swapped=130,
                gained=54,
                lost=54,
                both=76,
                changed=108,
                neither=79,
            ),
        )
        for split in self.results["cue_diagnostics"].values():
            for row in split["swap"].values():
                self.assertEqual(row["both"] + row["changed"] + row["neither"], row["n"])
                self.assertEqual(row["swapped"] - row["original"], row["gained"] - row["lost"])
                self.assertEqual(row["both"] + row["lost"], row["original"])

    def test_method_coverage_and_word_strata(self):
        self.assertEqual(
            self.results["cue_diagnostics"]["Meetings"]["dyads"], dict(n=147, llama=94)
        )
        expected = {
            "terra_jev": (17, 24, 92, 84),
            "haiku_jev": (11, 21, 91, 84),
            "glm_jev": (29, 23, 81, 81),
            "haiku_haiku": (11, 12, 91, 90),
        }
        self.assertEqual(set(self.results["graphs"]), set(expected))
        for name, d in self.results["graphs"].items():
            strata = d["word_strata"]
            a, b = strata["professor_less"], strata["professor_more"]
            self.assertEqual((a["n"], b["n"]), (50, 100))
            self.assertEqual(
                (a["base_hits"], a["hits"], b["base_hits"], b["hits"]), expected[name]
            )
            self.assertEqual(
                d["direct_to_full"]["gained"] - d["direct_to_full"]["lost"],
                d["graph"]["hits"] - d["graph"]["base_hits"],
            )

    def test_mapping_free_bounds(self):
        a = self.results["attribution"]
        self.assertEqual(
            [a["all"][k] for k in ("mixed", "any_mixed", "local", "words")], [326, 139, 903, 15655]
        )
        self.assertEqual(
            [a["dyads"][k] for k in ("n", "best", "words", "fixed", "key_costlier")],
            [147, 4191, 15043, 8758, 85],
        )
        for d in a["details"].values():
            if "best" in d:
                self.assertLessEqual(d["local"], d["best"])
                self.assertLessEqual(d["best"], d["fixed"])

    def test_position_and_exclusion(self):
        z = self.results["positions"]["Court test"]
        self.assertEqual((z["n"], z["common"], z["all_correct"]), (192, 127, 124))
        self.assertEqual([x["first"] for x in z["shifts"]], [157, 35, 157])
        self.assertEqual([x["q_first"] for x in z["shifts"]], [180, 150, 176])
        r = self.results["transfer"]
        self.assertEqual([r[k]["n"] for k in ("0", "15", "60")], [1617, 1448, 1166])
        for arm, expected in [
            (r["60"], (138, 240, 61, 5)),
            (r["60"]["other_meetings"], (24, 43, 16, 3)),
        ]:
            self.assertEqual(
                tuple(arm[k] for k in ("conflict_hits", "conflict", "meetings", "professors")),
                expected,
            )

    def test_xml_source_alignment(self):
        d = self.results["xml_check"]
        self.assertEqual(
            d,
            dict(
                excerpts=151,
                segment_occurrences=1881,
                unique_segments=1881,
                mixed=326,
                discrepancies=0,
            ),
        )

    def test_later_court_results(self):
        d = self.results["followup"]
        self.assertEqual(
            d["totals"],
            dict(
                n=241,
                first=200,
                words=107,
                q_then_first=228,
                gained=31,
                lost=3,
                q_ties=36,
                conflicts=111,
                q_on_conflicts=110,
            ),
        )
        self.assertEqual(d["primary"]["ci"], [8.475, 14.672])
        self.assertEqual(len(d["by_docket"]), 8)
        self.assertTrue(all(row["gained"] > row["lost"] for row in d["by_docket"].values()))
        self.assertEqual(d["untied"]["q_then_first"], 202)
        self.assertEqual(d["ties"]["q_then_first"], 26)
        self.assertEqual(
            d["calibration"], dict(matched=333, spacing_differences=112, word_gap_differences=107)
        )
        estimates = [r["estimate"] for r in d["leave_one_out"].values()]
        self.assertEqual((min(estimates), max(estimates)), (10.748, 12.558))

    def test_later_positions_and_conflicting_cues(self):
        d = self.results["followup"]
        p = d["positions"]
        self.assertEqual((p["n"], p["common"], p["all_correct"]), (193, 130, 126))
        self.assertEqual([x["first"] for x in p["shifts"]], [166, 27, 166])
        self.assertEqual([x["q_first"] for x in p["shifts"]], [184, 155, 180])
        z = d["second_and_shorter"]
        self.assertEqual((z["q_on_conflicts"], z["conflicts"]), (23, 24))
        self.assertEqual(z["gained"] - z["lost"], 22)
        self.assertEqual(d["totals"]["gained"] - d["totals"]["lost"], 28)
        gains = [v["estimate"] for v in d["leave_one_out"].values()]
        self.assertEqual((round(min(gains), 1), round(max(gains), 1)), (10.7, 12.6))

    def test_later_court_protocol_on_historical_test_data(self):
        from court_holdout import SESSION, score, court

        cases = {x[0].split("_")[0] for x in SESSION}
        self.assertEqual(len(cases), 8)
        self.assertFalse(cases.intersection(court.SOURCES))
        self.assertTrue(all(x[2] > "2026-11-10" for x in SESSION))
        docs = [
            json.loads(line)
            for line in (ROOT / "data/scotus_ot2026/snippets_masked.jsonl")
            .read_text()
            .splitlines()
        ]
        z = score([x for x in docs if x["split"] == "test"])
        self.assertEqual(
            [
                z["totals"][k]
                for k in ("n", "first", "q_then_first", "q_ties", "conflicts", "q_on_conflicts")
            ],
            [263, 214, 247, 31, 121, 119],
        )
        self.assertEqual(len(z["by_docket"]), 10)
        self.assertEqual(z["totals"]["gained"] - z["totals"]["lost"], 33)

    def test_factorial_and_exceptions(self):
        z = self.results["ablations"]
        self.assertEqual(len(z), 4)
        for metric, total in [("gained", 24), ("lost", 24)]:
            self.assertEqual(
                sum(x["rebuttals_without_relations"][metric] for x in z.values()), total
            )
        self.assertEqual(
            sum(
                x["relations_without_rebuttals"]["gained"]
                + x["relations_without_rebuttals"]["lost"]
                for x in z.values()
            ),
            1,
        )
        e = {}
        for name, entry in z.items():
            self.assertEqual(entry["relations_without_rebuttals"]["ties"], 0)
            for i, d in entry["details"].items():
                a, b = d["scales"]["0"], d["scales"]["1"]
                if a["winner"] != b["winner"]:
                    e[name, i] = (a["winner"], a["gap"], d["cost"], b["winner"], b["gap"])
        self.assertEqual(
            e,
            {
                ("glm_jev", "40"): ("B", 0.04, 2.37, "A", 0.97),
                ("glm_jev", "109"): ("B", 0.08, 2.13, "A", 1.24),
                ("haiku_haiku", "28"): ("A", 0.4, 2.4, "B", 1.2),
            },
        )

    def test_scale_and_matching(self):
        z = list(self.results["ablations"].values())
        for scale, expect in [
            ("1", (588, 1, 2, 0)),
            ("5", (511, 6, 7, 1)),
            ("20", (247, 8, 9, 0)),
        ]:
            self.assertEqual(
                tuple(
                    sum(a["scales"][scale][k] for a in z)
                    for k in ("certified", "gained", "lost", "ties")
                ),
                expect,
            )
        self.assertEqual(sum(a["matching"]["all"]["stable"] for a in z), 538)
        self.assertEqual(sum(a["matching"]["rr"]["flip"] for a in z), 54)
        self.assertEqual(sum(a["matching"]["rr"]["stable_among_changes"] for a in z), 23)
        self.assertTrue(
            all(a["matching"][mode]["boundary"] == 0 for a in z for mode in ("rr", "all"))
        )

    def test_short_paper_headlines(self):
        matched = self.results["paired"]["All matched"]
        self.assertEqual(matched["word_changes"], {"gained": 57, "lost": 33})
        self.assertEqual([r[2] for r in self.results["word_split"][:3]], [6, 6, 6])
        record = json.loads((ROOT / "data/icsi_audit_inputs.jsonl").read_text().splitlines()[0])
        self.assertEqual((record["id"], record["label"]), ("0", "B"))
        ends = dict(record["ends"])
        matrix = [[sum(n for c, speaker, n in record["segments"]
                       if c == displayed and speaker == ends[actual])
                   for actual in "AB"] for displayed in "AB"]
        self.assertEqual(matrix, [[5, 86], [3, 4]])

    def test_short_paper_and_graph_appendix(self):
        from pypdf import PdfReader

        reader = PdfReader(ROOT / "report/paper/paper.pdf")
        pages = [page.extract_text().strip() for page in reader.pages]
        self.assertEqual(len(pages), 6)
        self.assertTrue(pages[4].startswith("References"))
        body = "\n".join(pages[:4])
        self.assertNotIn("References", body)
        for tag in (
            "Conclusion", "Limitations", "Ethics and reproducibility",
            "Acknowledgments", "10.7", "12.6", "930",
        ):
            self.assertIn(tag, pages[3])
        self.assertIn("Which arguments", pages[5])
        self.assertIn("588", pages[5])
        self.assertIn("Table 5:", pages[5])
        for tag in ("228/241", "110/111", "Figure 1:", "Table 4:"):
            self.assertIn(tag, body)
        self.assertGreater(min(map(len, pages)), 1500)
        text = "\n".join(pages)
        self.assertIn("References", text)
        self.assertIn("Limitations", text)
        self.assertIn("Alladin", text)
        for tag in ("TODO", "TBD", "FIXME", "??", "Anonymous submission"):
            self.assertNotIn(tag, text)
