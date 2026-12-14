# Held-out tender reviews

These four reviews test whether the reviewer can distinguish a change to a date field from a claim supported by the buyer's wording. The expected answers are fixed. No model has been evaluated on these pairs yet.

From the repository root, run the following command with Python 3.8 or later. Add `--json` for the expected labels, evidence phrases and review notes. It needs no network, model server or decision database.

```sh
python scripts/verify_held_out.py
```

## What the sources establish

Each row covers one lot and two deadline questions. “Abstain” means there is insufficient evidence to interpret the buyer's wording for that deadline. A field change still warrants attention.

| TED amendment and lot | Submission target | Questions target | What the bid manager should check |
| --- | --- | --- | --- |
| [642063-2025](https://ted.europa.eu/en/notice/-/detail/642063-2025) · 1 | Changed | Abstain | The replacement submission date is 20 October, a week after the previous date. Submission at 16:00 and opening at 16:30 are separate events. Both notices lack a questions deadline. |
| [644453-2025](https://ted.europa.eu/en/notice/-/detail/644453-2025) · 1 | Changed | Abstain | The buyer explicitly moves submission and opening. The submission field moves from 29 October to 5 November. Confirm the malformed date `05/112025` in the description. Neither notice gives a questions deadline. |
| [677307-2025](https://ted.europa.eu/en/notice/-/detail/677307-2025) · 1 | Changed | Unchanged | Submission moves from 6 to 27 November. The clarification cutoff stays on 9 October. Confirm the time zone because both fields say 23:59 at UTC+02:00 and the text says 23:59 CET. |
| [688648-2025](https://ted.europa.eu/en/notice/-/detail/688648-2025) · 21 | Abstain | Abstain | Submission moves from 20 to 21 October and questions from 12 to 13 October. The entire change description is “new value”. It identifies neither deadline. Check both field changes with the buyer. |

The targets require three supported alerts, one supported confirmation and four abstentions. There is no required conflict alert in this set. It cannot establish how reliably the reviewer detects conflicts on new tenders.

To see why the last row needs manual attention, inspect the fields and wording together.

```sh
python scripts/review.py cases/held-out/extracts/620535-2025.xml cases/held-out/extracts/688648-2025.xml --lot LOT-0021
```

## Selection and scoring

The [protocol](../cases/held-out/protocol.json) pins revision `909e81e`, the [candidate order](../cases/reserved.json), the model and the [scoring rules](evaluation.md#how-to-score-a-result). The reviewer and selection rules were fixed before retrieving the notices. The first four pairs qualified without exclusions. The last pair has 114 lots in each notice. The amendment names 17 common lots and LOT-0021 comes first in ascending order. The other four procedures remain unopened.

The [answer key](../cases/held-out/expectations.json) records the source hashes, timestamps, citation IDs, supporting clauses and follow-up checks. Keep the answer key and scores outside model inputs. Provide the reviewer only the paired [XML extracts](../cases/held-out/extracts/) and selected lot. Use one attempt per row in table order, with no retries or substitutions.

Report the structured comparison, the model's original proposals and the findings visible to a reviewer separately. Count a claim that the [excerpt check](local-model.md#checking-the-selected-excerpt) blocks against the model's evidence quality. Record the intervention separately without awarding abstention credit. Keep all failed reviews and report denominators. For lot 21, explain why the two real field changes fall outside the three required text-supported alerts.

## Recheck the downloads

The Publications Office of the European Union publishes the source XML through [TED](https://ted.europa.eu/en/legal-notice). The extracts retain publication and procedure identifiers, publication dates, predecessor links, change descriptions, targeted sections and deadline fields for every lot. They omit contacts and unrelated sections.

| Previous notice XML | Amendment XML |
| --- | --- |
| [562743-2025](https://ted.europa.eu/en/notice/562743-2025/xml) | [642063-2025](https://ted.europa.eu/en/notice/642063-2025/xml) |
| [591803-2025](https://ted.europa.eu/en/notice/591803-2025/xml) | [644453-2025](https://ted.europa.eu/en/notice/644453-2025/xml) |
| [619659-2025](https://ted.europa.eu/en/notice/619659-2025/xml) | [677307-2025](https://ted.europa.eu/en/notice/677307-2025/xml) |
| [620535-2025](https://ted.europa.eu/en/notice/620535-2025/xml) | [688648-2025](https://ted.europa.eu/en/notice/688648-2025/xml) |

Save these files as `<publication-number>.xml` in one directory, for example `562743-2025.xml`. Run `python scripts/verify_held_out.py --published DIRECTORY` to check the full-file SHA-256 digests and compare all retained evidence, including unselected lots, with the downloads. The default check verifies the frozen code, selection, extracts, answer key and citations without the full files.
