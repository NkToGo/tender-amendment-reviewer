"""Verify the offline source records for TED case 34468-2025."""

import argparse
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree as ET


MANIFEST = Path(__file__).resolve().parents[1] / "cases" / "34468-2025" / "case.json"


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, found {actual!r}")


def verify_notice(directory, source, lot_id):
    notice_id = source["noticeId"]
    raw = (directory / f"{notice_id}.xml").read_bytes()
    check(f"{notice_id} SHA-256", hashlib.sha256(raw).hexdigest(), source["sha256"])
    root = ET.fromstring(raw)
    publication = root.find(".//{*}Publication")
    if publication is None:
        raise ValueError(f"{notice_id}: missing publication metadata")
    published_id = publication.findtext("{*}NoticePublicationID", "")
    check("publication ID", published_id.lstrip("0"), notice_id)
    check("publication date", publication.findtext("{*}PublicationDate"),
          source["publishedOn"] + "+01:00")

    lot = root.find(f"{{*}}ProcurementProjectLot[{{*}}ID='{lot_id}']")
    if lot is None:
        raise ValueError(f"{notice_id}: missing lot {lot_id}")
    periods = {
        "TenderSubmissionDeadlinePeriod": source["structuredSubmissionDeadline"],
        "AdditionalInformationRequestPeriod": source["structuredQuestionsDeadline"],
    }
    for period, stamp in periods.items():
        path = f"{{*}}TenderingProcess/{{*}}{period}"
        label = f"{notice_id} {lot_id} {period}"
        check(f"{label} end date", lot.findtext(path + "/{*}EndDate"), stamp[:10] + stamp[-6:])
        check(f"{label} end time", lot.findtext(path + "/{*}EndTime"), stamp[11:])
    return root


def verify_case(directory):
    case = json.loads(MANIFEST.read_text(encoding="utf-8"))
    original = case["sources"]["original"]
    amendment = case["sources"]["amendment"]
    lot_id = case["lotId"]
    verify_notice(directory, original, lot_id)
    root = verify_notice(directory, amendment, lot_id)
    check("amendment ID", amendment["noticeId"], case["caseId"])
    check("previous notice", amendment["replacesNoticeId"], original["noticeId"])
    check("referenced notice", root.findtext(".//{*}Changes/{*}ChangedNoticeIdentifier"),
          original["noticeId"])
    changes = [change for change in root.findall(".//{*}Changes/{*}Change")
               if change.findtext("{*}ChangedSection/{*}ChangedSectionIdentifier") == lot_id]
    check(f"number of changes for {lot_id}", len(changes), 1)

    description = changes[0].findtext("{*}ChangeDescription[@languageID='ENG']", "")
    claim = amendment["changeDescription"]
    old_date = date.fromisoformat(claim["previousSubmissionDate"])
    new_deadline = datetime.fromisoformat(claim["reportedSubmissionDeadline"])
    check("reported deadline offset for CET", new_deadline.strftime("%z"), "+0100")
    extension = f"from {old_date:%d/%m/%Y} to {new_deadline:%d/%m/%Y, %H:%M:%S} CET"
    for phrase in (extension, "NO change to Deadline for requesting additional information"):
        if phrase not in description:
            raise ValueError(f"{lot_id}: expected to find {phrase!r} in the change description")
    check("reported change to question deadline", claim["questionsDeadlineChanged"], False)
    if datetime.fromisoformat(amendment["structuredSubmissionDeadline"]) == new_deadline:
        raise ValueError(f"{lot_id}: the two recorded submission deadlines agree")
    check("question deadline across versions", amendment["structuredQuestionsDeadline"],
          original["structuredQuestionsDeadline"])
    check("expected review", case["expectedReview"], {
        "disposition": "human_review_required",
        "affectedDeadline": "submission",
        "questionsDeadlineChanged": False,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing both notice XML files")
    args = parser.parse_args()
    try:
        verify_case(args.directory)
    except (OSError, ValueError, ET.ParseError, KeyError) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1
    print("Both TED sources match. Lot LOT-0001 has conflicting submission deadlines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
