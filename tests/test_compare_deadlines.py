import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.compare_deadlines import NS, compare_deadlines


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "cases" / "34468-2025" / "sources"
ORIGINAL = SOURCES / "751779-2024.xml"
AMENDMENT = SOURCES / "34468-2025.xml"
LOT = "LOT-0001"
COMMAND = [sys.executable, str(ROOT / "scripts" / "compare_deadlines.py")]


class CompareDeadlinesTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.modified = Path(directory.name) / "amendment.xml"
        self.tree = ET.parse(AMENDMENT)
        self.lot = self.tree.find("cac:ProcurementProjectLot", NS)
        self.process = self.lot.find("cac:TenderingProcess", NS)
        self.submission = self.process.find("cac:TenderSubmissionDeadlinePeriod", NS)

    def compare_modified(self):
        self.tree.write(self.modified, encoding="utf-8")
        return compare_deadlines(ORIGINAL, self.modified, LOT)["deadlines"]

    def test_published_pair_compares_fields_without_reading_the_extension_from_prose(self):
        result = subprocess.run(
            COMMAND + [str(ORIGINAL), str(AMENDMENT), "--lot", LOT, "--json"],
            capture_output=True, text=True, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["scope"], "structured_fields_only")
        self.assertEqual(report["lotId"], LOT)
        for key, source in (("original", ORIGINAL), ("amendment", AMENDMENT)):
            self.assertEqual(report[key]["noticeId"], source.stem)
            self.assertEqual(report[key]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        for key, stamp in (
            ("submission", "2025-01-30T12:00:00+01:00"),
            ("questions", "2025-01-09T23:59:59+01:00"),
        ):
            self.assertEqual(report["deadlines"][key], {
                "status": "unchanged", "original": stamp, "amendment": stamp,
            })

    def test_only_the_selected_lot_and_period_change(self):
        other_lot = copy.deepcopy(self.lot)
        other_lot.find("cbc:ID", NS).text = "LOT-0002"
        self.tree.getroot().insert(0, other_lot)
        self.submission.find("cbc:EndDate", NS).text = "2025-02-27+01:00"
        deadlines = self.compare_modified()
        self.assertEqual(deadlines["submission"]["status"], "changed")
        self.assertEqual(deadlines["submission"]["amendment"], "2025-02-27T12:00:00+01:00")
        self.assertEqual(deadlines["questions"]["status"], "unchanged")

    def test_questions_can_change_independently_of_the_submission_deadline(self):
        questions = self.process.find("cac:AdditionalInformationRequestPeriod", NS)
        questions.find("cbc:EndTime", NS).text = "17:00:00+01:00"
        deadlines = self.compare_modified()
        self.assertEqual(deadlines["questions"]["status"], "changed")
        self.assertEqual(deadlines["submission"]["status"], "unchanged")

    def test_equal_instants_with_different_offsets_keep_both_recorded_times(self):
        self.submission.find("cbc:EndDate", NS).text = "2025-01-30Z"
        self.submission.find("cbc:EndTime", NS).text = "11:00:00Z"
        result = self.compare_modified()["submission"]
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(result["original"], "2025-01-30T12:00:00+01:00")
        self.assertEqual(result["amendment"], "2025-01-30T11:00:00+00:00")

    def test_incomplete_or_inconsistent_timestamp_preserves_the_other_evidence(self):
        for value in ("", "12:00:00", "12:00:00+02:00", "25:00:00+01:00"):
            with self.subTest(value=value):
                self.submission.find("cbc:EndTime", NS).text = value
                deadlines = self.compare_modified()
                self.assertEqual(deadlines["submission"]["status"], "unavailable")
                self.assertIsNone(deadlines["submission"]["amendment"])
                self.assertEqual(deadlines["submission"]["original"], "2025-01-30T12:00:00+01:00")
                self.assertEqual(deadlines["questions"]["status"], "unchanged")

    def test_missing_and_duplicate_periods_are_unavailable(self):
        self.process.remove(self.submission)
        self.assertEqual(self.compare_modified()["submission"]["status"], "unavailable")
        self.process.extend([self.submission, copy.deepcopy(self.submission)])
        self.assertEqual(self.compare_modified()["submission"]["status"], "unavailable")

    def test_missing_on_both_sides_is_unavailable(self):
        source = ET.parse(ORIGINAL)
        original_path = self.modified.with_name("original.xml")
        for tree, path in ((source, original_path), (self.tree, self.modified)):
            process = tree.find("cac:ProcurementProjectLot/cac:TenderingProcess", NS)
            process.remove(process.find("cac:AdditionalInformationRequestPeriod", NS))
            tree.write(path, encoding="utf-8")
        deadlines = compare_deadlines(original_path, self.modified, LOT)["deadlines"]
        self.assertEqual(deadlines["questions"], {
            "status": "unavailable", "original": None, "amendment": None,
        })
        self.assertEqual(deadlines["submission"]["status"], "unchanged")

    def test_date_without_offset_uses_the_explicit_time_offset(self):
        self.submission.find("cbc:EndDate", NS).text = "2025-01-30"
        self.assertEqual(self.compare_modified()["submission"]["status"], "unchanged")
        self.submission.find("cbc:EndTime", NS).text = "12:00:00+14:01"
        self.assertEqual(self.compare_modified()["submission"]["status"], "unavailable")

    def test_invalid_xml_or_unknown_encoding_identifies_the_file(self):
        for raw in (b"<unfinished>", b'<?xml version="1.0" encoding="unknown-xml-encoding"?><a/>'):
            with self.subTest(raw=raw):
                self.modified.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, "Cannot parse amendment.xml"):
                    compare_deadlines(ORIGINAL, self.modified, LOT)

    def test_rejects_missing_or_ambiguous_lot(self):
        self.lot.find("cbc:ID", NS).text = "LOT-0002"
        with self.assertRaisesRegex(ValueError, "exactly one lot"):
            self.compare_modified()
        self.lot.find("cbc:ID", NS).text = LOT
        self.tree.getroot().append(copy.deepcopy(self.lot))
        with self.assertRaisesRegex(ValueError, "exactly one lot"):
            self.compare_modified()

    def test_rejects_wrong_procedure(self):
        self.tree.find("cbc:ContractFolderID", NS).text = "other-procedure"
        with self.assertRaisesRegex(ValueError, "different procedures"):
            self.compare_modified()

    def test_unrelated_pair_exits_without_a_report(self):
        self.tree.find(".//efbc:ChangedNoticeIdentifier", NS).text = "999999-2024"
        self.tree.write(self.modified, encoding="utf-8")
        result = subprocess.run(
            COMMAND + [str(ORIGINAL), str(self.modified), "--lot", LOT, "--json"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("different original notice", result.stderr)
        self.assertEqual(result.stdout, "")
