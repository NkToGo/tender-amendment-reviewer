"""Score saved development investigations against verified notices. No inference."""

import argparse
import json
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from .evidence import Investigation
    from .investigate import DEADLINES, MAX_CALLS, MAX_TURNS, check_finding
    from .verify_evaluation import DEVELOPMENT, EXTRACTS, MANIFEST, load, verify
else:
    from evidence import Investigation
    from investigate import DEADLINES, MAX_CALLS, MAX_TURNS, check_finding
    from verify_evaluation import DEVELOPMENT, EXTRACTS, MANIFEST, load, verify


ALERTS = ("changed", "possible_conflict")
LABELS = (*ALERTS, "unchanged")


def replay_lookups(row, run):
    """Rebuild the issued citations from the pinned files, never from the reported quotes."""
    directory = EXTRACTS
    if row["amendment"] == MANIFEST.parent.name:
        directory = MANIFEST.parent / "sources"
    case = Investigation(
        directory / f"{row['original']}.xml", directory / f"{row['amendment']}.xml", row["lotId"],
    )
    trace = run["trace"]
    if (not isinstance(trace, list) or type(run["toolCalls"]) is not int
            or len(trace) != run["toolCalls"] or len(trace) > MAX_CALLS):
        raise ValueError("Invalid tool count")
    turns = run["turns"]
    if (type(turns) is not int or not 1 <= turns <= MAX_TURNS
            or turns not in (len(trace), len(trace) + 1)):
        raise ValueError("Invalid turn count")
    pages = set()
    for index, step in enumerate(trace):
        if (step == {"status": "rejected"} and run["status"] == "stopped"
                and index == len(trace) - 1):
            continue
        keys = {"tool", "arguments", "status", "citationId"}
        if not isinstance(step, dict) or set(step) != keys:
            raise ValueError(f"Invalid lookup {index + 1}")
        result = case.call(step["tool"], step["arguments"])
        if (result.get("status", "available") != step["status"]
                or result.get("citationId") != step["citationId"]):
            raise ValueError(f"Lookup {index + 1} does not match the selected source pair and lot")
        if "quote" in result:
            pages.add(step["arguments"]["page"])
    if run["status"] in ("partial", "for_review", "manual_review"):
        if len(pages) != case.call("inspect_notices", {})["changePages"]:
            raise ValueError("Incomplete change text in reported investigation")
    return case


def evidence_error(case, run, name, finding, row):
    # Restore the input to the host check, then verify every derived field it produced.
    if run.get("task") == "interpret_wording" and "wording" not in finding:
        return "Missing interpretation of the buyer's wording"
    proposal = finding.copy()
    proposal.pop("structuredComparison", None)
    if "wording" in proposal:
        proposal.pop("assessment")
    try:
        checked, sources = check_finding(case, name, proposal)
    except ValueError as error:
        return str(error)
    if checked != finding:
        return "Reported assessment or field comparison is inconsistent"
    if any(run["citations"].get(key) != value for key, value in sources.items()):
        return "Missing or altered source evidence"
    if finding["assessment"] != row["expected"][name]:
        return "Claim contradicts the reviewed evidence or requires abstention"
    if row["evidence"][name] not in finding["excerpt"]:
        return "Quote lacks the reviewed wording for this deadline"
    return None


def execution_details(run):
    details = {key: run[key] for key in ("turns", "toolCalls", "trace")}
    if run["mode"] != "local_model":
        return details
    if not isinstance(run.get("model"), str) or not run["model"].strip():
        raise ValueError("Missing local model identifier")
    requests, usage, seconds = run["requests"], run["usage"], run["elapsedSeconds"]
    if (type(requests) is not int or not 0 <= requests <= run["turns"]
            or not isinstance(usage, list) or len(usage) > requests
            or type(seconds) not in (int, float) or seconds < 0 or not math.isfinite(seconds)):
        raise ValueError("Invalid local execution counts or duration")
    if run["status"] != "stopped" and (len(usage) != requests or requests != run["turns"]):
        raise ValueError("Incomplete local execution record")
    for item in usage:
        if (not isinstance(item, dict) or set(item) != {"prompt_tokens", "completion_tokens"}
                or any(type(n) is not int or n < 0 for n in item.values())):
            raise ValueError("Invalid token counts")
    return {**details, "requests": requests, "usage": usage, "elapsedSeconds": seconds}


