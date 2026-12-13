import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import verify_evaluation as evaluation
from scripts.compare_deadlines import NS, read_notice
from scripts.evidence import Investigation


ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, str(ROOT / "scripts" / "verify_evaluation.py")]
EXTRACTS = evaluation.EXTRACTS


class EvaluationTests(unittest.TestCase):
    def test_development_targets_are_separate_from_observed_fields(self):
        with patch("socket.socket", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            report = evaluation.verify()
        self.assertEqual(report["scope"], "development_evidence")
        self.assertFalse(report["publishedFilesChecked"])
        self.assertEqual(report["reservedPairs"], 8)
        actual = {
            (row["amendment"], row["lotId"]): (
                row["structured"]["submission"], row["expected"]["submission"],
                row["structured"]["questions"], row["expected"]["questions"],
            ) for row in report["reviews"]
        }
        no_claim = ("unchanged", "abstain", "unchanged", "abstain")
        self.assertEqual(actual, {
            ("34468-2025", "LOT-0001"): (
                "unchanged", "possible_conflict", "unchanged", "unchanged",
            ),
            ("16365-2025", "LOT-0001"): ("changed", "changed", "unavailable", "abstain"),
            ("197624-2025", "LOT-0001"): ("changed", "changed", "unchanged", "unchanged"),
            ("138130-2025", "LOT-0003"): no_claim,
            ("138130-2025", "LOT-0001"): no_claim,
        })

    def test_cli_is_offline_and_missing_published_files_fail_explicitly(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                COMMAND + ["--json"], cwd=temp, capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(result.stdout), evaluation.verify())
            missing = subprocess.run(
                COMMAND + ["--published", temp], cwd=temp, capture_output=True, text=True,
            )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("Verification failed", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)
        self.assertFalse(missing.stdout)

    def test_annex_is_visible_only_for_the_selected_lot(self):
        before, after = EXTRACTS / "17175-2025.xml", EXTRACTS / "138130-2025.xml"
        selected = Investigation(before, after, "LOT-0003")
        other = Investigation(before, after, "LOT-0001")
        result = selected.call("read_change", {"page": 1})
        self.assertIn("TECHNICAL OFFER for Lot 3", result["quote"])
        self.assertIsNone(result["nextPage"])
        self.assertEqual(other.call("read_change", {"page": 1})["status"], "unavailable")
        with self.assertRaises(ValueError):
            other.resolve(result["citationId"])

    def test_reservations_cannot_reuse_procedures_or_publications(self):
        notice = read_notice(EXTRACTS / "17175-2025.xml")
        notices = {"17175-2025": notice}
        procedure = notice[0].findtext("cbc:ContractFolderID", "", NS)
        pair = {"original": "1-2025", "amendment": "2-2025", "procedure": "separate"}
        evaluation.check_reservations([pair], notices)
        for candidates in [
            [dict(pair, procedure=procedure.upper())],
            [dict(pair, original="017175-2025")],
            [pair, dict(pair, original="3-2025", amendment="4-2025")],
            [pair, dict(pair, original="2-2025", amendment="3-2025", procedure="other")],
        ]:
            with self.subTest(candidates=candidates), self.assertRaises(ValueError):
                evaluation.check_reservations(candidates, notices)

    def test_published_hash_and_retained_values_are_independent_checks(self):
        number = "16365-2025"
        name = f"{number}.xml"
        raw = (EXTRACTS / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        digests = {"publishedSha256": digest, "extractSha256": digest}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / name
            path.write_bytes(raw)
            evaluation.read_extract(number, digests, path.parent)
            changed = raw.replace(b"29th January", b"30th January")
            path.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "published SHA-256"):
                evaluation.read_extract(number, digests, path.parent)
            digests["publishedSha256"] = hashlib.sha256(changed).hexdigest()
            with self.assertRaisesRegex(ValueError, "differs from published evidence"):
                evaluation.read_extract(number, digests, path.parent)
            with patch.object(evaluation, "EXTRACTS", path.parent):
                with self.assertRaisesRegex(ValueError, "extract SHA-256"):
                    evaluation.read_extract(number, digests)

    def test_invented_text_and_unavailable_field_cannot_support_a_target(self):
        data = evaluation.load(evaluation.DEVELOPMENT / "expectations.json")
        row = next(item for item in data["reviews"] if item["amendment"] == "16365-2025")
        notices = {row[key]: read_notice(EXTRACTS / f"{row[key]}.xml")
                   for key in ("original", "amendment")}
        invented = dict(row["submission"], evidence="extended by three weeks")
        with self.assertRaisesRegex(ValueError, "missing submission evidence"):
            evaluation.verify_review(dict(row, submission=invented), notices)
        missing = dict(row["questions"], expected="unchanged", evidence="no change")
        with self.assertRaisesRegex(ValueError, "unsupported questions target"):
            evaluation.verify_review(dict(row, questions=missing), notices)
