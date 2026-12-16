# Local release roadmap

The release is intended for a bid manager reviewing changes to a selected English-language TED notice. The reviewer owns any decision about a deadline. An amendment can also point to a changed attachment whose contents are unavailable.

| Milestone | Work | Acceptance |
| --- | --- | --- |
| 1. Review one amendment | Establish a source-verified case. Add a structured-field comparison and a local review record. Give an investigation agent read-only tools to inspect the two notices and cite the evidence it uses. | On the first case, a reviewer can see the conflicting submission dates, distinguish the question deadline, record a decision, and reopen it. Evaluate a real agent on the case alongside the structured-field comparison. |
| 2. Evaluate different changes | Exercise ordinary extensions, conflicting dates, lot-specific changes and unavailable information. Select unseen cases and define expected evidence before running the final evaluation. | Report missed changes, incorrect alerts, unsupported claims and abstentions. Distinguish tool-call replay from observed model behavior and identify which cases the release supports. |
| 3. Package and demonstrate the local workflow | Provide installation instructions, a way to reproduce the included cases, and a public walkthrough of recorded results suitable for sharing. | Verify a clean installation, reopen a saved decision, and check that each walkthrough example accurately identifies its sources and execution mode. |

On the [first case](../cases/34468-2025/README.md), the [structured comparison](evidence.md#compare-the-structured-deadlines) finds matching fields and misses the extension in the amendment text. A reviewer can [read the lot's change descriptions, save a decision and reopen it](../INSTALL.md#review-a-tender). The [scripted investigation](investigation.md) exercises the [read-only evidence tools](evidence.md), citation checks and stopping rules.

The [local model evaluation](local-model.md#observed-results) completes the first milestone. The first approach failed validation. A separate run with Python comparing timestamps and the model interpreting the buyer's text identified the conflict and cited both deadlines correctly. Both runs used the same known case.

Milestone 2 has [five development reviews](evaluation.md). The [offline scorer](evaluation.md#score-the-recordings) checks both approaches on the first review and [two separate trials on the other four lots](evaluation.md#second-trial-on-the-same-four-lots). Three of four passed in each trial. The annex review finished in the second trial, but the model cited unrelated material for two deadline claims. The [current excerpt check](evaluation.md#check-the-annex-offline) withheld both claims in offline replay.

The [held-out evaluation](held-out.md#recorded-results) completes the second milestone. The model identified all three supported extensions. The application showed one change alert and referred two valid alerts and two unsupported claims to a reviewer.

The [portable installation](../INSTALL.md) opens all nine sample reviews, saves decisions and replays the four held-out recordings offline. The [browser walkthrough](https://nktogo.github.io/tender-amendment-reviewer/) covers an extension, conflicting dates and a change specific to one lot. It uses the evidence from samples 2, 1, 4 and 5, recorded AI findings and a simulated practice log. It also compares proposed and displayed findings on the four held-out lots. The [offline copy](../walkthrough.html) is the same file. The tests compare its quotations, timestamps, publication links and result tables with the verified cases and recordings.

## Supported review workflow

Use the [manual review command](../INSTALL.md#review-a-tender) for one lot in a linked pair of English-language TED notices. Compare submission and question timestamps, inspect all matching descriptions and save or reopen a human decision. Check field changes even when the buyer's wording is vague. Read the text even when the fields agree.

The optional model can suggest passages and flag possible conflicts for review. A person must check the cited meaning, confirm ambiguous dates or time zones and obtain any missing attachments. The held-out sample contains no conflict case. The first development case illustrates a conflict but cannot establish detection reliability.

The release does not support relying on model alerts alone, setting authoritative dates, calendar writes, bid submission or unattended monitoring.
