#!/usr/bin/env python3
"""Execute the complete approved workspace-cleanup ticket contract.

The orchestrator deliberately delegates authority checks, lifecycle writes, and
deletion to their canonical modules.  Its own mutation surface is limited to
deterministic UTF-8 append operations that are present, byte-for-byte, in both
the root plan and selected ticket.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import preflight_cleanup_execution
import update_cleanup_lifecycle
import verify_destructive_cleanup


SUPPORTED_TYPES = {
    "keep",
    "cross_link",
    "mark_stale",
    "consolidate",
    "delete_candidate",
    "investigate",
}
READ_ONLY_TYPES = {"keep", "investigate"}
TEXT_MUTATION_TYPES = {"cross_link", "mark_stale"}
DESTRUCTIVE_TYPES = {"consolidate", "delete_candidate"}
TEXT_EDIT_ACTIONS = {"cross_link", "mark_stale"}
ACCEPTANCE_CHECKS = {
    "contains",
    "absent",
    "exists",
    "unchanged",
    "inspected",
    "lifecycle_update",
    "destructive_postcheck",
}
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


@dataclass
class ExecutionReport:
    ticket_id: str
    classification: str
    cleanup_type: str | None = None
    code: str | None = None
    message: str | None = None
    changed_paths: list[str] = field(default_factory=list)
    changed_control_artifacts: list[str] = field(default_factory=list)
    deleted_paths: list[str] = field(default_factory=list)
    source_files_verified: list[str] = field(default_factory=list)
    failed_criteria: list[str] = field(default_factory=list)
    durable_failure_recorded: bool = False


@dataclass
class ExecutionResult:
    workspace_root: str
    mode: str
    continue_on_error: bool = False
    reports: list[ExecutionReport] = field(default_factory=list)
    fatal_refusals: list[dict[str, str]] = field(default_factory=list)
    readiness: dict[str, list[str]] = field(
        default_factory=lambda: {"executable": [], "skipped": [], "refused": []}
    )
    remaining_approved: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.fatal_refusals and all(
            report.classification in {"executed", "skipped", "dry_run"}
            for report in self.reports
        )

    def summary(self) -> dict[str, Any]:
        def ids(classification: str) -> list[str]:
            return [report.ticket_id for report in self.reports if report.classification == classification]

        changed: list[str] = []
        for report in self.reports:
            for path in report.changed_paths + report.changed_control_artifacts:
                if path not in changed:
                    changed.append(path)
        executed = ids("executed")
        skipped = ids("skipped")
        refused = ids("refused")
        failed = ids("failed")
        dry_run = ids("dry_run")
        if self.mode == "dry-run" and dry_run:
            next_action = "Run without --dry-run to execute the ready tickets."
        elif refused or failed:
            next_action = "Resolve refused or failed tickets before rerunning."
            if self.remaining_approved:
                next_action += " Remaining approved: " + ", ".join(self.remaining_approved) + "."
        elif self.remaining_approved:
            next_action = "Execute remaining approved tickets: " + ", ".join(self.remaining_approved) + "."
        else:
            next_action = "No approved tickets remain."
        return {
            "executed": executed,
            "changed": changed,
            "skipped": skipped,
            "refused": refused,
            "failed": failed,
            "dry_run": dry_run,
            "remaining_approved": self.remaining_approved,
            "next_action": next_action,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_root": self.workspace_root,
            "mode": self.mode,
            "continue_on_error": self.continue_on_error,
            "passed": self.passed,
            "fatal_refusals": self.fatal_refusals,
            "readiness": self.readiness,
            "tickets": [asdict(report) for report in self.reports],
            "summary": self.summary(),
        }


@dataclass(frozen=True)
class PreparedTicket:
    cleanup_type: str
    content_edits: list[dict[str, str]]
    acceptance_checks: list[dict[str, str]]
    survivor_identity: dict[str, str] | None


class ExecutionFailure(Exception):
    def __init__(self, code: str, message: str, *, classification: str = "failed") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.classification = classification


def _sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _evidence_paths(payload: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for item in payload.get("evidence", []):
        if isinstance(item, str):
            paths.append(item)
        elif isinstance(item, dict) and isinstance(item.get("path"), str):
            paths.append(item["path"])
    return paths


def _canonical(
    root: Path,
    raw_path: Any,
    *,
    require_exists: bool,
    field_name: str,
) -> str:
    canonical, path_refusal = preflight_cleanup_execution.canonical_path(
        root,
        raw_path,
        require_exists=require_exists,
        field_name=field_name,
    )
    if path_refusal or canonical is None:
        raise ExecutionFailure(
            path_refusal.code if path_refusal else f"{field_name}_invalid",
            path_refusal.message if path_refusal else f"Invalid {field_name} path {raw_path!r}.",
            classification="refused",
        )
    return canonical


def _direct_regular_file(root: Path, raw_path: Any, *, field_name: str) -> tuple[str, Path]:
    canonical = _canonical(root, raw_path, require_exists=True, field_name=field_name)
    candidate = Path(raw_path).expanduser()
    lexical = candidate if candidate.is_absolute() else root / candidate
    path = root / canonical
    if lexical.is_symlink() or lexical.resolve(strict=False) != path.resolve(strict=False):
        raise ExecutionFailure(
            f"{field_name}_symlink",
            f"{field_name} {raw_path!r} must be a direct path, not a symlinked path.",
            classification="refused",
        )
    if not path.is_file():
        raise ExecutionFailure(
            f"{field_name}_not_regular_file",
            f"{field_name} {canonical!r} is not a regular file.",
            classification="refused",
        )
    return canonical, path


def _scope_paths(root: Path, payload: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for raw_path in list(payload.get("affected_paths", [])) + _evidence_paths(payload):
        canonical = _canonical(root, raw_path, require_exists=False, field_name="approved_read_path")
        if canonical not in paths:
            paths.append(canonical)
    return paths


def _scope_snapshot(root: Path, payload: dict[str, Any]) -> dict[str, str | None]:
    snapshot: dict[str, str | None] = {}
    for canonical in _scope_paths(root, payload):
        path = root / canonical
        if path.is_symlink():
            raise ExecutionFailure(
                "approved_read_path_symlink",
                f"Approved path {canonical!r} is a symlink; execution requires a direct path.",
                classification="refused",
            )
        if not path.exists():
            snapshot[canonical] = None
        elif not path.is_file():
            raise ExecutionFailure(
                "approved_read_path_not_regular_file",
                f"Approved path {canonical!r} is not a regular file.",
                classification="refused",
            )
        else:
            snapshot[canonical] = _sha256_path(path)
    return snapshot


def _changed_since(root: Path, before: dict[str, str | None]) -> list[str]:
    changed: list[str] = []
    for canonical, old_digest in before.items():
        path = root / canonical
        if not path.exists() or not path.is_file() or path.is_symlink():
            new_digest = None
        else:
            new_digest = _sha256_path(path)
        if new_digest != old_digest:
            changed.append(canonical)
    return changed


def _investigation_findings(digests: dict[str, str | None]) -> list[str]:
    return [
        f"Inspected approved read-only path {path}; sha256={digest}."
        for path, digest in sorted(digests.items())
        if digest is not None
    ]


def _require_plan_ticket_parity(records: Any, field_name: str, *, required: bool) -> Any:
    in_plan = field_name in records.ticket_index
    in_ticket = field_name in records.ticket_payload
    if not in_plan and not in_ticket and not required:
        return None
    if not in_plan or not in_ticket:
        raise ExecutionFailure(
            f"{field_name}_incomplete",
            f"{field_name} must be present in both the plan index and ticket payload.",
            classification="refused",
        )
    if records.ticket_index[field_name] != records.ticket_payload[field_name]:
        raise ExecutionFailure(
            f"{field_name}_mismatch",
            f"{field_name} differs between the plan index and ticket payload.",
            classification="refused",
        )
    return records.ticket_payload[field_name]


def _prepare_content_edits(root: Path, records: Any, cleanup_type: str) -> list[dict[str, str]]:
    required = cleanup_type in TEXT_MUTATION_TYPES
    raw_edits = _require_plan_ticket_parity(records, "content_edits", required=required)
    if raw_edits is None:
        raw_edits = []
    if not isinstance(raw_edits, list) or (required and not raw_edits):
        raise ExecutionFailure(
            "content_edits_invalid",
            "content_edits must be a non-empty list for cross_link and mark_stale tickets.",
            classification="refused",
        )

    affected = {
        _canonical(root, item, require_exists=True, field_name="affected_paths")
        for item in records.ticket_payload.get("affected_paths", [])
    }
    survivor = None
    source_actions: dict[str, str] = {}
    if cleanup_type == "consolidate":
        survivor = _canonical(
            root,
            records.ticket_payload.get("survivor_target"),
            require_exists=True,
            field_name="survivor_target",
        )
        for item in records.ticket_payload.get("source_handling", []):
            if isinstance(item, dict) and isinstance(item.get("path"), str) and isinstance(item.get("action"), str):
                source_actions[_canonical(root, item["path"], require_exists=True, field_name="source_handling")] = item[
                    "action"
                ]

    edits: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    required_keys = {"path", "action", "literal", "reference_path", "expected_sha256"}
    for raw_edit in raw_edits:
        if not isinstance(raw_edit, dict) or set(raw_edit) != required_keys:
            raise ExecutionFailure(
                "content_edits_invalid",
                "Every content_edits entry must contain exactly path, action, literal, reference_path, and expected_sha256.",
                classification="refused",
            )
        path, path_obj = _direct_regular_file(root, raw_edit["path"], field_name="content_edit_path")
        reference, reference_obj = _direct_regular_file(
            root,
            raw_edit["reference_path"],
            field_name="content_edit_reference_path",
        )
        action = raw_edit["action"]
        literal = raw_edit["literal"]
        expected = raw_edit["expected_sha256"]
        if path in seen_paths:
            raise ExecutionFailure("content_edits_duplicate", f"content_edits repeats {path}.", classification="refused")
        seen_paths.add(path)
        if path not in affected:
            raise ExecutionFailure(
                "content_edit_outside_affected_paths",
                f"Content edit path {path} is outside affected_paths.",
                classification="refused",
            )
        if action not in TEXT_EDIT_ACTIONS or not isinstance(literal, str) or not literal.strip():
            raise ExecutionFailure(
                "content_edits_invalid",
                "Content edit action and literal must describe an approved cross_link or mark_stale append.",
                classification="refused",
            )
        if path == reference or reference not in literal:
            raise ExecutionFailure(
                "content_edit_reference_invalid",
                "Every content edit must reference a different readable workspace path and include its canonical path in the literal.",
                classification="refused",
            )
        if not reference_obj.is_file():
            raise ExecutionFailure(
                "content_edit_reference_not_file",
                f"Content edit reference {reference} is not a regular file.",
                classification="refused",
            )
        if not isinstance(expected, str) or SHA256_PATTERN.fullmatch(expected) is None:
            raise ExecutionFailure(
                "content_edit_identity_invalid",
                "Every content edit requires a 64-character lowercase expected_sha256.",
                classification="refused",
            )
        if _sha256_path(path_obj) != expected:
            raise ExecutionFailure(
                "unrelated_user_change_detected",
                f"Content edit target {path} no longer matches its approved SHA-256 identity.",
                classification="refused",
            )
        if cleanup_type in TEXT_MUTATION_TYPES and action != cleanup_type:
            raise ExecutionFailure(
                "content_edit_action_mismatch",
                f"A {cleanup_type} ticket may contain only {cleanup_type} content edits.",
                classification="refused",
            )
        if cleanup_type == "consolidate":
            if source_actions.get(path) != action:
                raise ExecutionFailure(
                    "content_edit_action_mismatch",
                    f"Consolidation content edit for {path} does not match source_handling.",
                    classification="refused",
                )
            if reference != survivor:
                raise ExecutionFailure(
                    "content_edit_reference_invalid",
                    "Consolidation source edits must reference the approved survivor_target.",
                    classification="refused",
                )
        edits.append(
            {
                "path": path,
                "action": action,
                "literal": literal,
                "reference_path": reference,
                "expected_sha256": expected,
            }
        )

    if cleanup_type == "consolidate":
        expected_edit_paths = {path for path, action in source_actions.items() if action in TEXT_EDIT_ACTIONS}
        if seen_paths != expected_edit_paths:
            raise ExecutionFailure(
                "content_edits_scope_mismatch",
                "Consolidation content_edits must cover exactly the cross_link and mark_stale source actions.",
                classification="refused",
            )
    elif cleanup_type not in TEXT_MUTATION_TYPES and edits:
        raise ExecutionFailure(
            "content_edits_unsupported",
            f"content_edits is not valid for cleanup_type {cleanup_type}.",
            classification="refused",
        )
    return edits


def _prepare_survivor_identity(root: Path, records: Any, cleanup_type: str) -> dict[str, str] | None:
    raw = _require_plan_ticket_parity(records, "survivor_identity", required=cleanup_type == "consolidate")
    if cleanup_type != "consolidate":
        if raw is not None:
            raise ExecutionFailure(
                "survivor_identity_unsupported",
                "survivor_identity is valid only for consolidate tickets.",
                classification="refused",
            )
        return None
    if not isinstance(raw, dict) or set(raw) != {"path", "kind", "sha256"} or raw.get("kind") != "file":
        raise ExecutionFailure(
            "survivor_identity_invalid",
            "survivor_identity must contain exactly path, kind: file, and sha256.",
            classification="refused",
        )
    canonical, path = _direct_regular_file(root, raw["path"], field_name="survivor_identity")
    survivor = _canonical(
        root,
        records.ticket_payload.get("survivor_target"),
        require_exists=True,
        field_name="survivor_target",
    )
    digest = raw.get("sha256")
    if canonical != survivor or not isinstance(digest, str) or SHA256_PATTERN.fullmatch(digest) is None:
        raise ExecutionFailure(
            "survivor_identity_invalid",
            "survivor_identity must identify the approved survivor_target with a lowercase SHA-256 digest.",
            classification="refused",
        )
    if _sha256_path(path) != digest:
        raise ExecutionFailure(
            "unrelated_user_change_detected",
            f"Survivor {canonical} no longer matches its approved SHA-256 identity.",
            classification="refused",
        )
    return {"path": canonical, "kind": "file", "sha256": digest}


def _prepare_acceptance_checks(root: Path, records: Any, cleanup_type: str) -> list[dict[str, str]]:
    raw_checks = _require_plan_ticket_parity(records, "acceptance_checks", required=True)
    criteria = records.ticket_payload.get("acceptance_criteria")
    if not isinstance(raw_checks, list) or not isinstance(criteria, list) or len(raw_checks) != len(criteria):
        raise ExecutionFailure(
            "acceptance_checks_invalid",
            "acceptance_checks must map every acceptance criterion exactly once and in ticket order.",
            classification="refused",
        )
    readable_scope = set(_scope_paths(root, records.ticket_payload))
    normalized: list[dict[str, str]] = []
    for position, (raw_check, criterion) in enumerate(zip(raw_checks, criteria)):
        if not isinstance(raw_check, dict) or raw_check.get("criterion") != criterion:
            raise ExecutionFailure(
                "acceptance_checks_invalid",
                f"Acceptance check {position + 1} does not match its approved criterion.",
                classification="refused",
            )
        check_type = raw_check.get("check")
        if check_type not in ACCEPTANCE_CHECKS:
            raise ExecutionFailure(
                "acceptance_check_unsupported",
                f"Unsupported acceptance check {check_type!r}.",
                classification="refused",
            )
        expected_keys = {"criterion", "check"}
        if check_type in {"contains", "unchanged"}:
            expected_keys |= {"path", "literal" if check_type == "contains" else "sha256"}
        elif check_type in {"absent", "exists", "inspected"}:
            expected_keys.add("path")
        if set(raw_check) != expected_keys:
            raise ExecutionFailure(
                "acceptance_checks_invalid",
                f"Acceptance check {position + 1} has unsupported or missing fields.",
                classification="refused",
            )
        item = {"criterion": criterion, "check": check_type}
        if "path" in raw_check:
            path = _canonical(
                root,
                raw_check["path"],
                require_exists=check_type not in {"absent"},
                field_name="acceptance_check_path",
            )
            if path not in readable_scope:
                raise ExecutionFailure(
                    "acceptance_check_outside_approved_scope",
                    f"Acceptance check path {path} is outside approved affected/evidence paths.",
                    classification="refused",
                )
            item["path"] = path
        if check_type == "contains":
            literal = raw_check["literal"]
            if not isinstance(literal, str) or not literal:
                raise ExecutionFailure(
                    "acceptance_checks_invalid",
                    "A contains acceptance check requires a non-empty literal.",
                    classification="refused",
                )
            item["literal"] = literal
        elif check_type == "unchanged":
            digest = raw_check["sha256"]
            if not isinstance(digest, str) or SHA256_PATTERN.fullmatch(digest) is None:
                raise ExecutionFailure(
                    "acceptance_checks_invalid",
                    "An unchanged acceptance check requires a lowercase SHA-256 digest.",
                    classification="refused",
                )
            item["sha256"] = digest
        elif check_type == "inspected" and cleanup_type != "investigate":
            raise ExecutionFailure(
                "acceptance_check_type_mismatch",
                "The inspected check is valid only for investigate tickets.",
                classification="refused",
            )
        elif check_type == "destructive_postcheck" and cleanup_type not in DESTRUCTIVE_TYPES:
            raise ExecutionFailure(
                "acceptance_check_type_mismatch",
                "The destructive_postcheck check is valid only for consolidate and delete_candidate tickets.",
                classification="refused",
            )
        normalized.append(item)
    return normalized


def _prepare_ticket(root: Path, records: Any) -> PreparedTicket:
    cleanup_type = records.ticket_payload.get("cleanup_type")
    if cleanup_type not in SUPPORTED_TYPES:
        raise ExecutionFailure(
            "cleanup_type_not_implemented",
            f"No executor exists for cleanup_type {cleanup_type!r}.",
            classification="refused",
        )
    return PreparedTicket(
        cleanup_type=cleanup_type,
        content_edits=_prepare_content_edits(root, records, cleanup_type),
        acceptance_checks=_prepare_acceptance_checks(root, records, cleanup_type),
        survivor_identity=_prepare_survivor_identity(root, records, cleanup_type),
    )


def _append_literal(text: str, literal: str) -> str:
    if literal in text:
        return text
    separator = "" if not text or text.endswith("\n") else "\n"
    return text + separator + literal + ("" if literal.endswith("\n") else "\n")


def _atomic_write(path: Path, text: str) -> None:
    staged = update_cleanup_lifecycle._stage_file(path, text)
    try:
        update_cleanup_lifecycle._replace_file(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def _apply_content_edits(
    root: Path,
    edits: list[dict[str, str]],
    *,
    write_text: Callable[[Path, str], None],
) -> list[str]:
    changed: list[str] = []
    for edit in edits:
        path = root / edit["path"]
        if _sha256_path(path) != edit["expected_sha256"]:
            raise ExecutionFailure(
                "unrelated_user_change_detected",
                f"Content edit target {edit['path']} changed immediately before mutation.",
                classification="refused",
            )
        try:
            before = path.read_text(encoding="utf-8")
            after = _append_literal(before, edit["literal"])
            if after != before:
                write_text(path, after)
                changed.append(edit["path"])
            if edit["literal"] not in path.read_text(encoding="utf-8"):
                raise ExecutionFailure(
                    "mutation_verification_failed",
                    f"Approved literal was not present after editing {edit['path']}.",
                )
        except ExecutionFailure:
            raise
        except (OSError, UnicodeError) as exc:
            raise ExecutionFailure("mutation_failed", f"Failed to update {edit['path']}: {exc}") from exc
    return changed


def _update_consolidation_survivor(
    root: Path,
    records: Any,
    survivor_identity: dict[str, str],
    *,
    write_text: Callable[[Path, str], None],
) -> list[str]:
    path = root / survivor_identity["path"]
    if _sha256_path(path) != survivor_identity["sha256"]:
        raise ExecutionFailure(
            "unrelated_user_change_detected",
            f"Survivor {survivor_identity['path']} changed immediately before mutation.",
            classification="refused",
        )
    try:
        before = path.read_text(encoding="utf-8")
        after = before
        for check in records.ticket_payload.get("preservation_checks", []):
            if not isinstance(check, dict) or not isinstance(check.get("literal"), str):
                raise ExecutionFailure(
                    "preservation_checks_invalid",
                    "Consolidation preservation_checks are not executable.",
                    classification="refused",
                )
            after = _append_literal(after, check["literal"])
        if after != before:
            write_text(path, after)
            return [survivor_identity["path"]]
        return []
    except ExecutionFailure:
        raise
    except (OSError, UnicodeError) as exc:
        raise ExecutionFailure("mutation_failed", f"Failed to update the consolidation survivor: {exc}") from exc


def _destructive_failure(result: Any, *, changed: bool) -> ExecutionFailure:
    issue = result.issues[0] if result.issues else None
    return ExecutionFailure(
        issue.code if issue else "destructive_verification_failed",
        issue.message if issue else "The canonical destructive verifier did not pass.",
        classification="failed" if changed or result.deleted_paths else "refused",
    )


def _perform_ticket(
    root: Path,
    ticket_id: str,
    records: Any,
    prepared: PreparedTicket,
    before: dict[str, str | None],
    *,
    write_text: Callable[[Path, str], None],
) -> tuple[list[str], list[str], list[str], bool, list[str], str]:
    cleanup_type = prepared.cleanup_type
    changed: list[str] = []
    deleted: list[str] = []
    findings: list[str] = []
    destructive_verified = False

    if cleanup_type == "keep":
        action = "Recorded the approved keep/protect decision without source-file mutation."
    elif cleanup_type == "investigate":
        findings = _investigation_findings(before)
        if not findings:
            raise ExecutionFailure(
                "investigation_scope_empty",
                "The approved investigation did not identify a readable file.",
                classification="refused",
            )
        action = "Completed the approved targeted read-only investigation without source cleanup."
    elif cleanup_type in TEXT_MUTATION_TYPES:
        changed.extend(_apply_content_edits(root, prepared.content_edits, write_text=write_text))
        action = f"Applied and verified {len(prepared.content_edits)} approved {cleanup_type} text edit(s)."
    elif cleanup_type == "consolidate":
        assert prepared.survivor_identity is not None
        changed.extend(
            _update_consolidation_survivor(
                root,
                records,
                prepared.survivor_identity,
                write_text=write_text,
            )
        )
        before_handling = verify_destructive_cleanup.verify_ticket(
            root,
            ticket_id,
            phase="before-source-handling",
        )
        if not before_handling.passed:
            raise _destructive_failure(before_handling, changed=bool(changed))
        if before_handling.deletion_targets:
            deletion = verify_destructive_cleanup.verify_ticket(root, ticket_id, phase="execute-deletion")
            deleted.extend(deletion.deleted_paths)
            if not deletion.passed:
                raise _destructive_failure(deletion, changed=bool(changed or deleted))
        changed.extend(_apply_content_edits(root, prepared.content_edits, write_text=write_text))
        post = verify_destructive_cleanup.verify_post_execution(root, ticket_id)
        if not post.passed:
            raise _destructive_failure(post, changed=bool(changed or deleted))
        destructive_verified = True
        action = "Consolidated approved material and applied only the explicit source-handling actions."
    else:
        deletion = verify_destructive_cleanup.verify_ticket(root, ticket_id, phase="execute-deletion")
        deleted.extend(deletion.deleted_paths)
        if not deletion.passed:
            raise _destructive_failure(deletion, changed=bool(deleted))
        post = verify_destructive_cleanup.verify_post_execution(root, ticket_id)
        if not post.passed:
            raise _destructive_failure(post, changed=bool(deleted))
        destructive_verified = True
        action = "Deleted only the approved targets through the canonical destructive verifier."

    verified_files = sorted(path for path, digest in before.items() if digest is not None)
    return changed, deleted, findings, destructive_verified, verified_files, action


def _validate_acceptance(
    root: Path,
    checks: list[dict[str, str]],
    *,
    inspected: set[str],
    destructive_verified: bool,
) -> list[str]:
    failed: list[str] = []
    for check in checks:
        check_type = check["check"]
        criterion = check["criterion"]
        try:
            if check_type == "contains":
                passed = check["literal"] in (root / check["path"]).read_text(encoding="utf-8")
            elif check_type == "absent":
                path = root / check["path"]
                passed = not path.exists() and not path.is_symlink()
            elif check_type == "exists":
                passed = (root / check["path"]).is_file()
            elif check_type == "unchanged":
                path = root / check["path"]
                passed = path.is_file() and not path.is_symlink() and _sha256_path(path) == check["sha256"]
            elif check_type == "inspected":
                passed = check["path"] in inspected
            elif check_type == "destructive_postcheck":
                passed = destructive_verified
            else:
                passed = True  # lifecycle_update is proved after the updater returns and parity validates.
        except (OSError, UnicodeError):
            passed = False
        if not passed:
            failed.append(criterion)
    return failed


def _record_post_mutation_failure(
    lifecycle_update: Callable[..., Any],
    root: Path,
    ticket_id: str,
    changed_paths: list[str],
    failed_criteria: list[str],
) -> tuple[bool, Any]:
    result = lifecycle_update(
        root,
        ticket_id,
        outcome="post_mutation_failed",
        changed_paths=changed_paths,
        failed_criteria=failed_criteria,
    )
    return result.passed and result.classification == "updated", result


def _remaining_approved(root: Path) -> list[str]:
    plan_path = root / preflight_cleanup_execution.PLAN_FILENAME
    if not plan_path.is_file():
        return []
    try:
        indexes, parse_refusal = preflight_cleanup_execution.parse_plan_ticket_index(
            plan_path.read_text(encoding="utf-8")
        )
    except OSError:
        return []
    if parse_refusal or indexes is None:
        return []
    return [
        item["ticket_id"]
        for item in indexes
        if isinstance(item, dict)
        and isinstance(item.get("ticket_id"), str)
        and item.get("status") == "approved"
        and item.get("execution_approved") is True
        and item.get("included_in_current_plan") is True
    ]


def consumer_snapshot(workspace_root: Path) -> dict[str, list[str]]:
    """Classify durable states and the next safe frontier from control artifacts only."""

    root = workspace_root.expanduser().resolve(strict=False)
    state = {
        "executed": [],
        "approved_remaining": [],
        "post_mutation_failed": [],
        "proposed": [],
        "rejected": [],
        "skipped": [],
        "refused": [],
        "next_frontier": [],
    }
    plan_path = root / preflight_cleanup_execution.PLAN_FILENAME
    if not plan_path.is_file():
        state["refused"].append("<plan_missing>")
        return state
    try:
        indexes, parse_refusal = preflight_cleanup_execution.parse_plan_ticket_index(
            plan_path.read_text(encoding="utf-8")
        )
    except OSError:
        state["refused"].append("<plan_unreadable>")
        return state
    if parse_refusal or indexes is None:
        state["refused"].append("<plan_malformed>")
        return state
    for item in indexes:
        if not isinstance(item, dict) or not isinstance(item.get("ticket_id"), str):
            state["refused"].append("<invalid_identity>")
            continue
        ticket_id = item["ticket_id"]
        lifecycle = update_cleanup_lifecycle.validate_lifecycle(root, ticket_id)
        if not lifecycle.passed:
            state["refused"].append(ticket_id)
        elif lifecycle.lifecycle_state == "passed":
            state["executed"].append(ticket_id)
            state["skipped"].append(ticket_id)
        elif lifecycle.lifecycle_state == "post_mutation_failed":
            state["approved_remaining"].append(ticket_id)
            state["post_mutation_failed"].append(ticket_id)
        elif lifecycle.lifecycle_state == "approved":
            state["approved_remaining"].append(ticket_id)
        elif lifecycle.lifecycle_state in {"proposed", "rejected"}:
            state[lifecycle.lifecycle_state].append(ticket_id)
    frontier = preflight_cleanup_execution.preflight(root)
    state["next_frontier"] = frontier.executable if frontier.passed else []
    return state


def execute(
    workspace_root: Path,
    *,
    ticket_ids: list[str] | None = None,
    dry_run: bool = False,
    continue_on_error: bool = False,
    write_text: Callable[[Path, str], None] = _atomic_write,
    lifecycle_update: Callable[..., Any] | None = None,
) -> ExecutionResult:
    root = workspace_root.expanduser().resolve(strict=False)
    mode = "dry-run" if dry_run else "execute"
    lifecycle_update = lifecycle_update or update_cleanup_lifecycle.update_lifecycle
    result = ExecutionResult(
        workspace_root=str(root),
        mode=mode,
        continue_on_error=continue_on_error,
    )
    initial = preflight_cleanup_execution.preflight(root, ticket_ids=ticket_ids, mode=mode)
    result.fatal_refusals = [asdict(item) for item in initial.fatal_refusals]
    result.readiness = {
        "executable": initial.executable,
        "skipped": initial.skipped,
        "refused": initial.refused,
    }
    for report in initial.reports:
        if report.classification == "skipped":
            result.reports.append(ExecutionReport(ticket_id=report.ticket_id, classification="skipped"))
        elif report.classification == "refused":
            result.reports.append(
                ExecutionReport(
                    ticket_id=report.ticket_id,
                    classification="refused",
                    code=report.refusal_codes[0] if report.refusal_codes else "preflight_refused",
                    message="Canonical preflight refused execution; no source or lifecycle mutation was attempted.",
                )
            )
    if initial.fatal_refusals or (initial.refused and not continue_on_error):
        result.remaining_approved = _remaining_approved(root)
        return result

    reports_by_id = {report.ticket_id: report for report in initial.reports}
    for ticket_id in initial.executable:
        preflight_report = reports_by_id[ticket_id]
        prepared: PreparedTicket | None = None
        failed_criteria: list[str] | None = None
        if not dry_run:
            runtime = preflight_cleanup_execution.preflight(root, ticket_ids=[ticket_id], mode=mode)
            runtime_report = next((item for item in runtime.reports if item.ticket_id == ticket_id), None)
            if not runtime.passed or runtime.executable != [ticket_id]:
                report = ExecutionReport(
                    ticket_id=ticket_id,
                    classification="refused",
                    code=(
                        runtime_report.refusal_codes[0]
                        if runtime_report and runtime_report.refusal_codes
                        else "runtime_preflight_refused"
                    ),
                    message="Immediate canonical pre-execution preflight refused the ticket.",
                )
                result.reports.append(report)
                if not continue_on_error:
                    break
                continue

        try:
            records = update_cleanup_lifecycle._load_records(root, ticket_id)
            prepared = _prepare_ticket(root, records)
            before = _scope_snapshot(root, records.ticket_payload)
        except (ExecutionFailure, update_cleanup_lifecycle.LifecycleError) as exc:
            code = exc.code if hasattr(exc, "code") else "ticket_context_invalid"
            message = exc.message if hasattr(exc, "message") else str(exc)
            result.reports.append(
                ExecutionReport(
                    ticket_id=ticket_id,
                    classification="refused",
                    cleanup_type=prepared.cleanup_type if prepared is not None else None,
                    code=code,
                    message=message,
                )
            )
            if not continue_on_error:
                break
            continue

        if dry_run:
            result.reports.append(
                ExecutionReport(
                    ticket_id=ticket_id,
                    classification="dry_run",
                    cleanup_type=prepared.cleanup_type,
                    message="All execution gates passed; no source or lifecycle mutation was attempted.",
                    source_files_verified=sorted(path for path, digest in before.items() if digest is not None),
                )
            )
            continue

        try:
            changed, deleted, findings, destructive_verified, verified_files, action = _perform_ticket(
                root,
                ticket_id,
                records,
                prepared,
                before,
                write_text=write_text,
            )
            actual_changed = _changed_since(root, before)
            failed_criteria = _validate_acceptance(
                root,
                prepared.acceptance_checks,
                inspected=set(verified_files),
                destructive_verified=destructive_verified,
            )
            if failed_criteria:
                raise ExecutionFailure(
                    "acceptance_validation_failed",
                    "One or more approved acceptance checks failed after mutation.",
                )
            lifecycle = lifecycle_update(
                root,
                ticket_id,
                outcome="passed",
                executed_actions=[action],
                verified_criteria=records.ticket_payload["acceptance_criteria"],
                investigation_findings=findings or None,
            )
            if not lifecycle.passed or lifecycle.classification != "updated":
                lifecycle_failed = [
                    check["criterion"]
                    for check in prepared.acceptance_checks
                    if check["check"] == "lifecycle_update"
                ] or list(records.ticket_payload["acceptance_criteria"])
                durable = False
                failure_lifecycle = None
                if actual_changed:
                    durable, failure_lifecycle = _record_post_mutation_failure(
                        lifecycle_update,
                        root,
                        ticket_id,
                        actual_changed,
                        lifecycle_failed,
                    )
                failure_code = lifecycle.code or "lifecycle_update_failed"
                failure_message = lifecycle.message or "Lifecycle completion failed."
                if failure_lifecycle is not None and not durable:
                    failure_message += " Failure-state recording also failed: " + (
                        failure_lifecycle.message or failure_lifecycle.code or "unknown lifecycle error"
                    )
                result.reports.append(
                    ExecutionReport(
                        ticket_id=ticket_id,
                        classification="failed",
                        cleanup_type=prepared.cleanup_type,
                        code=failure_code,
                        message=failure_message,
                        changed_paths=actual_changed,
                        deleted_paths=deleted,
                        source_files_verified=verified_files,
                        failed_criteria=lifecycle_failed,
                        durable_failure_recorded=durable,
                    )
                )
                if not continue_on_error:
                    break
                continue
            parity = update_cleanup_lifecycle.validate_lifecycle(root, ticket_id)
            if not parity.passed or parity.lifecycle_state != "passed":
                raise ExecutionFailure(
                    parity.code or "lifecycle_parity_failed",
                    parity.message or "Lifecycle parity did not validate after completion.",
                )
            if prepared.cleanup_type in READ_ONLY_TYPES and _changed_since(root, before):
                raise ExecutionFailure(
                    "source_mutation_detected",
                    "Read-only execution changed an approved source or evidence file.",
                )
            result.reports.append(
                ExecutionReport(
                    ticket_id=ticket_id,
                    classification="executed",
                    cleanup_type=prepared.cleanup_type,
                    changed_paths=actual_changed,
                    changed_control_artifacts=lifecycle.changed_control_artifacts,
                    deleted_paths=deleted,
                    source_files_verified=verified_files,
                )
            )
        except ExecutionFailure as exc:
            actual_changed = _changed_since(root, before)
            criteria_to_record = failed_criteria or list(records.ticket_payload["acceptance_criteria"])
            durable = False
            failure_lifecycle = None
            if actual_changed:
                durable, failure_lifecycle = _record_post_mutation_failure(
                    lifecycle_update,
                    root,
                    ticket_id,
                    actual_changed,
                    criteria_to_record,
                )
            message = exc.message
            if failure_lifecycle is not None and not durable:
                message += " Failure-state recording also failed: " + (
                    failure_lifecycle.message or failure_lifecycle.code or "unknown lifecycle error"
                )
            result.reports.append(
                ExecutionReport(
                    ticket_id=ticket_id,
                    classification="failed" if actual_changed else exc.classification,
                    cleanup_type=prepared.cleanup_type,
                    code=exc.code,
                    message=message,
                    changed_paths=actual_changed,
                    deleted_paths=[path for path in actual_changed if not (root / path).exists()],
                    source_files_verified=sorted(path for path, digest in before.items() if digest is not None),
                    failed_criteria=criteria_to_record if actual_changed or exc.classification == "failed" else [],
                    durable_failure_recorded=durable,
                )
            )
            if not continue_on_error:
                break

    result.remaining_approved = _remaining_approved(root)
    return result


def render_text(result: ExecutionResult) -> str:
    summary = result.summary()
    lines = [f"CLEANUP EXECUTION {'PASSED' if result.passed else 'STOPPED'} ({result.mode})"]
    for key in ("executed", "changed", "skipped", "refused", "failed", "remaining_approved"):
        value = summary[key]
        label = key.replace("_", " ").title()
        lines.append(f"{label}: {', '.join(value) if value else 'none'}")
    lines.append(f"Next action: {summary['next_action']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute approved workspace cleanup tickets end to end.")
    parser.add_argument("workspace_root", nargs="?", default=".")
    parser.add_argument("--ticket", action="append", dest="ticket_ids")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--continue-on-error", action="store_true")
    parser.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args(argv)
    result = execute(
        Path(args.workspace_root),
        ticket_ids=args.ticket_ids,
        dry_run=args.dry_run,
        continue_on_error=args.continue_on_error,
    )
    if args.json_output:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(result))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
