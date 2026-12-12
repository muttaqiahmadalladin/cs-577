"""Tests for the working paper. No source downloads, credentials, or live inference."""

from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from paper_graph import choice, margins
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

    def test_single_eight_page_paper(self):
        from pypdf import PdfReader

        reader = PdfReader(ROOT / "report/paper/paper.pdf")
        self.assertEqual(len(reader.pages), 8)
        text = "\n".join(page.extract_text() for page in reader.pages)
        self.assertIn("References", text)
        self.assertIn("Limitations", text)
        self.assertIn("Alladin", text)
        for tag in ("TODO", "TBD", "FIXME", "??", "Anonymous submission"):
            self.assertNotIn(tag, text)
