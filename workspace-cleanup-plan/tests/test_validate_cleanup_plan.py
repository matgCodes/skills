#!/usr/bin/env python3
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
CREATE_SCRIPT = SKILL_DIR / "scripts" / "create_cleanup_plan.py"
VALIDATE_SCRIPT = SKILL_DIR / "scripts" / "validate_cleanup_plan.py"
TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from test_create_cleanup_plan import (  # noqa: E402
    mark_stale_candidate,
    ready_synthesis,
    rewrite_ticket_lifecycle,
)


spec = importlib.util.spec_from_file_location("validate_cleanup_plan", VALIDATE_SCRIPT)
validate_cleanup_plan = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = validate_cleanup_plan
spec.loader.exec_module(validate_cleanup_plan)


def run_create(workspace: Path):
    return subprocess.run(
        [sys.executable, str(CREATE_SCRIPT), str(workspace)],
        text=True,
        capture_output=True,
        check=False,
    )


def run_validate(workspace: Path):
    return subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), str(workspace)],
        text=True,
        capture_output=True,
        check=False,
    )


def remove_ticket_payload_field(ticket_path: Path, field_name: str) -> None:
    text = ticket_path.read_text(encoding="utf-8")
    match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", text, re.DOTALL)
    if match is None:
        raise AssertionError(f"missing ticket yaml payload in {ticket_path}")
    payload = yaml.safe_load(match.group("yaml"))
    payload.pop(field_name, None)
    updated = (
        text[: match.start()]
        + "```yaml\n"
        + yaml.safe_dump(payload, sort_keys=False).strip()
        + "\n```"
        + text[match.end() :]
    )
    ticket_path.write_text(updated, encoding="utf-8")


class CleanupPlanValidationTest(unittest.TestCase):
    def test_validate_accepts_generated_plan_and_reports_proposed_ticket_refusal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)

            result = run_validate(workspace)
            validation = validate_cleanup_plan.validate(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("VALID", result.stdout)
            self.assertIn("Simulated executor ready tickets: 0", result.stdout)
            self.assertIn("Simulated executor refused tickets: 1", result.stdout)
            self.assertTrue(validation.valid, validation.errors)
            self.assertEqual(list(validation.yaml_sections), validate_cleanup_plan.PLAN_SECTIONS)
            self.assertEqual(validation.executor_reports[0]["refusal_codes"], ["approval_not_granted"])

    def test_validate_rejects_missing_required_plan_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
            plan_path = workspace / "WORKSPACE_CLEANUP_PLAN.md"
            text = plan_path.read_text(encoding="utf-8")
            plan_path.write_text(text.replace("authority: generated_planning_only\n", ""), encoding="utf-8")

            result = validate_cleanup_plan.validate(workspace)

            self.assertFalse(result.valid)
            self.assertIn("plan frontmatter missing required field 'authority'", result.errors)

    def test_validate_rejects_changed_section_order_and_invalid_section_yaml(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
            plan_path = workspace / "WORKSPACE_CLEANUP_PLAN.md"
            text = plan_path.read_text(encoding="utf-8")
            text = text.replace("## Planning Status", "## Next Action", 1)
            text = text.replace("planning_only: true", "planning_only: [", 1)
            plan_path.write_text(text, encoding="utf-8")

            result = validate_cleanup_plan.validate(workspace)

            self.assertFalse(result.valid)
            self.assertTrue(any("fixed order" in error for error in result.errors))
            self.assertTrue(any("invalid YAML" in error for error in result.errors))

    def test_validate_rejects_missing_required_ticket_payload_field(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            remove_ticket_payload_field(ticket_path, "rollback_notes")

            result = validate_cleanup_plan.validate(workspace)

            self.assertFalse(result.valid)
            self.assertIn(
                "ticket WC-001: payload missing required field 'rollback_notes'",
                result.errors,
            )

    def test_simulated_executor_identifies_approved_current_complete_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="approved",
                frontmatter_execution_approved=True,
                body_status="approved",
                body_execution_approved=True,
            )
            rerun = run_create(workspace)
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)

            validation = validate_cleanup_plan.validate(workspace)

            self.assertTrue(validation.valid, validation.errors)
            self.assertEqual(len(validation.executor_reports), 1)
            self.assertTrue(validation.executor_reports[0]["ready"])
            self.assertEqual(validation.executor_reports[0]["refusal_codes"], [])

    def test_simulated_executor_refuses_inconsistent_approval_state(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            create = run_create(workspace)
            self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="proposed",
                frontmatter_execution_approved=False,
                body_status="approved",
                body_execution_approved=True,
            )
            rerun = run_create(workspace)
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)

            validation = validate_cleanup_plan.validate(workspace)

            self.assertTrue(validation.valid, validation.errors)
            self.assertFalse(validation.executor_reports[0]["ready"])
            self.assertIn("approval_state_mismatch", validation.executor_reports[0]["refusal_codes"])


if __name__ == "__main__":
    unittest.main()
