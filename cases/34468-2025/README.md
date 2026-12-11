# Conflicting submission deadlines for lot LOT-0001

A bid manager reviewing TED amendment 34468-2025 has two different submission dates for the same lot. The amendment's structured submission field retains the original date of 30 January 2025 at 12:00 CET. Its change description reports an extension to 27 February 2025 at 12:00 CET. The expected review action is to flag the conflict and have a person confirm the deadline before updating the bid calendar. [Original notice](https://ted.europa.eu/en/notice/751779-2024/xml) · [Amendment](https://ted.europa.eu/en/notice/34468-2025/xml)

The deadline for requesting additional information is a separate field. Both structured records give 9 January 2025 at 23:59:59 CET, and the change description explicitly leaves that deadline in place. [Amendment](https://ted.europa.eu/en/notice/34468-2025/xml)

## Reproducing the observation

The [offline case record](case.json) contains selected fields from the two TED XML documents published by the Publications Office of the European Union and the SHA-256 digest of each source download. The amendment identifies the earlier notice in `ChangedNoticeIdentifier` and the lot in `ChangedSectionIdentifier`. Compare its `ChangeDescription` with `TenderSubmissionDeadlinePeriod` and `AdditionalInformationRequestPeriod`. The expected review decision is a reference for testing. [TED reuse terms](https://ted.europa.eu/en/legal-notice)

The [source directory](sources/) contains byte-for-byte copies of the original and amended notices as distributed by the Publications Office of the European Union through TED. To verify either these copies or fresh downloads, keep the filenames `751779-2024.xml` and `34468-2025.xml`. From the repository root, run the verifier with Python 3.8 or later and supply the directory.

```sh
python3 scripts/verify_case.py /path/to/downloads
```
