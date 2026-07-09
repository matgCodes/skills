#!/usr/bin/env python3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_cleanup_plan_readiness.py"

SECTIONS = [
    "Coverage",
    "Workspace Thesis",
    "Competing Interpretations",
    "Source-of-Truth Map",
    "Relationship Graph Model",
    "Relationship Inventory",
    "Overlap Classification",
    "Stale or Conflicting Material",
    "Structural Opportunities",
    "Action Candidates",
    "Evidence Checked",
    "Notes for Downstream Skills",
]


def ready_synthesis(cleanup_plan_ready: str = "true") -> str:
    synthesis_state = "complete" if cleanup_plan_ready == "true" else "incomplete"
    frontmatter = f"""---
artifact_type: workspace_synthesis
schema_version: "1.0"
generated_support: true
canonical: false
workspace_root: "/tmp/workspace"
discovery_mode: bounded_recursive
synthesis_state: {synthesis_state}
cleanup_plan_ready: {cleanup_plan_ready}
---"""
    blocks = {
        "Coverage": """```yaml
scanned:
  - path: "."
    read_depth: filename_only
deep_read:
  - path: "README.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations: []
```""",
        "Source-of-Truth Map": """```yaml
candidates:
  - claim: "Workspace purpose"
    scope: "workspace"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README declares the purpose."
```""",
        "Relationship Graph Model": """```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Root workspace"
    path: "."
  - id: "file:README.md"
    type: file
    label: "README.md"
    path: "README.md"
edges:
  - from: "workspace:root"
    to: "file:README.md"
    label: contains
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```""",
        "Relationship Inventory": """```yaml
relationships:
  - subject: "."
    relation: contains
    object: "README.md"
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```""",
        "Overlap Classification": """```yaml
findings: []
```""",
        "Action Candidates": """```yaml
candidates: []
```""",
        "Evidence Checked": """```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "line 1"
```""",
    }

    body = [frontmatter]
    for section in SECTIONS:
        body.append(f"\n## {section}\n")
        body.append(blocks.get(section, "None found."))
    return "\n".join(body) + "\n"


class CleanupPlanReadinessGateTest(unittest.TestCase):
    def run_gate(self, workspace: Path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(workspace)],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_missing_synthesis_stops_without_creating_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            result = self.run_gate(workspace)

            self.assertEqual(result.returncode, 1)
            self.assertIn("STOP", result.stdout)
            self.assertIn("missing required root-level WORKSPACE_SYNTHESIS.md", result.stdout)
            self.assertIn("run or rerun workspace-synthesis", result.stdout)
            self.assertIn("No cleanup tickets", result.stdout)
            self.assertEqual(list(workspace.iterdir()), [])

    def test_malformed_synthesis_stops_without_creating_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(ready_synthesis().replace("## Action Candidates\n", ""), encoding="utf-8")

            result = self.run_gate(workspace)

            self.assertEqual(result.returncode, 1)
            self.assertIn("STOP", result.stdout)
            self.assertIn("malformed or not contract-valid", result.stdout)
            self.assertIn("section order", result.stdout)
            self.assertIn("run or rerun workspace-synthesis", result.stdout)
            self.assertEqual(sorted(path.name for path in workspace.iterdir()), ["WORKSPACE_SYNTHESIS.md"])

    def test_cleanup_plan_ready_false_stops_without_creating_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(ready_synthesis(cleanup_plan_ready="false"), encoding="utf-8")

            result = self.run_gate(workspace)

            self.assertEqual(result.returncode, 1)
            self.assertIn("STOP", result.stdout)
            self.assertIn("cleanup_plan_ready must be true; found false", result.stdout)
            self.assertIn("run or rerun workspace-synthesis", result.stdout)
            self.assertEqual(sorted(path.name for path in workspace.iterdir()), ["WORKSPACE_SYNTHESIS.md"])

    def test_ready_synthesis_allows_planning_to_start(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(ready_synthesis(), encoding="utf-8")

            result = self.run_gate(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("READY", result.stdout)
            self.assertEqual(sorted(path.name for path in workspace.iterdir()), ["WORKSPACE_SYNTHESIS.md"])


if __name__ == "__main__":
    unittest.main()
