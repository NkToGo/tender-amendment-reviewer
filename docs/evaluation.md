# Checking a deadline review

The test unit is one lot in one amendment and the notice it replaces. Each review covers two separate questions. Did the submission deadline move? Did the cutoff for requesting information move? A change to an annex can matter to the bid even when neither question has an answer in the text.

## Try the development cases

From the repository root, run `python scripts/verify_evaluation.py`. Add `--json` for the same comparisons and review notes in a machine-readable report. The verifier checks the [expected answers](../cases/development/expectations.json) against the published evidence. The [first case](local-model.md#observed-results) and the [four subsequent reviews](#four-additional-lot-reviews) have separate recordings.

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

## Score the recordings

Run `python scripts/score_evaluation.py` from the repository root. Add `--json` for the scores, execution traces, recorded usage, latency and unscored lots. The command replays evidence lookups on the pinned XML. It makes no model requests and opens no saved decisions.

| Recording on 34468-2025, lot 1 | Supported findings | Missed alerts | Review outcome |
| --- | ---: | ---: | --- |
| [Direct assessment](../cases/34468-2025/local-assessment-run.json) | 0 of 2 | 1 of 1 | Stopped during validation. No findings reached the reviewer. |
| [Model interprets wording](../cases/34468-2025/local-wording-run.json) | 2 of 2 | 0 of 1 | Flagged the submission conflict and kept questions unchanged. |

The fields alone missed the one required alert on this lot. These two recordings concern the same lot, so pooling them would obscure the change in approach. The scorer reports [two separate trials](#second-trial-on-the-same-four-lots) on the other four reviews. The reference notes describe follow-up work for a person and are separate from the model's output.

The scorer checks the selected lot and rebuilds citation IDs from the recorded calls. It checks each proposed finding against the cited source fields and page, recomputes the comparison and verifies the stored evidence. For these fixed cases, the quote must contain the reviewed clause identifying the deadline and its treatment. A date alone or a quote about opening cannot earn credit. This is a conservative test against known wording. A person still needs to check meaning in context and review any alternative phrasing.

### Four additional lot reviews

**Three of four passed in the first trial.** The [recorded batch](../cases/development/local-wording-batch.json) covers three procedures. The model chose evidence and interpreted the wording. Python compared the timestamps. To reproduce just these scores without inference, run the following command.

```sh
python scripts/score_evaluation.py --batch cases/development/local-wording-batch.json
```

| Amendment and lot | Observed submission result | Observed question result | Outcome | Seconds |
| --- | --- | --- | --- | ---: |
| 16365-2025 · 1 | Extension to 29 January | Withheld, both fields missing | Passed | 1.953 |
| 197624-2025 · 1 | Extension to 15 May | Unchanged | Passed, confirm the hour | 1.735 |
| 138130-2025 · 3 | Stopped | Stopped | Failed, inspect the annex | 1.750 |
| 138130-2025 · 1 | Withheld | Withheld | Passed, no matching lot text | 1.156 |

Both approaches caught both required alerts and issued zero incorrect alerts. The model-assisted workflow supported all three required findings and issued no unsupported claims. It withheld three of the five answers that lacked evidence. The failed review accounts for the two remaining answers. No supported finding was unnecessarily withheld.

The additional cases show no improvement in alert detection over the fields alone. The model selected source quotes for the three findings. The evidence tools kept the Lot 3 annex out of Lot 1. With no matching text in Lot 1, abstention was the only final choice. The warning about the hour in 197624-2025 is a reference note for the reviewer. The model did not resolve the time zone. Lot 3 still needs the actual annex, whose contents were unavailable.

The run used revision `9074d7e`, its [scoring rules](#how-to-score-a-result), the six pinned extracts and the [local model and limits](local-model.md#reference-evaluation-protocol). Each row received one attempt in table order, with no retries. The four independent clients used the same loaded server. The batch made 28 of 36 permitted requests, performed 24 read-only lookups and used 11,988 prompt tokens and 415 completion tokens. Times exclude model loading. The reserved procedures were excluded.

**Where Lot 3 stopped.** All six lookups returned evidence, including the complete lot-specific description. The seventh response reached the application, which stopped with `Decision request failed` before issuing any finding. The recording contains no rejected response, so the exact selection is unknown. A stopped review earns no credit for abstention.

**Offline diagnosis.** The model could pair any of three answers with either of two passages or with no passage. Across the two deadlines, the response format allowed 81 combinations. The application accepted only 25. For example, it rejected an abstention that cited a passage. This mismatch could explain the stop. Only withholding both findings would have met the evidence requirements for this lot.

The [revised response format](local-model.md#division-of-work) allows only those 25 combinations on the same evidence. An offline check tested all 81 combinations against the revised format and the application. The two checks agreed in every case.

### Second trial on the same four lots

**The annex review finished but failed on evidence.** In the [second recording](../cases/development/local-wording-v2-batch.json), the model reported both deadlines as unchanged. It cited the same passage about technical specifications for each. The two pairs of timestamps did match, but the buyer said nothing about deadlines in that passage. The reviewer needed to withhold both answers. A `for_review` status describes completion and does not establish accuracy.

```sh
python scripts/score_evaluation.py --batch cases/development/local-wording-v2-batch.json
```

| Measure | Original format | Response schema 2 |
| --- | ---: | ---: |
| Reviews passed | 3/4 | 3/4 |
| Reviews stopped | 1/4 | 0/4 |
| Required findings supported | 3/3 | 3/3 |
| Unsupported claims among findings issued | 0/3 | 2/5 |
| Required abstentions made | 3/5 | 3/5 |
| Missed alerts | 0/2 | 0/2 |
| Incorrect alerts | 0/2 | 0/2 |

The second trial used revision `10ef071`, the same model, runtime, source files, scoring criteria, lot order and limits. It allowed one attempt per review without retries. All four lookup histories matched the first trial. The other three reviews returned the same findings and abstentions. The model still added no alerts beyond the fields alone on these four reviews. The two unsupported statements of “unchanged” do not count as alerts.

The second batch used 28 of 36 permitted requests, 24 read-only lookups, 11,988 prompt tokens and 417 completion tokens. In table order the reviews took 1.656, 1.656, 1.688 and 1.094 seconds, excluding loading. Both batches concern the same known examples. Neither tests generalization to unseen procedures.

### Check the annex offline

After the second trial, the local client added a [check for explicit deadline references](local-model.md#checking-the-selected-excerpt). Run this Python snippet from the repository root to see what the reviewer would receive for the recorded annex claims. It reads a saved response and makes no model requests.

```python
import json
from pathlib import Path
from scripts.investigate import print_report, screen_for_review

batch = json.loads(Path("cases/development/local-wording-v2-batch.json").read_bytes())
annex = next(item for item in batch if item["lotId"] == "LOT-0003")
print_report(screen_for_review(annex["report"]), "Recorded response, current checks")
```

Both deadlines show **Manual review required**. The notice gives matching timestamps and refers to a revised technical annex. Obtain the annex to assess the change. The offline check left the other three results and the first case's submission conflict intact. These observations concern saved responses. The score for the second trial remains three of four.

### Score a supplied batch

Use `python scripts/score_evaluation.py --batch FILE --json` with a JSON list. Each entry supplies the amendment, the selected lot and the complete saved report. For example, the following Python snippet creates a batch from the existing wording recording without running the model.

```python
import json
import subprocess
import sys
import tempfile
from pathlib import Path

record = Path("cases/34468-2025/local-wording-run.json")
batch = [{
    "amendment": "34468-2025",
    "lotId": "LOT-0001",
    "report": json.loads(record.read_text(encoding="utf-8")),
}]
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "batch.json"
    path.write_text(json.dumps(batch), encoding="utf-8")
    subprocess.run([sys.executable, "scripts/score_evaluation.py", "--batch", path], check=True)
```

Keep one attempt per amendment and lot in each batch. Use separate files for different methods, models, response schema versions and execution modes (`local_model`, `scripted_replay` or `simulated`). Keep earlier unversioned reports separate from versioned ones. A supplied report declares its origin. Replaying a trace cannot authenticate the model or prove that inference occurred. Use the same XML files as the development set because citation IDs depend on their exact bytes.

The command exits with status 1 for invalid inputs such as a duplicate review, a mismatched lookup trace or an inconsistent status. It never silently drops a failed attempt. A valid report that scored poorly or stopped still produces scores and exits with status 0. Inspect `metrics` for performance and `matchedBaseline` for field-only results on those same reviews. A zero denominator appears as `n/a` in text and a `null` rate in JSON.

For `manual_review` reports the scorer includes the model's original proposals from `withheld`. The application cannot earn the model abstention credit by hiding a claim. Use the report's `findings` for the proposals that reached the reviewer.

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

For example, an alert with the right label but an irrelevant quote counts as a missed supported alert and an unsupported claim. Its label matches the target, so it does not count as an incorrect alert. A stopped investigation produces no claims and no alerts.

Record a zero denominator as unavailable. Keep lookup order, request counts, tokens, latency and failures for every attempt. Report scripted replay, simulated responses and actual model runs separately. The baseline has no text citations, so report its missed changes and incorrect alerts separately from model citation quality.

## Reserve unseen procedures

The [reserved list](../cases/reserved.json) contains identifiers for eight other procedures. The [TED Search API](https://docs.ted.europa.eu/api/latest/search.html) query in that file selects English-language competition notices with lot-level changes from October through December 2025. The initial search requested only publication metadata and identifiers. In ascending publication number order, take the first eight distinct procedures with a prior publication number from 2025, excluding development procedures.

Keep the reserved documents out of development. Once the implementation is fixed, take the first four eligible pairs in list order. Require linked notices from the listed procedure and at least one common lot explicitly targeted by an English change. Use the first such lot in ascending lot ID order. Keep missing deadlines eligible. Record any exclusion and its reason before inference. If fewer than four qualify, report the shortfall.

Before any measured run, freeze the selected documents, hashes, expected findings and evidence, implementation revision, model build, request and time limits and attempt count. Use one attempt per review and the [local resource limits](local-model.md#reference-evaluation-protocol). Keep stopped runs and abstentions. Never replace a case after seeing its output. Publish separate results for development and reserved reviews.

The [held-out recording](held-out.md#recorded-results) covers the first four procedures. All four qualified. Run `python scripts/score_held_out.py` to compare proposals with the findings shown to a person. The remaining four stay in reserve. The development commands continue to check only the reserved identifiers.

## Check the published downloads

The Publications Office of the European Union publishes the notices through [TED](https://ted.europa.eu/en/legal-notice). The [first pair](../cases/34468-2025/sources/) retains the original downloads. The six [new XML extracts](../cases/development/extracts/) contain the published identifiers, publication dates, lot IDs, deadline fields, changed sections and descriptions. They omit contacts and unrelated sections. Each extract has its own file hash, so a saved review for an extract stays separate from a review of the full notice.

| Original TED XML | Amended TED XML |
| --- | --- |
| [782019-2024](https://ted.europa.eu/en/notice/782019-2024/xml) | [16365-2025](https://ted.europa.eu/en/notice/16365-2025/xml) |
| [147425-2025](https://ted.europa.eu/en/notice/147425-2025/xml) | [197624-2025](https://ted.europa.eu/en/notice/197624-2025/xml) |
| [17175-2025](https://ted.europa.eu/en/notice/17175-2025/xml) | [138130-2025](https://ted.europa.eu/en/notice/138130-2025/xml) |

For an independent check, save these six XML downloads in one directory using their publication numbers as filenames, for example `16365-2025.xml`. Run `python scripts/verify_evaluation.py --published DIRECTORY`. The command checks the full-file SHA-256 digests and compares retained values for every lot, including lots outside the five review rows. The default offline command checks the pinned extract hashes without contacting TED.
