"""Review one TED amendment or explore the included cases offline."""

import argparse
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts import review, score_held_out, verify_evaluation, verify_held_out


def samples():
    """Use the verified publication and lot identifiers, never the expected decisions."""
    reference = verify_evaluation.MANIFEST.parent
    for group, source in (("Development", verify_evaluation), ("Held-out", verify_held_out)):
        for row in source.verify()["reviews"]:
            folder = source.EXTRACTS
            if row["amendment"] == reference.name:
                folder = reference / "sources"
            yield group, folder, row


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Start with: python tender.py sample")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the numbered tender samples")
    sample = commands.add_parser("sample", help="review a sample, starting with the deadline conflict")
    sample.add_argument("number", nargs="?", type=int, default=1, help="sample number from 'list'")
    review.add_history_options(sample, Path.home() / ".tender-amendment-reviewer" / "samples")
    review.add_review_options(commands.add_parser("review", help="review your own pair of XML files"))
    commands.add_parser("recordings", help="replay four recorded AI reviews without a model")
    commands.add_parser("scores", help="compare proposed and displayed findings offline")
    if len(sys.argv) == 1:
        parser.print_help()
        return 0
    args = parser.parse_args()

    if args.command == "review":
        return review.run_review(args)
    if args.command in ("recordings", "scores"):
        return score_held_out.main(["--reviews"] if args.command == "recordings" else [])

    try:
        cases = list(samples())
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError) as error:
        print(f"Sample verification failed: {error}", file=sys.stderr)
        return 1
    if args.command == "list":
        for number, (group, _, row) in enumerate(cases, 1):
            print(f"{number}  {row['original']} -> {row['amendment']}  {row['lotId']}  {group}")
        return 0

    if not 1 <= args.number <= len(cases):
        sample.error(f"choose a sample from 1 to {len(cases)}")
    group, folder, row = cases[args.number - 1]
    print(f"Sample {args.number} | {group} | Manual review")
    args.original = folder / f"{row['original']}.xml"
    args.amendment = folder / f"{row['amendment']}.xml"
    args.lot = row["lotId"]
    return review.run_review(args)


if __name__ == "__main__":
    sys.exit(main())
