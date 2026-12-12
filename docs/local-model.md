# Investigate with a local model

The model chooses which evidence to request, assesses the two deadlines separately and selects a supporting quote for each. The application opens the selected notices and checks each proposed finding. Only a reviewer can [save a decision](../README.md#save-and-reopen-a-decision).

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
- The adapter labels excerpts in reading order, splitting only on line breaks and spaced dashes. The model selects a label and an assessment. The host expands the label into the exact excerpt and page citation, attaches the retrieved field IDs for that deadline and applies the [investigation checks](investigation.md#how-the-application-checks-a-response). Review the full passage to check meaning. A valid citation alone cannot establish that an assessment is correct.

## Reference evaluation protocol

Use the [verified notice pair](../cases/34468-2025/README.md) for lot LOT-0001. This is one known development case. Compare the [structured fields](../README.md#compare-the-structured-deadlines) to **one** local investigation on the same files. No retries or substitutions. Keep failures, partial answers and abstentions in the results. Preflight checks of sources, server health and model identity generate no answers.

A pass requires `for_review`, the correct field citations from both notices for both deadlines, and both of these findings, checked against the buyer's text.

| Deadline | Required assessment | Required supporting excerpt |
| --- | --- | --- |
| Submission | `possible_conflict` | Extension from 30 January to 27 February 2025 at noon. The opening date does not qualify. |
| Questions | `unchanged` | Explicit confirmation that the deadline for requesting additional information has not changed. |

Record the order of the tools, outcome, number of requests, server-reported prompt and completion tokens, and elapsed time excluding model loading. Do not select an authoritative date or write a decision.

Each of at most nine turns allows one model request. The host permits eight tool calls. Each request uses temperature 0, seed 42, a 6,400-byte request limit and a 256-token generation limit. The server uses an 8,192-token context without context shifting. The client caps response bodies at 32,768 bytes, limits socket inactivity to 45 seconds and rejects new requests or answers after 180 seconds. This is an acceptance deadline. It does not kill a running server. A stopped run exits with status 1. Count all attempted requests even when a response has no usable token counts.

## Observed result

**Failed the reference check.** The [recorded investigation](../cases/34468-2025/local-assessment-run.json) stopped at validation. No findings reached the reviewer. The reviewer can still [inspect the source text and save a decision](../README.md#review-a-tender-lot).

| Method | Submission | Questions |
| --- | --- | --- |
| Structured fields only | Unchanged, 30 January in both notices. Missed the extension in the text. | Unchanged, 9 January in both notices. |
| Local model, one attempt | No accepted finding | No accepted finding |

The model inspected the notices, read submission and questions in the original, read the same two fields in the amendment and retrieved the entire change description. All six lookups succeeded. The two structured pairs each contain equal timestamps. The model returned `changed` for at least one of them, so the host rejected the report. The trace did not identify which deadline triggered the rejection. Subsequent diagnostics name the affected deadline without publishing rejected findings.

The run used seven requests, 3,143 prompt tokens and 113 completion tokens in 1.844 seconds on a laptop RTX 5070 with the CUDA 12 llama.cpp build `59b7165`. This is a single observation on a known case. There is no estimate of performance on unseen amendments. The automated tests use simulated responses and do not rerun inference.
