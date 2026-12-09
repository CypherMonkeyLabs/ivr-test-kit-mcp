"""Acceptance tests T1–T5 for the lab IVR Test Kit."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from ivr_test_kit.engine import coverage_report, diff_report, replay_report, validate_report

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
CLEAN = FIXTURES / "clean.json"
REGRESSION = FIXTURES / "regression.json"
LOOP = FIXTURES / "loop.json"
BAD_TYPE = FIXTURES / "malformed-bad-type.json"
MISSING_ENTRY = FIXTURES / "malformed-missing-entry.json"

CLEAN_PATHS = {
    ("welcome", "hours"),
    ("welcome", "lab-front-desk"),
    ("welcome", "goodbye"),
    ("welcome", "timeout_end"),
    ("welcome", "invalid_notice"),
}


class AcceptanceTests(unittest.TestCase):
    def test_t1_schema_accepts_fixtures_and_rejects_malformed(self) -> None:
        accepted = []
        for path in (CLEAN, REGRESSION, LOOP):
            report = validate_report(str(path))
            accepted.append({"file": path.name, "ok": report["ok"], "schemaErrors": report["schemaErrors"]})
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["schemaErrors"], [])
            self.assertEqual(report["semanticErrors"], [])
        rejected = []
        for path in (BAD_TYPE, MISSING_ENTRY):
            report = validate_report(str(path))
            rejected.append({"file": path.name, "ok": report["ok"], "schemaErrors": report["schemaErrors"]})
            self.assertFalse(report["ok"], report)
            self.assertGreaterEqual(len(report["schemaErrors"]), 1)
        print("T1 accepted", json.dumps(accepted))
        print("T1 rejected", json.dumps(rejected))

    def test_t2_clean_coverage_is_complete(self) -> None:
        report = coverage_report(str(CLEAN))
        listed = {tuple(step["node"] for step in path["steps"]) for path in report["paths"]}
        print(
            "T2",
            json.dumps(
                {
                    "pathCount": report["pathCount"],
                    "pathCoveragePercent": report["pathCoveragePercent"],
                    "edgeCoveragePercent": report["edgeCoveragePercent"],
                    "paths": sorted(" → ".join(nodes) for nodes in listed),
                }
            ),
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["pathCoveragePercent"], 100)
        self.assertEqual(report["edgeCoveragePercent"], 100)
        self.assertFalse(report["truncated"])
        self.assertEqual(report["pathCount"], 5)
        self.assertEqual(listed, CLEAN_PATHS)
        self.assertIn("Path coverage: 100%", report["markdown"])
        self.assertEqual(report["markdown"].count("\n| p"), 5)

    def test_t3_diff_reports_one_dtmf_change_and_exits_nonzero(self) -> None:
        report = diff_report(str(CLEAN), str(REGRESSION))
        proc = subprocess.run(
            [sys.executable, "-m", "ivr_test_kit", "diff", str(CLEAN), str(REGRESSION)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        same = subprocess.run(
            [sys.executable, "-m", "ivr_test_kit", "diff", str(CLEAN), str(CLEAN)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        print("T3 exit", proc.returncode)
        print(proc.stdout)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(same.returncode, 0)
        self.assertEqual(report["added"], [])
        self.assertEqual(report["removed"], [])
        self.assertEqual(len(report["changed"]), 1)
        self.assertEqual(report["changedDtmfCount"], 1)
        change = report["changed"][0]
        self.assertEqual(change["node"], "welcome")
        self.assertEqual(change["kind"], "dtmf")
        self.assertEqual(change["dtmf"], "1")
        self.assertEqual(change["from"], "hours")
        self.assertEqual(change["to"], "lab-front-desk")
        self.assertEqual(report["exitCode"], 1)
        cli_payload = json.loads(proc.stdout)
        self.assertEqual(cli_payload["changed"], report["changed"])

    def test_t4_loop_fixture_stops_at_loop_cap(self) -> None:
        report = coverage_report(str(LOOP))
        replay = replay_report(str(LOOP))
        print(
            "T4",
            json.dumps(
                {
                    "pathCount": report["pathCount"],
                    "loopCap": report["loopCap"],
                    "terminatedByLoopCap": report["terminatedByLoopCap"],
                    "loopCapPathCount": report["loopCapPathCount"],
                    "truncated": report["truncated"],
                    "replayOk": replay["ok"],
                }
            ),
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["loopCap"], 2)
        self.assertTrue(report["terminatedByLoopCap"])
        self.assertEqual(report["loopCapPathCount"], 4)
        self.assertEqual(report["pathCount"], 10)
        self.assertFalse(report["truncated"])
        self.assertLess(report["pathCount"], 256)
        for path in report["paths"]:
            self.assertLessEqual(len(path["edges"]), report["maxSteps"])
        self.assertTrue(replay["ok"])
        self.assertTrue(any(row["endState"] == "loop_cap" for row in replay["paths"]))

    def test_t5_stdio_lists_four_tools_and_calls_each(self) -> None:
        asyncio.run(self._stdio_smoke())

    async def _stdio_smoke(self) -> None:
        python_path = os.environ.get("PYTHONPATH")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "ivr_test_kit.server"],
            cwd=str(ROOT),
            env={"PYTHONPATH": python_path} if python_path else None,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=15) as session:
                await session.initialize()
                listed = await session.list_tools()
                names = sorted(tool.name for tool in listed.tools)
                print("T5 tools", names)
                self.assertEqual(
                    names,
                    ["coverage_matrix", "diff_flows", "lint_flow", "replay_paths", "validate_flow"],
                )
                lint_clean = ROOT / "tests" / "fixtures" / "lint-clean.json"
                calls = [
                    ("validate_flow", {"flow_path": str(CLEAN)}),
                    ("coverage_matrix", {"flow_path": str(CLEAN)}),
                    ("replay_paths", {"flow_path": str(CLEAN)}),
                    ("diff_flows", {"left_path": str(CLEAN), "right_path": str(REGRESSION)}),
                    ("lint_flow", {"flow_path": str(lint_clean), "max_depth": 4}),
                ]
                for name, arguments in calls:
                    result = await session.call_tool(name, arguments=arguments)
                    self.assertFalse(getattr(result, "isError", False), result)
                    payload = result.structured_content
                    if not isinstance(payload, dict):
                        text = result.content[0].text
                        payload = json.loads(text)
                    print(
                        "T5 call",
                        name,
                        json.dumps(
                            {
                                "ok": payload.get("ok"),
                                "exitCode": payload.get("exitCode"),
                                "pathCoveragePercent": payload.get("pathCoveragePercent"),
                                "pathCount": payload.get("pathCount"),
                            }
                        ),
                    )
                    self.assertTrue(payload.get("ok"))


if __name__ == "__main__":
    unittest.main()
