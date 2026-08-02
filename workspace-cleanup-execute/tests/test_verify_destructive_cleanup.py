#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "verify_destructive_cleanup.py"
PREFLIGHT_SCRIPT = SKILL_DIR / "scripts" / "preflight_cleanup_execution.py"
LIFECYCLE_SCRIPT = SKILL_DIR / "scripts" / "update_cleanup_lifecycle.py"

spec = importlib.util.spec_from_file_location("verify_destructive_cleanup", SCRIPT)
verify_destructive_cleanup = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
sys.modules[spec.name] = verify_destructive_cleanup
spec.loader.exec_module(verify_destructive_cleanup)


def fenced_yaml(value: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class CleanupFixture:
    def __init__(self, root: Path, *, cleanup_type: str = "delete_candidate") -> None:
        self.root = root
        self.cleanup_type = cleanup_type
        self.ticket_id = "WC-001"
        self.target_content = "# Old note\nApproved content to recover.\n"
        self.literal = "Approved content to recover."
        self.ticket_path = root / "tickets" / (
            "WC-001-consolidate.md" if cleanup_type == "consolidate" else "WC-001-delete-candidate.md"
        )
        self.target_path = root / "notes" / "old.md"
        self.survivor_path = root / "notes" / "current.md"
        self.recovery_path = root / "recovery" / "old.md"
        self.plan_path = root / "WORKSPACE_CLEANUP_PLAN.md"
        affected_paths = (
            ["notes/old.md", "notes/current.md"]
            if cleanup_type == "consolidate"
            else ["notes/old.md"]
        )
        common = {
            "ticket_id": self.ticket_id,
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "cleanup_type": cleanup_type,
            "affected_paths": affected_paths,
        }
        self.frontmatter: dict[str, Any] = {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            **common,
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
        }
        self.payload: dict[str, Any] = {
            **common,
            "evidence": [{"path": "notes/old.md", "locator": self.literal}],
            "proposed_action": "Perform only the approved cleanup action.",
            "acceptance_criteria": [
                "Approved preserved material and source handling are verified.",
                "Approved deletion targets are absent when deletion is authorized.",
            ],
            "rollback_notes": ["Restore notes/old.md with the verified recovery mechanism."],
            "blocking_questions": [],
            "prerequisites": [],
            "source_synthesis": str(root / "WORKSPACE_SYNTHESIS.md"),
            "source_plan": str(self.plan_path),
        }
        self.index: dict[str, Any] = {
            **common,
            "path": self.ticket_path.relative_to(root).as_posix(),
            "prerequisites": [],
        }
        if cleanup_type == "consolidate":
            consolidation = {
                "overlap_class": "bloating",
                "survivor_target": "notes/current.md",
                "source_paths": ["notes/old.md"],
                "preserve_requirements": ["Preserve the approved recovery sentence."],
                "source_handling": [{"path": "notes/old.md", "action": "cross_link"}],
                "source_identities": [
                    {
                        "path": "notes/old.md",
                        "kind": "file",
                        "sha256": sha256_text(self.target_content),
                    }
                ],
                "preservation_checks": [
                    {
                        "requirement": "Preserve the approved recovery sentence.",
                        "source_path": "notes/old.md",
                        "literal": self.literal,
                    }
                ],
            }
            self.payload.update(consolidation)
            self.index.update(consolidation)
        else:
            self.add_deletion_authority()

    def add_deletion_authority(self, *, recovery: dict[str, Any] | None = None) -> None:
        deletion = {
            "superseded_by": ["notes/current.md"],
            "safe_recovery_path": "Restore the exact approved content using the structured recovery evidence.",
            "deletion_rationale": "superseded",
            "target_identities": [
                {
                    "path": "notes/old.md",
                    "kind": "file",
                    "sha256": sha256_text(self.target_content),
                }
            ],
            "recovery_verification": recovery
            or {
                "mechanism": "archive",
                "copies": [
                    {
                        "target": "notes/old.md",
                        "recovery_path": "recovery/old.md",
                    }
                ],
            },
        }
        self.payload.update(deletion)
        self.index.update(deletion)

    def set_source_action(self, action: str) -> None:
        handling = [{"path": "notes/old.md", "action": action}]
        self.payload["source_handling"] = handling
        self.index["source_handling"] = handling

    def prepare_files(self, *, survivor_has_literal: bool = True) -> None:
        for directory in ("tickets", "notes", "recovery", "scripts"):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        self.target_path.write_text(self.target_content, encoding="utf-8")
        survivor = "# Current note\n"
        if survivor_has_literal:
            survivor += self.literal + "\n"
        self.survivor_path.write_text(survivor, encoding="utf-8")
        self.recovery_path.write_text(self.target_content, encoding="utf-8")
        (self.root / "WORKSPACE_SYNTHESIS.md").write_text("generated support\n", encoding="utf-8")

    def write_controls(self) -> None:
        plan_frontmatter = {
            "artifact_type": "workspace_cleanup_plan",
            "schema_version": "1.0",
            "workspace_root": str(self.root),
            "source_synthesis": str(self.root / "WORKSPACE_SYNTHESIS.md"),
            "ticket_directory": str(self.root / "tickets"),
        }
        self.plan_path.write_text(
            "\n".join(
                [
                    "---",
                    yaml.safe_dump(plan_frontmatter, sort_keys=False).strip(),
                    "---",
                    "",
                    "# Workspace Cleanup Plan",
                    "",
                    "## Proposed Cleanup Tickets",
                    "",
                    fenced_yaml({"tickets": [self.index]}),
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
                    f"# {self.ticket_id}",
                    "",
                    fenced_yaml(self.payload),
                    "",
                ]
            ),
            encoding="utf-8",
        )

    def write(self, *, survivor_has_literal: bool = True) -> None:
        self.prepare_files(survivor_has_literal=survivor_has_literal)
        self.write_controls()


class VerifyDestructiveCleanupTest(unittest.TestCase):
    def make_fixture(self, tmpdir: str, *, cleanup_type: str = "delete_candidate") -> CleanupFixture:
        return CleanupFixture(Path(tmpdir) / "workspace", cleanup_type=cleanup_type)

    def assert_result_issue(self, result, code: str) -> None:
        self.assertIn(code, result.issue_codes, result.to_dict())
        self.assertFalse(result.passed)

    def test_archive_backup_and_regeneration_have_concrete_success_rules(self):
        recoveries = {
            "archive": {
                "mechanism": "archive",
                "copies": [{"target": "notes/old.md", "recovery_path": "recovery/old.md"}],
            },
            "backup": {
                "mechanism": "backup",
                "copies": [{"target": "notes/old.md", "recovery_path": "recovery/old.md"}],
            },
            "regeneration": {
                "mechanism": "regeneration",
                "working_directory": ".",
                "expected_outputs": ["notes/old.md"],
                "command": ["python3", "scripts/regenerate.py", "--output", "notes/old.md"],
            },
        }
        for mechanism, recovery in recoveries.items():
            with self.subTest(mechanism=mechanism), tempfile.TemporaryDirectory() as tmpdir:
                fixture = self.make_fixture(tmpdir)
                fixture.add_deletion_authority(recovery=recovery)
                fixture.write()
                (fixture.root / "scripts" / "regenerate.py").write_text("# available procedure\n", encoding="utf-8")

                cli = subprocess.run(
                    [
                        sys.executable,
                        str(PREFLIGHT_SCRIPT),
                        str(fixture.root),
                        "--ticket",
                        fixture.ticket_id,
                        "--json",
                    ],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                result = verify_destructive_cleanup.verify_ticket(
                    fixture.root,
                    fixture.ticket_id,
                    phase="before-delete",
                )

                self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
                self.assertEqual(json.loads(cli.stdout)["summary"]["executable"], [fixture.ticket_id])
                self.assertTrue(result.passed, result.to_dict())

    def test_version_history_proves_exact_target_blob_at_full_commit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.prepare_files()
            subprocess.run(["git", "init", "-q", str(fixture.root)], check=True)
            subprocess.run(["git", "-C", str(fixture.root), "add", "notes/old.md"], check=True)
            commit_environment = os.environ.copy()
            commit_environment.update(
                {
                    "GIT_AUTHOR_NAME": "Cleanup Test",
                    "GIT_AUTHOR_EMAIL": "cleanup@example.test",
                    "GIT_COMMITTER_NAME": "Cleanup Test",
                    "GIT_COMMITTER_EMAIL": "cleanup@example.test",
                }
            )
            subprocess.run(
                ["git", "-C", str(fixture.root), "commit", "-q", "-m", "recovery fixture"],
                check=True,
                env=commit_environment,
            )
            revision = subprocess.run(
                ["git", "-C", str(fixture.root), "rev-parse", "HEAD"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            fixture.add_deletion_authority(
                recovery={
                    "mechanism": "version_history",
                    "repository": ".",
                    "revision": revision,
                }
            )
            fixture.write_controls()

            result = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="before-delete",
            )

            self.assertTrue(result.passed, result.to_dict())
            self.assertTrue(any("immutable Git commit" in check for check in result.checks))

    def test_unverified_text_or_unreadable_recovery_content_is_refused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.add_deletion_authority(recovery="git history")  # type: ignore[arg-type]
            fixture.write()

            textual = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="before-delete",
            )
            self.assert_result_issue(textual, "recovery_verification_invalid")
            self.assertTrue(fixture.target_path.exists())

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()
            fixture.recovery_path.write_text("different content\n", encoding="utf-8")

            mismatched = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="before-delete",
            )
            self.assert_result_issue(mismatched, "recovery_content_mismatch")
            self.assertTrue(fixture.target_path.exists())

    def test_changed_target_content_or_file_class_is_refused_without_deletion(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()
            fixture.target_path.write_text("changed after approval\n", encoding="utf-8")

            changed = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="execute-deletion",
            )
            self.assert_result_issue(changed, "target_identity_changed")
            self.assertTrue(fixture.target_path.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()
            fixture.target_path.unlink()
            fixture.target_path.mkdir()

            changed_class = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="execute-deletion",
            )
            self.assert_result_issue(changed_class, "target_identity_not_regular_file")
            self.assertTrue(fixture.target_path.is_dir())

    def test_consolidation_refuses_preservation_failure_before_source_handling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.write(survivor_has_literal=False)

            result = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="before-source-handling",
            )

            self.assert_result_issue(result, "preservation_not_in_survivor")
            self.assertTrue(fixture.target_path.exists())

    def test_consolidation_cannot_delete_implicitly_or_without_full_authority(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.set_source_action("delete")
            fixture.write()

            unauthorized = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="execute-deletion",
            )
            self.assert_result_issue(unauthorized, "consolidation_deletion_not_authorized")
            self.assertTrue(fixture.target_path.exists())

        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.write()
            before = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="before-source-handling",
            )
            self.assertTrue(before.passed, before.to_dict())
            fixture.target_path.unlink()

            post = verify_destructive_cleanup.verify_post_execution(fixture.root, fixture.ticket_id)
            self.assert_result_issue(post, "implicit_source_deletion")

    def test_consolidation_deletion_runs_only_with_complete_delete_candidate_authority(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.set_source_action("delete")
            fixture.add_deletion_authority()
            fixture.write()

            result = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="execute-deletion",
            )

            self.assertTrue(result.passed, result.to_dict())
            self.assertEqual(result.classification, "deleted")
            self.assertEqual(result.deleted_paths, ["notes/old.md"])
            self.assertFalse(fixture.target_path.exists())
            self.assertTrue(fixture.survivor_path.exists())

    def test_successful_safe_deletion_passes_post_checks_and_lifecycle_guard(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()

            execute_cli = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    str(fixture.root),
                    "--ticket",
                    fixture.ticket_id,
                    "--phase",
                    "execute-deletion",
                    "--json",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            execution = json.loads(execute_cli.stdout)
            post = verify_destructive_cleanup.verify_post_execution(fixture.root, fixture.ticket_id)
            lifecycle_command = [
                sys.executable,
                str(LIFECYCLE_SCRIPT),
                str(fixture.root),
                "--ticket",
                fixture.ticket_id,
                "--outcome",
                "passed",
                "--executed-action",
                "Deleted the approved target through the canonical safety verifier.",
            ]
            for criterion in fixture.payload["acceptance_criteria"]:
                lifecycle_command.extend(["--verified-criterion", criterion])
            lifecycle_command.append("--json")
            lifecycle_cli = subprocess.run(
                lifecycle_command,
                text=True,
                capture_output=True,
                check=False,
            )
            ticket_text = fixture.ticket_path.read_text(encoding="utf-8")

            self.assertEqual(execute_cli.returncode, 0, execute_cli.stdout + execute_cli.stderr)
            self.assertEqual(execution["classification"], "deleted")
            self.assertEqual(execution["deleted_paths"], ["notes/old.md"])
            self.assertFalse(fixture.target_path.exists())
            self.assertTrue(post.passed, post.to_dict())
            self.assertEqual(lifecycle_cli.returncode, 0, lifecycle_cli.stdout + lifecycle_cli.stderr)
            self.assertEqual(json.loads(lifecycle_cli.stdout)["lifecycle_state"], "passed")
            self.assertIn("rollback_notes:", ticket_text)
            self.assertIn("recovery_verification:", ticket_text)
            self.assertIn("safe_recovery_path:", ticket_text)

    def test_post_execution_refuses_when_rollback_information_is_removed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir)
            fixture.write()
            execution = verify_destructive_cleanup.verify_ticket(
                fixture.root,
                fixture.ticket_id,
                phase="execute-deletion",
            )
            self.assertTrue(execution.passed, execution.to_dict())
            del fixture.payload["rollback_notes"]
            fixture.write_controls()

            post = verify_destructive_cleanup.verify_post_execution(fixture.root, fixture.ticket_id)

            self.assert_result_issue(post, "rollback_notes_missing_after_execution")

    def test_lifecycle_refuses_destructive_completion_when_post_checks_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture = self.make_fixture(tmpdir, cleanup_type="consolidate")
            fixture.write(survivor_has_literal=False)
            command = [
                sys.executable,
                str(LIFECYCLE_SCRIPT),
                str(fixture.root),
                "--ticket",
                fixture.ticket_id,
                "--outcome",
                "passed",
                "--executed-action",
                "Claimed completion must be refused.",
            ]
            for criterion in fixture.payload["acceptance_criteria"]:
                command.extend(["--verified-criterion", criterion])
            command.append("--json")

            lifecycle_cli = subprocess.run(command, text=True, capture_output=True, check=False)
            result = json.loads(lifecycle_cli.stdout)

            self.assertEqual(lifecycle_cli.returncode, 1, lifecycle_cli.stdout + lifecycle_cli.stderr)
            self.assertEqual(result["classification"], "refused")
            self.assertEqual(result["code"], "preservation_not_in_survivor")
            self.assertIn("status: approved", fixture.ticket_path.read_text(encoding="utf-8"))

    def test_skill_contract_wires_all_destructive_phases_and_forbids_ad_hoc_delete(self):
        skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("scripts/verify_destructive_cleanup.py", skill_text)
        self.assertIn("--phase before-source-handling", skill_text)
        self.assertIn("--phase execute-deletion", skill_text)
        self.assertIn("--phase post-execution", skill_text)
        self.assertIn("Never delete an approved cleanup target with `rm`", skill_text)
        self.assertIn("target_identities", skill_text)
        self.assertIn("recovery_verification", skill_text)
        self.assertIn("preservation_checks", skill_text)


if __name__ == "__main__":
    unittest.main()
