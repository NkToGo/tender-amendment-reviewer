import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts.compare_deadlines import NS
from scripts.evidence import PAGE_SIZE
from scripts.investigate import MAX_CALLS, MAX_TURNS, investigate
from scripts.replay_investigation import replay


ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "cases" / "34468-2025"
ORIGINAL = CASE / "sources" / "751779-2024.xml"
AMENDMENT = CASE / "sources" / "34468-2025.xml"
LOT = "LOT-0001"
ABSTAIN = {"findings": {"submission": None, "questions": None}}


def run_actions(actions, **limits):
    responses = iter(actions)
    return investigate(ORIGINAL, AMENDMENT, LOT, lambda request: next(responses), **limits)


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        self.actions = json.loads((CASE / "scripted-actions.json").read_text(encoding="utf-8"))

    def test_published_replay_resolves_five_sources_at_the_exact_limits(self):
        command = [
            sys.executable, str(ROOT / "scripts" / "replay_investigation.py"),
            "--max-turns", "7", "--max-calls", "6", "--json",
        ]
        result = subprocess.run(command, capture_output=True, check=True, text=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["mode"], "scripted_replay")
        self.assertEqual(report["status"], "for_review")
        self.assertEqual((report["turns"], report["toolCalls"]), (7, 6))
        submission = report["findings"]["submission"]
        questions = report["findings"]["questions"]
        self.assertEqual(submission["assessment"], "possible_conflict")
        self.assertEqual(submission["structuredComparison"], "unchanged")
        self.assertEqual(questions["assessment"], "unchanged")
        self.assertIn("27/02/2025", submission["excerpt"])
        self.assertIn("NO change", questions["excerpt"])
        issued = {step["citationId"] for step in report["trace"] if step["citationId"]}
        self.assertEqual(len(issued), 5)
        self.assertEqual(set(report["citations"]), issued)
        for finding in (submission, questions):
            passage = report["citations"][finding["passage"]]
            self.assertIn(finding["excerpt"], passage["quote"])

    def test_chooser_follows_next_page_and_uses_only_ids_from_results(self):
        tree = ET.parse(AMENDMENT)
        end = tree.find(".//cac:TenderSubmissionDeadlinePeriod/cbc:EndDate", NS)
        end.text = "2025-02-27+01:00"
        field = tree.find(".//efac:Change/efbc:ChangeDescription", NS)
        field.text = "A" * PAGE_SIZE + field.text

        def choose(request):
            history = request["history"]
            self.assertEqual(request["callsLeft"], MAX_CALLS - len(history))
            self.assertEqual(request["turnsLeft"], MAX_TURNS - len(history))
            if len(history) < 2:
                role = ("original", "amendment")[len(history)]
                args = {"source": role, "deadline": "submission"}
                return {"tool": "read_deadline", "arguments": args}
            page = 1 if len(history) == 2 else history[-1]["result"]["nextPage"]
            if page is not None:
                return {"tool": "read_change", "arguments": {"page": page}}
            last = history[-1]["result"]
            return {"findings": {
                "submission": {
                    "assessment": "changed",
                    "original": history[0]["result"]["citationId"],
                    "amendment": history[1]["result"]["citationId"],
                    "passage": last["citationId"], "excerpt": last["quote"],
                },
                "questions": None,
            }}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree.write(path, encoding="utf-8")
            report = investigate(ORIGINAL, path, LOT, choose)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["toolCalls"], 4)
        self.assertIsNone(report["findings"]["questions"])
        self.assertEqual(report["findings"]["submission"]["structuredComparison"], "changed")
        self.assertIn("27/02/2025", report["findings"]["submission"]["excerpt"])

    def test_failure_to_read_all_change_pages_stops_the_report(self):
        tree = ET.parse(AMENDMENT)
        changes = tree.find(".//efac:Changes", NS)
        changes.append(copy.deepcopy(changes.find("efac:Change", NS)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree.write(path, encoding="utf-8")
            for page in (1, 2):
                with self.subTest(page=page):
                    read = {"tool": "read_change", "arguments": {"page": page}}
                    actions = iter(self.actions[1:3] + [read])

                    def choose(request):
                        history = request["history"]
                        if len(history) < 3:
                            return next(actions)
                        finding = self.actions[-1]["findings"]["submission"].copy()
                        for role, step in zip(("original", "amendment", "passage"), history):
                            finding[role] = step["result"]["citationId"]
                        return {"findings": {"submission": finding, "questions": None}}

                    result = investigate(ORIGINAL, path, LOT, choose)
                    self.assertIn("unread pages", result["reason"])
                    self.assertNotIn("findings", result)

    def test_rejects_misleading_and_unsupported_findings_without_partial_output(self):
        findings = self.actions[-1]["findings"]
        for key, value in (
            ("original", "invented"),
            ("original", findings["submission"]["amendment"]),
            ("amendment", findings["questions"]["amendment"]),
            ("passage", findings["submission"]["original"]),
            ("excerpt", "Deadline extended by six months"),
            ("excerpt", " "),
            ("assessment", "changed"),
            ("assessment", "approved"),
            ("calendarDate", "2025-02-27"),
        ):
            with self.subTest(key=key, value=value):
                actions = copy.deepcopy(self.actions)
                actions[-1]["findings"]["submission"][key] = value
                result = run_actions(actions)
                self.assertEqual(result["status"], "stopped")
                self.assertNotIn("findings", result)
                self.assertNotIn("citations", result)

    def test_direct_assessments_still_require_agreement_with_the_fields(self):
        for name in ("submission", "questions"):
            with self.subTest(deadline=name):
                actions = copy.deepcopy(self.actions)
                finding = actions[-1]["findings"][name]
                finding["assessment"] = "changed"
                result = run_actions(actions)
                self.assertEqual(result["status"], "stopped")
                self.assertEqual(
                    result["reason"],
                    f"{name.capitalize()} assessment disagrees with the structured deadlines",
                )
                self.assertNotIn("findings", result)
                finding["wording"] = "changed"
                self.assertEqual(run_actions(actions)["status"], "stopped")
                del finding["assessment"]
                finding["wording"] = "possible_conflict"
                self.assertEqual(run_actions(actions)["status"], "stopped")

    def test_reusing_an_id_without_requesting_it_in_this_run_fails(self):
        self.assertEqual(replay()["status"], "for_review")
        result = run_actions(self.actions[:3] + self.actions[4:])
        self.assertIn("not issued", result["reason"])

    def test_abstention_and_rejection_are_distinct(self):
        self.assertEqual(run_actions([ABSTAIN])["status"], "abstained")
        for action in (None, {}, {"findings": {}}, {"findings": [], "tool": "read_change"}):
            with self.subTest(action=action):
                self.assertEqual(run_actions([action])["status"], "stopped")

    def test_missing_evidence_can_lead_to_abstention_within_the_call_limit(self):
        tree = ET.parse(AMENDMENT)
        tree.find(".//efbc:ChangedSectionIdentifier", NS).text = "LOT-0002"

        def choose(request):
            if not request["history"]:
                return {"tool": "read_change", "arguments": {"page": 1}}
            self.assertEqual(request["callsLeft"], 0)
            self.assertEqual(request["history"][0]["result"]["status"], "unavailable")
            return ABSTAIN

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree.write(path, encoding="utf-8")
            report = investigate(ORIGINAL, path, LOT, choose, max_calls=1)
        self.assertEqual(report["status"], "abstained")
        self.assertEqual(report["citations"], {})
        self.assertEqual(report["trace"][0]["status"], "unavailable")

    def test_limits_apply_before_another_call_or_turn(self):
        calls = replay(max_calls=3)
        self.assertEqual((calls["turns"], calls["toolCalls"]), (4, 3))
        self.assertEqual(len(calls["trace"]), 3)
        self.assertEqual(calls["reason"], "Tool call limit reached")
        turns = replay(max_turns=3)
        self.assertEqual((turns["turns"], turns["toolCalls"]), (3, 3))
        self.assertEqual(turns["reason"], "Turn limit reached")
        for limits in (
            {"max_calls": 0}, {"max_calls": MAX_CALLS + 1},
            {"max_turns": True}, {"max_turns": MAX_TURNS + 1},
        ):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                run_actions([], **limits)

    def test_observations_are_copies_and_rejected_payloads_stay_out_of_trace(self):
        def choose(request):
            if not request["history"]:
                return self.actions[3]
            request["history"][0]["arguments"]["page"] = 42
            return {"tool": "save_decision", "arguments": {"reason": "untrusted payload"}}

        no_database = patch("sqlite3.connect", side_effect=AssertionError)
        with no_database, patch("socket.socket", side_effect=AssertionError):
            result = investigate(ORIGINAL, AMENDMENT, LOT, choose)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["toolCalls"], 2)
        self.assertEqual(result["trace"][0]["arguments"]["page"], 1)
        self.assertEqual(result["trace"][1]["status"], "rejected")
        self.assertNotIn("untrusted payload", json.dumps(result))

    def test_interrupted_or_failed_request_stops_without_a_retry(self):
        self.assertEqual(run_actions(self.actions[:-1])["reason"], "No final response")

        def fail(request):
            raise TimeoutError("private diagnostic")

        report = investigate(ORIGINAL, AMENDMENT, LOT, fail)
        self.assertEqual((report["turns"], report["toolCalls"]), (1, 0))
        self.assertEqual(report["reason"], "Decision request failed")
        self.assertNotIn("private diagnostic", json.dumps(report))
