import http.client
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from itertools import product
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import local_model as local
from scripts.evidence import Investigation, NS, PAGE_SIZE


SOURCES = Path(__file__).resolve().parents[1] / "cases" / "34468-2025" / "sources"
ORIGINAL = SOURCES / "751779-2024.xml"
AMENDMENT = SOURCES / "34468-2025.xml"
DEVELOPMENT = SOURCES.parents[1] / "development"
LOT = "LOT-0001"
LOOKUPS = [
    "read_change 1", "read_deadline amendment questions", "read_deadline original questions",
    "read_deadline original submission", "read_deadline amendment submission",
]
FINDINGS = {
    "submission": {"wording": "changed", "passage": "P1"},
    "questions": {"wording": "unchanged", "passage": "P3"},
}
UNCERTAIN = {"wording": "uncertain", "passage": "none"}


class RecordedInvestigationTests(unittest.TestCase):
    """Resolve the recorded lookups again, without asking a model to reproduce them."""

    def test_published_results_resolve_against_the_reference_pair(self):
        def recorded(method):
            path = SOURCES.parent / f"local-{method}-run.json"
            return json.loads(path.read_text(encoding="utf-8"))

        rejected = recorded("assessment")
        accepted = recorded("wording")
        self.assertEqual(rejected["status"], "stopped")
        self.assertNotIn("findings", rejected)
        self.assertEqual(accepted["status"], "for_review")
        self.assertEqual(rejected["trace"], accepted["trace"])
        case = Investigation(ORIGINAL, AMENDMENT, LOT)
        citations = {}
        for step in accepted["trace"]:
            result = case.call(step["tool"], step["arguments"])
            self.assertEqual(result.get("status", "available"), step["status"])
            self.assertEqual(result.get("citationId"), step["citationId"])
            if step["citationId"]:
                citations[step["citationId"]] = case.resolve(step["citationId"])
        self.assertEqual(accepted["citations"], citations)
        self.assertEqual(len(citations), 5)

        submission = "30/01/2025 to 27/02/2025, 12:00:00 CET"
        questions = "NO change to Deadline for requesting additional information"
        for name, wording, assessment, phrase in [
            ("submission", "changed", "possible_conflict", submission),
            ("questions", "unchanged", "unchanged", questions),
        ]:
            finding = accepted["findings"][name]
            self.assertEqual(finding["wording"], wording)
            self.assertEqual(finding["structuredComparison"], "unchanged")
            self.assertEqual(finding["assessment"], assessment)
            for role in ("original", "amendment"):
                field = citations[finding[role]]
                self.assertEqual((field["source"], field["deadline"]), (role, name))
            self.assertIn(phrase, finding["excerpt"])
            self.assertNotIn("28/02/2025", finding["excerpt"])
            self.assertIn(finding["excerpt"], citations[finding["passage"]]["quote"])


def response(reply, finish="stop"):
    content = reply if isinstance(reply, str) else json.dumps(reply)
    return json.dumps({
        "model": local.MODEL,
        "choices": [{
            "finish_reason": finish,
            "message": {"role": "assistant", "content": content},
        }],
        "usage": {"prompt_tokens": 123, "completion_tokens": 20},
    }).encode()


