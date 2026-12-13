# Investigating a deadline conflict

Run the walkthrough from the repository root. Add `--json` to see each tool call, the proposed findings, and the sources behind each citation.

```sh
python scripts/replay_investigation.py --json
```

The walkthrough uses [seven hand-authored actions](../cases/34468-2025/scripted-actions.json). Six request evidence from the [published notices](../cases/34468-2025/README.md). The last proposes two findings. The workflow runs the lookups on the documents each time. The replay shows how the application checks a response. It gives no evidence about a model's ability to find a conflict.

| Deadline | Structured fields | Buyer’s wording | Proposed finding |
|---|---|---|---|
| Submission | Both give 30 January 2025 | The buyer reports a four-week extension to 27 February | Possible conflict. Ask the buyer to confirm the date. |
| Questions | Both give 9 January 2025 | The buyer explicitly leaves the cutoff in place | Unchanged |

Use the [local review command](../README.md#review-a-tender-lot) to record a human decision. An investigation cannot read earlier decisions or write new ones.

## How the application checks a response

The host calls [`investigate`](../scripts/investigate.py) with the two XML paths, the lot ID and a `choose(request)` function. On each turn that function receives the task, lot, [tool definitions](evidence.md), remaining limits and a copy of prior calls and results. Its response is either one tool request or a final report. The host dispatches only the three read-only tools. The scripted example supplies responses in order. The [local model](local-model.md) chooses the next action based on earlier results.

Each deadline requires a separate finding or an explicit `null` to abstain. A finding needs a citation for each notice's matching deadline and an exact excerpt from a cited change page. The host resolves the IDs against evidence retrieved in that run, checks that all change pages were retrieved and compares the two timestamps as instants.

A finding must supply exactly one of two interpretations.

- A direct `assessment` of `changed` or `unchanged` must match the fields. The scripted example also allows `possible_conflict` to flag a discrepancy for human review.
- The local model reports only the `wording` of the change description. The host compares that reading with the fields and sets the assessment to `possible_conflict` if they disagree about whether the deadline moved. Missing evidence cannot support a finding.

An exact excerpt can still be misleading out of context. Read the full cited passage before relying on the proposed interpretation. In the JSON output, use the finding’s `passage` ID to look up its full `quote` under `citations`.

## Limits and outcomes

The host allows at most nine turns and eight evidence calls. Each turn allows one tool request or a final response. A final response can still arrive after the eighth call. The [local model adapter](local-model.md#reference-evaluation-protocol) also limits request sizes, output tokens and time.

- `for_review` means both findings passed the checks. `partial` means the model withheld judgment on one deadline. `abstained` means it withheld judgment on both.
- `manual_review` means the [local client's excerpt check](local-model.md#checking-the-selected-excerpt) withheld at least one proposal. Inspect the cited evidence before acting. Any independent finding remains visible.
- `stopped` preserves the reason and tool trace without presenting any findings. Invalid actions, missing citations, unread pages, failed requests and exhausted limits stop the run. There are no automatic retries.

To exercise the stop condition, run `python scripts/replay_investigation.py --max-calls 3`. The fourth request is blocked before dispatch and the command exits with status 1.
