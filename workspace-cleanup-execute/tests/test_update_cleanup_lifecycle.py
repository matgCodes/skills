#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest import mock

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "update_cleanup_lifecycle.py"
PREFLIGHT_SCRIPT = SKILL_DIR / "scripts" / "preflight_cleanup_execution.py"

spec = importlib.util.spec_from_file_location("update_cleanup_lifecycle", SCRIPT)
update_cleanup_lifecycle = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = update_cleanup_lifecycle
spec.loader.exec_module(update_cleanup_lifecycle)


def fenced_yaml(value: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LifecycleFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.ticket_path = root / "tickets" / "WC-001-consolidate.md"
        self.plan_path = root / "WORKSPACE_CLEANUP_PLAN.md"
        self.source_content = "old\nThe unique decision is final.\n"
        self.survivor_content = "current\nThe unique decision is final.\n"
        common = {
            "ticket_id": "WC-001",
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": "consolidate",
            "affected_paths": ["notes/old.md", "notes/current.md"],
        }
        type_scope = {
            "overlap_class": "bloating",
            "survivor_target": "notes/current.md",
            "source_paths": ["notes/old.md"],
            "preserve_requirements": ["Preserve the unique decision."],
            "source_handling": [
                {"path": "notes/old.md", "action": "cross_link"},
            ],
            "source_identities": [
                {
                    "path": "notes/old.md",
                    "kind": "file",
                    "sha256": hashlib.sha256(self.source_content.encode("utf-8")).hexdigest(),
                }
            ],
            "preservation_checks": [
                {
                    "requirement": "Preserve the unique decision.",
                    "source_path": "notes/old.md",
                    "literal": "The unique decision is final.",
                }
            ],
        }
        self.frontmatter: dict[str, Any] = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            **common,
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
            "owner_note": "frontmatter must survive",
        }
        self.payload: dict[str, Any] = {
            **common,
            "evidence": [{"path": "notes/old.md", "locator": "line 1"}],
            "proposed_action": "Merge the approved unique decision into notes/current.md.",
            "acceptance_criteria": [
                "The unique decision is present in notes/current.md.",
                "notes/old.md points to notes/current.md.",
            ],
            "rollback_notes": ["Restore both notes from version control."],
            "blocking_questions": [],
            "prerequisites": [],
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
            **type_scope,
            "custom_payload_field": {"must": "survive"},
        }
        self.index: dict[str, Any] = {
            **common,
            "path": "tickets/WC-001-consolidate.md",
            "prerequisites": [],
            **type_scope,
            "custom_plan_field": ["must survive"],
        }
        self.unselected_index: dict[str, Any] = {
            "ticket_id": "WC-002",
            "path": "tickets/WC-002-keep.md",
            "status": "proposed",
            "execution_approved": False,
            "included_in_current_plan": True,
            "cleanup_type": "keep",
            "affected_paths": ["notes/current.md"],
            "unrelated_nested_field": {"must": "survive"},
        }
        self.plan_frontmatter = {
            "artifact_type": "workspace_cleanup_plan",
            "schema_version": "1.0",
            "workspace_root": str(root),
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "ticket_directory": str(root / "tickets"),
            "custom_plan_frontmatter": "must survive",
        }

    def set_lifecycle(self, status: str, approval: bool) -> None:
        for artifact in (self.frontmatter, self.payload, self.index):
            artifact["status"] = status
            artifact["execution_approved"] = approval

    def write(self) -> None:
        (self.root / "tickets").mkdir(parents=True, exist_ok=True)
        (self.root / "notes").mkdir(exist_ok=True)
        (self.root / "notes" / "old.md").write_text(self.source_content, encoding="utf-8")
        (self.root / "notes" / "current.md").write_text(self.survivor_content, encoding="utf-8")
        (self.root / "WORKSPACE_SYNTHESIS.md").write_text("support\n", encoding="utf-8")
        self.plan_path.write_text(
            "\n".join(
                [
                    "---",
                    yaml.safe_dump(self.plan_frontmatter, sort_keys=False).strip(),
                    "---",
                    "",
                    "# Workspace Cleanup Plan",
                    "",
                    "## Proposed Cleanup Tickets",
                    "",
                    fenced_yaml(
                        {
                            "index_schema": "preserve-this-top-level-value",
                            "tickets": [self.index, self.unselected_index],
                        }
                    ),
                    "",
                ]
            ),
            encoding="utf-8",
        )
        self.ticket_path.write_text(
            "\n".join(
                [
                    "---",
                    yaml.safe_dump(self.frontmatter, sort_keys=False).strip(),
                    "---",
                    "",
                    "# WC-001",
                    "",
                    "Human-authored text must survive byte-for-byte.",
                    "",
                    fenced_yaml(self.payload),
                    "",
                ]
            ),
            encoding="utf-8",
        )


