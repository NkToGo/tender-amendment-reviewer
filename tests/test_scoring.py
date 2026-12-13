import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.investigate import investigate, screen_for_review
from scripts.replay_investigation import replay
from scripts.score_evaluation import evaluate, score_batch
from scripts.verify_evaluation import EXTRACTS, MANIFEST, load, verify


ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, str(ROOT / "scripts" / "score_evaluation.py")]


def attempt(number, run):
    return {"amendment": number, "lotId": run["lotId"], "report": run}


def simulate(original, amendment, lot, submission=None, questions=None):
    """Request real evidence with fixed responses independent of the scoring key."""
    calls = [
        {"tool": "read_deadline", "arguments": {"source": role, "deadline": name}}
        for name in ("submission", "questions") for role in ("original", "amendment")
    ]
    calls.append({"tool": "read_change", "arguments": {"page": 1}})

    def choose(request):
        steps = request["history"]
        if len(steps) < len(calls):
            return calls[len(steps)]
        page = steps[-1]["result"]

        def claim(wording, index):
            if wording is None:
                return None
            return {
                "wording": wording, "passage": page["citationId"], "excerpt": page["quote"],
                "original": steps[index]["result"]["citationId"],
                "amendment": steps[index + 1]["result"]["citationId"],
            }

        return {"findings": {"submission": claim(submission, 0), "questions": claim(questions, 2)}}

    run = investigate(EXTRACTS / f"{original}.xml", EXTRACTS / f"{amendment}.xml", lot, choose)
    return attempt(amendment, {"mode": "simulated", **run})


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = verify()["reviews"]

    def setUp(self):
        self.record = load(MANIFEST.parent / "local-wording-run.json")

    def test_recorded_runs_are_independent_and_offline(self):
        with patch("socket.socket", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            report = evaluate()
        self.assertEqual(report["source"], "recorded")
        failed, passed, batch, revised = report["groups"]
        self.assertEqual(len(batch["reviews"]), 4)
        self.assertEqual(len(revised["reviews"]), 4)
        self.assertEqual(failed["metrics"]["stoppedReviews"]["count"], 1)
        self.assertEqual(failed["metrics"]["correctFindings"]["total"], 2)
        self.assertEqual(failed["metrics"]["missedAlerts"]["count"], 1)
        self.assertEqual(failed["metrics"]["unnecessaryAbstentions"]["count"], 0)
        self.assertIsNone(failed["metrics"]["unsupportedClaims"]["rate"])
        self.assertEqual(passed["metrics"]["correctFindings"]["count"], 2)
        self.assertEqual(passed["metrics"]["passedReviews"]["count"], 1)
        self.assertEqual(passed["metrics"]["missedAlerts"]["count"], 0)
        self.assertEqual(passed["matchedBaseline"], failed["matchedBaseline"])
        self.assertEqual(passed["matchedBaseline"]["missedAlerts"]["count"], 1)
        self.assertEqual(len(passed["unscored"]), 4)
        execution = passed["reviews"][0]["execution"]
        for key in ("trace", "requests", "usage", "elapsedSeconds"):
            self.assertEqual(execution[key], self.record[key])

    def test_recorded_development_batch_keeps_the_stopped_lot_and_matching_baseline(self):
        group = evaluate()["groups"][2]
        self.assertEqual(group["record"], "local-wording-batch.json")
        self.assertEqual(group["unscored"], [{"amendment": "34468-2025", "lotId": "LOT-0001"}])
        reviews = group["reviews"]
        self.assertEqual(
            [(r["amendment"], r["lotId"], r["status"], r["passed"]) for r in reviews],
            [
                ("16365-2025", "LOT-0001", "partial", True),
                ("197624-2025", "LOT-0001", "for_review", True),
                ("138130-2025", "LOT-0003", "stopped", False),
                ("138130-2025", "LOT-0001", "abstained", True),
            ],
        )
        self.assertEqual(reviews[2]["stopReason"], "Decision request failed")
        self.assertEqual(reviews[2]["execution"]["trace"][-1]["status"], "available")
        self.assertEqual(reviews[3]["execution"]["trace"][-1]["status"], "unavailable")
        metrics = group["metrics"]
        self.assertEqual(metrics["justifiedAbstentions"], {"count": 3, "total": 5, "rate": 0.6})
        self.assertEqual(metrics["correctFindings"], {"count": 3, "total": 3, "rate": 1})
        self.assertEqual(metrics["unsupportedClaims"]["count"], 0)
        for key in ("missedAlerts", "incorrectAlerts"):
            self.assertEqual(metrics[key], {"count": 0, "total": 2, "rate": 0})
            self.assertEqual(metrics[key], group["matchedBaseline"][key])

    def test_completed_annex_review_counts_two_unsupported_claims(self):
        original, revised = evaluate()["groups"][2:]
        self.assertNotIn("responseSchema", original)
        self.assertEqual(revised["responseSchema"], 2)
        self.assertEqual(revised["record"], "local-wording-v2-batch.json")
        self.assertEqual(revised["matchedBaseline"], original["matchedBaseline"])
        for before, after in zip(original["reviews"], revised["reviews"]):
            self.assertEqual(before["execution"]["trace"], after["execution"]["trace"])
            if before["status"] != "stopped":
                self.assertEqual(before["decisions"], after["decisions"])
        annex = revised["reviews"][2]
        self.assertEqual(annex["status"], "for_review")
        self.assertFalse(annex["passed"])
        for decision in annex["decisions"].values():
            self.assertEqual(decision["expected"], "abstain")
            self.assertEqual(decision["actual"], "unchanged")
            self.assertEqual(decision["outcome"], "unsupported")
        metrics = revised["metrics"]
        self.assertEqual(metrics["unsupportedClaims"], {"count": 2, "total": 5, "rate": 0.4})
        self.assertEqual(metrics["stoppedReviews"]["count"], 0)
        for key in ("passedReviews", "justifiedAbstentions", "correctFindings",
                    "missedAlerts", "incorrectAlerts"):
            self.assertEqual(metrics[key], original["metrics"][key])

    def test_recorded_batches_cannot_drop_or_relabel_failed_reviews(self):
        from scripts import score_evaluation

        def altered(path):
            data = load(path)
            if path.name == filename:
                if change == "drop":
                    data.pop(2)
                elif change == "reorder":
                    data.reverse()
                else:
                    for item in data:
                        item["report"]["responseSchema"] = 3
            return data

        for filename in ("local-wording-batch.json", "local-wording-v2-batch.json"):
            for change in ("drop", "reorder", "relabel"):
                with self.subTest(filename=filename, change=change), \
                        patch.object(score_evaluation, "load", side_effect=altered), \
                        self.assertRaisesRegex(ValueError, "complete"):
                    evaluate()

    def test_screening_recorded_outputs_does_not_award_abstention_credit(self):
        batch = load(EXTRACTS.parent / "local-wording-v2-batch.json")
        original = copy.deepcopy(batch)
        screened = [dict(item, report=screen_for_review(item["report"])) for item in batch]
        self.assertEqual(batch, original)
        self.assertEqual(screened[:2], batch[:2])
        self.assertEqual(screened[3], batch[3])
        self.assertEqual(screened[2]["report"]["status"], "manual_review")
        self.assertEqual(screened[2]["report"]["withheld"], batch[2]["report"]["findings"])
        scored = score_batch(self.rows, screened)
        self.assertEqual(scored["metrics"], score_batch(self.rows, batch)["metrics"])
        for decision in scored["reviews"][2]["decisions"].values():
            self.assertTrue(decision["withheldByHost"])
            self.assertEqual(decision["outcome"], "unsupported")
        reference = screen_for_review(self.record)
        self.assertEqual(reference["status"], "for_review")
        self.assertEqual(reference["findings"]["submission"]["assessment"], "possible_conflict")

    def test_withheld_proposals_cannot_be_hidden_in_an_abstention_or_double_counted(self):
        item = load(EXTRACTS.parent / "local-wording-v2-batch.json")[2]
        report = screen_for_review(item["report"])
        for bad in [
            dict(report, status="abstained"), dict(report, withheld={}),
            dict(report, withheld={"submission": None}),
            dict(report, withheld={"wrong": {}}),
            dict(report, findings=item["report"]["findings"]),
        ]:
            with self.assertRaisesRegex(ValueError, "withheld|Withheld"):
                score_batch(self.rows, [dict(item, report=bad)])

    def test_partial_and_abstained_reviews_can_pass(self):
        runs = [
            simulate("782019-2024", "16365-2025", "LOT-0001", "changed"),
            simulate("147425-2025", "197624-2025", "LOT-0001", "changed", "unchanged"),
            simulate("17175-2025", "138130-2025", "LOT-0003"),
            simulate("17175-2025", "138130-2025", "LOT-0001"),
        ]
        result = score_batch(self.rows, runs)
        self.assertEqual(result["mode"], "simulated")
        self.assertEqual(result["reviews"][0]["status"], "partial")
        self.assertIn("time zone", result["reviews"][1]["reviewNote"])
        self.assertEqual(len(result["unscored"]), 1)
        metrics = result["metrics"]
        self.assertEqual(metrics["passedReviews"]["count"], 4)
        self.assertEqual(metrics["correctFindings"]["count"], 3)
        self.assertEqual(metrics["justifiedAbstentions"], {"count": 5, "total": 5, "rate": 1})
        self.assertEqual(metrics["missedAlerts"], {"count": 0, "total": 2, "rate": 0})

    def test_stopped_run_cannot_earn_credit_for_expected_abstentions(self):
        entry = simulate("17175-2025", "138130-2025", "LOT-0001")
        run = entry["report"]
        del run["findings"], run["citations"]
        run.update(status="stopped", reason="time_limit")
        metrics = score_batch(self.rows, [entry])["metrics"]
        self.assertEqual(metrics["stoppedReviews"]["count"], 1)
        self.assertEqual(metrics["justifiedAbstentions"], {"count": 0, "total": 2, "rate": 0})
        self.assertIsNone(metrics["missedAlerts"]["rate"])
        self.assertIsNone(metrics["correctFindings"]["rate"])

    def test_missed_change_false_alarm_and_contradiction_can_overlap(self):
        entry = simulate("147425-2025", "197624-2025", "LOT-0001", None, "changed")
        results = score_batch(self.rows, [entry])
        metrics = results["metrics"]
        self.assertEqual(metrics["passedReviews"]["count"], 0)
        self.assertEqual(metrics["missedAlerts"]["count"], 1)
        self.assertEqual(metrics["incorrectAlerts"]["count"], 1)
        self.assertEqual(metrics["unsupportedClaims"]["count"], 1)
        self.assertEqual(metrics["unnecessaryAbstentions"]["rate"], 0.5)
        self.assertEqual(results["matchedBaseline"]["missedAlerts"]["count"], 0)

    def test_label_alone_never_earns_credit(self):
        for problem in ("opening", "fragment", "other_field", "unissued", "altered", "wording"):
            with self.subTest(problem=problem):
                run = copy.deepcopy(self.record)
                finding = run["findings"]["submission"]
                if problem == "opening":
                    finding["excerpt"] = "The tender opening date is now foreseen on 28/02/2025"
                elif problem == "fragment":
                    finding["excerpt"] = "from 30/01/2025 to 27/02/2025, 12:00:00 CET"
                elif problem == "other_field":
                    finding["original"] = run["findings"]["questions"]["original"]
                elif problem == "unissued":
                    del run["trace"][1]
                    del run["usage"][1]
                    run.update(turns=6, toolCalls=5, requests=6)
                elif problem == "altered":
                    run["citations"][finding["original"]]["sha256"] = "edited"
                else:
                    finding["wording"] = "unchanged"
                result = score_batch(self.rows, [attempt("34468-2025", run)])
                metrics = result["metrics"]
                self.assertEqual(metrics["unsupportedClaims"]["count"], 1)
                self.assertEqual(metrics["correctFindings"]["count"], 1)
                self.assertEqual(metrics["missedAlerts"]["count"], 1)
                self.assertEqual(metrics["incorrectAlerts"]["count"], 0)
                self.assertTrue(result["reviews"][0]["decisions"]["submission"]["reason"])

    def test_refuses_unrelated_or_inconsistent_records(self):
        observed = attempt("34468-2025", self.record)
        other = simulate("782019-2024", "16365-2025", "LOT-0001", "changed")
        for attempts in (
            [], [observed, observed], [observed, other],
            [dict(observed, amendment="999999-2025")],
            [dict(observed, amendment="16365-2025")],
            [dict(other, amendment="138130-2025", lotId="LOT-0003")],
            [dict(observed, report=dict(self.record, status="partial"))],
            [dict(observed, report=dict(self.record, status="stopped", reason="failed"))],
        ):
            with self.assertRaises(ValueError):
                score_batch(self.rows, attempts)

    def test_incomplete_or_corrupt_execution_history_fails_the_batch(self):
        for problem in ("missing_usage", "negative", "trace", "unread", "empty"):
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                run = copy.deepcopy(self.record)
                if problem == "missing_usage":
                    run["usage"].pop()
                elif problem == "negative":
                    run["usage"][0]["prompt_tokens"] = -1
                elif problem == "trace":
                    run["trace"][1]["citationId"] = "unrelated"
                elif problem == "unread":
                    run["trace"][-1] = run["trace"][0]
                else:
                    run["findings"] = {}
                score_batch(self.rows, [attempt("34468-2025", run)])

    def test_response_schema_revisions_cannot_be_pooled(self):
        original = simulate("782019-2024", "16365-2025", "LOT-0001", "changed")
        later = simulate("17175-2025", "138130-2025", "LOT-0003")
        later["report"]["responseSchema"] = 2
        with self.assertRaisesRegex(ValueError, "response schemas"):
            score_batch(self.rows, [original, later])
        original["report"]["responseSchema"] = 2
        self.assertEqual(score_batch(self.rows, [original, later])["responseSchema"], 2)
        for invalid in (None, True, 0, "2", 2.0):
            original["report"]["responseSchema"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "version"):
                score_batch(self.rows, [original])

    def test_failed_request_without_token_counts_retains_the_attempt(self):
        report = {
            "mode": "local_model", "model": "tender-local", "lotId": "LOT-0001",
            "requests": 1, "turns": 1, "toolCalls": 0, "usage": [], "elapsedSeconds": 0.1,
            "status": "stopped", "trace": [], "reason": "connection_error",
        }
        result = score_batch(self.rows, [attempt("34468-2025", report)])
        self.assertEqual(result["reviews"][0]["stopReason"], "connection_error")
        self.assertEqual(result["reviews"][0]["execution"]["requests"], 1)
        self.assertEqual(result["reviews"][0]["execution"]["usage"], [])
        self.assertEqual(result["metrics"]["missedAlerts"]["count"], 1)

    def test_cli_separates_scripted_reports_and_fails_on_invalid_batches(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "batch.json"
            command = COMMAND + ["--batch", str(path), "--json"]
            path.write_text(json.dumps([attempt("34468-2025", replay())]), encoding="utf-8")
            run = subprocess.run(command, cwd=temp, capture_output=True, text=True, check=True)
            result = json.loads(run.stdout)
            self.assertEqual(result["source"], "supplied")
            self.assertEqual(result["groups"][0]["mode"], "scripted_replay")
            path.write_text("[]", encoding="utf-8")
            failed = subprocess.run(command, cwd=temp, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1)
            self.assertFalse(failed.stdout)
            self.assertIn("Scoring failed", failed.stderr)
            self.assertNotIn("Traceback", failed.stderr)
