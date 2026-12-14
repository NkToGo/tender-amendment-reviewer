"""Verify the frozen held-out inputs, lot selection and evidence without inference."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from . import verify_evaluation as development
    from .compare_deadlines import NS, PERIODS, read_notice, required_text
    from .evidence import Investigation, change_passages
    from .verify_case import check
else:
    import verify_evaluation as development
    from compare_deadlines import NS, PERIODS, read_notice, required_text
    from evidence import Investigation, change_passages
    from verify_case import check


ROOT = development.CASES.parent
HELD_OUT = development.CASES / "held-out"
EXTRACTS = HELD_OUT / "extracts"
ROLES = ("original", "amendment")
PROTOCOL_SHA256 = "b4a09078f232ae8fe3f6109fe55e3fc40a19875f4890aa76119b4c3145894f70"
TARGETS_SHA256 = "74fdb0cb4026889b651698ae52c82917d6fe7f1c3ea894957f4038ff814df1e7"


def verify_text(path, expected):
    # Git can check text out with CRLF on Windows. XML citation hashes use exact bytes.
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    check(f"{path.name} SHA-256", hashlib.sha256(raw).hexdigest(), expected)


def read_source(number, digests, published):
    path = EXTRACTS / f"{number}.xml"
    root, identity = read_notice(path)
    check("extract publication", identity["noticeId"], number)
    check(f"{number} extract SHA-256", identity["sha256"], digests["extractSha256"])
    if published is not None:
        full, source = read_notice(published / path.name)
        check(f"{number} published SHA-256", source["sha256"], digests["publishedSha256"])
        if development.projection(full) != development.projection(root):
            raise ValueError(f"{number} extract differs from published evidence")
    return root, identity


def eligible_lots(pair, notices):
    lots = []
    for role in ROLES:
        root, _ = notices[pair[role]]
        check(f"{role} procedure", required_text(root, "cbc:ContractFolderID"), pair["procedure"])
        ids = [required_text(lot, "cbc:ID") for lot in root.findall("cac:ProcurementProjectLot", NS)]
        check(f"{role} unique lots", len(set(ids)), len(ids))
        lots.append(set(ids))
    amendment, _ = notices[pair["amendment"]]
    return [lot for lot in sorted(lots[0] & lots[1]) if any(change_passages(amendment, lot))]


def verify_citations(row):
    case = Investigation(
        EXTRACTS / f"{row['original']}.xml", EXTRACTS / f"{row['amendment']}.xml", row["lotId"],
    )
    page = case.call("read_change", {"page": 1})
    check("change citation", page["citationId"], row["changeCitation"])
    check("complete change description", page["nextPage"], None)
    for name in PERIODS:
        for role in ROLES:
            result = case.call("read_deadline", {"source": role, "deadline": name})
            check(f"{role} {name} citation", result.get("citationId"), row[name]["citations"][role])
    return page["location"]


def verify_selection(candidates, data, published=None):
    # All four initial candidates qualified. Replacing any one changes this evaluation.
    check("exclusions", data["exclusions"], [])
    check("held-out reviews", len(data["reviews"]), 4)
    selected = candidates[:4]
    check("reserved pairs selected", len(selected), 4)
    numbers = {pair[role] for pair in selected for role in ROLES}
    check("held-out sources", set(data["sources"]), numbers)
    notices = {n: read_source(n, data["sources"][n], published) for n in numbers}
    reviews = []
    for pair, row in zip(selected, data["reviews"]):
        for role in ROLES:
            check(f"reserved {role} in order", row[role], pair[role])
        lots = eligible_lots(pair, notices)
        if not lots:
            raise ValueError(f"No common lot with English change text for {row['amendment']}")
        check("first eligible lot", row["lotId"], lots[0])
        # Also checks the amendment's reference to its predecessor and both timestamps.
        review = development.verify_review(row, notices)
        reviews.append({
            **review, "eligibleLots": len(lots), "changeLocation": verify_citations(row),
        })
    return reviews


def verify(published=None):
    protocol_file = HELD_OUT / "protocol.json"
    targets_file = HELD_OUT / "expectations.json"
    verify_text(protocol_file, PROTOCOL_SHA256)
    verify_text(targets_file, TARGETS_SHA256)
    protocol = development.load(protocol_file)
    for relative, digest in protocol["inputSha256"].items():
        verify_text(ROOT / relative, digest)
    development.verify()  # Includes procedure and publication overlap checks.
    pool = development.load(development.CASES / "reserved.json")["candidates"]
    data = development.load(targets_file)
    return {
        "scope": "held_out_evidence", "implementation": protocol["implementation"],
        "publishedFilesChecked": published is not None, "exclusions": data["exclusions"],
        "reviews": verify_selection(pool, data, published),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", type=Path, help="directory with the eight full TED downloads")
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
    print("Held-out evidence verified. Expected answers only. No model was run.")
    if args.published:
        print("All eight extracts match the published downloads.")
    for row in report["reviews"]:
        print(f"\n{row['original']} -> {row['amendment']} | {row['lotId']} "
              f"| Eligible lots {row['eligibleLots']}")
        for name in PERIODS:
            print(f"  {name.capitalize():10} Fields {row['structured'][name]:11} "
                  f"Expected {row['expected'][name]}")
        print(f"  Review note: {row['review']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
