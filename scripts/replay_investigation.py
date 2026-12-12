"""Replay hand-authored actions against the published notices. No model is called."""

import argparse
import json
import sys
from pathlib import Path

if __package__:
    from .investigate import MAX_CALLS, MAX_TURNS, investigate, print_report
else:
    from investigate import MAX_CALLS, MAX_TURNS, investigate, print_report


CASE = Path(__file__).resolve().parents[1] / "cases" / "34468-2025"


def replay(max_turns=MAX_TURNS, max_calls=MAX_CALLS):
    actions = json.loads((CASE / "scripted-actions.json").read_text(encoding="utf-8"))
    if not isinstance(actions, list):
        raise ValueError("Expected a list of scripted actions")
    responses = iter(actions)
    report = investigate(
        CASE / "sources" / "751779-2024.xml", CASE / "sources" / "34468-2025.xml",
        "LOT-0001", lambda request: next(responses), max_turns=max_turns, max_calls=max_calls,
    )
    if report["status"] != "stopped" and report["turns"] != len(actions):
        raise ValueError("Unused actions after the final response")
    return {"mode": "scripted_replay", **report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS, choices=range(1, MAX_TURNS + 1))
    parser.add_argument("--max-calls", type=int, default=MAX_CALLS, choices=range(1, MAX_CALLS + 1))
    parser.add_argument("--json", action="store_true", help="include the tool trace and citations")
    args = parser.parse_args()
    try:
        report = replay(args.max_turns, args.max_calls)
    except (OSError, ValueError) as error:
        print(f"Replay failed: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_report(report, "Scripted replay (no model)")
    return 1 if report["status"] == "stopped" else 0


if __name__ == "__main__":
    sys.exit(main())
