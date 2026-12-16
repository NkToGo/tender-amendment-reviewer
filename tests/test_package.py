import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
NAME = "tender-amendment-reviewer"


class PortableInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        base = Path(workspace.name)
        runtime = base / "clean python"
        venv.EnvBuilder(with_pip=False).create(runtime)
        cls.python = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        cls.archive = base / f"{NAME}.zip"
        subprocess.run(
            [cls.python, "-E", ROOT / "tools/build_package.py", "--output-dir", base],
            cwd=base, check=True, capture_output=True,
        )

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.history = self.home / ".tender-amendment-reviewer"
        self.app = self.install("first install")

    def install(self, destination):
        folder = self.home / destination
        with ZipFile(self.archive) as package:
            package.extractall(folder)
        return folder / NAME

    def execute(self, *args, answers="", code=0):
        result = subprocess.run(
            [self.python, "-E", "-B", "-X", "utf8", *args],
            cwd=self.home, env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            input=answers, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout if not code else result.stderr

    def tender(self, *args, **kwargs):
        return self.execute(self.app / "tender.py", *args, **kwargs)

    def test_build_ignores_extra_files_and_preserves_cited_bytes(self):
        for path in ("INSTALL.md", "README.md", "docs/held-out.md", "docs/interactive-demo.svg",
                     "docs/workflow.svg", "docs/workflow-phone.svg", "walkthrough.html"):
            with self.subTest(path=path):
                self.assertEqual((self.app / path).read_text(encoding="utf-8"),
                                 (ROOT / path).read_text(encoding="utf-8"))
        sources = list((self.app / "cases").rglob("*.xml"))
        self.assertEqual(len(sources), 16)
        for path in sources:
            self.assertEqual(path.read_bytes(), (ROOT / path.relative_to(self.app)).read_bytes())
        tools = self.app / "tools"
        tools.mkdir()
        for name in ("build_package.py", "package-files.txt"):
            shutil.copyfile(ROOT / "tools" / name, tools / name)
        for name in (".env", "reviews.sqlite3", "model.gguf", "cases/extra.xml", "docs/notes.md"):
            (self.app / name).write_bytes(b"exclude from archive")
        source = self.app / "tender.py"
        source.write_bytes(source.read_bytes().replace(b"\n", b"\r\n"))
        output = self.execute(tools / "build_package.py")
        self.assertIn(hashlib.sha256(self.archive.read_bytes()).hexdigest(), output)
        self.assertEqual((self.app / "dist" / self.archive.name).read_bytes(), self.archive.read_bytes())

    def test_catalogue_opens_each_verified_pair_and_lot_without_writing_history(self):
        self.assertIn("python tender.py sample", self.tender())
        rows = self.tender("list").splitlines()
        self.assertEqual(len(rows), 9)
        for row in rows:
            number, original, _, amendment, lot, group = row.split()
            with self.subTest(number=number):
                result = self.tender("sample", number)
                self.assertIn(f"Sample {number} | {group} | Manual review", result)
                self.assertIn(f"TED {original} -> {amendment}   Lot {lot}", result)
                self.assertIn("No decisions saved", result)
        self.assertIn("choose a sample", self.tender("sample", "0", code=2))
        self.assertFalse(self.history.exists())

    def test_explicit_state_directory_follows_the_caller_and_keeps_lots_separate(self):
        options = ("--state-dir", "case notes")
        self.tender("sample", "4", *options, "--record", answers="EF\n1\n1\nObtain annex.\ny\n")
        self.assertTrue((self.home / "case notes/reviews.sqlite3").is_file())
        self.assertIn("Obtain annex.", self.tender("sample", "4", *options))
        self.assertNotIn("Obtain annex.", self.tender("sample", "5", *options))
        self.assertFalse(self.history.exists())

    def test_sample_survives_reinstallation_and_stays_out_of_regular_history(self):
        preview = self.tender("sample")
        self.assertIn("2025-01-30T12:00:00+01:00", preview)
        self.assertIn("27/02/2025", preview)
        saved = self.tender("sample", "--record", answers="AB\n1\n1\nAsk about February.\ny\n")
        self.assertIn("Decision saved locally", saved)
        self.assertTrue((self.history / "samples/reviews.sqlite3").is_file())
        self.app = self.install("fresh copy")
        self.assertIn("Ask about February.", self.tender("sample", "1"))
        files = self.app / "cases/34468-2025/sources"
        shutil.copyfile(files / "751779-2024.xml", self.home / "original notice.xml")
        shutil.copyfile(files / "34468-2025.xml", self.home / "amendment.xml")
        args = ("review", "original notice.xml", "amendment.xml", "--lot", "LOT-0001")
        self.assertIn("No decisions saved", self.tender(*args))
        self.tender(*args, "--record", answers="CD\n2\n3\nKeep question deadline.\ny\n")
        self.assertIn("Keep question deadline.", self.tender(*args))
        self.assertTrue((self.history / "reviews.sqlite3").is_file())
        self.assertNotIn("Keep question deadline.", self.tender("sample"))

    def test_recordings_and_scripted_replay_work_from_the_archive(self):
        reviews = self.tender("recordings")
        self.assertEqual(reviews.count("Recorded review |"), 4)
        self.assertEqual(reviews.count("Manual review required"), 4)
        scores = self.tender("scores")
        self.assertIn("No new model calls", scores)
        self.assertIn("withheld 2 supported and 2 unsupported", scores)
        scripts = self.app / "scripts"
        self.assertIn("possible_conflict", self.execute(scripts / "replay_investigation.py", "--json"))
        self.execute(scripts / "score_evaluation.py")
        self.assertFalse(self.history.exists())

    def test_altered_sample_is_rejected_before_recording(self):
        path = self.app / "cases/34468-2025/sources/34468-2025.xml"
        path.write_bytes(path.read_bytes() + b"\n")
        error = self.tender("sample", "--record", code=1)
        self.assertIn("Sample verification failed", error)
        self.assertFalse(self.history.exists())