class LocalModelTests(unittest.TestCase):
    def setUp(self):
        connection = patch("scripts.local_model.http.client.HTTPConnection")
        self.addCleanup(connection.stop)
        self.connect = connection.start()
        self.server = self.connect.return_value
        self.http = self.server.getresponse.return_value
        self.http.status = 200

    def run_replies(self, actions, final, amendment=AMENDMENT):
        replies = [response({"action": action}) for action in actions]
        self.http.read.side_effect = replies + [response(final)]
        return local.run_local(ORIGINAL, amendment, LOT)

    def payload(self, turn):
        method, path, body, headers = self.server.request.call_args_list[turn].args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers, {"Content-Type": "application/json"})
        self.assertLessEqual(len(body), local.MAX_REQUEST_BYTES)
        data = json.loads(body)
        self.assertEqual(data["max_tokens"], 256)
        self.assertEqual(data["response_format"]["type"], "json_schema")
        self.assertNotIn("case.json", str(data))
        self.assertNotIn("scripted", str(data))
        return json.loads(data["messages"][1]["content"])

    def test_annex_reply_offers_only_consistent_claims_or_abstentions(self):
        extracts = DEVELOPMENT / "extracts"
        actions = ["inspect_notices", *LOOKUPS[1:], "read_change 1"]
        responses = [response({"action": name}) for name in actions]
        self.http.read.side_effect = responses + [
            response({"submission": UNCERTAIN, "questions": UNCERTAIN}),
        ]
        report = local.run_local(
            extracts / "17175-2025.xml", extracts / "138130-2025.xml", "LOT-0003",
        )
        self.assertEqual(report["status"], "abstained")
        self.assertEqual(report["responseSchema"], 2)
        self.assertEqual(report["requests"], 7)
        payload = json.loads(self.server.request.call_args_list[-1].args[2])
        schema = payload["response_format"]["json_schema"]["schema"]
        allowed = {
            ("uncertain", "none"), ("changed", "P1"), ("changed", "P2"),
            ("unchanged", "P1"), ("unchanged", "P2"),
        }
        for deadline in ("submission", "questions"):
            choices = set()
            for branch in schema["properties"][deadline]["anyOf"]:
                self.assertEqual(set(branch["required"]), {"wording", "passage"})
                self.assertFalse(branch["additionalProperties"])
                properties = branch["properties"]
                choices.update(product(
                    properties["wording"]["enum"], properties["passage"]["enum"],
                ))
            self.assertEqual(choices, allowed)

    def test_annex_claims_are_withheld_with_their_evidence_and_no_extra_request(self):
        extracts = DEVELOPMENT / "extracts"
        claim = {"wording": "unchanged", "passage": "P1"}
        actions = ["inspect_notices", *LOOKUPS[1:], "read_change 1"]
        self.http.read.side_effect = [
            *[response({"action": action}) for action in actions],
            response({"submission": claim, "questions": claim}),
        ]
        report = local.run_local(
            extracts / "17175-2025.xml", extracts / "138130-2025.xml", "LOT-0003",
        )
        self.assertEqual(report["status"], "manual_review")
        self.assertEqual(report["findings"], {"submission": None, "questions": None})
        self.assertEqual(self.server.request.call_count, 7)
        recorded = json.loads((DEVELOPMENT / "local-wording-v2-batch.json").read_bytes())
        self.assertEqual(report["withheld"], recorded[2]["report"]["findings"])
        self.assertEqual(report["citations"], recorded[2]["report"]["citations"])
        output = io.StringIO()
        with redirect_stdout(output):
            local.print_report(report, "Simulated")
        self.assertEqual(output.getvalue().count("Manual review required"), 2)
        self.assertIn("TECHNICAL SPECIFICATIONS", output.getvalue())
        self.assertNotIn("unchanged", output.getvalue().lower())

    def test_irrelevant_quote_does_not_hide_an_independent_supported_conflict(self):
        for key in ("P1", "P2"):
            with self.subTest(passage=key):
                reply = dict(FINDINGS, questions={"wording": "unchanged", "passage": key})
                report = self.run_replies(LOOKUPS, reply)
                self.assertEqual(report["status"], "manual_review")
                self.assertEqual(report["findings"]["submission"]["assessment"], "possible_conflict")
                self.assertIsNone(report["findings"]["questions"])
                self.assertEqual(set(report["withheld"]), {"questions"})

    def test_reference_check_recognizes_each_topic_separately(self):
        for excerpt, expected in [
            ("Time limit for receipt of bids is extended.", {"submission"}),
            ("TENDERS must be\nsubmitted by Friday.", {"submission"}),
            ("Deadline for submission of questions is unchanged.", {"questions"}),
            ("Question submission deadline is tomorrow.", {"questions"}),
            ("Submission deadline for clarification requests", {"questions"}),
            ("Questions shall be received by noon.", {"questions"}),
            ("Deadline for requesting additional information", {"questions"}),
            ("Bid deadline and clarification cut-off moved.", {"submission", "questions"}),
            ("Deadline for delivery of samples is unchanged.", set()),
            ("Tender opening date is now Friday.", set()),
            ("The deadline has changed.", set()),
        ]:
            with self.subTest(excerpt=excerpt):
                findings = {k: {"excerpt": excerpt} for k in ("submission", "questions")}
                screened = local.screen_for_review({"findings": findings})
                self.assertEqual({k for k, v in screened["findings"].items() if v}, expected)

    def test_invalid_combinations_stop_with_specific_codes_without_echoing_content(self):
        for wording, passage, reason in [
            ("uncertain", "P1", "questions_abstention_has_passage"),
            ("changed", "none", "questions_invalid_wording_or_passage"),
            ("unchanged", "untrusted", "questions_invalid_wording_or_passage"),
        ]:
            with self.subTest(wording=wording):
                bad = {"wording": wording, "passage": passage}
                report = self.run_replies(LOOKUPS, dict(FINDINGS, questions=bad))
                self.assertEqual(report["status"], "stopped")
                self.assertEqual(report["reason"], reason)
                self.assertEqual(report["requests"], len(LOOKUPS) + 1)
                self.assertNotIn("untrusted", str(report))
                self.assertNotIn("findings", report)

    def test_only_requested_evidence_is_visible_and_selected_quotes_are_resolved(self):
        with patch("sqlite3.connect", side_effect=AssertionError), \
                patch.object(Path, "read_text", side_effect=AssertionError):
            report = self.run_replies(LOOKUPS, FINDINGS)
        self.connect.assert_called_with("127.0.0.1", local.PORT, timeout=45)
        self.assertEqual(report["mode"], "local_model")
        self.assertEqual(report["status"], "for_review")
        self.assertEqual((report["requests"], report["toolCalls"]), (6, 5))
        self.assertEqual(len(report["usage"]), 6)
        self.assertEqual(self.server.close.call_count, 6)
        self.assertEqual(self.payload(0)["evidence"], {})
        self.assertNotIn("27/02/2025", str(self.server.request.call_args_list[0]))
        second = self.payload(1)
        self.assertNotIn("read_change 1", second["actions"])
        self.assertEqual(list(second["evidence"]), ["read_change 1"])
        self.assertEqual(self.payload(-1)["actions"], [])
        self.assertNotIn("possible_conflict", str(self.server.request.call_args_list[-1]))
        submission = report["findings"]["submission"]
        questions = report["findings"]["questions"]
        self.assertEqual(submission["wording"], "changed")
        self.assertEqual(submission["structuredComparison"], "unchanged")
        self.assertEqual(submission["assessment"], "possible_conflict")
        self.assertEqual(questions["assessment"], "unchanged")
        self.assertIn("27/02/2025", submission["excerpt"])
        self.assertIn("NO change", questions["excerpt"])
        self.assertEqual(len(report["citations"]), 5)

    def test_can_inspect_metadata_and_abstain_without_findings(self):
        report = self.run_replies(["inspect_notices"], {"action": "abstain"})
        self.assertEqual(report["status"], "abstained")
        self.assertEqual(self.payload(1)["evidence"]["inspect_notices"]["changePages"], 1)

    def test_partial_report_keeps_only_the_supported_deadline(self):
        report = self.run_replies(LOOKUPS[:3], dict(FINDINGS, submission=UNCERTAIN))
        self.assertEqual(report["status"], "partial")
        self.assertIsNone(report["findings"]["submission"])
        self.assertEqual(len(report["citations"]), 3)

    def test_next_page_is_offered_and_bound_to_its_own_citation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree = ET.parse(AMENDMENT)
            change = tree.find(".//efac:Change/efbc:ChangeDescription", NS)
            change.text = "X" * PAGE_SIZE + change.text
            tree.write(path)
            report = self.run_replies(LOOKUPS + ["read_change 2"], {
                "submission": dict(FINDINGS["submission"], passage="P2"),
                "questions": dict(FINDINGS["questions"], passage="P4"),
            }, path)
        self.assertEqual(report["status"], "for_review")
        self.assertNotIn("read_change 2", self.payload(0)["actions"])
        self.assertIn("read_change 2", self.payload(1)["actions"])
        self.assertEqual(
            report["findings"]["submission"]["passage"], report["trace"][-1]["citationId"],
        )

    def test_same_wording_against_two_changed_fields_moves_the_conflict_to_questions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree = ET.parse(AMENDMENT)
            for name, date in [
                ("TenderSubmissionDeadlinePeriod", "2025-02-27+01:00"),
                ("AdditionalInformationRequestPeriod", "2025-01-16+01:00"),
            ]:
                tree.find(f".//cac:{name}/cbc:EndDate", NS).text = date
            tree.write(path)
            report = self.run_replies(LOOKUPS, FINDINGS, path)
        self.assertEqual(report["status"], "for_review")
        self.assertEqual(report["findings"]["submission"]["assessment"], "changed")
        questions = report["findings"]["questions"]
        self.assertEqual(questions["structuredComparison"], "changed")
        self.assertEqual(questions["wording"], "unchanged")
        self.assertEqual(questions["assessment"], "possible_conflict")

    def test_wording_alone_cannot_replace_an_unavailable_timestamp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree = ET.parse(AMENDMENT)
            tree.find(".//cac:TenderSubmissionDeadlinePeriod/cbc:EndDate", NS).text = ""
            tree.write(path)
            invalid = self.run_replies(LOOKUPS, FINDINGS, path)
            partial = self.run_replies(LOOKUPS, dict(FINDINGS, submission=UNCERTAIN), path)
        self.assertEqual(invalid["status"], "stopped")
        self.assertEqual(invalid["reason"], "submission_missing_field_evidence")
        self.assertEqual(partial["status"], "partial")
        self.assertIsNone(partial["findings"]["submission"])
        payload = json.loads(self.server.request.call_args_list[-1].args[2])
        schema = payload["response_format"]["json_schema"]["schema"]
        submission = schema["properties"]["submission"]
        self.assertEqual(submission["properties"]["wording"]["enum"], ["uncertain"])
        self.assertEqual(submission["properties"]["passage"]["enum"], ["none"])
        self.assertIn("anyOf", schema["properties"]["questions"])

    def test_unavailable_calls_or_fabricated_findings_stop_without_retry(self):
        forbidden = {"wording": "possible_conflict", "passage": "P1"}
        for actions, final in [
            ([], {"action": "save_decision"}), ([], {"action": "read_change 2"}),
            (LOOKUPS[:1], {"action": LOOKUPS[0]}), (LOOKUPS[:3], FINDINGS),
            (LOOKUPS, dict(FINDINGS, submission={"assessment": "changed", "passage": "P1"})),
            (LOOKUPS, dict(FINDINGS, submission=forbidden)),
            (LOOKUPS, dict(FINDINGS, submission=dict(FINDINGS["submission"], passage="P99"))),
            (LOOKUPS, dict(FINDINGS, note="untrusted")),
        ]:
            with self.subTest(final=final):
                report = self.run_replies(actions, final)
                self.assertEqual(report["status"], "stopped")
                self.assertNotIn("findings", report)
                self.assertEqual(report["requests"], len(actions) + 1)

    def test_fail_closed_on_invalid_or_truncated_response(self):
        for raw in [
            b"invalid", b"[]", b"x" * (local.MAX_RESPONSE_BYTES + 1),
            response({"action": "abstain"}, finish="length"),
            response('{"action":"abstain","action":"abstain"}'),
            response({"action": "abstain"}).replace(local.MODEL.encode(), b"wrong"),
        ]:
            with self.subTest(size=len(raw)):
                self.http.read.return_value = raw
                report = local.run_local(ORIGINAL, AMENDMENT, LOT)
                self.assertEqual(report["reason"], "invalid_response")
                self.assertEqual(report["requests"], 1)
                self.assertEqual(report["toolCalls"], 0)

    def test_redirect_is_never_followed(self):
        self.http.status = 307
        report = local.run_local(ORIGINAL, AMENDMENT, LOT)
        self.assertEqual(report["reason"], "http_error")
        self.assertEqual(self.connect.call_count, 1)
        self.http.read.assert_not_called()

    def test_connection_errors_do_not_echo_response_data(self):
        self.server.getresponse.side_effect = http.client.BadStatusLine("untrusted")
        report = local.run_local(ORIGINAL, AMENDMENT, LOT)
        self.assertEqual(report["reason"], "connection_error")
        self.assertNotIn("untrusted", str(report))
        self.server.close.assert_called_once()

    def test_oversized_request_and_exhausted_budget_make_no_dispatch(self):
        model = local.LocalModel(local.PORT)
        with self.assertRaises(ValueError):
            model.complete("x" * local.MAX_REQUEST_BYTES, {}, {})
        model.requests = local.MAX_TURNS
        with self.assertRaises(ValueError):
            model.complete("task", {}, {})
        self.connect.assert_not_called()

    def test_late_answer_is_counted_but_not_accepted(self):
        with patch.object(local.time, "monotonic", side_effect=[0, 170, 181, 181]):
            report = self.run_replies([], {"action": "inspect_notices"})
        self.connect.assert_called_once_with("127.0.0.1", local.PORT, timeout=10)
        self.assertEqual(report["reason"], "time_limit")
        self.assertEqual(len(report["usage"]), 1)
        self.assertEqual(report["toolCalls"], 0)
