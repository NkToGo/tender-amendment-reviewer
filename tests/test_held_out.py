import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import verify_held_out as held
from scripts.compare_deadlines import NS, read_notice
from scripts.verify_evaluation import CASES, load


COMMAND = [sys.executable, str(held.ROOT / "scripts" / "verify_held_out.py")]


class HeldOutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = load(CASES / "reserved.json")["candidates"]
        cls.key = load(held.HELD_OUT / "expectations.json")

    def test_selected_targets_are_offline_and_separate_from_development(self):
        with patch("socket.socket", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            report = held.verify()
        self.assertEqual(report["scope"], "held_out_evidence")
        self.assertFalse(report["publishedFilesChecked"])
        self.assertEqual(report["exclusions"], [])
        self.assertEqual([
            (r["amendment"], r["lotId"], r["eligibleLots"],
             r["expected"]["submission"], r["expected"]["questions"])
            for r in report["reviews"]
        ], [
            ("642063-2025", "LOT-0001", 1, "changed", "abstain"),
            ("644453-2025", "LOT-0001", 1, "changed", "abstain"),
            ("677307-2025", "LOT-0001", 1, "changed", "unchanged"),
            ("688648-2025", "LOT-0021", 17, "abstain", "abstain"),
        ])
        self.assertEqual(report["reviews"][-1]["structured"],
                         {"submission": "changed", "questions": "changed"})
        self.assertEqual({p.stem for p in held.EXTRACTS.glob("*.xml")}, set(self.key["sources"]))

    def test_rejects_reordering_substitution_or_an_unjustified_exclusion(self):
        for change in ("reorder", "skip", "replace", "later lot", "exclusion"):
            key = copy.deepcopy(self.key)
            rows = key["reviews"]
            if change == "reorder":
                rows.reverse()
            elif change == "skip":
                rows.pop()
            elif change == "replace":
                rows[0]["amendment"] = self.pool[4]["amendment"]
            elif change == "later lot":
                rows[-1]["lotId"] = "LOT-0022"
            else:
                key["exclusions"].append(rows[0]["amendment"])
            with self.subTest(change=change), self.assertRaises(ValueError):
                held.verify_selection(self.pool, key)

    def test_only_english_text_targeting_a_common_lot_qualifies(self):
        pair = self.pool[0]
        notices = {
            pair[role]: read_notice(held.EXTRACTS / f"{pair[role]}.xml") for role in held.ROLES
        }
        root = notices[pair["amendment"]][0]
        text = root.find(".//efbc:ChangeDescription", NS)
        text.set("languageID", "FRA")
        self.assertEqual(held.eligible_lots(pair, notices), [])
        text.set("languageID", "ENG")
        root.find(".//efbc:ChangedSectionIdentifier", NS).text = "LOT-0099"
        self.assertEqual(held.eligible_lots(pair, notices), [])
        with self.assertRaisesRegex(ValueError, "procedure"):
            held.eligible_lots(dict(pair, procedure="different"), notices)

    def test_rejects_unissued_and_wrong_deadline_citations(self):
        row = copy.deepcopy(self.key["reviews"][2])
        with self.assertRaisesRegex(ValueError, "change citation"):
            held.verify_citations(dict(row, changeCitation="unknown"))
        row["submission"]["citations"] = row["questions"]["citations"]
        with self.assertRaisesRegex(ValueError, "submission citation"):
            held.verify_citations(row)

    def test_text_pins_allow_checkout_line_endings_but_refuse_changed_content(self):
        digest = hashlib.sha256(b"frozen\n").hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.txt"
            path.write_bytes(b"frozen\r\n")
            held.verify_text(path, digest)
            path.write_bytes(b"changed\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                held.verify_text(path, digest)

    def test_full_source_check_includes_lots_outside_the_selected_review(self):
        number = self.pool[3]["amendment"]
        raw = (held.EXTRACTS / f"{number}.xml").read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        hashes = {"publishedSha256": digest, "extractSha256": digest}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / f"{number}.xml"
            path.write_bytes(raw)
            held.read_source(number, hashes, path.parent)
            changed = raw.replace(b"LOT-0114", b"LOT-9999")
            path.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "published SHA-256"):
                held.read_source(number, hashes, path.parent)
            hashes["publishedSha256"] = hashlib.sha256(changed).hexdigest()
            with self.assertRaisesRegex(ValueError, "differs from published"):
                held.read_source(number, hashes, path.parent)

    def test_command_works_outside_checkout_and_fails_on_missing_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            ok = subprocess.run(COMMAND + ["--json"], cwd=directory, check=True,
                                capture_output=True, text=True)
            self.assertEqual(json.loads(ok.stdout), held.verify())
            missing = subprocess.run(COMMAND + ["--published", directory], cwd=directory,
                                     capture_output=True, text=True)
        self.assertEqual(missing.returncode, 1)
        self.assertFalse(missing.stdout)
        self.assertIn("Verification failed", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)
