#!/usr/bin/env python3
"""Verify destructive cleanup gates and own the approved unlink operation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
if str(SCRIPT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIRECTORY))

import destructive_cleanup_safety as safety  # noqa: E402
import preflight_cleanup_execution as preflight_cleanup  # noqa: E402


PLAN_FILENAME = "WORKSPACE_CLEANUP_PLAN.md"
TICKET_DIRECTORY = "tickets"
PHASE_EXECUTE_DELETION = "execute-deletion"
CLI_PHASES = {
    "before-source-handling",
    "before-delete",
    PHASE_EXECUTE_DELETION,
    "post-execution",
}
SAFETY_PHASES = {
    "before-source-handling": safety.PHASE_BEFORE_SOURCE_HANDLING,
    "before-delete": safety.PHASE_BEFORE_DELETE,
    "post-execution": safety.PHASE_POST_EXECUTION,
}


@dataclass
class TicketContext:
    root: Path
    ticket_id: str
    plan_path: Path
    ticket_path: Path
    plan_text: str
    ticket_text: str
    ticket_index: dict[str, Any]
    ticket_frontmatter: dict[str, Any]
    ticket_payload: dict[str, Any]

    @property
    def control_digests(self) -> dict[Path, str]:
        return {
            self.plan_path: hashlib.sha256(self.plan_text.encode("utf-8")).hexdigest(),
            self.ticket_path: hashlib.sha256(self.ticket_text.encode("utf-8")).hexdigest(),
        }


@dataclass
class DestructiveResult:
    workspace_root: str
    ticket_id: str
    phase: str
    classification: str
    checks: list[str] = field(default_factory=list)
    issues: list[safety.SafetyIssue] = field(default_factory=list)
    deletion_targets: list[str] = field(default_factory=list)
    deleted_paths: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.classification in {"verified", "deleted"} and not self.issues

    @property
    def issue_codes(self) -> list[str]:
        return [item.code for item in self.issues]

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_root": self.workspace_root,
            "ticket_id": self.ticket_id,
            "phase": self.phase,
            "passed": self.passed,
            "classification": self.classification,
            "checks": self.checks,
            "issues": [asdict(item) for item in self.issues],
            "deletion_targets": self.deletion_targets,
            "deleted_paths": self.deleted_paths,
        }


class ContextError(Exception):
    def __init__(self, issues: list[safety.SafetyIssue]) -> None:
        super().__init__(issues[0].message if issues else "Cannot load cleanup ticket context.")
        self.issues = issues


def _issue(code: str, message: str) -> safety.SafetyIssue:
    return safety.SafetyIssue(code=code, message=message)


def _add_issue(result: DestructiveResult, issue: safety.SafetyIssue) -> None:
    if issue.code not in result.issue_codes:
        result.issues.append(issue)


def _add_issues(result: DestructiveResult, issues: list[safety.SafetyIssue]) -> None:
    for issue in issues:
        _add_issue(result, issue)


def _read_text(path: Path, *, code: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContextError([_issue(code, f"Cannot read {path}: {exc}")]) from exc


def _load_context(
    workspace_root: Path,
    ticket_id: str,
    *,
    require_executable_preflight: bool,
) -> TicketContext:
    root = workspace_root.expanduser().resolve(strict=False)
    if require_executable_preflight:
        preflight_result = preflight_cleanup.preflight(root, ticket_ids=[ticket_id])
        if not preflight_result.passed or preflight_result.executable != [ticket_id]:
            issues: list[safety.SafetyIssue] = [
                _issue(item.code, item.message) for item in preflight_result.fatal_refusals
            ]
            for report in preflight_result.reports:
                issues.extend(_issue(item.code, item.message) for item in report.refusals)
            if not issues:
                issues.append(_issue("ticket_not_executable", "Ticket is not approved and executable."))
            raise ContextError(issues)

    if not root.is_dir():
        raise ContextError([_issue("workspace_root_missing", f"Workspace root does not exist: {root}.")])
    plan_path = root / PLAN_FILENAME
    if not plan_path.is_file():
        raise ContextError([_issue("plan_missing", f"Missing cleanup plan at {plan_path}.")])
    if plan_path.is_symlink():
        raise ContextError([_issue("plan_path_symlink", "The root cleanup plan must not be a symlink.")])
    plan_text = _read_text(plan_path, code="plan_unreadable")
    ticket_indexes, index_refusal = preflight_cleanup.parse_plan_ticket_index(plan_text)
    if index_refusal:
        raise ContextError([_issue(index_refusal.code, index_refusal.message)])
    assert ticket_indexes is not None
    matches = [item for item in ticket_indexes if isinstance(item, dict) and item.get("ticket_id") == ticket_id]
    if not matches:
        raise ContextError([_issue("ticket_not_found", f"Ticket {ticket_id} is absent from the current plan index.")])
    if len(matches) != 1:
        raise ContextError([_issue("duplicate_ticket_id", f"Ticket {ticket_id} appears more than once in the plan index.")])
    ticket_index = matches[0]

    ticket_relative, ticket_refusal = preflight_cleanup.canonical_path(
        root,
        ticket_index.get("path"),
        require_exists=True,
        field_name="ticket_path",
    )
    if ticket_refusal:
        raise ContextError([_issue(ticket_refusal.code, ticket_refusal.message)])
    assert ticket_relative is not None
    ticket_path = root / ticket_relative
    try:
        ticket_path.resolve(strict=True).relative_to((root / TICKET_DIRECTORY).resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise ContextError([_issue("ticket_path_outside_ticket_directory", "Ticket path is not a direct file under tickets/.")]) from exc
    if ticket_path.is_symlink():
        raise ContextError([_issue("ticket_path_symlink", "The selected ticket must not be a symlink.")])
    if not ticket_path.is_file() or not ticket_path.name.startswith(f"{ticket_id}-"):
        raise ContextError([_issue("ticket_identity_mismatch", "Ticket path does not identify the selected ticket file.")])

    ticket_text = _read_text(ticket_path, code="ticket_unreadable")
    ticket_frontmatter, frontmatter_refusal = preflight_cleanup.parse_frontmatter(ticket_text)
    ticket_payload, payload_refusal = preflight_cleanup.parse_ticket_payload(ticket_text)
    issues = []
    for refusal in (frontmatter_refusal, payload_refusal):
        if refusal:
            issues.append(_issue(refusal.code, refusal.message))
    if issues:
        raise ContextError(issues)
    assert ticket_frontmatter is not None and ticket_payload is not None

    sources = (ticket_index, ticket_frontmatter, ticket_payload)
    for field_name in ("ticket_id", "status", "execution_approved", "included_in_current_plan", "cleanup_type"):
        values = [source.get(field_name) for source in sources]
        if any(field_name not in source for source in sources) or any(value != values[0] for value in values[1:]):
            issues.append(_issue(f"{field_name}_mismatch", f"{field_name} differs across plan and ticket artifacts."))
    if ticket_payload.get("ticket_id") != ticket_id:
        issues.append(_issue("ticket_identity_mismatch", "Loaded ticket identity does not match the selected ticket."))
    if ticket_payload.get("status") not in {"approved", "executed"}:
        issues.append(_issue("approval_not_granted", "Destructive verification requires an approved or executed ticket."))
    if ticket_payload.get("execution_approved") is not True or ticket_payload.get("included_in_current_plan") is not True:
        issues.append(_issue("approval_state_invalid", "Destructive verification requires retained approval and current-plan inclusion."))
    if issues:
        raise ContextError(issues)
    return TicketContext(
        root=root,
        ticket_id=ticket_id,
        plan_path=plan_path,
        ticket_path=ticket_path,
        plan_text=plan_text,
        ticket_text=ticket_text,
        ticket_index=ticket_index,
        ticket_frontmatter=ticket_frontmatter,
        ticket_payload=ticket_payload,
    )


def _apply_validation(result: DestructiveResult, validation: safety.SafetyValidation) -> None:
    result.checks.extend(check for check in validation.checks if check not in result.checks)
    _add_issues(result, validation.issues)
    result.deletion_targets = validation.deletion_targets


def _control_files_unchanged(context: TicketContext) -> list[safety.SafetyIssue]:
    issues: list[safety.SafetyIssue] = []
    for path, expected_digest in context.control_digests.items():
        try:
            current_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            issues.append(_issue("control_artifact_unreadable", f"Cannot recheck {path}: {exc}"))
            continue
        if current_digest != expected_digest:
            issues.append(
                _issue(
                    "approved_scope_changed_before_deletion",
                    f"{path.name} changed after destructive validation; deletion stopped.",
                )
            )
    return issues


def _verify_one_recovery(
    context: TicketContext,
    identities: dict[str, safety.TargetIdentity],
) -> list[safety.SafetyIssue]:
    validation = safety.SafetyValidation(
        phase=safety.PHASE_BEFORE_DELETE,
        cleanup_type=context.ticket_payload.get("cleanup_type"),
    )
    safety.verify_recovery(
        context.root,
        context.ticket_payload.get("recovery_verification"),
        identities,
        validation=validation,
    )
    return validation.issues


def verify_ticket(
    workspace_root: Path,
    ticket_id: str,
    *,
    phase: str,
    unlink: Callable[[Path], None] = lambda path: path.unlink(),
) -> DestructiveResult:
    root = workspace_root.expanduser().resolve(strict=False)
    result = DestructiveResult(
        workspace_root=str(root),
        ticket_id=ticket_id,
        phase=phase,
        classification="refused",
    )
    if phase not in CLI_PHASES:
        _add_issue(result, _issue("destructive_phase_unsupported", f"Unsupported phase {phase!r}."))
        return result

    require_preflight = phase != "post-execution"
    try:
        context = _load_context(
            root,
            ticket_id,
            require_executable_preflight=require_preflight,
        )
    except ContextError as exc:
        _add_issues(result, exc.issues)
        return result

    if phase == "before-source-handling" and context.ticket_payload.get("cleanup_type") != "consolidate":
        _add_issue(
            result,
            _issue("cleanup_type_not_consolidate", "before-source-handling is valid only for consolidate tickets."),
        )
        return result

    safety_phase = (
        safety.PHASE_BEFORE_DELETE if phase == PHASE_EXECUTE_DELETION else SAFETY_PHASES[phase]
    )
    validation = safety.validate_destructive_scope(
        root,
        context.ticket_index,
        context.ticket_payload,
        phase=safety_phase,
    )
    _apply_validation(result, validation)
    if validation.issues:
        return result

    if phase != PHASE_EXECUTE_DELETION:
        result.classification = "verified"
        return result
    if not validation.deletion_targets:
        _add_issue(result, _issue("no_approved_deletion_targets", "Ticket contains no explicitly approved deletion target."))
        return result

    for relative_path in validation.deletion_targets:
        _add_issues(result, _control_files_unchanged(context))
        _add_issues(result, _verify_one_recovery(context, validation.target_identities))
        identity = validation.target_identities.get(relative_path)
        if identity is None:
            _add_issue(result, _issue("target_identity_missing", f"No approved identity exists for {relative_path}."))
        else:
            _add_issues(result, safety.recheck_target_identity(root, identity))
        if result.issues:
            result.classification = "mutation_failed" if result.deleted_paths else "refused"
            return result
        try:
            unlink(root / relative_path)
        except OSError as exc:
            _add_issue(result, _issue("deletion_failed", f"Failed to delete {relative_path}: {exc}"))
            result.classification = "mutation_failed" if result.deleted_paths else "refused"
            return result
        result.deleted_paths.append(relative_path)

    try:
        post_context = _load_context(root, ticket_id, require_executable_preflight=False)
    except ContextError as exc:
        _add_issues(result, exc.issues)
        result.classification = "post_execution_failed"
        return result
    post_validation = safety.validate_destructive_scope(
        root,
        post_context.ticket_index,
        post_context.ticket_payload,
        phase=safety.PHASE_POST_EXECUTION,
    )
    _apply_validation(result, post_validation)
    if post_validation.issues:
        result.classification = "post_execution_failed"
        return result
    result.classification = "deleted"
    return result


def verify_post_execution(workspace_root: Path, ticket_id: str) -> DestructiveResult:
    return verify_ticket(workspace_root, ticket_id, phase="post-execution")


def render_text(result: DestructiveResult) -> str:
    lines = [
        f"DESTRUCTIVE SAFETY {result.classification.upper()}: {result.ticket_id}",
        f"Phase: {result.phase}",
    ]
    lines.extend(f"- CHECK: {check}" for check in result.checks)
    lines.extend(f"- {issue.code}: {issue.message}" for issue in result.issues)
    if result.deleted_paths:
        lines.append(f"Deleted: {', '.join(result.deleted_paths)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify destructive cleanup safety and own approved deletion.",
    )
    parser.add_argument("workspace_root", nargs="?", default=".")
    parser.add_argument("--ticket", required=True, help="The approved WC-### ticket ID.")
    parser.add_argument("--phase", required=True, choices=sorted(CLI_PHASES))
    parser.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args(argv)

    result = verify_ticket(
        Path(args.workspace_root),
        args.ticket,
        phase=args.phase,
    )
    if args.json_output:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(result))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
