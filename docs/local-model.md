# Investigate with a local model

The model chooses which evidence to request, interprets the buyer's wording for each deadline and selects supporting quotes. Python compares the timestamps and flags disagreements between the fields and the wording. Only a reviewer can [save a decision](../README.md#save-and-reopen-a-decision).

## Run the reference case

Use a dedicated [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) with JSON schema support. Keep the weights outside the checkout. The reference run uses [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) in [Q6_K GGUF format](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q6_K.gguf) with SHA-256 `cd7b21b38b3e71400587c184b6a9b04d3beb4d13fdae6464d4075dee4f1bc5ad`.

Start the server in the directory containing the verified weights. These flags describe the CUDA configuration used here. The server must support the listed options.

```sh
llama-server -m Qwen3-4B-Instruct-2507-Q6_K.gguf --alias tender-local --host 127.0.0.1 --port 18765 --offline --no-ui --cors-origins localhost --no-agent --no-slots --no-mmproj --no-context-shift -c 8192 -ngl 99 -np 1 -n 256 --no-warmup
```

From another terminal at the repository root, run the command below. Add `--json` for tool order, source evidence, elapsed seconds and token counts per response.

```sh
python scripts/local_model.py cases/34468-2025/sources/751779-2024.xml cases/34468-2025/sources/34468-2025.xml --lot LOT-0001
```

Stop the server after use. The client sends evidence to `127.0.0.1` on port 18765 by default. To change the port, pass the same `--port` to both commands. Use a server you control. The model alias identifies the endpoint's response and cannot authenticate the weights. The client does not use a proxy, follow redirects or fall back to a hosted service.

## Division of work

