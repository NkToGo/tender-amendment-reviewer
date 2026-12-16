"""Check the standalone walkthrough against the source-backed offline scorers."""

import unittest
from datetime import datetime
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from scripts import replay_investigation, score_evaluation, score_held_out, verify_held_out
from scripts.compare_deadlines import read_notice
from scripts.review import change_descriptions
from scripts.verify_evaluation import DEVELOPMENT, EXTRACTS, MANIFEST, load


PAGE = verify_held_out.ROOT / "walkthrough.html"
LABELS = {"changed": "Changed", "unchanged": "Unchanged", "abstain": "Insufficient evidence"}
REVIEWS = {
    "extension": ("16365-2025", "LOT-0001"),
    "evidence": ("34468-2025", "LOT-0001"),
    "lot-3": ("138130-2025", "LOT-0003"),
    "lot-1": ("138130-2025", "LOT-0001"),
}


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
        cls.reviews = {s.get("id"): s for s in cls.page.findall("body/main/section[@class='review']")}
        cls.groups = score_evaluation.evaluate()["groups"]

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

    def test_self_contained_cases_and_practice_boundary(self):
        ids = [node.get("id") for node in self.page.iter() if node.get("id")]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(list(self.reviews), list(REVIEWS))
        self.assertEqual([a.get("href") for a in self.page.findall(".//nav/a")],
                         ["#extension", "#evidence", "#lot-3"])
        self.assertFalse(self.page.findall(".//*[@src]"))
        self.assertFalse(self.page.findall(".//link"))
        for link in self.page.iter("a"):
            href = link.get("href")
            if href.startswith("#"):
                self.assertIn(href[1:], ids)
            else:
                self.assertTrue(href.startswith("https://ted.europa.eu/en/"))
        self.assertIn("Practice notes clear on reload", text(self.page.find("body/footer")))
        self.assertIn("hidden", self.page.find(".//*[@id='ledger']").attrib)
        for lot in ("lot-3", "lot-1"):
            links = self.reviews[lot].findall(".//div[@class='lots']/a")
            self.assertEqual([a.get("href") for a in links], ["#lot-3", "#lot-1"])

    def test_supported_choices_and_next_steps(self):
        expected = {
            "extension": ("Use 29 January for bids", "Change confirmed · Bids", "#evidence"),
            "evidence": ("ask the buyer to confirm 27 February", "Needs confirmation · Bids", "#lot-3"),
            "lot-3": ("Get the revised specifications", "Follow-up · Lot 3", "#lot-1"),
            "lot-1": ("Keep the Lot 3 change separate", "Follow-up · Lot 1", "#extension"),
        }
        for key, (action, record, next_view) in expected.items():
            with self.subTest(key=key):
                review = self.reviews[key]
                self.assertIn("Practice only", text(review))
                choices = review.findall(".//label")
                self.assertEqual(len(choices), 3)
                for choice in choices:
                    self.assertEqual(choice.find("input").get("name"), key)
                supported = [text(c) for c in choices if "data-supported" in c.find("input").attrib]
                self.assertEqual(len(supported), 1)
                self.assertIn(action, supported[0])
                self.assertEqual(len(review.findall(".//div[@class='feedback']//p")), 3)
                receipt = review.find(".//div[@class='receipt']")
                self.assertEqual(text(receipt.find("h2")), record)
                self.assertEqual(receipt.find(".//a").get("href"), next_view)

    def test_workflow_illustrations_in_readme(self):
        readme = (PAGE.parent / "README.md").read_text(encoding="utf-8")
        self.assertLess(readme.index("## What it does"), readme.index("<picture>"))
        self.assertLess(readme.index("</picture>"), readme.index("## Build and test"))
        for path, attr in (("docs/workflow-phone.svg", "srcset"), ("docs/workflow.svg", "src")):
            with self.subTest(path=path):
                self.assertIn(f'{attr}="{path}"', readme)
                svg = ET.parse(PAGE.parent / path)
                labels = [text(node) for node in svg.iter("{http://www.w3.org/2000/svg}text")]
                for label in ("30 Jan", "9 Jan", "Bid due 27 Feb", "Needs confirmation"):
                    self.assertIn(label, labels)

    def check_sources(self, section, row):
        links = section.findall(".//a[@target]")
        self.assertEqual(len(links), 2)
        for link, role in zip(links, ("original", "amendment")):
            number = row[role]
            self.assertIn(number, text(link))
            self.assertEqual(link.get("href"), f"https://ted.europa.eu/en/notice/{number}/xml")
        if "data-lot" in section.attrib:
            self.assertEqual(section.get("data-lot"), row["lotId"])
            self.assertIn(f"Lot {int(row['lotId'].split('-')[1])}", text(section.find("div")))
        else:
            self.assertIn(row["lotId"], text(section))

    def test_case_dates_and_descriptions_match_published_evidence(self):
        targets = load(DEVELOPMENT / "expectations.json")["reviews"]
        for key, (amendment, lot) in REVIEWS.items():
            with self.subTest(key=key):
                review = self.reviews[key]
                row = next(r for r in targets if (r["amendment"], r["lotId"]) == (amendment, lot))
                self.check_sources(review, row)
                cells = review.findall(".//table/tbody/tr/td")
                dates = [row[name][role] for name in ("submission", "questions")
                         for role in ("original", "amendment")]
                self.assertEqual(len(cells), len(dates))
                for cell, value in zip(cells, dates):
                    if value is None:
                        self.assertEqual(text(cell), "Missing")
                        self.assertIsNone(cell.find("time"))
                    else:
                        self.assertEqual(cell.find("time").get("datetime"), value)
                        date = datetime.fromisoformat(value)
                        month = {1: "Jan", 2: "Feb", 3: "Mar"}[date.month]
                        clock = date.strftime("%H:%M:%S" if date.second else "%H:%M")
                        self.assertTrue(value.endswith("+01:00"))
                        self.assertEqual(text(cell), f"{date.day} {month} {clock} CET")
                directory = MANIFEST.parent / "sources" if key == "evidence" else EXTRACTS
                root, _ = read_notice(directory / f"{amendment}.xml")
                passages = list(change_descriptions(root, lot))
                quotes = review.findall(".//div[@class='quote']/blockquote")
                self.assertEqual([text(q) for q in quotes], passages)
                if not passages:
                    self.assertIn("No English change description names Lot 1", text(review))

    def test_additional_ai_summaries_match_recordings(self):
        first, second = self.groups[2:]
        for group in (first, second):
            self.assertEqual(group["mode"], "local_model")
            rows = {(r["amendment"], r["lotId"]): r for r in group["reviews"]}
            for key, expected in (("extension", ["changed", "abstain"]),
                                  ("lot-1", ["abstain", "abstain"])):
                row = rows[REVIEWS[key]]
                self.assertEqual([row["decisions"][d]["actual"] for d in ("submission", "questions")],
                                 expected)
        self.assertIn("extension to 29 January", text(self.reviews["extension"].find(".//details")))
        self.assertIn("no claims", text(self.reviews["lot-1"].find(".//details")))
        lot_three = [next(r for r in group["reviews"] if (r["amendment"], r["lotId"]) == REVIEWS["lot-3"])
                     for group in (first, second)]
        self.assertEqual(lot_three[0]["status"], "stopped")
        self.assertFalse(lot_three[1]["passed"])
        self.assertEqual([d["actual"] for d in lot_three[1]["decisions"].values()],
                         ["unchanged", "unchanged"])
        self.assertIn("withheld those claims", text(self.reviews["lot-3"].find(".//details")))

    def test_reference_fields_excerpts_and_both_recorded_outcomes(self):
        evidence = self.reviews["evidence"]
        ai = evidence.find(".//details[@id='investigation']")
        first, second = self.groups[:2]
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
        change = load(MANIFEST)["sources"]["amendment"]["changeDescription"]
        reported = datetime.fromisoformat(change["reportedSubmissionDeadline"])
        self.assertEqual(text(evidence.find(".//mark")), reported.strftime("%d/%m/%Y"))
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
        self.assertEqual(text(evidence.find(".//div[@id='buyer-note']/blockquote")), passage)

    def test_every_held_out_cell_matches_the_recording_and_answer_key(self):
        results = self.page.find("body/main/details[@id='results']")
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
