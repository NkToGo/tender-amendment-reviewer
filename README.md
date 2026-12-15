# Tender Amendment Reviewer

When a buyer extends a deadline in the text of an amendment, the date fields can still show the old deadline. Tender Amendment Reviewer lets a bid manager compare both sources for one lot, check the question deadline separately and save a decision with a reason.

**[Open the guided walkthrough](https://nktogo.github.io/tender-amendment-reviewer/)** to compare two dates, inspect a recorded AI review and try a practice decision in your browser. Then see which warnings reached reviewers on four more tenders.

For offline use, open the included [walkthrough.html](walkthrough.html) file directly in a browser. No Python installation, AI model or account is required for the walkthrough.

**[Run the local reviewer](INSTALL.md)** with Python 3.8 or later and SQLite. From the extracted folder or the repository root, open the [first amendment](cases/34468-2025/README.md).

```sh
python tender.py sample
```

Compare the **30 January** submission fields with the **27 February** extension in the buyer's text. Run `python tender.py sample --record` to save a practice decision, then reopen the sample to see it. Practice history is separate from regular reviews by default. Run `python tender.py list` for all nine samples.

**For a real bid, [review the date fields and the buyer's text together](#review-a-tender-lot).** The optional model can point to useful passages. Its alerts alone can miss a change.

## What would a bid manager see?

On [four tenders set aside for evaluation](docs/held-out.md#recorded-results), the model identified all three supported extensions. The application displayed one as a change alert and sent two to manual review. It also withheld two claims that the buyer's wording did not support.

Replay the recorded reviewer view, then compare it with the original proposals and the answer key. Both commands work offline without a model server.

```sh
python tender.py recordings
python tender.py scores
```

## Check other amendments

Run the [five development reviews](docs/evaluation.md) offline. Compare a straightforward extension with a missing question deadline, a time zone that needs confirmation and an annex that applies to only one lot.

```sh
python scripts/verify_evaluation.py
```

`Fields` shows what the structured date comparison found. `Expected` shows the target for a review of the wording and fields together. This command checks the evidence without running AI.

The [development recordings](docs/evaluation.md#score-the-recordings) include two attempts on the [first tender](docs/local-model.md#observed-results) and two separate trials on four other lots. Score those recordings with `python scripts/score_evaluation.py`. Verify the separate held-out selection and answer key with `python scripts/verify_held_out.py`.

For the [scripted investigation](docs/investigation.md), run `python scripts/replay_investigation.py`. It performs hand-authored lookups on the first pair of notices and checks the citations. No model runs during replay.

## Review a tender lot

Use your original TED XML file, amendment and lot identifier. The command displays the evidence before asking for any decision.

```sh
python tender.py review original.xml amendment.xml --lot LOT-0001
```

The command displays English descriptions of changes linked explicitly to this lot. A person still needs to interpret the text and check any wider changes or attachments.

### Save and reopen a decision

1. Add `--record` to the command. Enter your name or initials and select **Submission** or **Questions**.
2. Choose **Needs confirmation**, **Change confirmed** or **No change**. Record a reason or follow-up such as “Ask the buyer which submission date applies.”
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

Run the source verifier from either installation. It checks the included downloads against the recorded case, including the text of the amendment.

```sh
python scripts/verify_case.py cases/34468-2025/sources
```

From a source checkout, run `python -m unittest discover -s tests -v` to test the reviewer and a fresh ZIP installation. Review tests use temporary databases.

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

The local workflow covers [human review of a selected lot](docs/roadmap.md#supported-review-workflow) in English-language TED amendments. The manual review and recorded examples run with Python alone. The optional [local model command](docs/local-model.md) needs a separate inference server.
