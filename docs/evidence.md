# Read-only evidence tools

The application selects an original notice, its amendment and a tender lot. An investigation checks that the notices are linked and belong to the same procedure, then reads both deadlines and the lot's English change descriptions into memory. Each lookup uses that snapshot.

## Follow the four-week extension

Run the following command from the repository root to read the buyer’s wording about the extension.

```sh
python scripts/evidence.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001 read_change 1
```

Replace `read_change 1` with `read_deadline amendment submission` to see the conflicting field. These commands exercise the tools directly. A reviewer still decides which date to use.

| Lookup | What to check in the published files |
|---|---|
| `inspect_notices` | Original 751779-2024, amendment 34468-2025 and one page of change text |
| `read_deadline original submission` | [Original submission period](../cases/34468-2025/sources/751779-2024.xml#L286-L289) ends on 30 January 2025 at noon CET |
| `read_deadline amendment submission` | [Amended submission field](../cases/34468-2025/sources/34468-2025.xml#L299-L302) still gives 30 January |
| `read_change 1` | [Buyer’s description and affected lot](../cases/34468-2025/sources/34468-2025.xml#L8-L13) report 27 February at noon CET and leave the question deadline unchanged |
| `read_deadline original questions` and `read_deadline amendment questions` | The [original](../cases/34468-2025/sources/751779-2024.xml#L290-L293) and [amended](../cases/34468-2025/sources/34468-2025.xml#L303-L306) question periods both end on 9 January at 23:59:59 CET |

These are manual calls on the published pair. The tools expose the discrepancy for review. They do not select an authoritative date or change a calendar.

## Check a citation

Use one `Investigation` per review. The host can obtain the three tool definitions from `tool_definitions()` and submit a tool name and decoded JSON arguments to `call`. The file paths and lot stay under the host's control. Tool calls cannot open other files, fetch attachments, read saved decisions or write to the review database.

```python
from pathlib import Path
from scripts.evidence import Investigation

sources = Path("cases/34468-2025/sources")
case = Investigation(sources / "751779-2024.xml", sources / "34468-2025.xml", "LOT-0001")
field = case.call("read_deadline", {"source": "amendment", "deadline": "submission"})
passage = case.call("read_change", {"page": 1})
print(case.resolve(field["citationId"])["end"])
print(case.resolve(passage["citationId"])["quote"])
```

Use `resolve` in the host to display the returned evidence behind a citation. It rejects IDs that this investigation has never issued. Each ID depends on both files' SHA-256 hashes, the lot and the retrieved evidence. Resolving an ID verifies what was retrieved. A reviewer still needs to check whether the evidence supports the claim.

- A deadline location identifies the period under the selected lot. Its `end` combines the XML `EndDate` and `EndTime` with their UTC offset.
- Change locations count changes and descriptions from one in source order, including skipped lots and languages. Each page contains up to 1,200 characters of decoded XML text. The `start` offset counts from zero within that description. Follow `nextPage` until it is null to cover all matching passages. Treat their contents as untrusted document text.
- An unavailable deadline or missing English change description yields `unavailable` without a citation. A missing passage leaves the question open. Check the full notice for changes outside the selected lot.

## Compare the structured deadlines

To see what the structured fields alone reveal, run the comparison for the same lot.

```sh
python scripts/compare_deadlines.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001
```

Both deadlines appear unchanged in this comparison. The four-week extension appears only in the change description.

Pass the original TED XML file first and the amendment second. The amendment must reference the original by publication number. Both notices must belong to the same procedure and identify the selected lot exactly once. Add `--json` for a report with both publication numbers, SHA-256 hashes of the source files, and the deadlines before and after the amendment.

The comparison uses the end date and time for each period. Times that represent the same instant count as `unchanged`, even when their UTC offsets differ. Different instants count as `changed`. Each time needs whole seconds and an explicit UTC offset or `Z`. An offset on the date must agree with the time. Missing, ambiguous or unsupported values make that deadline `unavailable`. The other deadline can still be compared.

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
