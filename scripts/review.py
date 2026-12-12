"""Read a lot's amendment evidence and the decisions saved for these exact notices."""

import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .compare_deadlines import NS, compare_notices, print_report, read_notice
else:
    from compare_deadlines import NS, compare_notices, print_report, read_notice


def change_descriptions(amendment, lot):
    """Return English text only when the change explicitly references the selected lot."""
    for change in amendment.findall(".//efac:Changes/efac:Change", NS):
        sections = change.findall("efac:ChangedSection/efbc:ChangedSectionIdentifier", NS)
        if not any((section.text or "").strip() == lot for section in sections):
            continue
        for field in change.findall("efbc:ChangeDescription[@languageID='ENG']", NS):
            text = " ".join((field.text or "").split())
            if text:
                yield text


def show_evidence(report, amendment):
    print_report(report)
    lot = report["lotId"]
    print(f"\nEnglish change descriptions for {lot}")
    descriptions = list(change_descriptions(amendment, lot))
    for text in descriptions:
        print(f'  "{text}"')
    if not descriptions:
        print("  No English description explicitly identifies this lot. Check the full notice.")


def review_key(report):
    return {
        "original": report["original"]["noticeId"],
        "original_hash": report["original"]["sha256"],
        "amendment": report["amendment"]["noticeId"],
        "amendment_hash": report["amendment"]["sha256"],
        "lot": report["lotId"],
    }


def history(database, key):
    try:
        database.stat()
    except FileNotFoundError:
        return [], False
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        decisions = db.execute(
            """SELECT recorded_at, reviewer, deadline, decision, reason
               FROM decisions
               WHERE original_id = :original AND amendment_id = :amendment AND lot = :lot
                 AND original_sha256 = :original_hash AND amendment_sha256 = :amendment_hash
               ORDER BY id""",
            key,
        ).fetchall()
        other_versions = db.execute(
            """SELECT 1 FROM decisions
               WHERE original_id = :original AND amendment_id = :amendment AND lot = :lot
                 AND (original_sha256 <> :original_hash OR amendment_sha256 <> :amendment_hash)
               LIMIT 1""",
            key,
        ).fetchone()
        return decisions, other_versions is not None


def save_decision(database, key, reviewer, deadline, decision, reason):
    database.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS decisions (
                   id INTEGER PRIMARY KEY,
                   original_id TEXT NOT NULL, original_sha256 TEXT NOT NULL,
                   amendment_id TEXT NOT NULL, amendment_sha256 TEXT NOT NULL,
                   lot TEXT NOT NULL, recorded_at TEXT NOT NULL, reviewer TEXT NOT NULL,
                   deadline TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL
               )"""
        )
        db.execute(
            """INSERT INTO decisions
               (original_id, original_sha256, amendment_id, amendment_sha256, lot,
                recorded_at, reviewer, deadline, decision, reason)
               VALUES (:original, :original_hash, :amendment, :amendment_hash, :lot,
                       :recorded_at, :reviewer, :deadline, :decision, :reason)""",
            dict(
                key, recorded_at=recorded_at, reviewer=reviewer, deadline=deadline,
                decision=decision, reason=reason,
            ),
        )


def read_text(label):
    value = input(f"{label}: ").strip()
    if not value or not value.isprintable():
        raise ValueError(f"{label} must contain readable text")
    return value


def choose(label, options):
    print(label)
    choices = {str(i): option for i, option in enumerate(options, start=1)}
    for number, option in choices.items():
        print(f"  {number}. {option}")
    selected = input("Choice: ").strip()
    if selected not in choices:
        raise ValueError("Choose one of the listed numbers")
    return choices[selected]


def record(database, key):
    reviewer = read_text("Reviewer name or initials")
    deadline = choose("Which deadline?", ("Submission", "Questions"))
    decision = choose("Review decision", ("Needs confirmation", "Change confirmed", "No change"))
    reason = read_text("Reason or follow-up")
    print(f"\n{reviewer} | {deadline} | {decision}\n  {reason}")
    if input("Save this decision? [y/N] ").strip().lower() in ("y", "yes"):
        save_decision(database, key, reviewer, deadline, decision, reason)
        print("Decision saved locally.")
    else:
        print("No decision saved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="original notice XML")
    parser.add_argument("amendment", type=Path, help="amendment XML")
    parser.add_argument("--lot", required=True, help="lot identifier shared by both notices")
    parser.add_argument("--record", action="store_true", help="prompt for a new decision")
    parser.add_argument(
        "--state-dir", type=Path, default=Path.home() / ".tender-amendment-reviewer",
        help="directory for local review history (default: %(default)s)",
    )
    args = parser.parse_args()
    try:
        original = read_notice(args.original)
        amendment = read_notice(args.amendment)
        report = compare_notices(original, amendment, args.lot)
        key = review_key(report)
        database = args.state_dir / "reviews.sqlite3"
        decisions, other_versions = history(database, key)
        show_evidence(report, amendment[0])
        print("\nReviewer decisions for these exact notices and lot (oldest first)")
        if other_versions:
            print("  Other decisions for this lot belong to different file versions and are hidden.")
        if not decisions:
            print("  No decisions saved for this version.")
        for when, reviewer, deadline, decision, reason in decisions:
            print(f"  {when} | {reviewer} | {deadline} | {decision}\n    {reason}")
        if args.record:
            record(database, key)
    except (EOFError, KeyboardInterrupt):
        print("\nReview interrupted.", file=sys.stderr)
        return 1
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Review failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
