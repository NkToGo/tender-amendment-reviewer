# Tender Amendment Reviewer

When a buyer changes a tender, a bid manager needs to know which part of the bid to revisit. This project starts with a published amendment where the submission deadline in the change description disagrees with the deadline in the notice's structured data.

**[Inspect the first case](cases/34468-2025/README.md)** or try the offline walkthrough from the repository root with Python 3.8 or later.

```sh
python scripts/replay_investigation.py
```

The [scripted replay](docs/investigation.md) shows why a team should confirm the submission date while keeping the question deadline separate. The tool choices and proposed findings are hand-authored. The program runs each lookup on the published XML and checks the citations. No model runs in this walkthrough.

**[Compare the two recorded local model runs](docs/local-model.md#observed-results)** on the same tender. The first assessment failed validation. When the model read the buyer's wording and Python compared the timestamps, the reviewer flagged the submission conflict and kept the question deadline unchanged. This result covers one known case.

The reviewer passed [three of four additional lot reviews](docs/evaluation.md#four-additional-lot-reviews) in each of two trials. Both the reviewer and the fields alone caught both extensions. On a technical annex, the first trial stopped. The [second trial](docs/evaluation.md#second-trial-on-the-same-four-lots) produced two unsupported claims that deadlines were unchanged. [Replaying that result](docs/evaluation.md#check-the-annex-offline) through the current application sends both claims to manual review.

To [score all recordings](docs/evaluation.md#score-the-recordings) against the published evidence, run the command below. It works offline and needs no model server.

```sh
python scripts/score_evaluation.py
```

## Check other amendments

Run the [five development reviews](docs/evaluation.md) offline. Compare a straightforward extension with a missing question deadline, a time zone that needs confirmation and an annex that applies to only one lot.

```sh
python scripts/verify_evaluation.py
```

`Fields` shows what the structured date comparison found. `Expected` shows the target for a review of the wording and fields together. This command checks the evidence without running AI.

The [four held-out reviews](docs/held-out.md) have a separate answer key. Verify their selection, evidence and citations offline with `python scripts/verify_held_out.py`. These are expected answers. No model results are available for this set yet.

## Review a tender lot

To review the evidence yourself and optionally save a decision, use Python with its standard SQLite module.

```sh
python scripts/review.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001
```

Look at the submission dates. Both fields say **30 January 2025**, but the buyer's change description gives **27 February 2025**. The question deadline stays at **9 January 2025**. The command displays English descriptions of changes linked explicitly to this lot. A person still needs to interpret the text and check any wider changes or attachments.

### Save and reopen a decision

1. Add `--record` to the command. Enter your name or initials and select **Submission** or **Questions**.
2. Choose **Needs confirmation**, **Change confirmed** or **No change**. For this case, select **Submission** and **Needs confirmation**, then enter a follow-up such as “Ask the buyer which submission date applies.”
3. Confirm with `y` to save. Run the original command again without `--record` to see the evidence and decision history. Each save adds a dated entry so earlier decisions remain visible.

Keep both XML files. The review matches the lot, publication numbers and SHA-256 hashes of both documents. You can rename the files. If the same publication numbers appear with different file contents, the command warns about the other version and keeps its decisions separate.

The default database is `.tender-amendment-reviewer/reviews.sqlite3` under your home directory. Use `--state-dir DIRECTORY` on both commands to choose a different location. The database holds reviewer names, reasons, decisions, UTC timestamps and source identifiers. Protect it as local business data. Reviewer names are self-reported. The command makes no calendar changes.

## Compare the structured deadlines

To see what the structured fields alone reveal, run the comparison for the same lot.

```sh
python scripts/compare_deadlines.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001
```

Both deadlines appear unchanged in this comparison. The four-week extension appears only in the change description.

Pass the original TED XML file first and the amendment second. The amendment must reference the original by publication number. Both notices must belong to the same procedure and identify the selected lot exactly once. Add `--json` for a report with both publication numbers, SHA-256 hashes of the source files, and the deadlines before and after the amendment.

The comparison uses the end date and time for each period. Times that represent the same instant count as `unchanged`, even when their UTC offsets differ. Different instants count as `changed`. Each time needs whole seconds and an explicit UTC offset or `Z`. An offset on the date must agree with the time. Missing, ambiguous or unsupported values make that deadline `unavailable`. The other deadline can still be compared.

## Trace a date to its source

The [read-only evidence tools](docs/evidence.md) return individual deadlines and passages with source references. To see the buyer's wording about the extension, run this offline lookup.

```sh
python scripts/evidence.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001 read_change 1
```

Replace `read_change 1` with `read_deadline amendment submission` to see the conflicting field. These commands exercise the tools directly. A reviewer still decides which date to use.

## Verify the first case

Run the source verifier and tests from the repository root. The verifier checks the included downloads against the recorded case, including the text of the amendment. The review tests use temporary databases.

```sh
python scripts/verify_case.py cases/34468-2025/sources
python -m unittest discover -s tests -v
```

To check an independent download, save the original and amended XML records from TED into the same directory. You can do this in PowerShell.

```powershell
New-Item -ItemType Directory -Force -Path sources | Out-Null
foreach ($notice in '751779-2024', '34468-2025') {
    Invoke-WebRequest "https://ted.europa.eu/en/notice/$notice/xml" -OutFile "sources/$notice.xml"
}
python scripts/verify_case.py sources
```

Verification runs offline against those downloads. It checks the source fingerprints and the recorded deadline evidence. A reviewer still needs to confirm which date to use before changing a bid calendar.

## Release scope

The local workflow covers English-language TED amendments. The manual review and scripted example run with Python alone. The optional [local model command](docs/local-model.md) needs a separate inference server. The [release roadmap](docs/roadmap.md) describes the milestones and acceptance checks.
