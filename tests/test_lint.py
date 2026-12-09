"""QA lint rules for a lab IVR menu."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ivr_test_kit.engine import lint_report, validate_report

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CLEAN = FIXTURES / "lint-clean.json"
HARBOR = FIXTURES / "harbor-benefits.json"
ROOT = FIXTURES.parents[1]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _lint(menu: dict, max_depth: int | None = None) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
        json.dump(menu, handle)
        name = handle.name
    try:
        return lint_report(name, max_depth)
    finally:
        Path(name).unlink(missing_ok=True)


def _rules(report: dict) -> list[str]:
    return [item["rule"] for item in report["findings"]]


class LintRuleTests(unittest.TestCase):
    def test_lint_clean_menu_has_no_findings(self) -> None:
        report = lint_report(str(CLEAN))
        print("LINT clean", json.dumps({"exitCode": report["exitCode"], "findingCount": report["findingCount"]}))
        self.assertEqual(report["exitCode"], 0)
        self.assertEqual(report["findings"], [])

    def test_lint_unreachable_node(self) -> None:
        menu = _load(CLEAN)
        menu["nodes"].append(
            {"id": "attic", "title": "Attic", "kind": "agent", "x": 0, "y": 0, "prompt": "Nobody can reach this desk."}
        )
        report = _lint(menu)
        print("LINT unreachable", json.dumps(report["findings"]))
        self.assertIn("unreachable", _rules(report))
        self.assertTrue(any(item["node"] == "attic" for item in report["findings"]))
        self.assertNotIn("dead_end", _rules(report))

    def test_lint_dead_end(self) -> None:
        menu = _load(CLEAN)
        menu["nodes"].append(
            {"id": "stuck", "title": "Stuck", "kind": "prompt", "x": 0, "y": 0, "prompt": "This prompt has no way out."}
        )
        menu["edges"].append(
            {
                "id": "e-stuck",
                "from": "welcome",
                "to": "stuck",
                "trigger": {"type": "dtmf", "key": "2"},
                "label": "2 Stuck",
            }
        )
        report = _lint(menu)
        print("LINT dead_end", json.dumps(report["findings"]))
        self.assertIn("dead_end", _rules(report))
        self.assertTrue(any(item["rule"] == "dead_end" and item["node"] == "stuck" for item in report["findings"]))

    def test_lint_no_agent_within_depth(self) -> None:
        menu = _load(CLEAN)
        menu["nodes"] = [node for node in menu["nodes"] if node["id"] != "agent"]
        menu["goals"][0]["nodeId"] = "sorry"
        for edge in menu["edges"]:
            if edge["to"] == "agent":
                edge["to"] = "sorry"
        report = _lint(menu, max_depth=2)
        print("LINT no_agent", json.dumps({"maxDepth": report["maxDepth"], "rules": _rules(report)}))
        self.assertEqual(report["maxDepth"], 2)
        self.assertIn("no_agent_within", _rules(report))

    def test_lint_press_zero_escape(self) -> None:
        menu = _load(CLEAN)
        menu["edges"] = [edge for edge in menu["edges"] if edge["id"] != "e-zero"]
        report = _lint(menu, max_depth=4)
        print("LINT press_zero", json.dumps(_rules(report)))
        self.assertIn("press_zero", _rules(report))
        self.assertNotIn("no_agent_within", _rules(report))

    def test_lint_max_depth_is_configurable(self) -> None:
        menu = _load(CLEAN)
        menu["nodes"].extend(
            [
                {"id": "mid1", "title": "Mid one", "kind": "prompt", "x": 1, "y": 1, "prompt": "Keep going."},
                {"id": "mid2", "title": "Mid two", "kind": "prompt", "x": 2, "y": 2, "prompt": "Keep going."},
            ]
        )
        for edge in menu["edges"]:
            if edge["id"] == "e-zero":
                edge["to"] = "mid1"
        menu["edges"].extend(
            [
                {
                    "id": "e-mid",
                    "from": "mid1",
                    "to": "mid2",
                    "trigger": {"type": "dtmf", "key": "0"},
                    "label": "0 Continue",
                },
                {
                    "id": "e-mid-agent",
                    "from": "mid2",
                    "to": "agent",
                    "trigger": {"type": "dtmf", "key": "0"},
                    "label": "0 Person",
                },
            ]
        )
        near = _lint(menu, max_depth=1)
        far = _lint(menu, max_depth=3)
        print(
            "LINT depth",
            json.dumps({"at1": _rules(near), "at3": _rules(far), "depth1": near["maxDepth"], "depth3": far["maxDepth"]}),
        )
        self.assertIn("no_agent_within", _rules(near))
        self.assertNotIn("no_agent_within", _rules(far))
        self.assertNotIn("press_zero", _rules(far))

    def test_lint_missing_timeout_on_collect(self) -> None:
        menu = _load(CLEAN)
        menu["edges"] = [edge for edge in menu["edges"] if edge["id"] != "e-timeout"]
        report = _lint(menu)
        print("LINT missing_timeout", json.dumps(report["findings"]))
        self.assertIn("missing_timeout", _rules(report))
        self.assertTrue(any(item["node"] == "member" for item in report["findings"] if item["rule"] == "missing_timeout"))

    def test_lint_missing_no_input_on_collect(self) -> None:
        menu = _load(CLEAN)
        menu["edges"] = [
            edge for edge in menu["edges"] if edge["id"] not in {"e-invalid", "e-invalid-cap", "e-miss"}
        ]
        report = _lint(menu)
        print("LINT missing_no_input", json.dumps(report["findings"]))
        self.assertIn("missing_no_input", _rules(report))
        self.assertNotIn("retry_loop", _rules(report))

    def test_lint_retry_loop_without_cap(self) -> None:
        menu = _load(CLEAN)
        menu["edges"] = [edge for edge in menu["edges"] if edge["id"] != "e-invalid-cap"]
        report = _lint(menu)
        print("LINT retry_loop", json.dumps(report["findings"]))
        self.assertIn("retry_loop", _rules(report))
        self.assertTrue(any(item["node"] == "member" for item in report["findings"] if item["rule"] == "retry_loop"))

    def test_harbor_fixture_validates_and_lints(self) -> None:
        checked = validate_report(str(HARBOR))
        report = lint_report(str(HARBOR))
        summary = [
            {"rule": item["rule"], "node": item["node"]}
            for item in report["findings"]
        ]
        print("LINT harbor validate", json.dumps({"ok": checked["ok"], "schemaErrors": checked["schemaErrors"]}))
        print("LINT harbor", json.dumps(summary))
        self.assertTrue(checked["ok"])
        self.assertEqual(checked["schemaErrors"], [])
        self.assertEqual(checked["semanticErrors"], [])
        self.assertEqual(report["exitCode"], 1)
        self.assertIn("missing_timeout", _rules(report))
        self.assertIn("retry_loop", _rules(report))
        self.assertNotIn("unreachable", _rules(report))
        self.assertNotIn("dead_end", _rules(report))
        self.assertNotIn("press_zero", _rules(report))
        self.assertNotIn("no_agent_within", _rules(report))

    def test_lint_cli_exit_codes(self) -> None:
        clean = subprocess.run(
            [sys.executable, "-m", "ivr_test_kit", "lint", str(CLEAN)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        harbor = subprocess.run(
            [sys.executable, "-m", "ivr_test_kit", "lint", str(HARBOR), "--max-depth", "6"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        print("LINT cli clean", clean.returncode)
        print("LINT cli harbor", harbor.returncode)
        print(harbor.stdout)
        self.assertEqual(clean.returncode, 0)
        self.assertEqual(harbor.returncode, 1)
        payload = json.loads(harbor.stdout)
        self.assertGreaterEqual(payload["findingCount"], 1)


if __name__ == "__main__":
    unittest.main()
