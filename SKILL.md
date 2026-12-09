---
name: ivr-test-kit
description: >
  Check a lab IVR flow graph. Use when a JSON flow file needs schema validation,
  a path coverage matrix, a replay of each path, or a route diff between two
  files. Do not use it to place a telephone call.
---

# IVR Test Kit

LAB graph checker. The server name is `ivr-test-kit`. It reads a menu JSON file: `entryId`, `nodes`, `edges`, `retryLimit`, and `maxSteps`. `maxSteps` is the loop cap. It does not dial, transfer a live call, or send a message. The file is a plain JSON graph.

Call the tools in this order when you are unsure: `validate_flow`, then `coverage_matrix`, then `replay_paths`. Call `diff_flows` only when you have two files.

## validate_flow

Call when a flow file is new, was just edited, or another tool rejected it.

Argument: `flow_path` (string path to one JSON file).

Pass: `ok` is true and both error lists are empty.
Fail: `schemaErrors` or `semanticErrors` is non-empty. Fix the file before calling the other tools.

## coverage_matrix

Call when you need every path, the Markdown matrix, or the path-coverage percent.

Argument: `flow_path`.

Read `pathCoveragePercent`, `paths`, and `markdown`. A clean lab graph with no unreachable route reports 100. If `terminatedByLoopCap` is true, a cycle stopped at `loopCap` instead of running forever. If `truncated` is true, the graph is larger than the lab cap and the percent is not complete.

## replay_paths

Call when you need the reached node, the queue name, and the end state for each path.

Argument: `flow_path`.

Each row has `reachedNode`, `queue` (a lab queue name, or null), and `endState` (`completed`, `timeout`, `abandoned`, or `loop_cap`). `agreesWithCoverage` should be true. A false value means the replay and the matrix disagree; do not treat the matrix as final.

## diff_flows

Call when two flow files should be compared after an edit.

Arguments: `left_path`, `right_path`.

Read `added`, `removed`, and `changed`. A changed DTMF route has `kind` of `dtmf`, plus `from` and `to`. `exitCode` 0 means the routes match. `exitCode` 1 means they do not. The same code is the process exit code of `python -m ivr_test_kit diff`.

Titles and prompts are not routes. This tool does not report them.

## lint_flow

Call when a menu needs a QA pass before coverage.

Arguments: `flow_path`, and optional `max_depth` (defaults to the menu's `maxSteps`).

Findings:

- `unreachable` — a node cannot be reached from `entryId`.
- `dead_end` — a node is not an agent or a self-service end, and it has no way out.
- `no_agent_within` — no path reaches a live agent within `max_depth` steps.
- `press_zero` — pressing 0 never reaches a live agent within `max_depth` steps.
- `missing_timeout` — a collect node has no timeout route.
- `missing_no_input` — a collect node has no route for an unknown key or a missed phrase.
- `retry_loop` — a timeout, unknown key, or missed phrase repeats on the same node and has no `retries-exceeded` exit.

`exitCode` 0 means no findings. `exitCode` 1 means at least one finding. The same code is the process exit code of `python -m ivr_test_kit lint`.
