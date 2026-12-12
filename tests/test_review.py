import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.compare_deadlines import NS
from scripts.review import change_descriptions


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "cases" / "34468-2025" / "sources"
ORIGINAL = SOURCES / "751779-2024.xml"
AMENDMENT = SOURCES / "34468-2025.xml"
REASON = "Ask the buyer's team about 27 February."
ANSWERS = f"AB\n1\n1\n{REASON}\ny\n"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.temp = Path(directory.name)
        self.state = self.temp / "review data #1"
        self.database = self.state / "reviews.sqlite3"

    def review(self, original=ORIGINAL, amendment=AMENDMENT, lot="LOT-0001", answers=None, code=0):
        command = [
            sys.executable, "-X", "utf8", str(ROOT / "scripts" / "review.py"),
            str(original), str(amendment), "--lot", lot, "--state-dir", str(self.state),
        ]
        if answers is not None:
            command.append("--record")
        result = subprocess.run(
            command, input=answers or "", capture_output=True, encoding="utf-8", cwd=self.temp,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout if code == 0 else result.stderr

    def test_preview_keeps_source_text_separate_and_creates_no_state(self):
        preview = self.review()
        self.assertIn("Submission (unchanged)", preview)
        self.assertIn("2025-01-30T12:00:00+01:00", preview)
        self.assertIn("Questions (unchanged)", preview)
        self.assertIn("2025-01-09T23:59:59+01:00", preview)
        self.assertIn("27/02/2025, 12:00:00 CET", preview)
        self.assertIn("NO change to Deadline for requesting additional information", preview)
        self.assertIn("No decisions saved", preview)
        self.assertFalse(self.state.exists())

    def test_separate_process_reopens_decision_after_both_sources_move(self):
        self.assertIn("Decision saved locally", self.review(answers=ANSWERS))
        saved = self.database.read_bytes()
        renamed = [self.temp / "before.xml", self.temp / "after.xml"]
        for path, source in zip(renamed, (ORIGINAL, AMENDMENT)):
            path.write_bytes(source.read_bytes())
        reopened = self.review(*renamed)
        self.assertRegex(reopened, r"T\d\d:\d\d:\d\d\+00:00 \| AB \| Submission \| Needs confirmation")
        self.assertIn(REASON, reopened)
        self.assertIn("27/02/2025", reopened)
        self.assertEqual(self.database.read_bytes(), saved)

    def test_each_deadline_and_later_decisions_keep_their_own_history(self):
        self.review(answers=ANSWERS)
        self.review(answers="CD\n2\n3\nRetain the questions cutoff.\nyes\n")
        self.review(answers="EF\n1\n2\nBuyer confirmed the extension.\ny\n")
        history = self.review()
        first = history.index("AB | Submission | Needs confirmation")
        second = history.index("CD | Questions | No change")
        third = history.index("EF | Submission | Change confirmed")
        self.assertLess(first, second)
        self.assertLess(second, third)
        self.assertEqual(history.count(REASON), 1)

    def test_same_publication_numbers_with_different_bytes_never_reuse_decisions(self):
        self.review(answers=ANSWERS)
        for source in (ORIGINAL, AMENDMENT):
            with self.subTest(source=source.name):
                changed = self.temp / source.name
                changed.write_bytes(source.read_bytes() + b"\n")
                paths = (changed, AMENDMENT) if source == ORIGINAL else (ORIGINAL, changed)
                reopened = self.review(*paths)
                self.assertIn("different file versions", reopened)
                self.assertIn("No decisions saved", reopened)
                self.assertNotIn(REASON, reopened)
        self.assertIn(REASON, self.review())

    def test_lot_scopes_both_change_text_and_history(self):
        paths = []
        for source in (ORIGINAL, AMENDMENT):
            tree = ET.parse(source)
            extra = copy.deepcopy(tree.find("cac:ProcurementProjectLot", NS))
            extra.find("cbc:ID", NS).text = "LOT-0002"
            tree.getroot().append(extra)
            path = self.temp / source.name
            tree.write(path, encoding="utf-8")
            paths.append(path)
        self.review(*paths, answers=ANSWERS)
        other = self.review(*paths, lot="LOT-0002")
        self.assertIn("No English description", other)
        self.assertNotIn("27/02/2025", other)
        self.assertNotIn(REASON, other)
        self.assertNotIn("different file versions", other)

    def test_multiple_changes_use_every_matching_section_and_only_english_text(self):
        root = ET.parse(AMENDMENT).getroot()
        changes = root.find(".//efac:Changes", NS)
        first = changes.find("efac:Change", NS)
        shared = copy.deepcopy(first)
        shared.find("efbc:ChangeDescription", NS).text = "Joint extension."
        second = copy.deepcopy(shared.find("efac:ChangedSection", NS))
        second.find("efbc:ChangedSectionIdentifier", NS).text = "LOT-0002"
        shared.append(second)
        translated = copy.deepcopy(shared.find("efbc:ChangeDescription", NS))
        translated.set("languageID", "FRA")
        translated.text = "Prolongation."
        shared.append(translated)
        changes.append(shared)
        descriptions = list(change_descriptions(root, "LOT-0001"))
        self.assertEqual(len(descriptions), 2)
        self.assertIn("27/02/2025", descriptions[0])
        self.assertEqual(descriptions[1], "Joint extension.")
        self.assertEqual(list(change_descriptions(root, "LOT-0002")), ["Joint extension."])

    def test_cancellation_invalid_answers_and_interruption_write_nothing(self):
        for answers, code in (
            ("AB\n1\n1\nUnsure.\n\n", 0), ("   \n", 1), ("AB\n0\n", 1),
            ("AB\n2\n4\n", 1), ("AB\n1\n1\n  \n", 1), ("AB\n2\n3\nChecked.\n", 1),
        ):
            with self.subTest(answers=answers):
                self.review(answers=answers, code=code)
                self.assertFalse(self.state.exists())

    def test_invalid_pair_cannot_create_review(self):
        error = self.review(ORIGINAL, ORIGINAL, answers=ANSWERS, code=1)
        self.assertIn("same publication number", error)
        self.assertFalse(self.state.exists())

    def test_corrupt_storage_is_preserved_and_reported(self):
        self.state.mkdir()
        self.database.write_bytes(b"damaged history")
        self.assertIn("Review failed", self.review(answers=ANSWERS, code=1))
        self.assertEqual(self.database.read_bytes(), b"damaged history")
