#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "execute_cleanup_ticket.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
spec = importlib.util.spec_from_file_location("execute_cleanup_ticket", SCRIPT)
execute_cleanup_ticket = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = execute_cleanup_ticket
spec.loader.exec_module(execute_cleanup_ticket)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fenced_yaml(value: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


class ReadOnlyFixture:
    def __init__(self, root: Path, cleanup_type: str) -> None:
        self.root = root
        self.cleanup_type = cleanup_type
        slug = "keep-note" if cleanup_type == "keep" else "investigate-note"
        self.ticket_path = root / "tickets" / f"WC-001-{slug}.md"
        self.plan_path = root / "WORKSPACE_CLEANUP_PLAN.md"
        self.source_path = root / "notes" / "source.md"
        common = {
            "ticket_id": "WC-001",
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": ["notes/source.md"],
        }
        self.frontmatter = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            **common,
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
        }
        self.payload = {
            **common,
            "evidence": [{"path": "notes/source.md", "locator": "line 1"}],
            "proposed_action": (
                "Record the approved protect decision without changing notes/source.md."
                if cleanup_type == "keep"
                else "Inspect notes/source.md and record the approved read-only findings."
            ),
            "acceptance_criteria": [
                "The lifecycle record reflects the approved read-only outcome.",
                "notes/source.md remains unchanged.",
            ],
            "acceptance_checks": [
                {
                    "criterion": "The lifecycle record reflects the approved read-only outcome.",
                    "check": "lifecycle_update",
                },
                {
                    "criterion": "notes/source.md remains unchanged.",
                    "check": "unchanged",
                    "path": "notes/source.md",
                    "sha256": hashlib.sha256(b"approved source content\n").hexdigest(),
                },
            ],
            "rollback_notes": ["No source rollback is required; restore lifecycle records from version control."],
            "blocking_questions": [],
            "prerequisites": [],
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
        }
        self.index = {
            **common,
            "path": f"tickets/{self.ticket_path.name}",
            "prerequisites": [],
            "acceptance_checks": self.payload["acceptance_checks"],
        }

    def write(self) -> None:
        (self.root / "tickets").mkdir(parents=True, exist_ok=True)
        self.source_path.parent.mkdir(exist_ok=True)
        self.source_path.write_text("approved source content\n", encoding="utf-8")
        (self.root / "WORKSPACE_SYNTHESIS.md").write_text("generated support\n", encoding="utf-8")
        plan_frontmatter = {
            "artifact_type": "workspace_cleanup_plan",
            "schema_version": "1.0",
            "workspace_root": str(self.root),
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "ticket_directory": str(self.root / "tickets"),
        }
        self.plan_path.write_text(
            "\n".join(["---", yaml.safe_dump(plan_frontmatter, sort_keys=False).strip(), "---", "", "# Plan", "", "## Proposed Cleanup Tickets", "", fenced_yaml({"tickets": [self.index]}), ""]),
            encoding="utf-8",
        )
        self.ticket_path.write_text(
            "\n".join(["---", yaml.safe_dump(self.frontmatter, sort_keys=False).strip(), "---", "", "# WC-001", "", fenced_yaml(self.payload), ""]),
            encoding="utf-8",
        )


class ExecuteKeepInvestigateTest(unittest.TestCase):
    def make_fixture(self, tmpdir: str, cleanup_type: str) -> ReadOnlyFixture:
        fixture = ReadOnlyFixture(Path(tmpdir) / "workspace", cleanup_type)
        fixture.write()
        return fixture

    def test_keep_updates_only_lifecycle_records_and_revalidates_them(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, "keep")
            source_before = digest(fixture.source_path)
            synthesis_before = digest(fixture.root / "WORKSPACE_SYNTHESIS.md")

            result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            records = execute_cleanup_ticket.update_cleanup_lifecycle._load_records(fixture.root, "WC-001")

            self.assertTrue(result.passed)
            self.assertEqual(result.reports[0].classification, "executed")
            self.assertEqual(result.reports[0].changed_control_artifacts, ["WORKSPACE_CLEANUP_PLAN.md", "tickets/WC-001-keep-note.md"])
            self.assertEqual(digest(fixture.source_path), source_before)
            self.assertEqual(digest(fixture.root / "WORKSPACE_SYNTHESIS.md"), synthesis_before)
            self.assertEqual(execute_cleanup_ticket.update_cleanup_lifecycle._validate_lifecycle(records), "passed")
            self.assertEqual(records.ticket_index["status"], "executed")
            self.assertNotIn("investigation_findings", records.ticket_payload)

    def test_investigate_records_deterministic_findings_without_source_or_ticket_creation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, "investigate")
            source_before = digest(fixture.source_path)
            ticket_names_before = sorted(path.name for path in (fixture.root / "tickets").iterdir())

            result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            records = execute_cleanup_ticket.update_cleanup_lifecycle._load_records(fixture.root, "WC-001")
            expected = f"Inspected approved read-only path notes/source.md; sha256={source_before}."

            self.assertTrue(result.passed)
            self.assertEqual(digest(fixture.source_path), source_before)
            self.assertEqual(ticket_names_before, sorted(path.name for path in (fixture.root / "tickets").iterdir()))
            self.assertEqual(records.ticket_index["investigation_findings"], [expected])
            self.assertEqual(records.ticket_payload["investigation_findings"], [expected])
            self.assertEqual(execute_cleanup_ticket.update_cleanup_lifecycle._validate_lifecycle(records), "passed")

    def test_investigate_source_cleanup_authorization_is_refused_without_writes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, "investigate")
            fixture.payload["proposed_action"] = "Delete notes/source.md after inspection."
            fixture.write()
            before = {path: digest(path) for path in (fixture.source_path, fixture.plan_path, fixture.ticket_path)}

            result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])

            self.assertFalse(result.passed)
            self.assertEqual(result.reports[0].code, "investigate_source_mutation_authorized")
            self.assertEqual({path: digest(path) for path in before}, before)

    def test_dry_run_is_read_only_and_cli_is_parseable(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, "keep")
            before = {path: digest(path) for path in (fixture.source_path, fixture.plan_path, fixture.ticket_path)}
            cli = subprocess.run(
                [sys.executable, str(SCRIPT), str(fixture.root), "--ticket", "WC-001", "--dry-run", "--json"],
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
            self.assertEqual(json.loads(cli.stdout)["tickets"][0]["classification"], "dry_run")
            self.assertEqual({path: digest(path) for path in before}, before)


if __name__ == "__main__":
    unittest.main()
