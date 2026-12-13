# Checking a deadline review

The test unit is one lot in one amendment and the notice it replaces. Each review covers two separate questions. Did the submission deadline move? Did the cutoff for requesting information move? A change to an annex can matter to the bid even when neither question has an answer in the text.

## Try the development cases

From the repository root, run `python scripts/verify_evaluation.py`. Add `--json` for the same comparisons and review notes in a machine-readable report. The verifier checks the [expected answers](../cases/development/expectations.json) against the published evidence. Only the [first case](local-model.md#observed-results) has recorded model runs.

| Amendment and lot | Expected submission finding | Expected question finding | What a reviewer should check |
| --- | --- | --- | --- |
| [34468-2025](../cases/34468-2025/README.md) · 1 | Possible conflict | Unchanged | The text gives 27 February while both fields give 30 January. The 28 February opening is a separate event. |
| [16365-2025](../cases/development/extracts/16365-2025.xml) · 1 | Changed | Abstain | Submission moved from 15 to 29 January. Neither notice supplies a question period. |
| [197624-2025](../cases/development/extracts/197624-2025.xml) · 1 | Changed | Unchanged | Submission moved from 24 April to 15 May. Confirm the hour with the buyer. The field gives noon at UTC+02:00 while the text says noon CET. |
| [138130-2025](../cases/development/extracts/138130-2025.xml) · 3 | Abstain | Abstain | The buyer changed technical specifications for plastic containers. Obtain the revised annex before assessing its impact. |
| [138130-2025](../cases/development/extracts/138130-2025.xml) · 1 | Abstain | Abstain | No English change description identifies this lot. Keep the Lot 3 claim out of this review. |

These are ten targets across four procedures. Five require a supported finding and five require abstention. The two reviews of 138130-2025 share a source pair and test different lot selections. The sample is deliberately small and cannot estimate performance across TED.

To see why the last two rows differ, run the following command and then replace `LOT-0003` with `LOT-0001`. Lot 3 shows the annex reference. Lot 1 has no matching text. The command displays the evidence without fetching an attachment.

```sh
python scripts/review.py cases/development/extracts/17175-2025.xml cases/development/extracts/138130-2025.xml --lot LOT-0003
```

## How to score a result

Compare the [structured baseline](../README.md#compare-the-structured-deadlines) and the [local investigation](local-model.md) on the same files and lot. Keep the answer records outside the model's input. Record the baseline's field status independently. A matching pair of timestamps supports a statement about the fields alone. It cannot establish that the buyer explicitly confirmed a deadline in the amendment.

- Use `changed` or `unchanged` when the two fields and the wording agree about whether the deadline moved. Use `possible_conflict` when they disagree. This checks movement only. Never infer that two stated hours match from a movement label.
- Require the two matching field citations and an exact excerpt that supports the finding for that lot and deadline. Check the full page for context. The evidence phrases in the answer records identify what to look for. A literal substring match alone cannot establish meaning.
- Require abstention when a field is missing or the buyer's text does not support a claim. A partial response can be correct. Never use an unseen attachment, another lot or a different deadline to fill the gap.

Report counts with their denominators. Each deadline receives one outcome. Diagnostic categories can overlap. A review passes only when both deadlines meet their targets, including required abstentions. Track any remaining manual checks separately.

| Measure | Counting rule |
| --- | --- |
| Correct finding | Exact expected label and supporting evidence, out of deadlines requiring a finding |
| Missed change or conflict | An expected change or conflict lacked the correct supported alert, including on an abstention or stopped run |
| Incorrect alert | A change or conflict flag on a different target, out of all alerts issued |
| Unsupported claim | A finding with absent, irrelevant or contradictory evidence, out of all findings issued |
| Abstention | Count justified and unnecessary abstentions separately against their respective targets |
| Stopped investigation | Count once per failed review. Keep both deadlines in the totals and give neither credit for abstention. |

Record a zero denominator as unavailable. Keep lookup order, request counts, tokens, latency and failures for every attempt. Report scripted replay, simulated responses and actual model runs separately. The baseline has no text citations, so report its missed changes and incorrect alerts separately from model citation quality.

## Reserve unseen procedures

The [reserved list](../cases/reserved.json) contains identifiers for eight other procedures. The [TED Search API](https://docs.ted.europa.eu/api/latest/search.html) query in that file selects English-language competition notices with lot-level changes from October through December 2025. Only publication metadata and identifiers were requested. In ascending publication number order, take the first eight distinct procedures with a prior publication number from 2025, excluding development procedures. No reserved notice text or model result is included.

Keep the reserved documents out of development. Once the implementation is fixed, take the first four eligible pairs in list order. Require linked notices from the listed procedure and at least one common lot explicitly targeted by an English change. Use the first such lot in ascending lot ID order. Keep missing deadlines eligible. Record any exclusion and its reason before inference. If fewer than four qualify, report the shortfall.

Before any measured run, freeze the selected documents, hashes, expected findings and evidence, implementation revision, model build, request and time limits and attempt count. Use one attempt per review and the [local resource limits](local-model.md#reference-evaluation-protocol). Keep stopped runs and abstentions. Never replace a case after seeing its output. Publish separate results for development and reserved reviews.

## Check the published downloads

The Publications Office of the European Union publishes the notices through [TED](https://ted.europa.eu/en/legal-notice). The [first pair](../cases/34468-2025/sources/) retains the original downloads. The six [new XML extracts](../cases/development/extracts/) contain the published identifiers, publication dates, lot IDs, deadline fields, changed sections and descriptions. They omit contacts and unrelated sections. Each extract has its own file hash, so a saved review for an extract stays separate from a review of the full notice.

| Original TED XML | Amended TED XML |
| --- | --- |
| [782019-2024](https://ted.europa.eu/en/notice/782019-2024/xml) | [16365-2025](https://ted.europa.eu/en/notice/16365-2025/xml) |
| [147425-2025](https://ted.europa.eu/en/notice/147425-2025/xml) | [197624-2025](https://ted.europa.eu/en/notice/197624-2025/xml) |
| [17175-2025](https://ted.europa.eu/en/notice/17175-2025/xml) | [138130-2025](https://ted.europa.eu/en/notice/138130-2025/xml) |

For an independent check, save these six XML downloads in one directory using their publication numbers as filenames, for example `16365-2025.xml`. Run `python scripts/verify_evaluation.py --published DIRECTORY`. The command checks the full-file SHA-256 digests and compares retained values for every lot, including lots outside the five review rows. The default offline command checks the pinned extract hashes without contacting TED.
