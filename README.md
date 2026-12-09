LAB · IVR Test Kit MCP v1

**Live demo:** https://cyphermonkeylabs.github.io/ivr-test-kit-mcp/  
**Source:** https://github.com/CypherMonkeyLabs/ivr-test-kit-mcp  
**License:** MIT


This is a lab project. It checks invented call-flow graphs. It does not place telephone calls.

You give it a JSON menu. It can validate the file, list every path with a coverage matrix, replay each path, and diff the routes in two files. The MCP server is named `ivr-test-kit` and speaks stdio. The five tools are `validate_flow`, `lint_flow`, `coverage_matrix`, `replay_paths`, and `diff_flows`.

The file is a menu graph: an entry id, nodes, and edges. A node is a prompt, a collect step, an agent, or a self-service end. An edge trigger is a key, speech, a timeout, an unknown key, or a missed phrase. `maxSteps` is the loop cap. The format is a plain JSON graph, so other menu tools can read the same file.

## Run

From this folder, four commands:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m ivr_test_kit.server
```

The last command waits on stdin for an MCP client. Stop it with Ctrl-C. The tests do not need a model key.

Useful checks, after the install:

```bash
.venv/bin/python -m ivr_test_kit validate fixtures/clean.json
.venv/bin/python -m ivr_test_kit coverage fixtures/clean.json
.venv/bin/python -m ivr_test_kit replay fixtures/clean.json
.venv/bin/python -m ivr_test_kit diff fixtures/clean.json fixtures/regression.json
.venv/bin/python -m ivr_test_kit lint tests/fixtures/harbor-benefits.json --max-depth 6
```

`diff` exits 0 when the routes match and 1 when they do not. The clean-versus-regression pair exits 1.

## 90-second demo

0:00 Read the LAB line at the top of this file out loud. Say that the tool never dials.

0:10 Validate the clean fixture. `ok` is true.

0:25 Validate `fixtures/malformed-bad-type.json`. The schema rejects the node type.

0:40 Open the coverage result for the clean fixture. Five paths, path coverage 100 percent. One path names the queue `lab-front-desk`.

1:00 Diff clean against regression. One changed DTMF route: key 1 on `welcome` moves from `hours` to `lab-front-desk`. The process exit code is 1.

1:15 Run coverage on `fixtures/loop.json`. The walk stops because `maxSteps` is 2. Some paths end as `loop_cap`.

1:30 Stop. Point at `SKILL.md` for when an agent should call each tool.

## Fixtures

`fixtures/clean.json` is a small menu with no cycle. `fixtures/regression.json` is the same menu with one key target changed. `fixtures/loop.json` sends a key back into the same menu and stops at `maxSteps`. The two `malformed-*.json` files are supposed to fail the schema. All five files are invented. They contain no customer data and no phone numbers.

## Layout

`schema/ivr-flow.schema.json` is the contract. `ivr_test_kit/` is the checker, the command line, and the stdio server. `SKILL.md` tells an agent when to call each tool. `.cursor-plugin/plugin.json` and `mcp.json` are a local plugin manifest. `registry/server.json` is an unpublished registry manifest. Nothing here is submitted to a registry.

## Credits

Inspired by Andrej Karpathy; built with Grok Bot. Published by CypherMonkey Labs under the MIT license.
