# Design note

LAB · IVR Test Kit MCP v1 · 2026-12-08 (AZ)

This is a lab graph checker. A flow is a JSON document. The checker validates it, lints it, lists every path, replays those paths, and diffs routes. It does not place a telephone call.

## Parts

The JSON Schema in `schema/ivr-flow.schema.json` is the contract. It describes a plain menu graph: nodes (`prompt`, `collect`, `agent`, `self-service`), edges with a trigger (`dtmf`, `speech`, `timeout`, `invalid`, `no-match`), an `entryId`, a `retryLimit`, and `maxSteps`. Goals and journeys travel with the file so one JSON object is enough. `maxSteps` is the loop cap. An agent node id is the queue name in a replay. A prompt is never a phone number.

`ivr_test_kit.engine` does the work. The command line and the MCP server (`ivr-test-kit`, stdio) both call that module. One path walk serves the matrix and the replay, and the replay walks the recorded edges a second time so the two answers can disagree in a test.

The walk follows edges whose `when` is `always`. It stops on an agent or self-service node, and it stops when the next edge would pass `maxSteps`. It also stops at 256 paths. Those caps are the failure mode for a cycle or a very bushy graph.

`lint` is the QA pass. It flags an unreachable node, a non-terminal node with no exit, no live agent within a configurable step limit, no press-0 path to that agent, a collect node with no timeout or no-input route, and a retry loop with no `retries-exceeded` exit. Exit code 0 means the menu is clean. Exit code 1 means at least one finding.

`diff` compares declared routes. A route is a key, a spoken intent, a timeout, an unknown key, or a missed phrase, plus whether it is always taken or taken only after retries. Titles and prompts are ignored. Exit code 0 means the route maps match. Exit code 1 means they do not. Exit code 2 means a file failed validation.

## What changed the shape

Security: the reader refuses a file over 1 MB, the walk has hard caps, node kinds and triggers are closed lists, and a node id that looks like a phone number is rejected. Prompt text is never executed.

Data: the schema file is what the validator loads. The fixtures are not a second, hidden contract.

Teaching: the coverage result includes a Markdown table so a person can read the matrix during the short demo, and the skill file says when to call each tool.

## Threat sketch

Someone who can pass a path can ask the tool to read that file. The tool only reads, and only up to the size cap. A huge or cyclic graph cannot spin forever because of the caps. A flow cannot name a node kind outside the four menu kinds, so the lab graph cannot grow a dial action. Nothing in this folder holds a credential. The plugin manifest does not declare a secret variable.

## Failure modes

Bad JSON or a schema miss returns `ok: false` and does not enumerate. A dangling route fails the semantic check. A cycle ends as `loop_cap`. Two files with the same routes exit 0 even if the titles differ.
