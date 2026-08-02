#!/usr/bin/env python3
"""Ticket 06 end-to-end acceptance matrix for the cleanup executor."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "execute_cleanup_ticket.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
spec = importlib.util.spec_from_file_location("execute_cleanup_ticket_acceptance", SCRIPT)
execute_cleanup_ticket = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = execute_cleanup_ticket
spec.loader.exec_module(execute_cleanup_ticket)


SUPPORTED_TYPES = (
    "keep",
    "cross_link",
    "mark_stale",
    "consolidate",
    "delete_candidate",
    "investigate",
)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fenced_yaml(value: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


def tree_snapshot(root: Path) -> dict[str, tuple[str, str]]:
    snapshot: dict[str, tuple[str, str]] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            snapshot[relative] = ("symlink", os.readlink(path))
        elif path.is_file():
            snapshot[relative] = ("file", digest(path))
        elif path.is_dir():
            snapshot[relative] = ("directory", "")
    return snapshot


class MatrixWorkspace:
    """Build only the control records and approved paths needed by a scenario."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.records: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        self.file_contents: dict[str, str] = {
            "WORKSPACE_SYNTHESIS.md": "generated support artifact\n",
            "notes/unrelated.md": "unrelated user work\n",
        }

    def add_ticket(
        self,
        ticket_id: str,
        cleanup_type: str,
        *,
        prerequisites: list[str] | None = None,
        status: str = "approved",
        execution_approved: bool = True,
        included_in_current_plan: bool = True,
    ) -> dict[str, Any]:
        prerequisites = list(prerequisites or [])
        slug = cleanup_type.replace("_", "-")
        stem = ticket_id.lower()
        source = f"notes/{stem}-source.md"
        current = f"notes/{stem}-current.md"
        recovery = f"recovery/{stem}-source.md"
        source_text = f"# {ticket_id} source\nPreserved decision for {ticket_id}.\n"
        current_text = f"# {ticket_id} current\n"
        self.file_contents[source] = source_text
        self.file_contents[current] = current_text

        common = {
            "ticket_id": ticket_id,
            "status": status,
            "execution_approved": execution_approved,
            "included_in_current_plan": included_in_current_plan,
            "cleanup_type": cleanup_type,
            "affected_paths": [source],
        }
        frontmatter: dict[str, Any] = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            **common,
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        payload: dict[str, Any] = {
            **common,
            "evidence": [{"path": source, "locator": "approved fixture content"}],
            "proposed_action": f"Apply only the approved {cleanup_type} action for {ticket_id}.",
            "acceptance_criteria": [],
            "acceptance_checks": [],
            "rollback_notes": [f"Restore {source} and lifecycle records from version control."],
            "blocking_questions": [],
            "prerequisites": prerequisites,
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.root / "WORKSPACE_CLEANUP_PLAN.md"),
        }
        index: dict[str, Any] = {
            **common,
            "path": f"tickets/{ticket_id}-{slug}.md",
            "prerequisites": prerequisites,
        }

        def criterion(text: str, check: dict[str, str]) -> None:
            payload["acceptance_criteria"].append(text)
            payload["acceptance_checks"].append({"criterion": text, **check})

        if cleanup_type == "keep":
            payload["proposed_action"] = f"Keep and protect {source} without source mutation."
            criterion(f"{source} remains unchanged.", {"check": "unchanged", "path": source, "sha256": sha256_text(source_text)})
        elif cleanup_type == "investigate":
            payload["proposed_action"] = f"Inspect {source} and record read-only findings."
            criterion(f"{source} is inspected.", {"check": "inspected", "path": source})
            criterion(f"{source} remains unchanged.", {"check": "unchanged", "path": source, "sha256": sha256_text(source_text)})
        elif cleanup_type in {"cross_link", "mark_stale"}:
            action = cleanup_type
            literal = (
                f"See the approved current source at {current}."
                if cleanup_type == "cross_link"
                else f"> Stale: superseded by {current}."
            )
            edit = {
                "path": source,
                "action": action,
                "literal": literal,
                "reference_path": current,
                "expected_sha256": sha256_text(source_text),
            }
            payload["content_edits"] = [edit]
            index["content_edits"] = deepcopy(payload["content_edits"])
            criterion(f"{source} contains the approved {action} notice.", {"check": "contains", "path": source, "literal": literal})
        elif cleanup_type == "consolidate":
            preserved = f"Preserved decision for {ticket_id}."
            notice = f"> Stale: consolidated into {current}."
            common["affected_paths"] = [source, current]
            for artifact in (frontmatter, payload, index):
                artifact["affected_paths"] = [source, current]
            scope = {
                "overlap_class": "bloating",
                "survivor_target": current,
                "source_paths": [source],
                "preserve_requirements": [f"Preserve the decision for {ticket_id}."],
                "source_handling": [{"path": source, "action": "mark_stale"}],
                "source_identities": [{"path": source, "kind": "file", "sha256": sha256_text(source_text)}],
                "preservation_checks": [
                    {
                        "requirement": f"Preserve the decision for {ticket_id}.",
                        "source_path": source,
                        "literal": preserved,
                    }
                ],
            }
            payload.update(scope)
            index.update(deepcopy(scope))
            edit = {
                "path": source,
                "action": "mark_stale",
                "literal": notice,
                "reference_path": current,
                "expected_sha256": sha256_text(source_text),
            }
            payload["content_edits"] = [edit]
            index["content_edits"] = deepcopy(payload["content_edits"])
            identity = {"path": current, "kind": "file", "sha256": sha256_text(current_text)}
            payload["survivor_identity"] = identity
            index["survivor_identity"] = deepcopy(identity)
            criterion(f"{current} contains preserved material.", {"check": "contains", "path": current, "literal": preserved})
            criterion(f"{source} records approved source handling.", {"check": "contains", "path": source, "literal": notice})
            criterion("Destructive consolidation post-checks pass.", {"check": "destructive_postcheck"})
        elif cleanup_type == "delete_candidate":
            self.file_contents[recovery] = source_text
            delete_scope = {
                "superseded_by": [current],
                "safe_recovery_path": "Restore the exact target from the verified archive copy.",
                "deletion_rationale": "superseded",
                "target_identities": [{"path": source, "kind": "file", "sha256": sha256_text(source_text)}],
                "recovery_verification": {
                    "mechanism": "archive",
                    "copies": [{"target": source, "recovery_path": recovery}],
                },
            }
            payload.update(delete_scope)
            index.update(deepcopy(delete_scope))
            criterion(f"{source} is absent after verified deletion.", {"check": "absent", "path": source})
            criterion("Destructive deletion post-checks pass.", {"check": "destructive_postcheck"})
        else:
            criterion("Unsupported work never executes.", {"check": "lifecycle_update"})

        criterion("Lifecycle completion is durably recorded.", {"check": "lifecycle_update"})
        index["acceptance_checks"] = deepcopy(payload["acceptance_checks"])
        self.records[ticket_id] = {
            "frontmatter": frontmatter,
            "payload": payload,
            "index": index,
            "source": source,
            "current": current,
            "recovery": recovery,
        }
        self.order.append(ticket_id)
        return self.records[ticket_id]

    def write_files(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for relative, content in self.file_contents.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.write_controls()

    def write_controls(self) -> None:
        (self.root / "tickets").mkdir(parents=True, exist_ok=True)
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
                fenced_yaml({"tickets": [self.records[ticket_id]["index"] for ticket_id in self.order]}),
                "",
            ]
        )
        (self.root / "WORKSPACE_CLEANUP_PLAN.md").write_text(plan_text, encoding="utf-8")
        for ticket_id in self.order:
            record = self.records[ticket_id]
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


