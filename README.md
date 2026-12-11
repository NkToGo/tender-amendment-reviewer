# Tender Amendment Reviewer

When a buyer changes a tender, a bid manager needs to know which part of the bid to revisit. This project starts with a published amendment where the submission deadline in the change description disagrees with the deadline in the notice's structured data.

**[Inspect the first case](cases/34468-2025/README.md)** to see both dates, the affected lot, and the separate deadline for asking questions. The case record and a source verification script are available now. The review application and its investigation agent are in development.

## Verify the first case

Download the original and amended XML records from TED into the same directory. With Python 3, run the verifier from the repository root. For example, in PowerShell:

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