class UpdateCleanupLifecycleTest(unittest.TestCase):
    def make_fixture(self, tmpdir: str) -> LifecycleFixture:
        fixture = LifecycleFixture(Path(tmpdir) / "workspace")
        fixture.write()
        return fixture

    def test_success_updates_and_verifies_both_records_via_machine_readable_cli(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            before = update_cleanup_lifecycle._semantic_snapshot(
                update_cleanup_lifecycle._load_records(fixture.root, "WC-001")
            )
            command = [
                sys.executable,
                str(SCRIPT),
                str(fixture.root),
                "--ticket",
                "WC-001",
                "--outcome",
                "passed",
                "--executed-action",
                "Merged the approved decision and linked the source note.",
            ]
            for criterion in fixture.payload["acceptance_criteria"]:
                command.extend(["--verified-criterion", criterion])
            command.append("--json")

            cli = subprocess.run(command, text=True, capture_output=True, check=False)
            result = json.loads(cli.stdout)
            validation_cli = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    str(fixture.root),
                    "--ticket",
                    "WC-001",
                    "--validate-only",
                    "--json",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            records = update_cleanup_lifecycle._load_records(fixture.root, "WC-001")

            self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
            self.assertEqual(result["classification"], "updated")
            self.assertTrue(result["durable_record_written"])
            self.assertEqual(result["lifecycle_state"], "passed")
            self.assertEqual(validation_cli.returncode, 0, validation_cli.stdout + validation_cli.stderr)
            self.assertEqual(json.loads(validation_cli.stdout)["classification"], "valid")
            self.assertEqual(update_cleanup_lifecycle._validate_lifecycle(records), "passed")
            self.assertEqual(records.ticket_index["status"], "executed")
            self.assertEqual(records.ticket_frontmatter["status"], "executed")
            self.assertEqual(records.ticket_payload["execution_result"], "passed")
            self.assertEqual(update_cleanup_lifecycle._semantic_snapshot(records), before)
            self.assertEqual(
                records.plan_index_payload["index_schema"],
                "preserve-this-top-level-value",
            )
            self.assertEqual(records.ticket_indexes[1], fixture.unselected_index)
            self.assertIn("Human-authored text must survive byte-for-byte.", records.ticket_text)

    def test_pre_mutation_refusal_is_response_only(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = LifecycleFixture(Path(tmpdir) / "workspace")
            fixture.set_lifecycle("proposed", False)
            fixture.write()
            before = (file_digest(fixture.plan_path), file_digest(fixture.ticket_path))

            result = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="passed",
                executed_actions=["must not persist"],
                verified_criteria=fixture.payload["acceptance_criteria"],
            )

            self.assertEqual(result.classification, "refused")
            self.assertEqual(result.code, "approval_not_granted")
            self.assertFalse(result.durable_record_written)
            self.assertEqual((file_digest(fixture.plan_path), file_digest(fixture.ticket_path)), before)

    def test_partial_mutation_records_paths_and_failed_criteria_in_both_records(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            failed = [fixture.payload["acceptance_criteria"][1]]

            result = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="post_mutation_failed",
                changed_paths=["./notes/current.md", "notes/old.md"],
                failed_criteria=failed,
            )
            records = update_cleanup_lifecycle._load_records(fixture.root, "WC-001")

            self.assertEqual(result.classification, "updated")
            self.assertEqual(result.lifecycle_state, "post_mutation_failed")
            self.assertEqual(records.ticket_index["status"], "approved")
            self.assertEqual(records.ticket_frontmatter["status"], "approved")
            self.assertEqual(records.ticket_payload["status"], "approved")
            for artifact in (records.ticket_index, records.ticket_payload):
                self.assertEqual(artifact["execution_result"], "post_mutation_failed")
                self.assertEqual(artifact["changed_paths"], ["notes/current.md", "notes/old.md"])
                self.assertEqual(artifact["failed_acceptance_criteria"], failed)
            self.assertEqual(update_cleanup_lifecycle._validate_lifecycle(records), "post_mutation_failed")

    def test_interrupted_second_record_update_restores_original_consistency(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            before = (file_digest(fixture.plan_path), file_digest(fixture.ticket_path))
            calls = 0

            def fail_second(staged: Path, destination: Path) -> None:
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("injected plan replace failure")
                update_cleanup_lifecycle._replace_file(staged, destination)

            result = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="passed",
                executed_actions=["Completed approved consolidation."],
                verified_criteria=fixture.payload["acceptance_criteria"],
                replace_file=fail_second,
            )

            self.assertEqual(result.classification, "update_failed")
            self.assertEqual(result.code, "lifecycle_update_interrupted_consistency_restored")
            self.assertEqual(result.mismatches, [])
            self.assertEqual((file_digest(fixture.plan_path), file_digest(fixture.ticket_path)), before)
            self.assertEqual(update_cleanup_lifecycle.validate_lifecycle(fixture.root, "WC-001").lifecycle_state, "approved")

    def test_unrestorable_interruption_returns_exact_lifecycle_mismatch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            calls = 0

            def fail_second(staged: Path, destination: Path) -> None:
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("injected plan replace failure")
                update_cleanup_lifecycle._replace_file(staged, destination)

            with mock.patch.object(
                update_cleanup_lifecycle,
                "_restore_file",
                side_effect=OSError("injected rollback failure"),
            ):
                result = update_cleanup_lifecycle.update_lifecycle(
                    fixture.root,
                    "WC-001",
                    outcome="passed",
                    executed_actions=["Completed approved consolidation."],
                    verified_criteria=fixture.payload["acceptance_criteria"],
                    replace_file=fail_second,
                )

            mismatch_fields = {item.field for item in result.mismatches}
            status_mismatch = next(item for item in result.mismatches if item.field == "status")
            self.assertEqual(result.classification, "update_failed")
            self.assertEqual(result.code, "lifecycle_update_interrupted_mismatch")
            self.assertIn("status", mismatch_fields)
            self.assertEqual(status_mismatch.values["plan_index"], "approved")
            self.assertEqual(status_mismatch.values["ticket_frontmatter"], "executed")
            self.assertFalse(result.durable_record_written)

    def test_preexisting_lifecycle_mismatch_is_refused_without_writes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.index["status"] = "executed"
            fixture.write()
            before = (file_digest(fixture.plan_path), file_digest(fixture.ticket_path))

            result = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="post_mutation_failed",
                changed_paths=["notes/current.md"],
                failed_criteria=[fixture.payload["acceptance_criteria"][0]],
            )

            self.assertEqual(result.classification, "refused")
            self.assertEqual(result.code, "lifecycle_record_mismatch")
            self.assertIn("status", {item.field for item in result.mismatches})
            self.assertEqual((file_digest(fixture.plan_path), file_digest(fixture.ticket_path)), before)

    def test_prerequisite_mismatch_is_refused_without_writes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.payload["prerequisites"] = ["WC-002"]
            fixture.write()
            before = (file_digest(fixture.plan_path), file_digest(fixture.ticket_path))

            result = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="passed",
                executed_actions=["must not persist"],
                verified_criteria=fixture.payload["acceptance_criteria"],
            )

            self.assertEqual(result.classification, "refused")
            self.assertEqual(result.code, "lifecycle_record_mismatch")
            self.assertIn("prerequisites", {item.field for item in result.mismatches})
            self.assertEqual((file_digest(fixture.plan_path), file_digest(fixture.ticket_path)), before)

    def test_rerun_skips_passed_ticket_and_failure_can_later_pass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            failure = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="post_mutation_failed",
                changed_paths=["notes/current.md"],
                failed_criteria=[fixture.payload["acceptance_criteria"][0]],
            )
            failure_preflight = subprocess.run(
                [sys.executable, str(PREFLIGHT_SCRIPT), str(fixture.root), "--ticket", "WC-001", "--json"],
                text=True,
                capture_output=True,
                check=False,
            )
            passed = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="passed",
                executed_actions=["Completed the approved consolidation on retry."],
                verified_criteria=fixture.payload["acceptance_criteria"],
            )
            passed_preflight = subprocess.run(
                [sys.executable, str(PREFLIGHT_SCRIPT), str(fixture.root), "--ticket", "WC-001", "--json"],
                text=True,
                capture_output=True,
                check=False,
            )
            before_rerun = (file_digest(fixture.plan_path), file_digest(fixture.ticket_path))
            skipped = update_cleanup_lifecycle.update_lifecycle(
                fixture.root,
                "WC-001",
                outcome="passed",
                executed_actions=["must not be recorded"],
                verified_criteria=fixture.payload["acceptance_criteria"],
            )
            records = update_cleanup_lifecycle._load_records(fixture.root, "WC-001")

            self.assertEqual(failure.lifecycle_state, "post_mutation_failed")
            self.assertEqual(failure_preflight.returncode, 0, failure_preflight.stdout + failure_preflight.stderr)
            self.assertEqual(json.loads(failure_preflight.stdout)["summary"]["executable"], ["WC-001"])
            self.assertEqual(passed.lifecycle_state, "passed")
            self.assertEqual(passed_preflight.returncode, 0, passed_preflight.stdout + passed_preflight.stderr)
            self.assertEqual(json.loads(passed_preflight.stdout)["summary"]["skipped"], ["WC-001"])
            self.assertEqual(skipped.classification, "skipped")
            self.assertEqual(skipped.code, "ticket_already_executed")
            self.assertFalse(skipped.durable_record_written)
            self.assertEqual((file_digest(fixture.plan_path), file_digest(fixture.ticket_path)), before_rerun)
            self.assertNotIn("changed_paths", records.ticket_index)
            self.assertNotIn("failed_acceptance_criteria", records.ticket_payload)

    def test_contract_wires_exact_success_failure_validation_and_response_only_usage(self):
        skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("scripts/update_cleanup_lifecycle.py", skill_text)
        self.assertIn("--outcome passed", skill_text)
        self.assertIn("--outcome post_mutation_failed", skill_text)
        self.assertIn("--validate-only", skill_text)
        self.assertIn("response-only", skill_text)


if __name__ == "__main__":
    unittest.main()
