"""Replay the four recorded held-out investigations and compare proposals with visible findings."""

import argparse
import importlib.util
import json
import sys
from xml.etree import ElementTree as ET

if __package__:
    from . import score_evaluation as scoring, verify_held_out as held
    from .investigate import print_report, screen_for_review
    from .verify_evaluation import load
else:
    import score_evaluation as scoring
    import verify_held_out as held
    from investigate import print_report, screen_for_review
    from verify_evaluation import load


RECORD = held.HELD_OUT / "local-wording-v2-batch.json"
RECORD_SHA256 = "6240106b838bbe49502caf8dfd23a89cf3094fd2bdc1805c264d25c569150c25"


def recorded_scores(rows, attempts):
    """Use the frozen scorer with its own extract directory, leaving development intact."""
    expected = [(row["amendment"], row["lotId"]) for row in rows]
    if [(a["amendment"], a["lotId"]) for a in attempts] != expected:
        raise ValueError("Expected the complete held-out batch in selection order")

    # The pinned replay_lookups reads EXTRACTS from its module namespace.
    spec = scoring.__spec__
    isolated = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isolated)
    isolated.EXTRACTS = held.EXTRACTS
    result = isolated.score_batch(rows, attempts)
    if (result["mode"], result["model"], result["task"], result.get("responseSchema")) != (
        "local_model", "tender-local", "interpret_wording", 2,
    ):
        raise ValueError("Unexpected held-out model or response format")

    for item in attempts:
        run = item["report"]
        if run["status"] == "stopped":
            continue
        # Re-apply the excerpt check to the original proposals, without the answer key.
        original = {**run["findings"], **run.get("withheld", {})}
        screened = screen_for_review({"findings": original})
        if (screened["findings"] != run["findings"]
                or screened.get("withheld") != run.get("withheld")):
            raise ValueError("Recorded visibility disagrees with the frozen excerpt check")
    return result


def reviewer_metrics(reviews):
    """A referral removes the proposal from view. It cannot satisfy a required alert."""
    decisions = [d for review in reviews for d in review["decisions"].values()]
    withheld = [d for d in decisions if d.get("withheldByHost")]
    visible = [
        dict(d, actual="manual_review", outcome="manual_review") if d.get("withheldByHost") else d
        for d in decisions
    ]
    issued = [d for d in visible if d["actual"] in scoring.LABELS]
    required = sum(d["expected"] in scoring.LABELS for d in decisions)
    return {
        "visibleFindings": len(issued),
        "correctFindings": scoring.fraction(sum(d["outcome"] == "correct" for d in issued), required),
        "unsupportedClaims": scoring.fraction(
            sum(d["outcome"] == "unsupported" for d in issued), len(issued),
        ),
        **scoring.alert_counts(visible, "actual"),
        "manualReviews": scoring.fraction(
            sum(r["status"] == "manual_review" for r in reviews), len(reviews),
        ),
        "withheldFindings": len(withheld),
        "withheldCorrect": sum(d["outcome"] == "correct" for d in withheld),
        "withheldUnsupported": sum(d["outcome"] == "unsupported" for d in withheld),
    }


def evaluate(verified, attempts):
    proposals = recorded_scores(verified["reviews"], attempts)
    executions = [review["execution"] for review in proposals["reviews"]]
    usage = [u for run in executions for u in run["usage"]]
    return {
        "scope": "held_out_recording", "record": RECORD.name,
        "implementation": verified["implementation"],
        "proposals": proposals, "reviewer": reviewer_metrics(proposals["reviews"]),
        "totals": {
            "requests": sum(run["requests"] for run in executions),
            "toolCalls": sum(run["toolCalls"] for run in executions),
            "requestsWithUsage": len(usage),
            "promptTokens": sum(u["prompt_tokens"] for u in usage),
            "completionTokens": sum(u["completion_tokens"] for u in usage),
            "elapsedSeconds": round(sum(run["elapsedSeconds"] for run in executions), 3),
        },
    }


def print_scores(result):
    proposals, reviewer = result["proposals"], result["reviewer"]
    model = proposals["metrics"]
    print("Held-out recording | Offline scoring | No new model calls")
    for item in proposals["reviews"]:
        print(f"\n{item['amendment']} {item['lotId']} | {item['status']}")
        print(f"  {'Deadline':12} {'Fields':13} {'Expected':12} "
              f"{'Proposed':12} {'Shown':16} Proposal score")
        for name, d in item["decisions"].items():
            shown = "manual review" if d.get("withheldByHost") else d["actual"]
            print(f"  {name.capitalize():12} {d['fields']:13} {d['expected']:12} "
                  f"{d['actual']:12} {shown:16} {d['outcome']}")
        if item["stopReason"]:
            print(f"  Stopped: {item['stopReason']}")
        print(f"  Reference note: {item['reviewNote']}")

    ratio = scoring.ratio
    print(f"\nBefore screening | reviews passed {ratio(model['passedReviews'])} | "
          f"stopped {ratio(model['stoppedReviews'])}")
    print(f"Model abstentions | justified {ratio(model['justifiedAbstentions'])} | "
          f"unnecessary {ratio(model['unnecessaryAbstentions'])}")
    print(f"Manual review {ratio(reviewer['manualReviews'])} | "
          f"withheld {reviewer['withheldCorrect']} supported and "
          f"{reviewer['withheldUnsupported']} unsupported findings")
    print("\nAgainst text-supported targets | n/a = no eligible observations")
    for title, metrics in (
        ("Fields alone", proposals["matchedBaseline"]), ("Proposed", model), ("Shown", reviewer),
    ):
        print(f"  {title:13} missed alerts {ratio(metrics['missedAlerts'])} | "
              f"incorrect alerts {ratio(metrics['incorrectAlerts'])}")
        if "correctFindings" in metrics:
            print(f"  {'':13} correct findings {ratio(metrics['correctFindings'])} | "
                  f"unsupported claims {ratio(metrics['unsupportedClaims'])}")
    print("The two extra field alerts on lot 21 are real date movements without supporting wording.")
    totals = result["totals"]
    print(f"\n{totals['requests']} requests | {totals['toolCalls']} lookups | "
          f"{totals['elapsedSeconds']:.3f} s excluding model loading")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="include traces, usage and metrics")
    output.add_argument("--reviews", action="store_true", help="show the recorded reviewer view")
    args = parser.parse_args(argv)
    try:
        verified = held.verify()
        held.verify_text(RECORD, RECORD_SHA256)
        attempts = load(RECORD)
        result = evaluate(verified, attempts)
        if args.json:
            print(json.dumps(result, indent=2, allow_nan=False))
        elif args.reviews:
            for item in attempts:
                print_report(item["report"], f"\nRecorded review | {item['amendment']}")
        else:
            print_scores(result)
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError) as error:
        print(f"Held-out scoring failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