- [The adapter](../scripts/local_model.py) offers unused read-only lookups and abstention. Only the next unread text page is offered. Each request includes the selected lot and evidence from earlier calls. The model gets no files, reference answers, comparison output, scripted actions or review history.
- The model chooses the lookups and their order. After the last page and at least one pair of fields it can report, including a partial finding. The host asks for a final answer when lookups are exhausted. The model can abstain on either deadline.
- The adapter labels excerpts in reading order, splitting only on line breaks and spaced dashes. The model selects a label and describes the wording as `changed`, `unchanged` or `uncertain`. The host expands the label into the exact excerpt and page citation, attaches the retrieved field IDs for that deadline and applies the [investigation checks](investigation.md#how-the-application-checks-a-response).
- Python compares the two timestamps as instants. If the model's reading and the fields disagree about whether the deadline moved, the result is `possible_conflict`. A `changed` result means both indicate a change. The program does not check whether a date written in prose matches the new timestamp exactly. Read the full cited passage before acting.

The current client identifies its response format with `responseSchema: 2` in JSON reports. A claim requires both fields and a passage label. An abstention requires `uncertain` with `none`. If either field is missing, the model can only abstain for that deadline. The client checks the response independently and records a reason code for an invalid selection without storing the rejected text. A valid pairing still needs a reviewer to confirm the passage supports the claim.

The recordings below and the [first four-lot trial](evaluation.md#four-additional-lot-reviews) predate this change. In the [second trial](evaluation.md#second-trial-on-the-same-four-lots), all four reports passed format checks. One report cited unrelated material for both deadlines.

## Checking the selected excerpt

After the model responds, the client looks for a recognizable English reference to the relevant deadline in each selected excerpt. For example, “time limit for receipt of bids” refers to submission and “deadline for requesting clarifications” refers to questions. An opening date alone supports neither. The check uses the selected excerpt, even when another sentence on the page mentions a deadline.

When the check fails, the command shows **Manual review required**, the timestamps and the quoted evidence. JSON reports use `manual_review` and set that deadline's entry in `findings` to `null`. The original proposal remains under `withheld` for audit and scoring. An independent finding for the other deadline stays visible.

This check can miss unfamiliar wording and cannot tell whether the passage actually confirms the model's reading. Review the full source before deciding. The [offline example](evaluation.md#check-the-annex-offline) uses an earlier recorded annex response. In the [held-out trial](held-out.md#recorded-results), the running application withheld two valid extension alerts and two unsupported claims. Always compare the dates and read the complete change description.

## Reference evaluation protocol

Use the [verified notice pair](../cases/34468-2025/README.md) for lot LOT-0001. This is one known development case. Compare the [structured fields](../README.md#compare-the-structured-deadlines) with two distinct approaches, each limited to **one** investigation. No retries or substitutions. Keep failures, partial answers and abstentions in the results. Preflight checks of sources, server health and model identity generate no answers.

1. In the first investigation, the model was responsible for both reading the text and judging its agreement with the fields. Revision `9506ae9` preserves this method with an improved error message.
2. The second investigation was designed after observing the first failure. The model interprets the wording. Python determines agreement with the fields. Keep the same model, notices, tools, evidence menu, limits and scoring criteria. Require the model to identify a change to submission and no change to questions, each with the correct supporting quote. Report the two outcomes separately.

A pass requires `for_review`, the correct field citations from both notices for both deadlines, and both of these findings, checked against the buyer's text.

| Deadline | Required assessment | Required supporting excerpt |
| --- | --- | --- |
| Submission | `possible_conflict` | Extension from 30 January to 27 February 2025 at noon. The opening date does not qualify. |
| Questions | `unchanged` | Explicit confirmation that the deadline for requesting additional information has not changed. |

Record the order of the tools, outcome, number of requests, server-reported prompt and completion tokens, and elapsed time excluding model loading. Do not select an authoritative date or write a decision.

Each of at most nine turns allows one model request. The host permits eight tool calls. Each request uses temperature 0, seed 42, a 6,400-byte request limit and a 256-token generation limit. The server uses an 8,192-token context without context shifting. The client caps response bodies at 32,768 bytes, limits socket inactivity to 45 seconds and rejects new requests or answers after 180 seconds. This is an acceptance deadline. It does not kill a running server. A stopped run exits with status 1. Count all attempted requests even when a response has no usable token counts.

## Observed results

The two investigations used the same public notices. A bid manager should [check the cited evidence](../README.md#review-a-tender-lot) and confirm the submission deadline with the buyer before changing the bid calendar.

| Method | Submission | Questions | Outcome |
| --- | --- | --- | --- |
| Structured fields only | Unchanged, 30 January in both notices | Unchanged, 9 January in both notices | Missed the extension in the text |
| [Direct model assessment](../cases/34468-2025/local-assessment-run.json) | No accepted finding | No accepted finding | Failed validation |
| [Model reads wording, Python compares fields](../cases/34468-2025/local-wording-run.json) | Possible conflict, 30 January versus 27 February | Unchanged, 9 January | Passed the reference check |

In both runs the model inspected the notices, read submission and questions in the original, read the same two fields in the amendment and retrieved the entire change description. All six lookups succeeded in the same order.

**First investigation.** Both pairs of timestamps were equal. The model returned `changed` as its overall assessment for at least one of them, so the host rejected the report. The original trace did not identify which deadline triggered the rejection.

**Second investigation.** The model identified the four-week extension to noon on 27 February and the explicit statement that the question deadline stayed in place. It selected the relevant excerpts for both, excluding the opening date of 28 February. The host linked them to the published change page and four field citations. It flagged only submission for confirmation.

| Investigation | Requests | Prompt tokens | Completion tokens | Time excluding model load |
| --- | ---: | ---: | ---: | ---: |
| Direct assessment | 7 | 3,143 | 113 | 1.844 s |
| Wording and field comparison | 7 | 3,158 | 115 | 1.891 s |

These are individual observations on a laptop RTX 5070 with CUDA 12 and llama.cpp build `59b7165`. Neither run estimates performance on unseen amendments. The automated tests exercise simulated responses and check the recorded evidence against the source files without rerunning inference.
