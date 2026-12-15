"""Check the standalone walkthrough against the source-backed offline scorers."""

import unittest
from datetime import datetime
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from scripts import replay_investigation, score_evaluation, score_held_out, verify_held_out
from scripts.verify_evaluation import MANIFEST, load


PAGE = verify_held_out.ROOT / "walkthrough.html"
LABELS = {"changed": "Changed", "unchanged": "Unchanged", "abstain": "Insufficient evidence"}


class WalkthroughParser(HTMLParser):
    """Keep the text, links and table cells together without a browser dependency."""

    def __init__(self):
        super().__init__()
        self.tree = ET.TreeBuilder()

    def handle_starttag(self, tag, attrs):
        self.tree.start(tag, dict(attrs))
        if tag in ("meta", "input"):
            self.tree.end(tag)

    def handle_data(self, data):
        self.tree.data(data)

    def handle_endtag(self, tag):
        self.tree.end(tag)


def text(element):
    return " ".join("".join(element.itertext()).split())


def stamp(value):
    if value is None:
        return "Missing"
    date = datetime.fromisoformat(value)
    month = {10: "Oct", 11: "Nov"}[date.month]
    return f"{date.day} {month} {date:%H:%M} UTC{value[-6:]}"


class WalkthroughTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parser = WalkthroughParser()
        parser.feed(PAGE.read_text(encoding="utf-8"))
        parser.close()
        cls.page = parser.tree.close()
        cls.chapters = {s.get("id"): s for s in cls.page.findall("body/main/section")}

    def test_guided_links_open_the_site_and_keep_the_offline_copy(self):
        site = "https://nktogo.github.io/tender-amendment-reviewer/"
        for path, label in (
            ("README.md", "![Try it yourself Interactive Demo](docs/interactive-demo.svg)"),
            ("INSTALL.md", "Open the guided walkthrough"),
        ):
            with self.subTest(path=path):
                document = (PAGE.parent / path).read_text(encoding="utf-8")
                self.assertIn(f"[{label}]({site})", document)
                self.assertIn("[walkthrough.html](walkthrough.html)", document)

    def test_self_contained_chapters_and_practice_boundary(self):
        self.assertEqual(list(self.chapters), ["evidence", "investigation", "decision", "results"])
        self.assertEqual([a.get("href") for a in self.page.findall(".//nav//a")],
                         ["#" + key for key in self.chapters])
        self.assertFalse(self.page.findall(".//*[@src]"))
        self.assertFalse(self.page.findall(".//link"))
        for link in self.page.findall(".//a"):
            href = link.get("href")
            if href.startswith("#"):
                self.assertIn(href[1:], self.chapters)
            else:
                self.assertTrue(href.startswith("https://ted.europa.eu/en/"))
        practice = self.chapters["decision"]
        self.assertIn("Practice only", text(practice))
        self.assertIn("Reloading clears", text(practice))
        self.assertEqual([text(option) for option in practice.iter("label")],
                         ["Needs confirmation", "Change confirmed", "No change"])

    def check_sources(self, section, row):
        links = section.findall(".//a[@target]")
        self.assertEqual(len(links), 2)
        for link, role in zip(links, ("original", "amendment")):
            number = row[role]
            self.assertIn(number, text(link))
            self.assertEqual(link.get("href"), f"https://ted.europa.eu/en/notice/{number}/xml")
        self.assertIn(row["amendment"], text(section))
        self.assertIn(row["lotId"], text(section))

    def test_reference_fields_excerpts_and_both_recorded_outcomes(self):
        evidence, ai = self.chapters["evidence"], self.chapters["investigation"]
        first, second = score_evaluation.evaluate()["groups"][:2]
        self.assertEqual([first["mode"], second["mode"]], ["local_model", "local_model"])
        self.assertIn("Recorded local runs", text(ai))
        self.assertEqual(replay_investigation.replay()["mode"], "scripted_replay")
        self.assertIn("separate scripted replay", text(ai))
        self.assertEqual(first["reviews"][0]["status"], "stopped")
        self.assertEqual(text(ai.find(".//article[@id='direct']/strong")), "Stopped")
        review = second["reviews"][0]
        self.assertTrue(review["passed"])
        self.assertEqual(review["decisions"]["submission"]["actual"], "possible_conflict")
        self.assertEqual(text(ai.find(".//article[@id='wording']/strong")), "Possible conflict")
        self.check_sources(evidence, review)
        case = load(MANIFEST)["sources"]["amendment"]
        self.assertEqual([t.get("datetime") for t in evidence.iter("time")], [
            case["structuredSubmissionDeadline"], case["changeDescription"]["reportedSubmissionDeadline"],
        ])
        self.assertEqual([text(t) for t in evidence.iter("time")], ["30 Jan 2025", "27 Feb 2025"])
        run = load(MANIFEST.parent / second["record"])
        trace = run["trace"]
        self.assertEqual(len(ai.findall(".//li")), len(trace))
        fields = [run["citations"][step["citationId"]]["end"]
                  for step in trace if step["tool"] == "read_deadline"]
        self.assertEqual([t.get("datetime") for t in ai.iter("time")], fields)
        self.assertEqual([text(t) for t in ai.iter("time")], [
            "30 Jan 2025 · 12:00 CET", "9 Jan 2025 · 23:59:59 CET",
        ] * 2)
        quotes = [run["findings"][key]["excerpt"] for key in ("submission", "questions")]
        self.assertEqual([text(q) for q in ai.iter("blockquote")], quotes)
        passage = run["citations"][run["findings"]["submission"]["passage"]]["quote"]
        self.assertEqual([text(q) for q in evidence.iter("blockquote")], [quotes[0], passage])

    def test_every_held_out_cell_matches_the_recording_and_answer_key(self):
        results = self.chapters["results"]
        verified = verify_held_out.verify()
        verify_held_out.verify_text(score_held_out.RECORD, score_held_out.RECORD_SHA256)
        recordings = load(score_held_out.RECORD)
        report = score_held_out.evaluate(verified, recordings)
        targets = load(verify_held_out.HELD_OUT / "expectations.json")["reviews"]
        self.assertIn("Recorded local AI", text(results))
        missed = report["reviewer"]["missedAlerts"]
        self.assertEqual(text(results.find(".//div[@class='outcome']/strong")),
                         f"{missed['total'] - missed['count']} of {missed['total']}")
        cases = results.findall(".//div[@class='sheet cases']/details")
        self.assertEqual(len(cases), len(targets))
        reviewed = report["proposals"]["reviews"]
        for case, target, recorded, scored in zip(cases, targets, recordings, reviewed):
            with self.subTest(amendment=target["amendment"]):
                self.check_sources(case, target)
                self.assertEqual(recorded["report"]["mode"], "local_model")
                citation = recorded["report"]["citations"][target["changeCitation"]]
                self.assertEqual(case.find(".//blockquote").text, citation["quote"])
                self.assertIn(target["review"], text(case))
                deadlines = ("submission", "questions")
                dates = [target[key][role] for role in ("original", "amendment") for key in deadlines]
                self.assertEqual([t.get("datetime") for t in case.iter("time")],
                                 [date for date in dates if date])
                decisions = [scored["decisions"][key] for key in deadlines]
                proposed = [LABELS[d["actual"]] for d in decisions]
                shown = ["Manual review" if d.get("withheldByHost") else LABELS[d["actual"]]
                         for d in decisions]
                summary = "Manual review" if "Manual review" in shown else "Change alert"
                self.assertIn(summary, text(case.find("summary")))
                self.assertEqual([[text(cell) for cell in row] for row in case.iter("tr")], [
                    ["2025", "Submission", "Questions"],
                    ["Original", stamp(dates[0]), stamp(dates[1])],
                    ["Amendment", stamp(dates[2]), stamp(dates[3])],
                    ["AI proposed", *proposed], ["Reviewer saw", *shown],
                    ["Expected", *[LABELS[d["expected"]] for d in decisions]],
                ])
