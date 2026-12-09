"""Enumerate, replay, and diff lab IVR menu graphs.

A flow file is a menu: nodes, edges, an entry id, a retry limit, and max steps.
Prompt text is data. This module never executes it and never places a call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

MAX_BYTES = 1_048_576
MAX_PATHS = 256
MAX_STEPS_HARD = 64
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "ivr-flow.schema.json"
SUCCESS_KINDS = ("agent", "self-service")

Node = dict[str, Any]
Flow = dict[str, Any]
Edge = dict[str, Any]


def load_schema() -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


_SCHEMA = load_schema()


def schema_errors(instance: Any) -> list[str]:
    validator = Draft202012Validator(_SCHEMA)
    found = sorted(validator.iter_errors(instance), key=lambda err: list(err.absolute_path))
    messages: list[str] = []
    for err in found[:20]:
        loc = "/".join(str(part) for part in err.absolute_path) or "(root)"
        messages.append(f"{loc}: {err.message}")
    return messages


def _looks_like_phone(value: str) -> bool:
    digits = [char for char in value if char.isdigit()]
    if len(digits) < 7:
        return False
    allowed = set("0123456789+().- ")
    return all(char in allowed for char in value)


def _trigger_parts(trigger: dict[str, Any]) -> tuple[str, str]:
    kind = str(trigger.get("type", ""))
    if kind == "dtmf":
        return "dtmf", str(trigger.get("key", ""))
    if kind == "speech":
        return "speech", str(trigger.get("intent", ""))
    if kind in ("timeout", "invalid", "no-match"):
        return kind, ""
    raise ValueError(f"unhandled trigger type: {kind}")


def _via_label(edge: Edge) -> str:
    kind, detail = _trigger_parts(edge["trigger"])
    if kind == "dtmf":
        return f"dtmf:{detail}"
    if kind == "speech":
        return f"speech:{detail}"
    return kind


def _when(edge: Edge) -> str:
    when = edge.get("when", "always")
    return when if isinstance(when, str) else "always"


def _index(flow: Flow) -> dict[str, Node]:
    indexed: dict[str, Node] = {}
    for node in flow.get("nodes") or []:
        if isinstance(node, dict) and isinstance(node.get("id"), str):
            indexed[node["id"]] = node
    return indexed


def _is_success(node: Node) -> bool:
    return node.get("kind") in SUCCESS_KINDS


def always_edges(flow: Flow, node_id: str) -> list[Edge]:
    found: list[Edge] = []
    for edge in flow.get("edges") or []:
        if not isinstance(edge, dict) or edge.get("from") != node_id:
            continue
        if _when(edge) != "always":
            continue
        found.append(edge)
    return found


def semantic_errors(flow: Flow) -> list[str]:
    errors: list[str] = []
    nodes = flow.get("nodes")
    edges = flow.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return ["nodes and edges must be lists"]
    by_id: dict[str, Node] = {}
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str):
            errors.append("node is missing an id")
            continue
        node_id = node["id"]
        if node_id in by_id:
            errors.append(f"duplicate node id: {node_id}")
        by_id[node_id] = node
        if isinstance(node_id, str) and _looks_like_phone(node_id):
            errors.append(f"{node_id}: node id must be a lab name, not a phone number")
    entry = flow.get("entryId")
    if isinstance(entry, str) and entry not in by_id:
        errors.append(f"entryId does not name a node: {entry}")
    seen_edges: set[str] = set()
    seen_routes: set[tuple[str, str, str, str]] = set()
    for edge in edges:
        if not isinstance(edge, dict):
            errors.append("edge is not an object")
            continue
        edge_id = edge.get("id")
        if isinstance(edge_id, str):
            if edge_id in seen_edges:
                errors.append(f"duplicate edge id: {edge_id}")
            seen_edges.add(edge_id)
        source = edge.get("from")
        target = edge.get("to")
        if isinstance(source, str) and source not in by_id:
            errors.append(f"{edge_id}: edge leaves unknown node {source}")
        if isinstance(target, str) and target not in by_id:
            errors.append(f"{edge_id}: edge enters unknown node {target}")
        trigger = edge.get("trigger")
        if not isinstance(trigger, dict):
            continue
        try:
            kind, detail = _trigger_parts(trigger)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        route_key = (str(source), _when(edge), kind, detail)
        if route_key in seen_routes:
            errors.append(f"{source}: duplicate {kind} route {detail or _when(edge)}")
        seen_routes.add(route_key)
    for goal in flow.get("goals") or []:
        if isinstance(goal, dict) and isinstance(goal.get("nodeId"), str) and goal["nodeId"] not in by_id:
            errors.append(f"goal {goal.get('id')} points at unknown node {goal['nodeId']}")
    return errors


def read_json(path: str | Path) -> tuple[Any, list[str]]:
    file_path = Path(path)
    if not file_path.is_file():
        return None, [f"not a file: {file_path}"]
    size = file_path.stat().st_size
    if size > MAX_BYTES:
        return None, [f"file is larger than {MAX_BYTES} bytes"]
    try:
        text = file_path.read_text(encoding="utf-8")
    except UnicodeError:
        return None, ["file is not UTF-8 text"]
    try:
        return json.loads(text), []
    except json.JSONDecodeError as exc:
        return None, [f"invalid JSON: {exc.msg}"]


def validate_document(flow: Any) -> dict[str, Any]:
    if not isinstance(flow, dict):
        return {
            "ok": False,
            "flowId": None,
            "schemaErrors": ["(root): flow must be a JSON object"],
            "semanticErrors": [],
        }
    found = schema_errors(flow)
    semantic = [] if found else semantic_errors(flow)
    flow_id = flow.get("id") if isinstance(flow.get("id"), str) else None
    return {
        "ok": not found and not semantic,
        "flowId": flow_id,
        "schemaErrors": found,
        "semanticErrors": semantic,
    }


def validate_report(flow_path: str) -> dict[str, Any]:
    payload, problems = read_json(flow_path)
    if problems:
        return {
            "ok": False,
            "flowId": None,
            "path": flow_path,
            "schemaErrors": problems,
            "semanticErrors": [],
        }
    report = validate_document(payload)
    report["path"] = flow_path
    return report


def _queue_of(steps: list[dict[str, str]], by_id: dict[str, Node]) -> str | None:
    found: str | None = None
    for step in steps:
        node = by_id.get(step["node"])
        if node and node.get("kind") == "agent":
            found = step["node"]
    return found


def _max_steps(flow: Flow) -> int:
    raw = flow.get("maxSteps", 6)
    if isinstance(raw, int) and raw > 0:
        return min(raw, MAX_STEPS_HARD)
    return 6


def enumerate_paths(flow: Flow) -> dict[str, Any]:
    by_id = _index(flow)
    max_steps = _max_steps(flow)
    entry = str(flow["entryId"])
    paths: list[dict[str, Any]] = []
    truncated = False
    route_keys = {
        (str(edge.get("from")), _when(edge), *_trigger_parts(edge["trigger"]))
        for edge in flow.get("edges") or []
        if isinstance(edge, dict) and isinstance(edge.get("trigger"), dict) and _when(edge) == "always"
    }

    def finish(
        steps: list[dict[str, str]],
        edges: list[Edge],
        end_state: str,
        reached: str,
    ) -> None:
        paths.append(
            {
                "steps": steps,
                "edges": [
                    {
                        "from": edge["from"],
                        "kind": _trigger_parts(edge["trigger"])[0],
                        "dtmf": _trigger_parts(edge["trigger"])[1]
                        if _trigger_parts(edge["trigger"])[0] == "dtmf"
                        else "",
                        "detail": _trigger_parts(edge["trigger"])[1],
                        "to": edge["to"],
                        "id": edge.get("id", ""),
                    }
                    for edge in edges
                ],
                "reachedNode": reached,
                "queue": _queue_of(steps, by_id),
                "endState": end_state,
            }
        )

    def walk(node_id: str, steps: list[dict[str, str]], edges_taken: list[Edge], via: str) -> None:
        nonlocal truncated
        if len(paths) >= MAX_PATHS:
            truncated = True
            return
        if len(edges_taken) > max_steps:
            finish(steps, edges_taken, "loop_cap", node_id)
            return
        node = by_id[node_id]
        new_steps = steps + [{"node": node_id, "type": str(node.get("kind")), "via": via}]
        if _is_success(node):
            finish(new_steps, edges_taken, "success", node_id)
            return
        outs = always_edges(flow, node_id)
        if not outs or len(edges_taken) >= max_steps:
            finish(new_steps, edges_taken, "dead_end" if not outs else "loop_cap", node_id)
            return
        for edge in outs:
            if len(paths) >= MAX_PATHS:
                truncated = True
                return
            walk(str(edge["to"]), new_steps, edges_taken + [edge], _via_label(edge))

    walk(entry, [], [], "entry")
    covered: set[tuple[str, str, str, str]] = set()
    for path in paths:
        for edge in path["edges"]:
            covered.add((edge["from"], "always", edge["kind"], edge["detail"]))
    for index, path in enumerate(paths, start=1):
        path["id"] = f"p{index}"
    edge_percent = 100 if not route_keys else int(round(100 * len(covered & route_keys) / len(route_keys)))
    path_percent = 100 if not truncated and edge_percent == 100 else edge_percent
    loop_hits = sum(1 for path in paths if path["endState"] == "loop_cap")
    return {
        "ok": True,
        "flowId": flow.get("id"),
        "loopCap": max_steps,
        "maxSteps": max_steps,
        "pathCount": len(paths),
        "pathCoveragePercent": path_percent,
        "edgeCoveragePercent": edge_percent,
        "truncated": truncated,
        "terminatedByLoopCap": loop_hits > 0,
        "loopCapPathCount": loop_hits,
        "paths": paths,
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Coverage · {report['flowId']}",
        "",
        f"Path coverage: {report['pathCoveragePercent']}%",
        f"Edge coverage: {report['edgeCoveragePercent']}%",
        f"Paths: {report['pathCount']}",
        f"Loop cap (max steps): {report['loopCap']}",
        "",
        "| Path | Route | Reached | Queue | End state |",
        "| --- | --- | --- | --- | --- |",
    ]
    for path in report["paths"]:
        route = " → ".join(
            step["node"] if step["via"] == "entry" else f"{step['node']} ({step['via']})"
            for step in path["steps"]
        )
        if path["endState"] == "loop_cap":
            route = f"{route} (loop cap)"
        queue = path["queue"] or "—"
        lines.append(
            f"| {path['id']} | {route} | {path['reachedNode']} | {queue} | {path['endState']} |"
        )
    lines.append("")
    return "\n".join(lines)


def coverage_report(flow_path: str) -> dict[str, Any]:
    checked = validate_report(flow_path)
    if not checked["ok"]:
        checked["markdown"] = ""
        checked["pathCount"] = 0
        checked["pathCoveragePercent"] = 0
        return checked
    payload, _problems = read_json(flow_path)
    report = enumerate_paths(payload)
    report["path"] = flow_path
    report["markdown"] = _markdown(report)
    return report


def replay_edges(flow: Flow, edges: list[dict[str, str]]) -> dict[str, Any]:
    by_id = _index(flow)
    max_steps = _max_steps(flow)
    node_id = str(flow["entryId"])
    queue: str | None = None
    taken = 0

    def arrive(current: str) -> str | None:
        nonlocal queue
        node = by_id[current]
        if node.get("kind") == "agent":
            queue = current
        if _is_success(node):
            return "success"
        return None

    done = arrive(node_id)
    if done:
        return {"reachedNode": node_id, "queue": queue, "endState": done}
    for edge in edges:
        if taken >= max_steps:
            return {"reachedNode": node_id, "queue": queue, "endState": "loop_cap"}
        offered = always_edges(flow, node_id)
        match = next(
            (
                item
                for item in offered
                if item.get("id") == edge.get("id") or (
                    item.get("to") == edge.get("to")
                    and _trigger_parts(item["trigger"])[0] == edge.get("kind")
                )
            ),
            None,
        )
        if match is None:
            return {"reachedNode": node_id, "queue": queue, "endState": "mismatch"}
        taken += 1
        node_id = str(match["to"])
        done = arrive(node_id)
        if done:
            return {"reachedNode": node_id, "queue": queue, "endState": done}
    if taken >= max_steps and not _is_success(by_id[node_id]):
        return {"reachedNode": node_id, "queue": queue, "endState": "loop_cap"}
    if not always_edges(flow, node_id) and not _is_success(by_id[node_id]):
        return {"reachedNode": node_id, "queue": queue, "endState": "dead_end"}
    return {"reachedNode": node_id, "queue": queue, "endState": "open"}


def replay_report(flow_path: str) -> dict[str, Any]:
    checked = validate_report(flow_path)
    if not checked["ok"]:
        return checked
    payload, _problems = read_json(flow_path)
    covered = enumerate_paths(payload)
    rows: list[dict[str, Any]] = []
    for path in covered["paths"]:
        played = replay_edges(payload, path["edges"])
        agrees = (
            played["reachedNode"] == path["reachedNode"]
            and played["endState"] == path["endState"]
            and played["queue"] == path["queue"]
        )
        rows.append(
            {
                "id": path["id"],
                "reachedNode": played["reachedNode"],
                "queue": played["queue"],
                "endState": played["endState"],
                "agreesWithCoverage": agrees,
            }
        )
    return {
        "ok": all(row["agreesWithCoverage"] for row in rows) if rows else False,
        "flowId": payload.get("id"),
        "path": flow_path,
        "pathCount": len(rows),
        "paths": rows,
    }


def _route_map(flow: Flow) -> dict[tuple[str, str, str, str], str]:
    mapped: dict[tuple[str, str, str, str], str] = {}
    for edge in flow.get("edges") or []:
        if not isinstance(edge, dict) or not isinstance(edge.get("trigger"), dict):
            continue
        kind, detail = _trigger_parts(edge["trigger"])
        mapped[(str(edge.get("from")), _when(edge), kind, detail)] = str(edge.get("to"))
    return mapped


def _route_row(key: tuple[str, str, str, str], target: str) -> dict[str, str]:
    node, when, kind, detail = key
    return {"node": node, "when": when, "kind": kind, "dtmf": detail if kind == "dtmf" else "", "target": target}


def diff_documents(left: Flow, right: Flow) -> dict[str, Any]:
    left_routes = _route_map(left)
    right_routes = _route_map(right)
    added = [
        _route_row(key, right_routes[key])
        for key in sorted(right_routes)
        if key not in left_routes
    ]
    removed = [
        _route_row(key, left_routes[key])
        for key in sorted(left_routes)
        if key not in right_routes
    ]
    changed = []
    for key in sorted(left_routes):
        if key in right_routes and left_routes[key] != right_routes[key]:
            node, when, kind, detail = key
            changed.append(
                {
                    "node": node,
                    "when": when,
                    "kind": kind,
                    "dtmf": detail if kind == "dtmf" else "",
                    "from": left_routes[key],
                    "to": right_routes[key],
                }
            )
    differences = len(added) + len(removed) + len(changed)
    return {
        "ok": True,
        "leftId": left.get("id"),
        "rightId": right.get("id"),
        "added": added,
        "removed": removed,
        "changed": changed,
        "changedDtmfCount": sum(1 for row in changed if row["kind"] == "dtmf"),
        "exitCode": 0 if differences == 0 else 1,
    }


def diff_report(left_path: str, right_path: str) -> dict[str, Any]:
    left_check = validate_report(left_path)
    right_check = validate_report(right_path)
    if not left_check["ok"] or not right_check["ok"]:
        return {
            "ok": False,
            "left": left_check,
            "right": right_check,
            "added": [],
            "removed": [],
            "changed": [],
            "changedDtmfCount": 0,
            "exitCode": 2,
        }
    left_payload, _left_problems = read_json(left_path)
    right_payload, _right_problems = read_json(right_path)
    report = diff_documents(left_payload, right_payload)
    report["leftPath"] = left_path
    report["rightPath"] = right_path
    return report


FAILURE_TRIGGERS = ("timeout", "invalid", "no-match")


def _reachable(flow: Flow) -> set[str]:
    entry = str(flow["entryId"])
    seen = {entry}
    queue = [entry]
    while queue:
        current = queue.pop(0)
        for edge in always_edges(flow, current):
            target = str(edge["to"])
            if target in seen:
                continue
            seen.add(target)
            queue.append(target)
    return seen


def _trigger_kind(edge: Edge) -> str:
    trigger = edge.get("trigger")
    if not isinstance(trigger, dict):
        return ""
    kind, _detail = _trigger_parts(trigger)
    return kind


def _has_always(flow: Flow, node_id: str, kinds: tuple[str, ...]) -> bool:
    return any(_trigger_kind(edge) in kinds for edge in always_edges(flow, node_id))


def _has_retry_cap(flow: Flow, node_id: str, kind: str) -> bool:
    for edge in flow.get("edges") or []:
        if not isinstance(edge, dict) or edge.get("from") != node_id:
            continue
        if _when(edge) != "retries-exceeded":
            continue
        if _trigger_kind(edge) == kind:
            return True
    return False


def _agent_within(flow: Flow, max_depth: int) -> bool:
    by_id = _index(flow)
    entry = str(flow["entryId"])
    if by_id[entry].get("kind") == "agent":
        return True
    seen = {entry}
    queue: list[tuple[str, int]] = [(entry, 0)]
    while queue:
        current, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        for edge in always_edges(flow, current):
            target = str(edge["to"])
            if target in seen:
                continue
            seen.add(target)
            if by_id[target].get("kind") == "agent":
                return True
            queue.append((target, depth + 1))
    return False


def _press_zero_within(flow: Flow, max_depth: int) -> bool:
    by_id = _index(flow)
    entry = str(flow["entryId"])
    if by_id[entry].get("kind") == "agent":
        return True
    seen = {(entry, False)}
    queue: list[tuple[str, int, bool]] = [(entry, 0, False)]
    while queue:
        current, depth, used_zero = queue.pop(0)
        if depth >= max_depth:
            continue
        for edge in always_edges(flow, current):
            kind, detail = _trigger_parts(edge["trigger"])
            next_used = used_zero or (kind == "dtmf" and detail == "0")
            target = str(edge["to"])
            mark = (target, next_used)
            if mark in seen:
                continue
            seen.add(mark)
            steps = depth + 1
            if by_id[target].get("kind") == "agent" and next_used and steps <= max_depth:
                return True
            queue.append((target, steps, next_used))
    return False


def lint_document(flow: Flow, max_depth: int | None = None) -> dict[str, Any]:
    by_id = _index(flow)
    depth = max_depth if isinstance(max_depth, int) and max_depth > 0 else _max_steps(flow)
    depth = min(depth, MAX_STEPS_HARD)
    findings: list[dict[str, str]] = []
    reached = _reachable(flow)
    for node_id, node in by_id.items():
        if node_id not in reached:
            findings.append(
                {
                    "rule": "unreachable",
                    "node": node_id,
                    "message": f"{node_id} cannot be reached from {flow.get('entryId')}.",
                }
            )
        if not _is_success(node) and not always_edges(flow, node_id):
            findings.append(
                {
                    "rule": "dead_end",
                    "node": node_id,
                    "message": f"{node_id} is not a terminal node and has no way out.",
                }
            )
        if node.get("kind") == "collect" and not _has_always(flow, node_id, ("timeout",)):
            findings.append(
                {
                    "rule": "missing_timeout",
                    "node": node_id,
                    "message": f"Collect node {node_id} has no timeout route.",
                }
            )
        if node.get("kind") == "collect" and not _has_always(flow, node_id, ("invalid", "no-match")):
            findings.append(
                {
                    "rule": "missing_no_input",
                    "node": node_id,
                    "message": f"Collect node {node_id} has no route for an unknown key or a missed phrase.",
                }
            )
        for edge in always_edges(flow, node_id):
            kind = _trigger_kind(edge)
            if kind not in FAILURE_TRIGGERS or str(edge.get("to")) != node_id:
                continue
            if _has_retry_cap(flow, node_id, kind):
                continue
            findings.append(
                {
                    "rule": "retry_loop",
                    "node": node_id,
                    "message": f"{node_id} repeats on {kind} and has no retries-exceeded exit.",
                }
            )
    if not _agent_within(flow, depth):
        findings.append(
            {
                "rule": "no_agent_within",
                "node": str(flow.get("entryId")),
                "message": f"No path reaches a live agent within {depth} steps.",
            }
        )
    if not _press_zero_within(flow, depth):
        findings.append(
            {
                "rule": "press_zero",
                "node": str(flow.get("entryId")),
                "message": f"Pressing 0 does not reach a live agent within {depth} steps.",
            }
        )
    findings.sort(key=lambda item: (item["rule"], item["node"], item["message"]))
    return {
        "ok": not findings,
        "flowId": flow.get("id"),
        "maxDepth": depth,
        "findingCount": len(findings),
        "findings": findings,
        "exitCode": 0 if not findings else 1,
    }


def lint_report(flow_path: str, max_depth: int | None = None) -> dict[str, Any]:
    checked = validate_report(flow_path)
    if not checked["ok"]:
        return {
            "ok": False,
            "flowId": checked.get("flowId"),
            "path": flow_path,
            "maxDepth": max_depth,
            "findingCount": 0,
            "findings": [],
            "schemaErrors": checked.get("schemaErrors", []),
            "semanticErrors": checked.get("semanticErrors", []),
            "exitCode": 2,
        }
    payload, _problems = read_json(flow_path)
    report = lint_document(payload, max_depth)
    report["path"] = flow_path
    return report
