#!/usr/bin/env python3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("validate_workspace_synthesis.py")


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


def valid_artifact(cleanup_plan_ready="true", action="keep"):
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
skipped:
  - path: "node_modules"
    reason: "dependency directory"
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
findings:
  - overlap_class: useful_summary
    summary: "README summarizes the workspace."
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: medium
```""",
        "Action Candidates": f"""```yaml
candidates:
  - action: {action}
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Declared purpose is current."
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
        body.append(blocks.get(section, "No issues found."))
    return "\n".join(body) + "\n"


class ValidateWorkspaceSynthesisTest(unittest.TestCase):
    def run_validator(self, content, filename="WORKSPACE_SYNTHESIS.md"):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / filename
            path.write_text(content, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                text=True,
                capture_output=True,
                check=False,
            )

    def test_valid_cleanup_ready_artifact_passes(self):
        result = self.run_validator(valid_artifact())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("valid", result.stdout)

    def test_missing_required_section_fails(self):
        result = self.run_validator(valid_artifact().replace("## Action Candidates\n", ""))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("section order", result.stdout)

    def test_wrong_filename_fails(self):
        result = self.run_validator(valid_artifact(), filename="SYNTHESIS.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("filename", result.stdout)

    def test_invalid_ready_vocab_fails_when_cleanup_ready(self):
        result = self.run_validator(valid_artifact(action="delete_now"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("invalid action", result.stdout)

    def test_invalid_ready_vocab_warns_when_cleanup_not_ready(self):
        result = self.run_validator(valid_artifact(cleanup_plan_ready="false", action="delete_now"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("warning", result.stdout)

    def test_incomplete_artifact_cannot_be_cleanup_ready(self):
        artifact = valid_artifact().replace("synthesis_state: complete", "synthesis_state: incomplete")
        result = self.run_validator(artifact)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cleanup_plan_ready true requires synthesis_state complete", result.stdout)

    def test_malformed_yaml_block_fails(self):
        artifact = valid_artifact().replace("candidates:\n  - action:", "candidates:\n  - action: [")
        result = self.run_validator(artifact)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("YAML", result.stdout)


if __name__ == "__main__":
    unittest.main()
