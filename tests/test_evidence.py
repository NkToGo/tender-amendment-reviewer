import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts.compare_deadlines import NS
from scripts.evidence import PAGE_SIZE, Investigation, tool_definitions


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "cases" / "34468-2025" / "sources"
ORIGINAL = SOURCES / "751779-2024.xml"
AMENDMENT = SOURCES / "34468-2025.xml"
LOT = "LOT-0001"
SUBMISSION = {"source": "original", "deadline": "submission"}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.case = Investigation(ORIGINAL, AMENDMENT, LOT)

    def modified_case(self, tree):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "amendment.xml"
            tree.write(path, encoding="utf-8")
            return Investigation(ORIGINAL, path, LOT)

    def test_pair_and_all_four_fields_match_the_two_published_notices(self):
        scope = self.case.call("inspect_notices", {})
        self.assertEqual(scope["lotId"], LOT)
        self.assertEqual(scope["changePages"], 1)
        citations = set()
        for source, path in (("original", ORIGINAL), ("amendment", AMENDMENT)):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(scope[source], {"noticeId": path.stem, "sha256": digest})
            for name, end, period in (
                ("submission", "2025-01-30T12:00:00+01:00", "TenderSubmissionDeadlinePeriod"),
                ("questions", "2025-01-09T23:59:59+01:00", "AdditionalInformationRequestPeriod"),
            ):
                result = self.case.call("read_deadline", {"source": source, "deadline": name})
                self.assertEqual(result["end"], end)
                citation = self.case.resolve(result["citationId"])
                self.assertEqual(citation["location"], f"TenderingProcess/{period}")
                self.assertEqual(citation["sha256"], digest)
                self.assertEqual(citation["lotId"], LOT)
                self.assertEqual(citation["end"], end)
                citations.add(result["citationId"])
        self.assertEqual(len(citations), 4)

    def test_command_returns_the_published_change_text(self):
        command = [
            sys.executable, str(ROOT / "scripts" / "evidence.py"), str(ORIGINAL),
            str(AMENDMENT), "--lot", LOT, "read_change", "1",
        ]
        result = subprocess.run(command, capture_output=True, check=True, text=True)
        page = json.loads(result.stdout)
        field = ET.parse(AMENDMENT).find(".//efac:Change/efbc:ChangeDescription", NS)
        self.assertEqual(page["quote"], field.text)
        self.assertIn("27/02/2025", page["quote"])
        self.assertEqual(page["noticeId"], AMENDMENT.stem)
        self.assertIsNone(page["nextPage"])

    def test_only_the_two_selected_files_are_needed_for_an_investigation(self):
        files = {path: path.read_bytes() for path in (ORIGINAL, AMENDMENT)}
        with ExitStack() as guards:
            for entry in ("sqlite3.connect", "socket.socket", "io.open", "builtins.open"):
                guards.enter_context(patch(entry, side_effect=AssertionError(entry)))
            guards.enter_context(patch.object(Path, "read_bytes", autospec=True, side_effect=files.pop))
            case = Investigation(ORIGINAL, AMENDMENT, LOT)
            self.assertFalse(files)
            case.call("inspect_notices", {})
            case.call("read_deadline", SUBMISSION)
            page = case.call("read_change", {"page": 1})
            self.assertIn("27/02/2025", case.resolve(page["citationId"])["quote"])

    def test_only_issued_citations_resolve_and_returned_data_cannot_rewrite_them(self):
        page = self.case.call("read_change", {"page": 1})
        identifier = page["citationId"]
        second = Investigation(ORIGINAL, AMENDMENT, LOT)
        with self.assertRaisesRegex(ValueError, "not issued"):
            second.resolve(identifier)
        self.assertEqual(second.call("read_change", {"page": 1})["citationId"], identifier)
        page["quote"] = "Replaced"
        self.case.resolve(identifier)["quote"] = "Replaced"
        self.assertIn("27/02/2025", self.case.resolve(identifier)["quote"])
        with self.assertRaisesRegex(ValueError, "not issued"):
            self.case.resolve("invented")

    def test_original_citation_is_bound_to_the_amendment_version_too(self):
        first = self.case.call("read_deadline", SUBMISSION)
        changed = self.modified_case(ET.parse(AMENDMENT))
        second = changed.call("read_deadline", SUBMISSION)
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertNotEqual(first["citationId"], second["citationId"])
        with self.assertRaisesRegex(ValueError, "not issued"):
            changed.resolve(first["citationId"])

    def test_filtered_passages_keep_source_positions_and_split_without_text_loss(self):
        tree = ET.parse(AMENDMENT)
        changes = tree.find(".//efac:Changes", NS)
        change = changes.find("efac:Change", NS)
        other = copy.deepcopy(change)
        other.find(".//efbc:ChangedSectionIdentifier", NS).text = "LOT-0002"
        changes.insert(0, other)
        field = change.find("efbc:ChangeDescription", NS)
        translation = copy.deepcopy(field)
        translation.set("languageID", "FRA")
        change.insert(0, translation)
        field.text = "A" * PAGE_SIZE + "  Read the attached file."
        case = self.modified_case(tree)
        self.assertEqual(case.call("inspect_notices", {})["changePages"], 2)
        first = case.call("read_change", {"page": 1})
        second = case.call("read_change", {"page": first["nextPage"]})
        self.assertEqual(first["location"], "Changes/Change[2]/ChangeDescription[2]")
        self.assertEqual(first["quote"] + second["quote"], field.text)
        self.assertEqual(second["start"], PAGE_SIZE)
        self.assertIsNone(second["nextPage"])
        self.assertNotEqual(first["citationId"], second["citationId"])

    def test_unavailable_evidence_cannot_be_cited(self):
        tree = ET.parse(AMENDMENT)
        tree.find(".//efbc:ChangedSectionIdentifier", NS).text = "LOT-0002"
        tree.find(".//cac:TenderSubmissionDeadlinePeriod/cbc:EndTime", NS).text = ""
        case = self.modified_case(tree)
        self.assertEqual(case.call("inspect_notices", {})["changePages"], 0)
        for result in (
            case.call("read_change", {"page": 1}),
            case.call("read_deadline", {"source": "amendment", "deadline": "submission"}),
        ):
            self.assertEqual(result["status"], "unavailable")
            self.assertNotIn("citationId", result)
        self.assertEqual(case.call("read_deadline", SUBMISSION)["status"], "available")

    def test_invalid_pair_and_missing_lot_stop_before_tool_use(self):
        with self.assertRaisesRegex(ValueError, "same publication"):
            Investigation(ORIGINAL, ORIGINAL, LOT)
        with self.assertRaisesRegex(ValueError, "exactly one lot"):
            Investigation(ORIGINAL, AMENDMENT, "LOT-0002")

    def test_dispatch_only_accepts_the_declared_read_operations(self):
        tools = {item["name"]: item["parameters"] for item in tool_definitions()}
        self.assertEqual(set(tools), {"inspect_notices", "read_deadline", "read_change"})
        for schema in tools.values():
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(set(schema["required"]), set(schema["properties"]))
        tools["read_deadline"]["properties"]["source"]["enum"].append("other")
        for name, args in (
            ("save_decision", {}), ("resolve", {}), ("inspect_notices", {"path": "case.json"}),
            ("read_deadline", dict(SUBMISSION, source="other")),
            ("read_deadline", dict(SUBMISSION, deadline="opening")),
            ("read_deadline", dict(SUBMISSION, lot="LOT-0002")),
            ("read_change", None), ("read_change", {}), ("read_change", {"page": True}),
            ("read_change", {"page": 0}), ("read_change", {"page": 2}),
        ):
            with self.subTest(name=name, args=args), self.assertRaises(ValueError):
                self.case.call(name, args)
