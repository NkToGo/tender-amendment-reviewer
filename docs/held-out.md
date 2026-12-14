# Held-out tender reviews

These four reviews test whether the reviewer can distinguish a change to a date field from a claim supported by the buyer's wording. The implementation and selection rules were fixed before retrieving the notices. The [answer key](../cases/held-out/expectations.json) was fixed before running the model.

## Recorded results

**Only one of three supported extensions appeared as a change alert.** The model identified all three. The application referred two to a person because its [excerpt check](local-model.md#checking-the-selected-excerpt) did not recognize their wording. Both timestamps and the excerpt remained visible for comparison. The same check blocked two unsupported claims on a different lot.

Replay the [recording](../cases/held-out/local-wording-v2-batch.json) from the repository root. The first command shows what a bid manager would see. The second compares that view with the original proposals and expected answers. Add `--json` to the second command for individual decisions, tool traces, timings and usage. Neither command starts a model or opens saved decisions.

```sh
python scripts/score_held_out.py --reviews
python scripts/score_held_out.py
```

| Amendment and lot | Before the excerpt check | Shown to the reviewer | Seconds |
| --- | --- | --- | ---: |
| 642063-2025 · 1 | Correct submission change, no questions claim | Manual review of “date of submission”. The model selected the submission line and excluded opening. | 1.719 |
| 644453-2025 · 1 | Correct submission change, no questions claim | Manual review of “Deadline for submission and opening”. The malformed date still needs confirmation. | 1.703 |
| 677307-2025 · 1 | Both claims correct | Submission changed, questions unchanged. The time zone still needs confirmation. | 1.750 |
| 688648-2025 · 21 | Two unsupported change claims based on “new value” | Manual review of both deadlines. The fields moved, but the wording identifies neither deadline. | 1.703 |

| Measure | Fields alone | Before the excerpt check | Shown to the reviewer |
| --- | ---: | ---: | ---: |
| Required alerts missed | 0/3 | 0/3 | 2/3 |
| Alerts outside the wording targets, among alerts issued | 2/5 | 2/5 | 0/1 |
| Required findings supported by citations | — | 4/4 | 2/4 |
| Unsupported claims among findings issued | — | 2/6 | 0/2 |

The [scoring rules](evaluation.md#how-to-score-a-result) count the two extra alerts on lot 21 as incorrect against the wording targets. Both date fields really moved. A reviewer should investigate those movements even though the buyer gave no usable explanation. The model added no alerts beyond the fields on these four lots.

Before screening, three of four reviews met both targets. All four finished. The model abstained on two of four deadlines requiring abstention and produced all four required findings. Both correct abstentions concerned missing questions fields, where the response format allowed only abstention. The application referred four proposals across three reviews to a person. Two were supported and two were unsupported. A referral earns no model abstention credit.

The [pinned Qwen3 model](../cases/held-out/protocol.json) ran locally on the same server for all four independent clients. Checkout `009a896` contained the frozen reviewer from `909e81e`. Each client inspected the pair, read four deadline fields and retrieved the change description before answering. There were 28 requests of 36 allowed, 24 read-only lookups, 12,027 prompt tokens and 457 completion tokens. Total client time was 6.875 seconds excluding model loading. There were no retries.

The offline scorer verifies the recording digest, replays the citations on the held-out extracts with the frozen scoring code and checks the recorded screening decisions. It cannot authenticate the original inference server or establish performance across TED. The four pairs are now known examples.

## Verify the answer key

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

The first four pairs in the [candidate order](../cases/reserved.json) qualified without exclusions. The last pair has 114 lots in each notice. The amendment names 17 common lots and LOT-0021 comes first in ascending order. The other four procedures remain unopened.

The [answer key](../cases/held-out/expectations.json) records the source hashes, timestamps, citation IDs, supporting clauses and follow-up checks. Each client received only the paired [XML extracts](../cases/held-out/extracts/) and selected lot. The model received no answer key, scores or prior reviews. Each row had one attempt in table order with no substitutions.

## Recheck the downloads

The Publications Office of the European Union publishes the source XML through [TED](https://ted.europa.eu/en/legal-notice). The extracts retain publication and procedure identifiers, publication dates, predecessor links, change descriptions, targeted sections and deadline fields for every lot. They omit contacts and unrelated sections.

| Previous notice XML | Amendment XML |
| --- | --- |
| [562743-2025](https://ted.europa.eu/en/notice/562743-2025/xml) | [642063-2025](https://ted.europa.eu/en/notice/642063-2025/xml) |
| [591803-2025](https://ted.europa.eu/en/notice/591803-2025/xml) | [644453-2025](https://ted.europa.eu/en/notice/644453-2025/xml) |
| [619659-2025](https://ted.europa.eu/en/notice/619659-2025/xml) | [677307-2025](https://ted.europa.eu/en/notice/677307-2025/xml) |
| [620535-2025](https://ted.europa.eu/en/notice/620535-2025/xml) | [688648-2025](https://ted.europa.eu/en/notice/688648-2025/xml) |

Save these files as `<publication-number>.xml` in one directory, for example `562743-2025.xml`. Run `python scripts/verify_held_out.py --published DIRECTORY` to check the full-file SHA-256 digests and compare all retained evidence, including unselected lots, with the downloads. The default check verifies the frozen code, selection, extracts, answer key and citations without the full files.