def score_review(row, run):
    if run["lotId"] != row["lotId"]:
        raise ValueError("Report belongs to another lot")
    case = replay_lookups(row, run)
    stopped = run["status"] == "stopped"
    findings = run.get("findings")
    if "withheld" in run and run["status"] != "manual_review":
        raise ValueError("Withheld proposals require manual review")
    if stopped:
        if ("findings" in run or "citations" in run
                or not isinstance(run.get("reason"), str) or not run["reason"].strip()):
            raise ValueError("Invalid stopped report")
    else:
        if (not isinstance(findings, dict) or set(findings) != set(DEADLINES)
                or not isinstance(run["citations"], dict)):
            raise ValueError("Expected both deadline entries and a citation table")
        if run["status"] == "manual_review":
            # Score the model's original proposals, including claims hidden by the host.
            withheld = run.get("withheld")
            if (not isinstance(withheld, dict) or not withheld
                    or any(name not in findings or findings[name] is not None
                           or not isinstance(proposal, dict)
                           for name, proposal in withheld.items())):
                raise ValueError("Invalid withheld proposals")
            findings = {**findings, **withheld}
        else:
            count = sum(value is not None for value in findings.values())
            if run["status"] != ("abstained", "partial", "for_review")[count]:
                raise ValueError("Status does not match findings")
        if run["turns"] != run["toolCalls"] + 1:
            raise ValueError("Missing final turn")

    decisions = {}
    for name in DEADLINES:
        expected = row["expected"][name]
        reason = None
        if stopped:
            actual = outcome = "stopped"
        elif findings[name] is None:
            actual = "abstain"
            outcome = "justified_abstention" if expected == actual else "unnecessary_abstention"
        else:
            actual = findings[name]["assessment"]
            if actual not in LABELS:
                raise ValueError("Unknown assessment")
            reason = evidence_error(case, run, name, findings[name], row)
            outcome = "unsupported" if reason else "correct"
        decisions[name] = {
            "expected": expected, "fields": row["structured"][name], "actual": actual,
            "outcome": outcome, "reason": reason,
        }
        if name in run.get("withheld", {}):
            decisions[name]["withheldByHost"] = True
    return {
        "original": row["original"], "amendment": row["amendment"], "lotId": row["lotId"],
        "status": run["status"], "stopReason": run["reason"] if stopped else None,
        "decisions": decisions, "reviewNote": row["review"],
        "passed": all(item["outcome"] in ("correct", "justified_abstention")
                      for item in decisions.values()),
        "execution": execution_details(run),
    }


def fraction(count, total):
    return {"count": count, "total": total, "rate": count / total if total else None}


def alert_counts(decisions, method):
    required = [d for d in decisions if d["expected"] in ALERTS]
    issued = [d for d in decisions if d[method] in ALERTS]
    missed = sum(
        d[method] != d["expected"] or (method == "actual" and d["outcome"] != "correct")
        for d in required
    )
    return {
        "missedAlerts": fraction(missed, len(required)),
        "incorrectAlerts": fraction(sum(d[method] != d["expected"] for d in issued), len(issued)),
    }


def summarize(reviews):
    decisions = [d for review in reviews for d in review["decisions"].values()]
    required = sum(d["expected"] != "abstain" for d in decisions)
    abstentions = len(decisions) - required
    issued = sum(d["actual"] in LABELS for d in decisions)

    def outcomes(label):
        return sum(d["outcome"] == label for d in decisions)

    return {
        "passedReviews": fraction(sum(r["passed"] for r in reviews), len(reviews)),
        "stoppedReviews": fraction(sum(r["status"] == "stopped" for r in reviews), len(reviews)),
        "correctFindings": fraction(outcomes("correct"), required),
        **alert_counts(decisions, "actual"),
        "unsupportedClaims": fraction(outcomes("unsupported"), issued),
        "justifiedAbstentions": fraction(outcomes("justified_abstention"), abstentions),
        "unnecessaryAbstentions": fraction(outcomes("unnecessary_abstention"), required),
    }


