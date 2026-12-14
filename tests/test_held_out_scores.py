import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import score_evaluation as development
from scripts import score_held_out as scores
from scripts import verify_held_out as held
from scripts.verify_evaluation import load


COMMAND = [sys.executable, str(held.ROOT / "scripts" / "score_held_out.py")]


class HeldOutScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified = held.verify()
        cls.attempts = load(scores.RECORD)

    def test_scoring_is_offline_and_leaves_development_sources_untouched(self):
        directory = development.EXTRACTS
        original = copy.deepcopy(self.attempts)
        with patch("socket.socket", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            report = scores.evaluate(self.verified, self.attempts)
        self.assertEqual(self.attempts, original)
        self.assertEqual(development.EXTRACTS, directory)
        self.assertEqual(len(development.evaluate()["groups"]), 4)
        self.assertEqual(report["totals"], {
            "requests": 28, "toolCalls": 24, "requestsWithUsage": 28,
            "promptTokens": 12027, "completionTokens": 457, "elapsedSeconds": 6.875,
        })

    def test_withheld_valid_alerts_are_missed_only_in_the_reviewer_view(self):
        report = scores.evaluate(self.verified, self.attempts)
        original = report["proposals"]
        metrics = original["metrics"]
        self.assertEqual([r["passed"] for r in original["reviews"]], [True, True, True, False])
        self.assertEqual(metrics["missedAlerts"]["count"], 0)
        self.assertEqual(metrics["incorrectAlerts"], {"count": 2, "total": 5, "rate": 0.4})
        self.assertEqual(metrics["incorrectAlerts"], original["matchedBaseline"]["incorrectAlerts"])
        self.assertEqual(metrics["correctFindings"]["count"], 4)
        self.assertEqual(metrics["unsupportedClaims"], {"count": 2, "total": 6, "rate": 2/6})
        self.assertEqual(metrics["justifiedAbstentions"], {"count": 2, "total": 4, "rate": 0.5})
        visible = report["reviewer"]
        self.assertEqual(visible["manualReviews"]["count"], 3)
        self.assertEqual(visible["withheldFindings"], 4)
        self.assertEqual(visible["withheldCorrect"], 2)
        self.assertEqual(visible["withheldUnsupported"], 2)
        self.assertEqual(visible["visibleFindings"], 2)
        self.assertEqual(visible["correctFindings"]["count"], 2)
        self.assertEqual(visible["missedAlerts"], {"count": 2, "total": 3, "rate": 2/3})
        self.assertEqual(visible["incorrectAlerts"], {"count": 0, "total": 1, "rate": 0})
        self.assertEqual(visible["unsupportedClaims"], {"count": 0, "total": 2, "rate": 0})

    def test_no_visible_claims_has_no_unsupported_claim_rate(self):
        original = scores.recorded_scores(self.verified["reviews"], self.attempts)
        last = original["reviews"][-1]
        for decision in last["decisions"].values():
            self.assertEqual(decision["fields"], "changed")
            self.assertEqual(decision["expected"], "abstain")
            self.assertEqual(decision["outcome"], "unsupported")
            self.assertTrue(decision["withheldByHost"])
        visible = scores.reviewer_metrics([last])
        self.assertEqual(visible["visibleFindings"], 0)
        for name in ("unsupportedClaims", "incorrectAlerts", "missedAlerts"):
            self.assertIsNone(visible[name]["rate"])

    def test_incomplete_reordered_or_relabeled_trials_are_rejected(self):
        attempts = self.attempts
        for batch in (attempts[1:], attempts[::-1], attempts + attempts[:1]):
            with self.assertRaisesRegex(ValueError, "selection order"):
                scores.recorded_scores(self.verified["reviews"], batch)
        other = copy.deepcopy(attempts)
        for item in other:
            item["report"]["responseSchema"] = 3
        with self.assertRaisesRegex(ValueError, "format"):
            scores.recorded_scores(self.verified["reviews"], other)

    def test_exposing_a_withheld_proposal_changes_the_recorded_screening(self):
        attempts = copy.deepcopy(self.attempts)
        first = attempts[0]["report"]
        first["findings"].update(first.pop("withheld"))
        first["status"] = "partial"
        with self.assertRaisesRegex(ValueError, "visibility"):
            scores.recorded_scores(self.verified["reviews"], attempts)

    def test_altered_trace_cannot_earn_credit(self):
        attempts = copy.deepcopy(self.attempts)
        attempts[2]["report"]["trace"][-1]["citationId"] = "another-passage"
        with self.assertRaisesRegex(ValueError, "Lookup"):
            scores.recorded_scores(self.verified["reviews"], attempts)

    def test_cli_renders_verified_scores_and_the_separate_reviewer_view(self):
        with tempfile.TemporaryDirectory() as cwd:
            def run(*options):
                return subprocess.check_output(COMMAND + list(options), cwd=cwd, text=True)

            self.assertEqual(json.loads(run("--json")), scores.evaluate(self.verified, self.attempts))
            summary = run()
            self.assertIn("reviews passed 3/4", summary)
            self.assertIn("missed alerts 2/3", summary)
            display = run("--reviews")
        self.assertEqual(display.count("Recorded review |"), 4)
        self.assertEqual(display.count("Manual review required"), 4)
        self.assertEqual(display.count("Submission | Changed"), 1)
        self.assertIn("2025-10-13T16:00:00+02:00", display)
        self.assertIn("2025-10-20T16:00:00+02:00", display)
        self.assertNotIn("Reference note", display)
        self.assertNotIn("Expected", display)
