"""Verify development evidence and list the expected decisions without running a model."""

import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from .compare_deadlines import NS, PERIODS, compare_notices, publication_number, read_notice
    from .evidence import change_passages
    from .verify_case import MANIFEST, check, verify_case
else:
    from compare_deadlines import NS, PERIODS, compare_notices, publication_number, read_notice
    from evidence import change_passages
    from verify_case import MANIFEST, check, verify_case


CASES = MANIFEST.parents[1]
DEVELOPMENT = CASES / "development"
EXTRACTS = DEVELOPMENT / "extracts"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def projection(root):
    """Compare every retained lot and change, including those outside the scored rows."""
    def values(node, path):
        return [(item.attrib, item.text) for item in node.findall(path, NS)]

    lots = [
        (values(lot, "cbc:ID"), [
            (period, values(item, "cbc:EndDate"), values(item, "cbc:EndTime"))
            for period in PERIODS.values()
            for item in lot.findall(f"cac:TenderingProcess/cac:{period}", NS)
        ])
        for lot in root.findall("cac:ProcurementProjectLot", NS)
    ]
    changes = [
        (values(change, "efbc:ChangeDescription"),
         values(change, "efac:ChangedSection/efbc:ChangedSectionIdentifier"))
        for change in root.findall(".//efac:Changes/efac:Change", NS)
    ]
    return (
        values(root, "cbc:ContractFolderID"),
        values(root, ".//efac:Publication/efbc:NoticePublicationID"),
        values(root, ".//efac:Publication/efbc:PublicationDate"),
        values(root, ".//efac:Changes/efbc:ChangedNoticeIdentifier"),
        lots, changes,
    )


def read_extract(number, digests, published=None):
    check("publication number", publication_number(number), number)
    extract = read_notice(EXTRACTS / f"{number}.xml")
    check("extract ID", extract[1]["noticeId"], number)
    check(f"{number} extract SHA-256", extract[1]["sha256"], digests["extractSha256"])
    if published is not None:
        root, identity = read_notice(published / f"{number}.xml")
        check(f"{number} published SHA-256", identity["sha256"], digests["publishedSha256"])
        if projection(root) != projection(extract[0]):
            raise ValueError(f"{number} extract differs from published evidence")
    return extract


def check_reservations(candidates, notices):
    """Keep versions of one procedure on the same side of the split."""
    procedures = {
        root.findtext("cbc:ContractFolderID", "", NS).strip().casefold()
        for root, _ in notices.values()
    }
    numbers = set(notices)
    for pair in candidates:
        procedure = pair["procedure"].strip().casefold()
        if not procedure or procedure in procedures:
            raise ValueError("Missing or repeated procedure in reserved cases")
        procedures.add(procedure)
        for role in ("original", "amendment"):
            number = publication_number(pair[role])
            if number in numbers:
                raise ValueError(f"Repeated publication {number} in reserved cases")
            numbers.add(number)


def verify_review(row, notices):
    original, amendment = notices[row["original"]], notices[row["amendment"]]
    lot = row["lotId"]
    label = f"{row['amendment']} {lot}"
    fields = compare_notices(original, amendment, lot)["deadlines"]
    passages = [text for _, text in change_passages(amendment[0], lot)]
    if "otherChange" in row:
        phrase = row["otherChange"]
        if phrase is None:
            check(f"{label} lot text", passages, [])
        elif not phrase or not any(phrase in text for text in passages):
            raise ValueError(f"{label} missing lot-specific change")

    for name in PERIODS:
        target = row[name]
        for role in ("original", "amendment"):
            check(f"{label} {name} {role}", fields[name][role], target[role])
        expected, phrase = target["expected"], target["evidence"]
        if expected == "abstain":
            check(f"{label} {name} evidence", phrase, None)
            continue
        comparison = fields[name]["status"]
        if comparison == "unavailable" or expected not in (comparison, "possible_conflict"):
            raise ValueError(f"{label} unsupported {name} target")
        if not phrase or not any(phrase in text for text in passages):
            raise ValueError(f"{label} missing {name} evidence")
    return {
        "original": row["original"], "amendment": row["amendment"], "lotId": lot,
        "structured": {name: fields[name]["status"] for name in PERIODS},
        "expected": {name: row[name]["expected"] for name in PERIODS},
        "evidence": {name: row[name]["evidence"] for name in PERIODS},
        "review": row["review"],
    }


def verify(published=None):
    verify_case(MANIFEST.parent / "sources")
    data = load(DEVELOPMENT / "expectations.json")
    notices = {}
    for source in load(MANIFEST)["sources"].values():
        number = source["noticeId"]
        notices[number] = read_notice(MANIFEST.parent / "sources" / f"{number}.xml")
    for number, digests in data["sources"].items():
        if number in notices:
            raise ValueError(f"Duplicate source {number}")
        notices[number] = read_extract(number, digests, published)

    candidates = load(CASES / "reserved.json")["candidates"]
    check_reservations(candidates, notices)
    reviews = data["reviews"]
    keys = {(row["amendment"], row["lotId"]) for row in reviews}
    check("distinct reviews", len(keys), len(reviews))
    used = {row[role] for row in reviews for role in ("original", "amendment")}
    check("review sources", used, set(notices))
    return {
        "scope": "development_evidence", "reservedPairs": len(candidates),
        "publishedFilesChecked": published is not None,
        "reviews": [verify_review(row, notices) for row in reviews],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", type=Path, help="directory with the six full TED downloads")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = verify(args.published)
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    print("Development evidence verified. No model was run.")
    if args.published:
        print("Extracts match the published downloads.")
    for item in report["reviews"]:
        print(f"\n{item['amendment']} | {item['lotId']}")
        for name in PERIODS:
            print(f"  {name.capitalize():10} Fields {item['structured'][name]:11} "
                  f"Expected {item['expected'][name]}")
        print(f"  Review note: {item['review']}")
    print(f"\n{report['reservedPairs']} reserved pairs checked by identifier only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
