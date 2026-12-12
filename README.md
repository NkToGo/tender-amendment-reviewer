# Tender Amendment Reviewer

When a buyer changes a tender, a bid manager needs to know which part of the bid to revisit. This project starts with a published amendment where the submission deadline in the change description disagrees with the deadline in the notice's structured data.

**[Inspect the first case](cases/34468-2025/README.md)** or compare the two published notices offline with Python 3.8 or later. The review application and its investigation agent are in development.

## Compare the structured deadlines

From the repository root, run the comparison for the lot you want to review.

```sh
python scripts/compare_deadlines.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001
```

In this example, both structured fields stay the same. The submission field still says **30 January 2025**, even though the amendment text gives **27 February 2025**. The question deadline stays at **9 January 2025**. The comparison reads only the XML deadline fields. Check the change description before acting on the result.

Pass the original TED XML file first and the amendment second. The amendment must reference the original by publication number. Both notices must belong to the same procedure and identify the selected lot exactly once. Add `--json` for a report with both publication numbers, SHA-256 hashes of the source files, and the deadlines before and after the amendment.

The comparison uses the end date and time for each period. Times that represent the same instant count as `unchanged`, even when their UTC offsets differ. Different instants count as `changed`. Each time needs whole seconds and an explicit UTC offset or `Z`. An offset on the date must agree with the time. Missing, ambiguous or unsupported values make that deadline `unavailable`. The other deadline can still be compared.

## Verify the first case

Run the source verifier and comparison tests from the repository root. The verifier checks the included downloads against the recorded case, including the text of the amendment.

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

The planned local release covers English-language TED amendments. A bid manager should be able to open a notice pair, inspect the evidence behind a finding, and save a review decision. The [release roadmap](docs/roadmap.md) describes the milestones and acceptance checks.
