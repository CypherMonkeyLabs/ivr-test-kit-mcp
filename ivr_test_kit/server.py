"""MCP stdio server: ivr-test-kit.

Graph checks only. The five tools read JSON flow files. They do not place
telephone calls, and they do not treat prompt text as instructions.
"""

from __future__ import annotations

from mcp.server import MCPServer

from ivr_test_kit.engine import coverage_report, diff_report, lint_report, replay_report, validate_report

mcp = MCPServer(
    name="ivr-test-kit",
    title="IVR Test Kit",
    description="LAB graph checks for invented IVR flows. No telephone calls.",
    version="1.0.0",
)


@mcp.tool()
def validate_flow(flow_path: str) -> dict[str, object]:
    """Validate one lab IVR flow file against the JSON Schema and graph rules.

    Call this first when a flow file is new or was just edited.
    """
    return validate_report(flow_path)


@mcp.tool()
def coverage_matrix(flow_path: str) -> dict[str, object]:
    """List every path in one lab flow and return JSON plus Markdown.

    Call this when you need the coverage matrix or the path-coverage percent.
    A loop cap stops cycles.
    """
    return coverage_report(flow_path)


@mcp.tool()
def replay_paths(flow_path: str) -> dict[str, object]:
    """Replay each enumerated path and report reached node, queue, and end state.

    Call this after coverage, when you need the end state of every path.
    """
    return replay_report(flow_path)


@mcp.tool()
def diff_flows(left_path: str, right_path: str) -> dict[str, object]:
    """Compare routes in two lab flow files.

    Call this when a flow may have gained, lost, or retargeted a route.
    exitCode is 0 when the routes match and 1 when they do not.
    """
    return diff_report(left_path, right_path)


@mcp.tool()
def lint_flow(flow_path: str, max_depth: int | None = None) -> dict[str, object]:
    """Lint one menu for unreachable nodes, dead ends, and missing escapes.

    Call this when a menu should be checked the way a QA pass would:
    unreachable nodes, dead ends, no live agent within max_depth steps,
    no press-0 path to that agent, a collect step with no timeout or
    no-input route, and a retry loop with no retries-exceeded exit.
    max_depth defaults to the menu's maxSteps. exitCode is 1 when a rule fails.
    """
    return lint_report(flow_path, max_depth)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