def score_batch(rows, attempts):
    """Keep conditions separate and retain every submitted review, including failures."""
    if not isinstance(attempts, list) or not attempts:
        raise ValueError("Expected a nonempty list of attempts")
    remaining = {(row["amendment"], row["lotId"]): row for row in rows}
    results = []
    condition = None
    for attempt in attempts:
        key = (attempt["amendment"], attempt["lotId"])
        if key not in remaining:
            raise ValueError("Unknown or duplicate development review")
        run = attempt["report"]
        if not isinstance(run, dict):
            raise ValueError("Expected an investigation report")
        mode = run["mode"]
        if mode not in ("local_model", "scripted_replay", "simulated"):
            raise ValueError("Unknown execution mode")
        current = {"mode": mode, "model": run.get("model"), "task": run.get("task")}
        if "responseSchema" in run:
            if type(run["responseSchema"]) is not int or run["responseSchema"] < 1:
                raise ValueError("Invalid response schema version")
            current["responseSchema"] = run["responseSchema"]
        if condition is not None and current != condition:
            raise ValueError("Score different methods, models and response schemas separately")
        condition = current
        results.append(score_review(remaining.pop(key), run))
    decisions = [d for result in results for d in result["decisions"].values()]
    return {
        **condition, "reviews": results, "metrics": summarize(results),
        "matchedBaseline": alert_counts(decisions, "fields"),
        "unscored": [{"amendment": number, "lotId": lot} for number, lot in remaining],
    }


def evaluate(batch=None):
    rows = verify()["reviews"]
    if batch is not None:
        return {"source": "supplied", "groups": [score_batch(rows, load(batch))]}
    groups = []
    reference = load(MANIFEST)
    for method in ("assessment", "wording"):
        path = MANIFEST.parent / f"local-{method}-run.json"
        report = load(path)
        if report["mode"] != "local_model":
            raise ValueError("Expected a recorded local investigation")
        group = score_batch(rows, [{
            "amendment": reference["caseId"], "lotId": reference["lotId"], "report": report,
        }])
        groups.append({"record": path.name, **group})
    expected = [(row["amendment"], row["lotId"]) for row in rows]
    expected.remove((reference["caseId"], reference["lotId"]))
    for filename, version in (
        ("local-wording-batch.json", None), ("local-wording-v2-batch.json", 2),
    ):
        group = score_batch(rows, load(DEVELOPMENT / filename))
        actual = [(item["amendment"], item["lotId"]) for item in group["reviews"]]
        if (actual != expected or group["mode"] != "local_model"
                or group["task"] != "interpret_wording" or group["model"] != "tender-local"
                or group.get("responseSchema") != version):
            raise ValueError(f"Expected the complete development batch in order for {filename}")
        groups.append({"record": filename, **group})
    return {"source": "recorded", "groups": groups}


def ratio(metric):
    return f"{metric['count']}/{metric['total']}" if metric["total"] else "n/a"


def print_report(report):
    print("Offline scoring | No new model calls | n/a = no eligible observations")
    for group in report["groups"]:
        title = f"Recorded {group['record']}" if "record" in group else "Supplied batch"
        if "responseSchema" in group:
            title += f" | response schema {group['responseSchema']}"
        print(f"\n{title} | {group['mode']} | {len(group['reviews'])} in group | "
              f"{len(group['unscored'])} outside group")
        for item in group["reviews"]:
            print(f"  {item['amendment']} {item['lotId']} | {item['status']}")
            print(f"    {'Deadline':12} {'Fields':13} {'Expected':19} {'Observed':19} Outcome")
            for name, result in item["decisions"].items():
                actual = "-" if item["stopReason"] else result["actual"]
                print(f"    {name.capitalize():12} {result['fields']:13} "
                      f"{result['expected']:19} {actual:19} {result['outcome']}")
                if result.get("withheldByHost"):
                    print("      Application withheld this proposal for manual review.")
                if result["reason"]:
                    print(f"      {result['reason']}")
            if item["stopReason"]:
                print(f"    Stopped: {item['stopReason']}")
            print(f"    Reference note: {item['reviewNote']}")
        baseline = group["matchedBaseline"]
        print(f"  Fields alone | missed alerts {ratio(baseline['missedAlerts'])} | "
              f"incorrect alerts {ratio(baseline['incorrectAlerts'])}")
        counts = {key: ratio(value) for key, value in group["metrics"].items()}
        print("  Reviews | passed {passedReviews} | stopped {stoppedReviews}".format(**counts))
        print("  Findings | correct {correctFindings} | "
              "unsupported {unsupportedClaims}".format(**counts))
        print("  Alerts | missed {missedAlerts} | incorrect {incorrectAlerts}".format(**counts))
        print("  Abstentions | justified {justifiedAbstentions} | "
              "unnecessary {unnecessaryAbstentions}".format(**counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, help="JSON list of development reports")
    parser.add_argument("--json", action="store_true", help="show traces, usage and unscored lots")
    args = parser.parse_args()
    try:
        report = evaluate(args.batch)
        if args.json:
            print(json.dumps(report, indent=2, allow_nan=False))
        else:
            print_report(report)
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError) as error:
        print(f"Scoring failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
