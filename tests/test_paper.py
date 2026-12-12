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
