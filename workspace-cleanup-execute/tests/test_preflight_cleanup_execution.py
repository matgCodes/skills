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

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "preflight_cleanup_execution.py"

spec = importlib.util.spec_from_file_location("preflight_cleanup_execution", SCRIPT)
preflight_cleanup_execution = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = preflight_cleanup_execution
spec.loader.exec_module(preflight_cleanup_execution)


def fenced_yaml(value: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


def tree_digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


class WorkspaceFixture:
    def __init__(self, root: Path, cleanup_type: str = "mark_stale") -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.ticket_path = self.root / "tickets" / "WC-001-mark-stale.md"
        self.target_paths = ["notes/old.md"]
        self.frontmatter: dict[str, Any] = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            "ticket_id": "WC-001",
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": list(self.target_paths),
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        self.payload: dict[str, Any] = {
            "ticket_id": "WC-001",
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": list(self.target_paths),
            "evidence": [{"path": "notes/old.md", "locator": "line 1"}],
            "proposed_action": "Add the approved superseded notice to notes/old.md.",
            "acceptance_criteria": ["The approved notice is present and points to the current source."],
            "rollback_notes": ["Remove the notice to restore the prior file."],
            "blocking_questions": [],
            "prerequisites": [],
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        self.index: dict[str, Any] = {
            "ticket_id": "WC-001",
            "path": "tickets/WC-001-mark-stale.md",
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": list(self.target_paths),
            "prerequisites": [],
        }
        self.extra_ticket_yaml_blocks: list[dict[str, Any]] = []
        self.additional_indexes: list[dict[str, Any]] = []

    def set_affected_paths(self, paths: list[str]) -> None:
        self.target_paths = list(paths)
        self.frontmatter["affected_paths"] = list(paths)
        self.payload["affected_paths"] = list(paths)
        self.index["affected_paths"] = list(paths)

    def set_lifecycle(self, status: str, execution_approved: bool) -> None:
        for artifact in (self.frontmatter, self.payload, self.index):
            artifact["status"] = status
            artifact["execution_approved"] = execution_approved

    def configure_consolidation(self) -> None:
        self.ticket_path = self.root / "tickets" / "WC-001-consolidate.md"
        self.index["path"] = "tickets/WC-001-consolidate.md"
        self.set_affected_paths(["notes/old.md", "notes/current.md"])
        for artifact in (self.index, self.payload):
            artifact.update(
                {
                    "overlap_class": "bloating",
                    "survivor_target": "notes/current.md",
                    "source_paths": ["notes/old.md"],
                    "preserve_requirements": ["Preserve the old note's unique decision."],
                }
            )
        self.frontmatter["cleanup_type"] = "consolidate"
        self.payload["cleanup_type"] = "consolidate"
        self.index["cleanup_type"] = "consolidate"

    def write(self) -> None:
        (self.root / "tickets").mkdir(exist_ok=True)
        (self.root / "notes").mkdir(exist_ok=True)
        for relative in {"notes/old.md", "notes/current.md"}:
            path = self.root / relative
            if not path.exists() and not path.is_symlink():
                path.write_text(f"# {path.stem}\n", encoding="utf-8")
        (self.root / "WORKSPACE_SYNTHESIS.md").write_text("generated support\n", encoding="utf-8")

        plan_frontmatter = {
            "artifact_type": "workspace_cleanup_plan",
            "schema_version": "1.0",
            "workspace_root": str(self.root),
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "ticket_directory": str(self.root / "tickets"),
        }
        indexes = [self.index, *self.additional_indexes]
        plan = "\n".join(
            [
                "---",
                yaml.safe_dump(plan_frontmatter, sort_keys=False).strip(),
                "---",
                "",
                "# Workspace Cleanup Plan",
                "",
                "## Proposed Cleanup Tickets",
                "",
                fenced_yaml({"tickets": indexes}),
                "",
            ]
        )
        (self.root / "WORKSPACE_CLEANUP_PLAN.md").write_text(plan, encoding="utf-8")

        extra_blocks = [item for block in self.extra_ticket_yaml_blocks for item in ("", fenced_yaml(block))]
        ticket = "\n".join(
            [
                "---",
                yaml.safe_dump(self.frontmatter, sort_keys=False).strip(),
                "---",
                "",
                "# WC-001",
                "",
                fenced_yaml(self.payload),
                *extra_blocks,
                "",
            ]
        )
        self.ticket_path.write_text(ticket, encoding="utf-8")


class BatchWorkspaceFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.tickets: dict[str, dict[str, dict[str, Any]]] = {}
        self.order: list[str] = []

    def add_ticket(
        self,
        ticket_id: str,
        *,
        prerequisites: list[str] | None = None,
        cleanup_type: str = "keep",
        status: str = "approved",
        execution_result: str | None = None,
    ) -> None:
        prerequisites = list(prerequisites or [])
        target = f"notes/{ticket_id.lower()}.md"
        common = {
            "ticket_id": ticket_id,
            "status": status,
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": [target],
        }
        frontmatter = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            **common,
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        payload = {
            **common,
            "evidence": [{"path": target}],
            "proposed_action": f"Apply the approved {cleanup_type} decision for {ticket_id}.",
            "acceptance_criteria": [f"The approved {ticket_id} decision is applied."],
            "rollback_notes": [f"Restore {target} from version control."],
            "blocking_questions": [],
            "prerequisites": prerequisites,
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        index = {
            **common,
            "path": f"tickets/{ticket_id}-ticket.md",
            "prerequisites": prerequisites,
        }
        if cleanup_type == "delete_candidate":
            target_content = f"{ticket_id}\n"
            recovery_path = f"recovery/{ticket_id.lower()}.md"
            delete_scope = {
                "superseded_by": ["notes/replacement.md"],
                "safe_recovery_path": "Restore the exact target from the verified archive copy.",
                "deletion_rationale": "superseded",
                "target_identities": [
                    {
                        "path": target,
                        "kind": "file",
                        "sha256": hashlib.sha256(target_content.encode("utf-8")).hexdigest(),
                    }
                ],
                "recovery_verification": {
                    "mechanism": "archive",
                    "copies": [{"target": target, "recovery_path": recovery_path}],
                },
            }
            index.update(delete_scope)
            payload.update(delete_scope)
        if execution_result is not None:
            index["execution_result"] = execution_result
            payload["execution_result"] = execution_result
        self.tickets[ticket_id] = {
            "frontmatter": frontmatter,
            "payload": payload,
            "index": index,
        }
        self.order.append(ticket_id)

    def write(self) -> None:
        (self.root / "tickets").mkdir(parents=True, exist_ok=True)
        (self.root / "notes").mkdir(exist_ok=True)
        (self.root / "recovery").mkdir(exist_ok=True)
        (self.root / "notes" / "replacement.md").write_text("replacement\n", encoding="utf-8")
        (self.root / "WORKSPACE_SYNTHESIS.md").write_text("generated support\n", encoding="utf-8")
        for ticket_id in self.order:
            record = self.tickets[ticket_id]
            target = self.root / record["payload"]["affected_paths"][0]
            target_content = f"{ticket_id}\n"
            target.write_text(target_content, encoding="utf-8")
            recovery = record["payload"].get("recovery_verification")
            if isinstance(recovery, dict) and recovery.get("mechanism") in {"archive", "backup"}:
                for copy in recovery.get("copies", []):
                    recovery_path = self.root / copy["recovery_path"]
                    recovery_path.parent.mkdir(parents=True, exist_ok=True)
                    recovery_path.write_text(target_content, encoding="utf-8")
            ticket_text = "\n".join(
                [
                    "---",
                    yaml.safe_dump(record["frontmatter"], sort_keys=False).strip(),
                    "---",
                    "",
                    f"# {ticket_id}",
                    "",
                    fenced_yaml(record["payload"]),
                    "",
                ]
            )
            (self.root / record["index"]["path"]).write_text(ticket_text, encoding="utf-8")

        plan_frontmatter = {
            "artifact_type": "workspace_cleanup_plan",
            "schema_version": "1.0",
            "workspace_root": str(self.root),
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "ticket_directory": str(self.root / "tickets"),
        }
        plan_text = "\n".join(
            [
                "---",
                yaml.safe_dump(plan_frontmatter, sort_keys=False).strip(),
                "---",
                "",
                "# Workspace Cleanup Plan",
                "",
                "## Proposed Cleanup Tickets",
                "",
                fenced_yaml({"tickets": [self.tickets[item]["index"] for item in self.order]}),
                "",
            ]
        )
        (self.root / "WORKSPACE_CLEANUP_PLAN.md").write_text(plan_text, encoding="utf-8")


class PreflightCleanupExecutionTest(unittest.TestCase):
    def make_fixture(self, tmpdir: str, cleanup_type: str = "mark_stale") -> WorkspaceFixture:
        return WorkspaceFixture(Path(tmpdir) / "workspace", cleanup_type=cleanup_type)

    def assert_refused(self, result, code: str, ticket_id: str = "WC-001") -> None:
        report = next(report for report in result.reports if report.ticket_id == ticket_id)
        self.assertEqual(report.classification, "refused")
        self.assertIn(code, report.refusal_codes)

    def test_valid_ticket_is_executable_and_cli_emits_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)
            cli = subprocess.run(
                [sys.executable, str(SCRIPT), str(fixture.root), "--json"],
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertTrue(result.passed)
            self.assertEqual(result.executable, ["WC-001"])
            self.assertEqual(result.reports[0].refusal_codes, [])
            self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
            self.assertEqual(json.loads(cli.stdout)["summary"]["executable"], ["WC-001"])

    def test_skill_contract_routes_every_mode_through_canonical_preflight(self):
        skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("scripts/preflight_cleanup_execution.py", skill_text)
        self.assertIn("add `--dry-run`; it changes only the report mode", skill_text)
        self.assertIn("source_synthesis: WORKSPACE_SYNTHESIS.md", skill_text)
        self.assertIn("Only tickets classified `executable`", skill_text)
        self.assertIn("prerequisites: []", skill_text)
        self.assertIn("dependency-frontier order emitted", skill_text)
        self.assertIn("Immediately before each ticket, rerun canonical preflight", skill_text)
        self.assertIn("Continue-on-error changes only whether independent", skill_text)

    def test_missing_control_artifacts_are_fatal_refusals(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()

            result = preflight_cleanup_execution.preflight(root)

            codes = [item.code for item in result.fatal_refusals]
            self.assertIn("plan_missing", codes)
            self.assertIn("ticket_directory_missing", codes)
            self.assertEqual(result.reports, [])

    def test_dry_run_and_execute_share_classification_and_do_not_mutate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()
            before = tree_digest(fixture.root)

            execute = preflight_cleanup_execution.preflight(fixture.root, mode="execute")
            dry_run = preflight_cleanup_execution.preflight(fixture.root, mode="dry-run")

            execute_shape = [(report.classification, report.refusal_codes) for report in execute.reports]
            dry_run_shape = [(report.classification, report.refusal_codes) for report in dry_run.reports]
            self.assertEqual(execute_shape, dry_run_shape)
            self.assertEqual(execute.executable, dry_run.executable)
            self.assertEqual(tree_digest(fixture.root), before)

    def test_complete_schema_requires_both_provenance_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            del fixture.frontmatter["source_synthesis"]
            del fixture.payload["source_plan"]
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "ticket_schema_incomplete")
            self.assert_refused(result, "source_synthesis_invalid")
            self.assert_refused(result, "source_plan_invalid")

    def test_approval_mismatch_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.payload["execution_approved"] = False
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "approval_state_mismatch")

    def test_lifecycle_mismatch_is_refused_instead_of_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.frontmatter["status"] = "executed"
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "lifecycle_state_mismatch")

    def test_consistently_executed_ticket_is_skipped_even_when_deleted_target_is_absent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.set_lifecycle("executed", True)
            fixture.set_affected_paths(["notes/already-deleted.md"])
            fixture.payload["evidence"] = [{"path": "notes/already-deleted.md"}]
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertTrue(result.passed)
            self.assertEqual(result.skipped, ["WC-001"])

    def test_stale_current_plan_state_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.payload["included_in_current_plan"] = False
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "current_plan_state_mismatch")

    def test_unsupported_cleanup_type_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="archive")
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "cleanup_type_unsupported")

    def test_cleanup_type_mismatch_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.payload["cleanup_type"] = "keep"
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "cleanup_type_mismatch")

    def test_canonical_affected_paths_must_agree(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.frontmatter["affected_paths"] = ["./notes/old.md"]
            fixture.write()

            equivalent = preflight_cleanup_execution.preflight(fixture.root)
            self.assertEqual(equivalent.executable, ["WC-001"])

            fixture.payload["affected_paths"] = ["notes/current.md"]
            fixture.write()
            mismatch = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(mismatch, "affected_paths_mismatch")

    def test_consolidation_type_specific_scope_mismatch_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.configure_consolidation()
            fixture.payload["survivor_target"] = "notes/old.md"
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "consolidation_scope_mismatch")

    def test_delete_type_specific_scope_mismatch_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="delete_candidate")
            delete_fields = {
                "superseded_by": ["notes/current.md"],
                "safe_recovery_path": "git history",
                "deletion_rationale": "superseded",
            }
            fixture.index.update(delete_fields)
            fixture.payload.update(delete_fields)
            fixture.payload["safe_recovery_path"] = "unverified backup"
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "deletion_scope_mismatch")

    def test_stale_plan_readiness_block_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.index["execution_readiness"] = {"ready": False, "checks": {}}
            fixture.index["refusal_conditions"] = [{"code": "approval_not_granted"}]
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "plan_readiness_not_ready")
            self.assert_refused(result, "plan_refusal_conditions_present")

    def test_missing_affected_path_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.set_affected_paths(["notes/missing.md"])
            fixture.payload["evidence"] = [{"path": "notes/missing.md"}]
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "affected_paths_missing")

    def test_parent_traversal_and_symlink_escape_are_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            outside = Path(tmpdir) / "outside.md"
            outside.write_text("outside\n", encoding="utf-8")
            fixture = WorkspaceFixture(root)
            fixture.write()

            fixture.set_affected_paths(["../outside.md"])
            fixture.payload["evidence"] = [{"path": "../outside.md"}]
            fixture.write()
            traversal = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(traversal, "affected_paths_workspace_escape")

            fixture.set_affected_paths(["notes/escape.md"])
            fixture.payload["evidence"] = [{"path": "notes/escape.md"}]
            link = fixture.root / "notes" / "escape.md"
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(outside)
            fixture.write()
            symlink = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(symlink, "affected_paths_workspace_escape")

    def test_duplicate_ticket_id_is_a_fatal_refusal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            duplicate = deepcopy(fixture.index)
            duplicate["path"] = "tickets/WC-001-duplicate.md"
            fixture.additional_indexes.append(duplicate)
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertFalse(result.passed)
            self.assertIn("duplicate_ticket_id", [item.code for item in result.fatal_refusals])
            self.assertEqual(result.executable, [])

    def test_canonically_duplicate_ticket_path_is_a_fatal_refusal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            duplicate = deepcopy(fixture.index)
            duplicate["ticket_id"] = "WC-002"
            duplicate["path"] = "./tickets/WC-001-mark-stale.md"
            fixture.additional_indexes.append(duplicate)
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertIn("duplicate_ticket_path", [item.code for item in result.fatal_refusals])
            self.assertEqual(result.reports, [])

    def test_ambiguous_or_malformed_ticket_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.extra_ticket_yaml_blocks.append({"unexpected": "second payload"})
            fixture.write()

            ambiguous = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(ambiguous, "ticket_payload_ambiguous")

            fixture.extra_ticket_yaml_blocks.clear()
            fixture.write()
            text = fixture.ticket_path.read_text(encoding="utf-8")
            fixture.ticket_path.write_text(text.replace("ticket_id: WC-001", "ticket_id: [", 1), encoding="utf-8")
            malformed = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(malformed, "frontmatter_malformed")

    def test_unknown_explicit_ticket_is_refused_without_substitution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root, ticket_ids=["WC-999"])

            self.assertEqual(result.executable, [])
            self.assert_refused(result, "ticket_not_found", ticket_id="WC-999")

    def test_linear_chain_uses_dependency_frontier_over_destructive_plan_order(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-003", prerequisites=["WC-002"], cleanup_type="delete_candidate")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.add_ticket("WC-001")
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertTrue(result.passed)
            self.assertEqual(result.executable, ["WC-001", "WC-002", "WC-003"])

    def test_parallel_frontier_honors_plan_order_among_ready_tickets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001")
            fixture.add_ticket("WC-003")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertEqual(result.executable, ["WC-001", "WC-003", "WC-002"])

    def test_missing_prerequisite_and_plan_ticket_dependency_mismatch_are_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001", prerequisites=["WC-999"])
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.tickets["WC-002"]["payload"]["prerequisites"] = []
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assert_refused(result, "prerequisite_unknown", ticket_id="WC-001")
            self.assert_refused(result, "prerequisites_mismatch", ticket_id="WC-002")

    def test_named_ticket_cannot_bypass_approved_unexecuted_prerequisite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root, ticket_ids=["WC-002"])

            self.assertEqual(result.executable, [])
            self.assert_refused(result, "prerequisite_unselected", ticket_id="WC-002")

    def test_destructive_named_ticket_refuses_until_prerequisite_is_executed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"], cleanup_type="delete_candidate")
            fixture.add_ticket("WC-001")
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root, ticket_ids=["WC-002"])

            self.assert_refused(result, "prerequisite_unselected", ticket_id="WC-002")
            self.assertEqual(result.executable, [])

    def test_rerun_skips_executed_prerequisite_and_runs_remaining_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001", status="executed", execution_result="passed")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.write()

            result = preflight_cleanup_execution.preflight(fixture.root)

            self.assertTrue(result.passed)
            self.assertEqual(result.skipped, ["WC-001"])
            self.assertEqual(result.executable, ["WC-002"])

    def test_continue_on_error_recheck_blocks_dependents_but_allows_independent_frontier(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001", execution_result="post_mutation_failed")
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.add_ticket("WC-003")
            fixture.write()

            dependent = preflight_cleanup_execution.preflight(fixture.root, ticket_ids=["WC-002"])
            independent = preflight_cleanup_execution.preflight(fixture.root, ticket_ids=["WC-003"])

            self.assert_refused(dependent, "prerequisite_failed", ticket_id="WC-002")
            self.assertEqual(dependent.executable, [])
            self.assertTrue(independent.passed)
            self.assertEqual(independent.executable, ["WC-003"])

    def test_executed_ticket_does_not_hide_unsatisfied_or_cyclic_dependency_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = BatchWorkspaceFixture(Path(tmpdir) / "workspace")
            fixture.add_ticket("WC-001")
            fixture.add_ticket(
                "WC-002",
                prerequisites=["WC-001"],
                status="executed",
                execution_result="passed",
            )
            fixture.write()

            unsatisfied = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(
                unsatisfied,
                "executed_prerequisite_unsatisfied",
                ticket_id="WC-002",
            )

            fixture = BatchWorkspaceFixture(Path(tmpdir) / "cycle-workspace")
            fixture.add_ticket("WC-001", prerequisites=["WC-002"])
            fixture.add_ticket("WC-002", prerequisites=["WC-001"])
            fixture.write()

            cycle = preflight_cleanup_execution.preflight(fixture.root)
            self.assert_refused(cycle, "prerequisite_cycle", ticket_id="WC-001")
            self.assert_refused(cycle, "prerequisite_cycle", ticket_id="WC-002")


if __name__ == "__main__":
    unittest.main()
