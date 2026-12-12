"""Compare a lot's structured submission and question deadlines in two TED notices."""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET


NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "efac": "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1",
    "efbc": "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1",
}
PERIODS = {
    "submission": "TenderSubmissionDeadlinePeriod",
    "questions": "AdditionalInformationRequestPeriod",
}
OFFSET = r"[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00)"
END_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(" + OFFSET + r")?")
END_TIME = re.compile(r"[0-9]{2}:[0-9]{2}:[0-9]{2}(" + OFFSET + r")")


def required_text(element, path):
    fields = element.findall(path, NS)
    if len(fields) != 1 or not (fields[0].text or "").strip():
        raise ValueError(f"Expected one nonempty {path}")
    return fields[0].text.strip()


def publication_number(value):
    if not re.fullmatch(r"0*[1-9][0-9]*-[0-9]{4}", value):
        raise ValueError("Expected a TED publication number, such as 751779-2024")
    return value.lstrip("0")


def read_notice(path):
    raw = path.read_bytes()
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise ValueError(f"Cannot parse {path.name}: {error}") from error
    number = required_text(root, ".//efac:Publication/efbc:NoticePublicationID")
    identity = {
        "noticeId": publication_number(number),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    return root, identity


def select_lot(root, lot_id):
    lots = [
        lot for lot in root.findall("cac:ProcurementProjectLot", NS)
        if required_text(lot, "cbc:ID") == lot_id
    ]
    if len(lots) != 1:
        raise ValueError(f"Expected exactly one lot {lot_id} in each notice")
    return lots[0]


def read_deadline(lot, period):
    periods = lot.findall(f"cac:TenderingProcess/cac:{period}", NS)
    if len(periods) != 1:
        return None
    try:
        day = required_text(periods[0], "cbc:EndDate")
        time = required_text(periods[0], "cbc:EndTime")
        # TED can repeat the UTC offset on the date and time. Never assume a local zone.
        day = day.replace("Z", "+00:00")
        time = time.replace("Z", "+00:00")
        date_match = END_DATE.fullmatch(day)
        time_match = END_TIME.fullmatch(time)
        if not date_match or not time_match:
            return None
        if date_match[1] and date_match[1] != time_match[1]:
            return None
        return datetime.fromisoformat(f"{day[:10]}T{time}")
    except ValueError:
        return None


def compare_period(original, amendment, period):
    before = read_deadline(original, period)
    after = read_deadline(amendment, period)
    if before is None or after is None:
        status = "unavailable"
    else:
        status = "unchanged" if before == after else "changed"
    return {
        "status": status,
        "original": before.isoformat() if before else None,
        "amendment": after.isoformat() if after else None,
    }


def compare_deadlines(original_path, amendment_path, lot_id):
    return compare_notices(read_notice(original_path), read_notice(amendment_path), lot_id)


def compare_notices(original_notice, amendment_notice, lot_id):
    """Compare already loaded notices so a review can display the same source bytes."""
    original, original_id = original_notice
    amendment, amendment_id = amendment_notice
    if original_id["noticeId"] == amendment_id["noticeId"]:
        raise ValueError("The two notices have the same publication number")
    previous = required_text(amendment, ".//efac:Changes/efbc:ChangedNoticeIdentifier")
    if publication_number(previous) != original_id["noticeId"]:
        raise ValueError("The amendment references a different original notice")
    procedure = required_text(original, "cbc:ContractFolderID")
    if procedure != required_text(amendment, "cbc:ContractFolderID"):
        raise ValueError("The notices belong to different procedures")

    before = select_lot(original, lot_id)
    after = select_lot(amendment, lot_id)
    return {
        "scope": "structured_fields_only",
        "lotId": lot_id,
        "original": original_id,
        "amendment": amendment_id,
        "deadlines": {
            name: compare_period(before, after, period) for name, period in PERIODS.items()
        },
    }


def print_report(report):
    print(
        f"TED {report['original']['noticeId']} -> {report['amendment']['noticeId']}   "
        f"Lot {report['lotId']}"
    )
    print("Structured fields only. Check the change description before acting.")
    for name, result in report["deadlines"].items():
        print(f"\n{name.capitalize()} ({result['status']})")
        print(f"  Original   {result['original'] or 'unavailable'}")
        print(f"  Amendment  {result['amendment'] or 'unavailable'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="original notice XML")
    parser.add_argument("amendment", type=Path, help="amendment XML")
    parser.add_argument("--lot", required=True, help="lot identifier shared by both notices")
    parser.add_argument("--json", action="store_true", help="include source hashes in a JSON report")
    args = parser.parse_args()
    try:
        report = compare_deadlines(args.original, args.amendment, args.lot)
    except (OSError, ValueError) as error:
        print(f"Comparison failed: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