class ExecuteEndToEndAcceptanceTest(unittest.TestCase):
    def workspace(self, tmpdir: str) -> MatrixWorkspace:
        return MatrixWorkspace(Path(tmpdir) / "workspace")

    def assert_code(self, result: Any, code: str, ticket_id: str | None = None) -> None:
        if ticket_id is None:
            self.assertIn(code, [item["code"] for item in result.fatal_refusals], result.to_dict())
            return
        report = next(item for item in result.reports if item.ticket_id == ticket_id)
        self.assertEqual(report.classification, "refused", result.to_dict())
        self.assertEqual(report.code, code, result.to_dict())

    def test_criterion_1_readiness_refusal_matrix(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()
            missing = execute_cleanup_ticket.execute(root)
            self.assertFalse(missing.passed)
            self.assertEqual({item["code"] for item in missing.fatal_refusals}, {"plan_missing", "ticket_directory_missing"})

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "keep", status="proposed", execution_approved=False)
            fixture.write_files()
            none_approved = execute_cleanup_ticket.execute(fixture.root)
            self.assertTrue(none_approved.passed)
            self.assertEqual(none_approved.reports, [])
            self.assertEqual(none_approved.summary()["next_action"], "No approved tickets remain.")

        mutations: list[tuple[str, Callable[[MatrixWorkspace, dict[str, Any]], None], str]] = [
            (
                "unknown ID",
                lambda fixture, record: None,
                "ticket_not_found",
            ),
            (
                "approval mismatch",
                lambda fixture, record: record["payload"].__setitem__("execution_approved", False),
                "approval_state_mismatch",
            ),
            (
                "lifecycle mismatch",
                lambda fixture, record: record["frontmatter"].__setitem__("status", "executed"),
                "lifecycle_state_mismatch",
            ),
            (
                "current-plan exclusion",
                lambda fixture, record: [artifact.__setitem__("included_in_current_plan", False) for artifact in (record["index"], record["frontmatter"], record["payload"])],
                "ticket_stale",
            ),
            (
                "blocking questions",
                lambda fixture, record: record["payload"].__setitem__("blocking_questions", ["Owner decision required"]),
                "blocking_questions_present",
            ),
        ]
        for label, mutate, code in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmpdir:
                fixture = self.workspace(tmpdir)
                record = fixture.add_ticket("WC-001", "keep")
                mutate(fixture, record)
                fixture.write_files()
                before = tree_snapshot(fixture.root)
                ticket_ids = ["WC-999"] if label == "unknown ID" else ["WC-001"]
                result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=ticket_ids)
                self.assert_code(result, code, ticket_ids[0])
                self.assertEqual(tree_snapshot(fixture.root), before)

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "keep")
            fixture.write_files()
            ticket = fixture.root / record["index"]["path"]
            ticket.write_text(ticket.read_text(encoding="utf-8").replace("ticket_id: WC-001", "ticket_id: [", 1), encoding="utf-8")
            malformed = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assert_code(malformed, "frontmatter_malformed", "WC-001")

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "archive")
            fixture.write_files()
            unsupported = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assert_code(unsupported, "cleanup_type_unsupported", "WC-001")

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "keep")
            fixture.write_files()
            fixture.records["WC-001"]["index"]["path"] = "tickets/WC-001-duplicate.md"
            duplicate = deepcopy(fixture.records["WC-001"]["index"])
            duplicate["path"] = "tickets/WC-001-keep.md"
            plan_path = fixture.root / "WORKSPACE_CLEANUP_PLAN.md"
            plan_text = plan_path.read_text(encoding="utf-8")
            indexes, refusal = execute_cleanup_ticket.preflight_cleanup_execution.parse_plan_ticket_index(plan_text)
            self.assertIsNone(refusal)
            assert indexes is not None
            plan_path.write_text(plan_text.replace(fenced_yaml({"tickets": indexes}), fenced_yaml({"tickets": [indexes[0], duplicate]})), encoding="utf-8")
            duplicate_result = execute_cleanup_ticket.execute(fixture.root)
            self.assert_code(duplicate_result, "duplicate_ticket_id")

    def test_criterion_2_every_cleanup_type_executes_and_type_refusals_are_safe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            for number, cleanup_type in enumerate(SUPPORTED_TYPES, start=1):
                fixture.add_ticket(f"WC-{number:03d}", cleanup_type)
            fixture.write_files()
            synthesis_before = digest(fixture.root / "WORKSPACE_SYNTHESIS.md")

            result = execute_cleanup_ticket.execute(fixture.root)

            self.assertTrue(result.passed, result.to_dict())
            self.assertEqual([report.cleanup_type for report in result.reports], list(SUPPORTED_TYPES))
            self.assertEqual(result.summary()["executed"], [f"WC-{number:03d}" for number in range(1, 7)])
            self.assertEqual(digest(fixture.root / "WORKSPACE_SYNTHESIS.md"), synthesis_before)
            cross = fixture.records["WC-002"]
            stale = fixture.records["WC-003"]
            consolidate = fixture.records["WC-004"]
            delete = fixture.records["WC-005"]
            self.assertIn(cross["payload"]["content_edits"][0]["literal"], (fixture.root / cross["source"]).read_text(encoding="utf-8"))
            self.assertIn(stale["payload"]["content_edits"][0]["literal"], (fixture.root / stale["source"]).read_text(encoding="utf-8"))
            self.assertIn("Preserved decision for WC-004.", (fixture.root / consolidate["current"]).read_text(encoding="utf-8"))
            self.assertFalse((fixture.root / delete["source"]).exists())
            investigate_records = execute_cleanup_ticket.update_cleanup_lifecycle._load_records(fixture.root, "WC-006")
            self.assertTrue(investigate_records.ticket_payload["investigation_findings"])

        refusal_mutations: list[tuple[str, str, Callable[[dict[str, Any]], None], str]] = [
            ("cross-link identity", "cross_link", lambda record: [record[artifact]["content_edits"][0].__setitem__("expected_sha256", "0" * 64) for artifact in ("payload", "index")], "unrelated_user_change_detected"),
            ("mark-stale action", "mark_stale", lambda record: [record[artifact]["content_edits"][0].__setitem__("action", "cross_link") for artifact in ("payload", "index")], "content_edit_action_mismatch"),
            ("consolidation survivor identity", "consolidate", lambda record: record["payload"]["survivor_identity"].__setitem__("sha256", "0" * 64), "survivor_identity_mismatch"),
            ("delete identity", "delete_candidate", lambda record: [record[artifact]["target_identities"][0].__setitem__("sha256", "0" * 64) for artifact in ("payload", "index")], "target_identity_changed"),
            ("investigate mutation authority", "investigate", lambda record: record["payload"].__setitem__("proposed_action", "Delete the source after inspection."), "investigate_source_mutation_authorized"),
        ]
        for label, cleanup_type, mutate, expected_code in refusal_mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmpdir:
                fixture = self.workspace(tmpdir)
                record = fixture.add_ticket("WC-001", cleanup_type)
                mutate(record)
                fixture.write_files()
                before = tree_snapshot(fixture.root)
                result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
                report = result.reports[0]
                self.assertIn(report.classification, {"refused", "failed"}, result.to_dict())
                self.assertEqual(report.code, expected_code, result.to_dict())
                self.assertEqual(tree_snapshot(fixture.root), before)

    def test_criterion_3_dry_run_matches_execution_readiness_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            for number, cleanup_type in enumerate(SUPPORTED_TYPES, start=1):
                fixture.add_ticket(f"WC-{number:03d}", cleanup_type)
            fixture.write_files()
            before = tree_snapshot(fixture.root)

            dry_run = execute_cleanup_ticket.execute(fixture.root, dry_run=True)

            self.assertTrue(dry_run.passed, dry_run.to_dict())
            self.assertEqual(dry_run.readiness["executable"], [f"WC-{number:03d}" for number in range(1, 7)])
            self.assertEqual([report.classification for report in dry_run.reports], ["dry_run"] * 6)
            self.assertEqual(tree_snapshot(fixture.root), before)

            execution = execute_cleanup_ticket.execute(fixture.root)
            self.assertTrue(execution.passed, execution.to_dict())
            self.assertEqual(execution.readiness, dry_run.readiness)

    def test_criterion_4_scope_boundaries_and_allowlists_hold(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "cross_link")
            fixture.write_files()
            source = fixture.root / record["source"]
            source.write_text(source.read_text(encoding="utf-8") + "unapproved concurrent edit\n", encoding="utf-8")
            before = tree_snapshot(fixture.root)
            refused = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assert_code(refused, "unrelated_user_change_detected", "WC-001")
            self.assertEqual(tree_snapshot(fixture.root), before)

        for escape_kind in ("parent", "symlink"):
            with self.subTest(escape_kind=escape_kind), tempfile.TemporaryDirectory() as tmpdir:
                fixture = self.workspace(tmpdir)
                record = fixture.add_ticket("WC-001", "keep")
                fixture.write_files()
                outside = Path(tmpdir) / "outside.md"
                outside.write_text("outside\n", encoding="utf-8")
                if escape_kind == "parent":
                    escaped = "../outside.md"
                else:
                    escaped = "notes/escape.md"
                    link = fixture.root / escaped
                    link.symlink_to(outside)
                for artifact in (record["index"], record["frontmatter"], record["payload"]):
                    artifact["affected_paths"] = [escaped]
                record["payload"]["evidence"] = [{"path": escaped}]
                record["payload"]["acceptance_checks"][0]["path"] = escaped
                record["index"]["acceptance_checks"] = deepcopy(record["payload"]["acceptance_checks"])
                fixture.write_controls()
                before = tree_snapshot(fixture.root)
                result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
                report = result.reports[0]
                self.assertIn("workspace_escape", report.code, result.to_dict())
                self.assertEqual(tree_snapshot(fixture.root), before)

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "mark_stale")
            fixture.write_files()
            neighbor = fixture.root / "notes" / "neighbor.md"
            neighbor.write_text("neighbor\n", encoding="utf-8")
            protected = {
                "neighbor": digest(neighbor),
                "unrelated": digest(fixture.root / "notes/unrelated.md"),
                "synthesis": digest(fixture.root / "WORKSPACE_SYNTHESIS.md"),
            }
            before_records = execute_cleanup_ticket.update_cleanup_lifecycle._semantic_snapshot(
                execute_cleanup_ticket.update_cleanup_lifecycle._load_records(fixture.root, "WC-001")
            )

            result = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            after_records = execute_cleanup_ticket.update_cleanup_lifecycle._load_records(fixture.root, "WC-001")

            self.assertTrue(result.passed, result.to_dict())
            self.assertEqual(digest(neighbor), protected["neighbor"])
            self.assertEqual(digest(fixture.root / "notes/unrelated.md"), protected["unrelated"])
            self.assertEqual(digest(fixture.root / "WORKSPACE_SYNTHESIS.md"), protected["synthesis"])
            self.assertEqual(execute_cleanup_ticket.update_cleanup_lifecycle._semantic_snapshot(after_records), before_records)
            self.assertEqual(
                set(result.reports[0].changed_control_artifacts),
                {"WORKSPACE_CLEANUP_PLAN.md", record["index"]["path"]},
            )

    def test_criterion_5_batch_order_frontier_idempotency_and_error_modes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-003", "keep")
            fixture.add_ticket("WC-002", "keep", prerequisites=["WC-001"])
            fixture.add_ticket("WC-001", "keep")
            fixture.write_files()
            ordered = execute_cleanup_ticket.execute(fixture.root)
            self.assertTrue(ordered.passed, ordered.to_dict())
            self.assertEqual([report.ticket_id for report in ordered.reports], ["WC-003", "WC-001", "WC-002"])

            rerun = execute_cleanup_ticket.execute(fixture.root)
            self.assertTrue(rerun.passed, rerun.to_dict())
            self.assertEqual(rerun.summary()["skipped"], ["WC-003", "WC-002", "WC-001"])
            self.assertEqual(rerun.summary()["changed"], [])

        def partial_write_then_fail(path: Path, text: str) -> None:
            path.write_text(text, encoding="utf-8")
            raise OSError("injected mutation interruption")

        for continue_on_error in (False, True):
            with self.subTest(continue_on_error=continue_on_error), tempfile.TemporaryDirectory() as tmpdir:
                fixture = self.workspace(tmpdir)
                fixture.add_ticket("WC-001", "cross_link")
                fixture.add_ticket("WC-002", "keep", prerequisites=["WC-001"])
                fixture.add_ticket("WC-003", "keep")
                fixture.write_files()

                result = execute_cleanup_ticket.execute(
                    fixture.root,
                    continue_on_error=continue_on_error,
                    write_text=partial_write_then_fail,
                )

                self.assertFalse(result.passed)
                self.assertEqual(result.reports[0].classification, "failed")
                self.assertTrue(result.reports[0].durable_failure_recorded)
                if continue_on_error:
                    self.assertEqual(
                        [(report.ticket_id, report.classification) for report in result.reports],
                        [("WC-001", "failed"), ("WC-002", "refused"), ("WC-003", "executed")],
                    )
                    self.assertEqual(result.remaining_approved, ["WC-001", "WC-002"])
                else:
                    self.assertEqual([report.ticket_id for report in result.reports], ["WC-001"])
                    self.assertEqual(result.remaining_approved, ["WC-001", "WC-002", "WC-003"])

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            refused = fixture.add_ticket("WC-001", "keep")
            refused["payload"]["blocking_questions"] = ["Resolve first"]
            fixture.add_ticket("WC-002", "keep")
            fixture.write_files()
            continued = execute_cleanup_ticket.execute(fixture.root, continue_on_error=True)
            self.assertEqual(
                [(report.ticket_id, report.classification) for report in continued.reports],
                [("WC-001", "refused"), ("WC-002", "executed")],
                continued.to_dict(),
            )

    def test_criterion_6_failure_records_and_lifecycle_recovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "keep")
            record["payload"]["blocking_questions"] = ["pre-mutation refusal"]
            fixture.write_files()
            before = tree_snapshot(fixture.root)
            refused = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assertEqual(refused.reports[0].classification, "refused")
            self.assertEqual(tree_snapshot(fixture.root), before)

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "cross_link")
            fixture.write_files()

            def fail_without_write(path: Path, text: str) -> None:
                raise OSError("injected write failure")

            failed = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"], write_text=fail_without_write)
            self.assertEqual(failed.reports[0].classification, "failed")
            self.assertFalse(failed.reports[0].durable_failure_recorded)
            self.assertEqual(
                execute_cleanup_ticket.update_cleanup_lifecycle.validate_lifecycle(fixture.root, "WC-001").lifecycle_state,
                "approved",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "cross_link")
            record["payload"]["acceptance_checks"][0]["literal"] = "literal that execution cannot produce"
            record["index"]["acceptance_checks"] = deepcopy(record["payload"]["acceptance_checks"])
            fixture.write_files()
            acceptance = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assertEqual(acceptance.reports[0].code, "acceptance_validation_failed")
            self.assertTrue(acceptance.reports[0].durable_failure_recorded)
            self.assertEqual(
                execute_cleanup_ticket.update_cleanup_lifecycle.validate_lifecycle(fixture.root, "WC-001").lifecycle_state,
                "post_mutation_failed",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "mark_stale")
            fixture.write_files()
            calls = 0

            def lifecycle_update(root: Path, ticket_id: str, **kwargs: Any) -> Any:
                nonlocal calls
                if kwargs["outcome"] != "passed":
                    return execute_cleanup_ticket.update_cleanup_lifecycle.update_lifecycle(root, ticket_id, **kwargs)

                def fail_second(staged: Path, destination: Path) -> None:
                    nonlocal calls
                    calls += 1
                    if calls == 2:
                        raise OSError("injected lifecycle interruption")
                    execute_cleanup_ticket.update_cleanup_lifecycle._replace_file(staged, destination)

                return execute_cleanup_ticket.update_cleanup_lifecycle.update_lifecycle(
                    root,
                    ticket_id,
                    replace_file=fail_second,
                    **kwargs,
                )

            interrupted = execute_cleanup_ticket.execute(
                fixture.root,
                ticket_ids=["WC-001"],
                lifecycle_update=lifecycle_update,
            )
            self.assertEqual(interrupted.reports[0].code, "lifecycle_update_interrupted_consistency_restored")
            self.assertTrue(interrupted.reports[0].durable_failure_recorded)
            self.assertEqual(
                execute_cleanup_ticket.update_cleanup_lifecycle.validate_lifecycle(fixture.root, "WC-001").lifecycle_state,
                "post_mutation_failed",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            record = fixture.add_ticket("WC-001", "keep")
            record["frontmatter"]["status"] = "executed"
            fixture.write_files()
            mismatch = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assert_code(mismatch, "lifecycle_state_mismatch", "WC-001")
            record["frontmatter"]["status"] = "approved"
            fixture.write_controls()
            recovered = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assertTrue(recovered.passed, recovered.to_dict())
            self.assertEqual(recovered.reports[0].classification, "executed")

    def test_criterion_7_result_and_json_response_are_complete(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "keep")
            fixture.add_ticket("WC-002", "keep", status="executed")
            fixture.add_ticket("WC-003", "keep")
            fixture.write_files()
            executed_record = fixture.records["WC-002"]
            for artifact in (executed_record["index"], executed_record["payload"]):
                artifact.update(
                    {
                        "execution_result": "passed",
                        "executed_actions": ["Previously kept the approved file."],
                        "post_execution_verification": executed_record["payload"]["acceptance_criteria"],
                    }
                )
            fixture.write_controls()

            def fail_first_ticket(root: Path, ticket_id: str, **kwargs: Any) -> Any:
                if ticket_id == "WC-001" and kwargs["outcome"] == "passed":
                    return execute_cleanup_ticket.update_cleanup_lifecycle.LifecycleResult(
                        workspace_root=str(root),
                        ticket_id=ticket_id,
                        operation="update:passed",
                        classification="update_failed",
                        code="injected_lifecycle_failure",
                        message="Injected response-matrix failure.",
                    )
                return execute_cleanup_ticket.update_cleanup_lifecycle.update_lifecycle(root, ticket_id, **kwargs)

            result = execute_cleanup_ticket.execute(
                fixture.root,
                continue_on_error=True,
                lifecycle_update=fail_first_ticket,
            )
            payload = result.to_dict()
            summary = payload["summary"]
            self.assertEqual(
                set(summary),
                {"executed", "changed", "skipped", "refused", "failed", "dry_run", "remaining_approved", "next_action"},
            )
            self.assertEqual(summary["executed"], ["WC-003"])
            self.assertEqual(summary["skipped"], ["WC-002"])
            self.assertEqual(summary["failed"], ["WC-001"])
            self.assertEqual(summary["refused"], [])
            self.assertIn("WC-001", summary["remaining_approved"])
            self.assertTrue(summary["changed"])
            self.assertIn("Resolve refused or failed tickets", summary["next_action"])

            cli = subprocess.run(
                [sys.executable, str(SCRIPT), str(fixture.root), "--dry-run", "--json"],
                text=True,
                capture_output=True,
                check=False,
            )
            cli_payload = json.loads(cli.stdout)
            self.assertIn("fatal_refusals", cli_payload)
            self.assertIn("readiness", cli_payload)
            self.assertIn("tickets", cli_payload)
            self.assertIn("summary", cli_payload)

    def test_criterion_8_consumers_can_classify_durable_states_and_next_frontier(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            fixture.add_ticket("WC-001", "keep")
            fixture.add_ticket("WC-002", "keep", prerequisites=["WC-001"])
            failed_record = fixture.add_ticket("WC-003", "keep")
            fixture.add_ticket("WC-004", "keep", status="proposed", execution_approved=False)
            fixture.add_ticket("WC-005", "keep", status="rejected", execution_approved=False)
            for artifact in (failed_record["index"], failed_record["payload"]):
                artifact.update(
                    {
                        "execution_result": "post_mutation_failed",
                        "changed_paths": [failed_record["source"]],
                        "failed_acceptance_criteria": [failed_record["payload"]["acceptance_criteria"][0]],
                    }
                )
            fixture.write_files()
            executed = execute_cleanup_ticket.execute(fixture.root, ticket_ids=["WC-001"])
            self.assertTrue(executed.passed, executed.to_dict())

            snapshot = execute_cleanup_ticket.consumer_snapshot(fixture.root)
            self.assertEqual(snapshot["executed"], ["WC-001"])
            self.assertEqual(snapshot["skipped"], ["WC-001"])
            self.assertEqual(snapshot["approved_remaining"], ["WC-002", "WC-003"])
            self.assertEqual(snapshot["post_mutation_failed"], ["WC-003"])
            self.assertEqual(snapshot["proposed"], ["WC-004"])
            self.assertEqual(snapshot["rejected"], ["WC-005"])
            self.assertEqual(snapshot["next_frontier"], ["WC-002", "WC-003"])

            fixture.records["WC-002"]["frontmatter"]["status"] = "executed"
            fixture.write_controls()
            mismatch = execute_cleanup_ticket.consumer_snapshot(fixture.root)
            self.assertEqual(mismatch["refused"], ["WC-002"])
            self.assertEqual(mismatch["next_frontier"], [])

    def test_criterion_9_execution_creates_no_unapproved_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.workspace(tmpdir)
            for number, cleanup_type in enumerate(SUPPORTED_TYPES, start=1):
                fixture.add_ticket(f"WC-{number:03d}", cleanup_type)
            fixture.write_files()
            before_paths = set(tree_snapshot(fixture.root))
            ticket_paths = {record["index"]["path"] for record in fixture.records.values()}

            result = execute_cleanup_ticket.execute(fixture.root)

            self.assertTrue(result.passed, result.to_dict())
            after_paths = set(tree_snapshot(fixture.root))
            deleted = {fixture.records["WC-005"]["source"]}
            self.assertEqual(after_paths, before_paths - deleted)
            self.assertEqual({path.relative_to(fixture.root).as_posix() for path in (fixture.root / "tickets").iterdir()}, ticket_paths)
            forbidden = {
                "WORKSPACE_CLEANUP_MANIFEST.md",
                ".cleanup-execution",
                ".workspace-cleanup",
                "cleanup-audit.log",
            }
            self.assertTrue(forbidden.isdisjoint(after_paths))
            self.assertTrue((fixture.root / "WORKSPACE_CLEANUP_PLAN.md").is_file())
            self.assertTrue((fixture.root / "WORKSPACE_SYNTHESIS.md").is_file())


if __name__ == "__main__":
    unittest.main()
