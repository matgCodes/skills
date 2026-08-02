#!/usr/bin/env python3
"""Failure-safe lifecycle updates for workspace cleanup plans and tickets."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
if str(SCRIPT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIRECTORY))

import verify_destructive_cleanup  # noqa: E402


PLAN_FILENAME = "WORKSPACE_CLEANUP_PLAN.md"
TICKET_DIRECTORY = "tickets"
TICKET_ID_PATTERN = re.compile(r"^WC-\d{3}$")
ALLOWED_STATUSES = {"proposed", "approved", "executed", "rejected"}
OUTCOME_PASSED = "passed"
OUTCOME_POST_MUTATION_FAILED = "post_mutation_failed"
ALLOWED_OUTCOMES = {OUTCOME_PASSED, OUTCOME_POST_MUTATION_FAILED}

STATE_FIELDS = {
    "status",
    "execution_approved",
    "included_in_current_plan",
}
OUTCOME_FIELDS = {
    "execution_result",
    "executed_actions",
    "post_execution_verification",
    "changed_paths",
    "failed_acceptance_criteria",
    "investigation_findings",
}
LIFECYCLE_FIELDS = STATE_FIELDS | OUTCOME_FIELDS
DEPENDENCY_FIELD = "prerequisites"
UNSUPPORTED_DEPENDENCY_FIELDS = {"blocked_by", "blockers", "dependencies", "depends_on"}
SUCCESS_FIELDS = {
    "execution_result",
    "executed_actions",
    "post_execution_verification",
}
FAILURE_FIELDS = {
    "execution_result",
    "changed_paths",
    "failed_acceptance_criteria",
}


@dataclass(frozen=True)
class Mismatch:
    field: str
    values: dict[str, Any]


@dataclass
class LifecycleResult:
    workspace_root: str
    ticket_id: str
    operation: str
    classification: str
    durable_record_written: bool = False
    lifecycle_state: str | None = None
    code: str | None = None
    message: str | None = None
    changed_control_artifacts: list[str] = field(default_factory=list)
    mismatches: list[Mismatch] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.classification in {"updated", "skipped", "valid"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_root": self.workspace_root,
            "ticket_id": self.ticket_id,
            "operation": self.operation,
            "passed": self.passed,
            "classification": self.classification,
            "durable_record_written": self.durable_record_written,
            "lifecycle_state": self.lifecycle_state,
            "code": self.code,
            "message": self.message,
            "changed_control_artifacts": self.changed_control_artifacts,
            "mismatches": [asdict(item) for item in self.mismatches],
        }


@dataclass
class ControlRecords:
    workspace_root: Path
    plan_path: Path
    ticket_path: Path
    plan_text: str
    ticket_text: str
    plan_frontmatter: dict[str, Any]
    plan_index_payload: dict[str, Any]
    ticket_indexes: list[dict[str, Any]]
    ticket_index: dict[str, Any]
    ticket_frontmatter: dict[str, Any]
    ticket_payload: dict[str, Any]


class LifecycleError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        mismatches: list[Mismatch] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.mismatches = mismatches or []


def _yaml_mapping(raw: str, *, code: str, label: str) -> dict[str, Any]:
    try:
        value = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise LifecycleError(code, f"Invalid {label} YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise LifecycleError(code, f"{label} YAML must be a mapping.")
    return value


def _frontmatter_match(text: str) -> re.Match[str]:
    match = re.match(r"\A---\n(?P<yaml>.*?)\n---(?P<ending>\n|\Z)", text, re.DOTALL)
    if match is None:
        raise LifecycleError("frontmatter_missing", "Missing or invalid YAML frontmatter.")
    return match


def _plan_index_match(text: str) -> re.Match[str]:
    sections = list(
        re.finditer(
            r"^## Proposed Cleanup Tickets\s*$\n(?P<body>.*?)(?=^## |\Z)",
            text,
            re.MULTILINE | re.DOTALL,
        )
    )
    if len(sections) != 1:
        raise LifecycleError(
            "plan_ticket_index_ambiguous",
            "The plan must contain exactly one Proposed Cleanup Tickets section.",
        )
    blocks = list(re.finditer(r"```yaml\s*\n(?P<yaml>.*?)\n```", sections[0].group("body"), re.DOTALL))
    if len(blocks) != 1:
        raise LifecycleError(
            "plan_ticket_index_ambiguous",
            "The Proposed Cleanup Tickets section must contain exactly one fenced YAML block.",
        )
    body_start = sections[0].start("body")
    block = blocks[0]
    return re.match(
        r"(?s)(?P<prefix>.{%d})(?P<block>.{%d})(?P<suffix>.*)"
        % (body_start + block.start(), block.end() - block.start()),
        text,
    )  # type: ignore[return-value]


def _ticket_payload_match(text: str) -> re.Match[str]:
    frontmatter = _frontmatter_match(text)
    body_start = frontmatter.end()
    blocks = list(re.finditer(r"```yaml\s*\n(?P<yaml>.*?)\n```", text[body_start:], re.DOTALL))
    if len(blocks) != 1:
        raise LifecycleError(
            "ticket_payload_ambiguous",
            "A cleanup ticket must contain exactly one fenced YAML payload.",
        )
    block = blocks[0]
    absolute_start = body_start + block.start()
    absolute_end = body_start + block.end()
    return re.match(
        r"(?s)(?P<prefix>.{%d})(?P<block>.{%d})(?P<suffix>.*)"
        % (absolute_start, absolute_end - absolute_start),
        text,
    )  # type: ignore[return-value]


def _parse_fenced_mapping(block: str, *, code: str, label: str) -> dict[str, Any]:
    match = re.fullmatch(r"```yaml\s*\n(?P<yaml>.*?)\n```", block, re.DOTALL)
    if match is None:
        raise LifecycleError(code, f"Invalid {label} fenced YAML block.")
    return _yaml_mapping(match.group("yaml"), code=code, label=label)


def _render_frontmatter(value: dict[str, Any]) -> str:
    return "---\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n---"


def _render_fenced(value: dict[str, Any]) -> str:
    return "```yaml\n" + yaml.safe_dump(value, sort_keys=False).strip() + "\n```"


def _replace_frontmatter(text: str, value: dict[str, Any]) -> str:
    match = _frontmatter_match(text)
    ending = match.group("ending")
    return _render_frontmatter(value) + ending + text[match.end():]


def _replace_plan_index(text: str, value: dict[str, Any]) -> str:
    match = _plan_index_match(text)
    return match.group("prefix") + _render_fenced(value) + match.group("suffix")


def _replace_ticket_payload(text: str, value: dict[str, Any]) -> str:
    match = _ticket_payload_match(text)
    return match.group("prefix") + _render_fenced(value) + match.group("suffix")


def _read_text(path: Path, *, code: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LifecycleError(code, f"Cannot read {path}: {exc}") from exc


def _canonical_workspace_path(root: Path, raw: Any, *, field_name: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise LifecycleError(f"{field_name}_invalid", f"{field_name} must be a non-empty path string.")
    candidate = Path(raw).expanduser()
    resolved = candidate.resolve(strict=False) if candidate.is_absolute() else (root / candidate).resolve(strict=False)
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise LifecycleError(
            f"{field_name}_workspace_escape",
            f"{field_name} {raw!r} resolves outside the active workspace root.",
        ) from exc
    return relative.as_posix() or "."


def _load_records(
    workspace_root: Path,
    ticket_id: str,
    *,
    plan_text: str | None = None,
    ticket_text: str | None = None,
) -> ControlRecords:
    root = workspace_root.expanduser().resolve(strict=False)
    if not root.is_dir():
        raise LifecycleError("workspace_root_missing", f"Workspace root does not exist: {root}.")
    plan_path = root / PLAN_FILENAME
    if plan_text is None:
        if not plan_path.is_file():
            raise LifecycleError("plan_missing", f"Missing root cleanup plan at {plan_path}.")
        plan_text = _read_text(plan_path, code="plan_unreadable")

    plan_frontmatter_match = _frontmatter_match(plan_text)
    plan_frontmatter = _yaml_mapping(
        plan_frontmatter_match.group("yaml"),
        code="plan_frontmatter_malformed",
        label="plan frontmatter",
    )
    plan_index_match = _plan_index_match(plan_text)
    plan_index = _parse_fenced_mapping(
        plan_index_match.group("block"),
        code="plan_ticket_index_malformed",
        label="plan ticket index",
    )
    ticket_indexes = plan_index.get("tickets")
    if not isinstance(ticket_indexes, list) or not all(isinstance(item, dict) for item in ticket_indexes):
        raise LifecycleError(
            "plan_ticket_index_malformed",
            "Proposed Cleanup Tickets YAML must contain a tickets list of mappings.",
        )
    matches = [item for item in ticket_indexes if item.get("ticket_id") == ticket_id]
    if not matches:
        raise LifecycleError("ticket_not_found", f"Ticket {ticket_id!r} does not exist in the current plan index.")
    if len(matches) != 1:
        raise LifecycleError("duplicate_ticket_id", f"Ticket {ticket_id!r} appears more than once in the plan index.")
    ticket_index = matches[0]
    relative_ticket_path = _canonical_workspace_path(root, ticket_index.get("path"), field_name="ticket_path")
    ticket_path = root / relative_ticket_path
    try:
        ticket_path.resolve(strict=False).relative_to((root / TICKET_DIRECTORY).resolve(strict=False))
    except ValueError as exc:
        raise LifecycleError(
            "ticket_path_outside_ticket_directory",
            "Ticket path is not under the root tickets directory.",
        ) from exc
    if ticket_text is None:
        if not ticket_path.is_file():
            raise LifecycleError("ticket_missing", f"Missing ticket file at {ticket_path}.")
        ticket_text = _read_text(ticket_path, code="ticket_unreadable")

    ticket_frontmatter_match = _frontmatter_match(ticket_text)
    ticket_frontmatter = _yaml_mapping(
        ticket_frontmatter_match.group("yaml"),
        code="ticket_frontmatter_malformed",
        label="ticket frontmatter",
    )
    ticket_payload_match = _ticket_payload_match(ticket_text)
    ticket_payload = _parse_fenced_mapping(
        ticket_payload_match.group("block"),
        code="ticket_payload_malformed",
        label="ticket payload",
    )
    return ControlRecords(
        workspace_root=root,
        plan_path=plan_path,
        ticket_path=ticket_path,
        plan_text=plan_text,
        ticket_text=ticket_text,
        plan_frontmatter=plan_frontmatter,
        plan_index_payload=plan_index,
        ticket_indexes=ticket_indexes,
        ticket_index=ticket_index,
        ticket_frontmatter=ticket_frontmatter,
        ticket_payload=ticket_payload,
    )


def _state_mismatches(records: ControlRecords) -> list[Mismatch]:
    mismatches: list[Mismatch] = []
    sources = {
        "plan_index": records.ticket_index,
        "ticket_frontmatter": records.ticket_frontmatter,
        "ticket_payload": records.ticket_payload,
    }
    for field_name in sorted(STATE_FIELDS | {"ticket_id", "cleanup_type", "affected_paths"}):
        values = {source_name: source.get(field_name) for source_name, source in sources.items()}
        compared_values = values
        if field_name == "affected_paths" and all(isinstance(value, list) for value in values.values()):
            try:
                compared_values = {
                    source_name: sorted(
                        _canonical_workspace_path(records.workspace_root, item, field_name="affected_paths")
                        for item in value
                    )
                    for source_name, value in values.items()
                }
            except LifecycleError:
                compared_values = values
        if any(field_name not in source for source in sources.values()) or len(_semantic_values(compared_values)) != 1:
            mismatches.append(Mismatch(field=field_name, values=values))
    dependency_values = {
        "plan_index": records.ticket_index.get(DEPENDENCY_FIELD, "<absent>"),
        "ticket_payload": records.ticket_payload.get(DEPENDENCY_FIELD, "<absent>"),
    }
    if (
        DEPENDENCY_FIELD not in records.ticket_index
        or DEPENDENCY_FIELD not in records.ticket_payload
        or len(_semantic_values(dependency_values)) != 1
    ):
        mismatches.append(Mismatch(field=DEPENDENCY_FIELD, values=dependency_values))
    if DEPENDENCY_FIELD in records.ticket_frontmatter:
        mismatches.append(
            Mismatch(
                field=f"ticket_frontmatter.{DEPENDENCY_FIELD}",
                values={
                    "ticket_frontmatter": records.ticket_frontmatter[DEPENDENCY_FIELD],
                    "required": "<absent>",
                },
            )
        )
    for field_name in sorted(OUTCOME_FIELDS):
        values = {
            "plan_index": records.ticket_index.get(field_name, "<absent>"),
            "ticket_payload": records.ticket_payload.get(field_name, "<absent>"),
        }
        if len(_semantic_values(values)) != 1:
            mismatches.append(Mismatch(field=field_name, values=values))
        if field_name in records.ticket_frontmatter:
            mismatches.append(
                Mismatch(
                    field=f"ticket_frontmatter.{field_name}",
                    values={"ticket_frontmatter": records.ticket_frontmatter[field_name], "required": "<absent>"},
                )
            )
    return mismatches


def _semantic_values(values: dict[str, Any]) -> set[str]:
    return {json.dumps(value, sort_keys=True, separators=(",", ":")) for value in values.values()}


def _nonempty_text_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, str) and bool(item.strip()) for item in value)


def _canonical_path_list(root: Path, value: Any, *, field_name: str) -> list[str]:
    if not _nonempty_text_list(value):
        raise LifecycleError(f"{field_name}_invalid", f"{field_name} must be a non-empty list of paths.")
    paths = [_canonical_workspace_path(root, item, field_name=field_name) for item in value]
    if len(paths) != len(set(paths)):
        raise LifecycleError(f"{field_name}_duplicate", f"{field_name} contains duplicate canonical paths.")
    return paths


def _validate_lifecycle(records: ControlRecords) -> str:
    mismatches = _state_mismatches(records)
    if mismatches:
        raise LifecycleError(
            "lifecycle_record_mismatch",
            "Root plan and ticket lifecycle records do not agree.",
            mismatches=mismatches,
        )
    prerequisites = records.ticket_index.get(DEPENDENCY_FIELD)
    if not isinstance(prerequisites, list) or any(
        not isinstance(item, str) or not TICKET_ID_PATTERN.fullmatch(item)
        for item in prerequisites
    ):
        raise LifecycleError(
            "prerequisites_invalid",
            "prerequisites must be a list of WC-### ticket IDs; use [] when there are none.",
        )
    if len(prerequisites) != len(set(prerequisites)):
        raise LifecycleError("prerequisites_duplicate", "prerequisites contains a duplicate ticket ID.")
    if records.ticket_index.get("ticket_id") in prerequisites:
        raise LifecycleError("prerequisite_self_reference", "A ticket cannot name itself as a prerequisite.")
    unsupported_fields = sorted(
        field_name
        for field_name in UNSUPPORTED_DEPENDENCY_FIELDS
        if any(
            field_name in artifact
            for artifact in (records.ticket_index, records.ticket_payload)
        )
    )
    if unsupported_fields:
        raise LifecycleError(
            "dependency_field_unsupported",
            "Use only prerequisites for dependency data; remove unsupported fields: "
            + ", ".join(unsupported_fields)
            + ".",
        )
    status = records.ticket_index.get("status")
    approval = records.ticket_index.get("execution_approved")
    included = records.ticket_index.get("included_in_current_plan")
    if status not in ALLOWED_STATUSES:
        raise LifecycleError("lifecycle_state_unsupported", f"Unsupported lifecycle status {status!r}.")
    if not isinstance(approval, bool) or not isinstance(included, bool):
        raise LifecycleError(
            "lifecycle_state_invalid",
            "execution_approved and included_in_current_plan must be booleans.",
        )

    outcome = records.ticket_index.get("execution_result")
    present_outcome_fields = OUTCOME_FIELDS & records.ticket_index.keys()
    if status in {"proposed", "rejected"}:
        if approval is not False or present_outcome_fields:
            raise LifecycleError(
                "lifecycle_state_invalid",
                "Proposed and rejected tickets must be unapproved and contain no durable execution outcome.",
            )
        return status

    if approval is not True or included is not True:
        raise LifecycleError(
            "lifecycle_state_invalid",
            "Approved and executed lifecycle records must preserve approval and current-plan inclusion.",
        )

    if status == "approved" and not present_outcome_fields:
        return "approved"
    if status == "approved" and outcome == OUTCOME_POST_MUTATION_FAILED:
        if present_outcome_fields != FAILURE_FIELDS:
            raise LifecycleError(
                "post_mutation_failure_record_invalid",
                "Post-mutation failure records require only execution_result, changed_paths, and failed_acceptance_criteria.",
            )
        changed_paths = _canonical_path_list(
            records.workspace_root,
            records.ticket_index.get("changed_paths"),
            field_name="changed_paths",
        )
        affected_paths = {
            _canonical_workspace_path(records.workspace_root, item, field_name="affected_paths")
            for item in records.ticket_payload.get("affected_paths", [])
        }
        if not set(changed_paths).issubset(affected_paths):
            raise LifecycleError(
                "changed_paths_outside_approved_scope",
                "changed_paths must be a subset of the approved affected_paths.",
            )
        failed = records.ticket_index.get("failed_acceptance_criteria")
        criteria = records.ticket_payload.get("acceptance_criteria")
        if not _nonempty_text_list(failed) or not _nonempty_text_list(criteria) or not set(failed).issubset(set(criteria)):
            raise LifecycleError(
                "failed_acceptance_criteria_invalid",
                "failed_acceptance_criteria must be a non-empty subset of the approved acceptance_criteria.",
            )
        return OUTCOME_POST_MUTATION_FAILED

    if status == "executed" and outcome == OUTCOME_PASSED:
        expected_success_fields = set(SUCCESS_FIELDS)
        if records.ticket_index.get("cleanup_type") == "investigate":
            expected_success_fields.add("investigation_findings")
        if present_outcome_fields != expected_success_fields:
            raise LifecycleError(
                "success_record_invalid",
                "Passed records require the standard success fields and investigation_findings only for investigate tickets.",
            )
        actions = records.ticket_index.get("executed_actions")
        verification = records.ticket_index.get("post_execution_verification")
        criteria = records.ticket_payload.get("acceptance_criteria")
        if not _nonempty_text_list(actions):
            raise LifecycleError("executed_actions_invalid", "executed_actions must be a non-empty list.")
        if records.ticket_index.get("cleanup_type") == "investigate" and not _nonempty_text_list(
            records.ticket_index.get("investigation_findings")
        ):
            raise LifecycleError(
                "investigation_findings_invalid",
                "Passed investigate records require at least one investigation finding.",
            )
        if not _nonempty_text_list(criteria) or verification != criteria:
            raise LifecycleError(
                "post_execution_verification_incomplete",
                "post_execution_verification must equal all approved acceptance_criteria in ticket order.",
            )
        return OUTCOME_PASSED

    raise LifecycleError(
        "durable_outcome_invalid",
        "Durable lifecycle outcomes are limited to executed/passed and approved/post_mutation_failed.",
    )


def _semantic_snapshot(records: ControlRecords) -> dict[str, Any]:
    def without_lifecycle(value: dict[str, Any]) -> dict[str, Any]:
        return {key: item for key, item in value.items() if key not in LIFECYCLE_FIELDS}

    return {
        "plan_frontmatter": records.plan_frontmatter,
        "plan_index_metadata": {
            key: value for key, value in records.plan_index_payload.items() if key != "tickets"
        },
        "unselected_plan_tickets": [
            value for value in records.ticket_indexes if value is not records.ticket_index
        ],
        "plan_ticket_index": without_lifecycle(records.ticket_index),
        "ticket_frontmatter": without_lifecycle(records.ticket_frontmatter),
        "ticket_payload": without_lifecycle(records.ticket_payload),
    }


def _apply_outcome(
    records: ControlRecords,
    *,
    outcome: str,
    executed_actions: list[str] | None,
    verified_criteria: list[str] | None,
    changed_paths: list[str] | None,
    failed_criteria: list[str] | None,
    investigation_findings: list[str] | None,
) -> tuple[str, str]:
    if outcome not in ALLOWED_OUTCOMES:
        raise LifecycleError("outcome_unsupported", f"Unsupported durable lifecycle outcome {outcome!r}.")
    plan_index = records.ticket_index.copy()
    ticket_frontmatter = records.ticket_frontmatter.copy()
    ticket_payload = records.ticket_payload.copy()
    for artifact in (plan_index, ticket_payload):
        for field_name in OUTCOME_FIELDS:
            artifact.pop(field_name, None)
    for field_name in OUTCOME_FIELDS:
        ticket_frontmatter.pop(field_name, None)

    if outcome == OUTCOME_PASSED:
        if not _nonempty_text_list(executed_actions):
            raise LifecycleError("executed_actions_invalid", "Passed updates require at least one --executed-action.")
        criteria = ticket_payload.get("acceptance_criteria")
        if verified_criteria != criteria:
            raise LifecycleError(
                "post_execution_verification_incomplete",
                "Repeat every approved acceptance criterion with --verified-criterion in ticket order.",
            )
        lifecycle = {
            "status": "executed",
            "execution_approved": True,
            "included_in_current_plan": True,
            "execution_result": OUTCOME_PASSED,
            "executed_actions": list(executed_actions),
            "post_execution_verification": list(verified_criteria or []),
        }
        if records.ticket_index.get("cleanup_type") == "investigate":
            if not _nonempty_text_list(investigation_findings):
                raise LifecycleError(
                    "investigation_findings_invalid",
                    "Passed investigate updates require at least one --investigation-finding.",
                )
            lifecycle["investigation_findings"] = list(investigation_findings)
        elif investigation_findings:
            raise LifecycleError(
                "investigation_findings_unsupported",
                "--investigation-finding is valid only for investigate tickets.",
            )
    else:
        canonical_changed = _canonical_path_list(
            records.workspace_root,
            changed_paths,
            field_name="changed_paths",
        )
        approved_paths = {
            _canonical_workspace_path(records.workspace_root, item, field_name="affected_paths")
            for item in ticket_payload.get("affected_paths", [])
        }
        if not set(canonical_changed).issubset(approved_paths):
            raise LifecycleError(
                "changed_paths_outside_approved_scope",
                "Every changed path must belong to approved affected_paths.",
            )
        criteria = ticket_payload.get("acceptance_criteria")
        if not _nonempty_text_list(failed_criteria) or not _nonempty_text_list(criteria):
            raise LifecycleError(
                "failed_acceptance_criteria_invalid",
                "Post-mutation failure updates require at least one --failed-criterion.",
            )
        if not set(failed_criteria).issubset(set(criteria)):
            raise LifecycleError(
                "failed_acceptance_criteria_invalid",
                "Every failed criterion must exactly match an approved acceptance criterion.",
            )
        lifecycle = {
            "status": "approved",
            "execution_approved": True,
            "included_in_current_plan": True,
            "execution_result": OUTCOME_POST_MUTATION_FAILED,
            "changed_paths": canonical_changed,
            "failed_acceptance_criteria": list(failed_criteria),
        }

    for artifact in (plan_index, ticket_payload):
        artifact.update(lifecycle)
    ticket_frontmatter.update({key: lifecycle[key] for key in STATE_FIELDS})
    indexes = [plan_index if item is records.ticket_index else item for item in records.ticket_indexes]
    plan_index_payload = records.plan_index_payload.copy()
    plan_index_payload["tickets"] = indexes
    plan_text = _replace_plan_index(records.plan_text, plan_index_payload)
    ticket_text = _replace_frontmatter(records.ticket_text, ticket_frontmatter)
    ticket_text = _replace_ticket_payload(ticket_text, ticket_payload)
    return plan_text, ticket_text


def _digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _digest_path(path: Path) -> str:
    try:
        return _digest_bytes(path.read_bytes())
    except OSError as exc:
        raise LifecycleError("control_artifact_unreadable", f"Cannot hash {path}: {exc}") from exc


def _stage_file(path: Path, text: str) -> Path:
    descriptor, raw_temp_path = tempfile.mkstemp(prefix=f"{path.name}.lifecycle-", dir=path.parent)
    temp_path = Path(raw_temp_path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_path, path.stat().st_mode)
        return temp_path
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _replace_file(staged_path: Path, destination: Path) -> None:
    os.replace(staged_path, destination)


def _restore_file(path: Path, original_text: str) -> None:
    staged = _stage_file(path, original_text)
    try:
        _replace_file(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def _current_validation(root: Path, ticket_id: str) -> tuple[str | None, list[Mismatch], str | None]:
    try:
        records = _load_records(root, ticket_id)
        return _validate_lifecycle(records), [], None
    except LifecycleError as exc:
        return None, exc.mismatches, exc.message


def validate_lifecycle(workspace_root: Path, ticket_id: str) -> LifecycleResult:
    root = workspace_root.expanduser().resolve(strict=False)
    try:
        records = _load_records(root, ticket_id)
        state = _validate_lifecycle(records)
    except LifecycleError as exc:
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation="validate",
            classification="invalid",
            code=exc.code,
            message=exc.message,
            mismatches=exc.mismatches,
        )
    return LifecycleResult(
        workspace_root=str(root),
        ticket_id=ticket_id,
        operation="validate",
        classification="valid",
        lifecycle_state=state,
        message="Root plan and ticket lifecycle records agree.",
    )


def update_lifecycle(
    workspace_root: Path,
    ticket_id: str,
    *,
    outcome: str,
    executed_actions: list[str] | None = None,
    verified_criteria: list[str] | None = None,
    changed_paths: list[str] | None = None,
    failed_criteria: list[str] | None = None,
    investigation_findings: list[str] | None = None,
    replace_file: Callable[[Path, Path], None] = _replace_file,
) -> LifecycleResult:
    root = workspace_root.expanduser().resolve(strict=False)
    operation = f"update:{outcome}"
    try:
        records = _load_records(root, ticket_id)
        current_state = _validate_lifecycle(records)
    except LifecycleError as exc:
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation=operation,
            classification="refused",
            code=exc.code,
            message=exc.message,
            mismatches=exc.mismatches,
        )

    if current_state == OUTCOME_PASSED:
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation=operation,
            classification="skipped",
            lifecycle_state=current_state,
            code="ticket_already_executed",
            message="Ticket is consistently executed; no lifecycle record was changed.",
        )
    if current_state in {"proposed", "rejected"}:
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation=operation,
            classification="refused",
            lifecycle_state=current_state,
            code="approval_not_granted",
            message="Pre-mutation refusal is response-only; lifecycle records were not changed.",
        )

    if outcome == OUTCOME_PASSED and records.ticket_payload.get("cleanup_type") in {
        "consolidate",
        "delete_candidate",
    }:
        destructive_result = verify_destructive_cleanup.verify_post_execution(root, ticket_id)
        if not destructive_result.passed:
            first_issue = destructive_result.issues[0] if destructive_result.issues else None
            return LifecycleResult(
                workspace_root=str(root),
                ticket_id=ticket_id,
                operation=operation,
                classification="refused",
                lifecycle_state=current_state,
                code=first_issue.code if first_issue else "destructive_post_execution_verification_failed",
                message=(
                    "Destructive post-execution verification refused lifecycle completion: "
                    + (first_issue.message if first_issue else "the deterministic safety verifier did not pass.")
                ),
            )

    original_plan = records.plan_text
    original_ticket = records.ticket_text
    original_snapshot = _semantic_snapshot(records)
    try:
        candidate_plan, candidate_ticket = _apply_outcome(
            records,
            outcome=outcome,
            executed_actions=executed_actions,
            verified_criteria=verified_criteria,
            changed_paths=changed_paths,
            failed_criteria=failed_criteria,
            investigation_findings=investigation_findings,
        )
        candidate_records = _load_records(
            root,
            ticket_id,
            plan_text=candidate_plan,
            ticket_text=candidate_ticket,
        )
        candidate_state = _validate_lifecycle(candidate_records)
        if _semantic_snapshot(candidate_records) != original_snapshot:
            raise LifecycleError(
                "non_lifecycle_fields_changed",
                "Lifecycle update would change one or more non-lifecycle fields.",
            )
    except LifecycleError as exc:
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation=operation,
            classification="refused",
            lifecycle_state=current_state,
            code=exc.code,
            message=exc.message,
            mismatches=exc.mismatches,
        )

    staged_plan: Path | None = None
    staged_ticket: Path | None = None
    committed: list[tuple[Path, str, str]] = []
    expected_original = {
        records.plan_path: _digest_bytes(original_plan.encode("utf-8")),
        records.ticket_path: _digest_bytes(original_ticket.encode("utf-8")),
    }
    try:
        staged_plan = _stage_file(records.plan_path, candidate_plan)
        staged_ticket = _stage_file(records.ticket_path, candidate_ticket)

        staged_records = _load_records(
            root,
            ticket_id,
            plan_text=_read_text(staged_plan, code="staged_plan_unreadable"),
            ticket_text=_read_text(staged_ticket, code="staged_ticket_unreadable"),
        )
        if _validate_lifecycle(staged_records) != candidate_state:
            raise LifecycleError("staged_lifecycle_mismatch", "Staged lifecycle state differs from the requested outcome.")
        if _semantic_snapshot(staged_records) != original_snapshot:
            raise LifecycleError("non_lifecycle_fields_changed", "Staged update changed non-lifecycle fields.")

        for staged, destination, original_text, candidate_text in (
            (staged_ticket, records.ticket_path, original_ticket, candidate_ticket),
            (staged_plan, records.plan_path, original_plan, candidate_plan),
        ):
            if _digest_path(destination) != expected_original[destination]:
                raise LifecycleError(
                    "control_artifact_changed_concurrently",
                    f"{destination} changed after lifecycle staging; update stopped.",
                )
            replace_file(staged, destination)
            committed.append((destination, original_text, _digest_bytes(candidate_text.encode("utf-8"))))

        final_records = _load_records(root, ticket_id)
        final_state = _validate_lifecycle(final_records)
        if final_state != candidate_state or _semantic_snapshot(final_records) != original_snapshot:
            raise LifecycleError(
                "post_commit_validation_failed",
                "Committed lifecycle records did not verify as the requested outcome.",
            )
    except (LifecycleError, OSError) as exc:
        restore_errors: list[str] = []
        for destination, original_text, candidate_digest in reversed(committed):
            try:
                if _digest_path(destination) != candidate_digest:
                    restore_errors.append(f"{destination} changed again before rollback")
                    continue
                _restore_file(destination, original_text)
            except (LifecycleError, OSError) as restore_exc:
                restore_errors.append(f"{destination}: {restore_exc}")
        restored_state, mismatches, validation_message = _current_validation(root, ticket_id)
        restored = not restore_errors and not mismatches and restored_state == current_state
        if isinstance(exc, LifecycleError):
            reason_code = exc.code
            reason_message = exc.message
        else:
            reason_code = "lifecycle_update_interrupted"
            reason_message = str(exc)
        if restored:
            code = "lifecycle_update_interrupted_consistency_restored"
            message = f"Lifecycle update stopped ({reason_code}: {reason_message}); original consistency was restored."
        else:
            code = "lifecycle_update_interrupted_mismatch"
            details = "; ".join(restore_errors) if restore_errors else validation_message or "unknown mismatch"
            message = f"Lifecycle update stopped ({reason_code}: {reason_message}); consistency could not be restored: {details}."
        return LifecycleResult(
            workspace_root=str(root),
            ticket_id=ticket_id,
            operation=operation,
            classification="update_failed",
            durable_record_written=False,
            lifecycle_state=restored_state,
            code=code,
            message=message,
            mismatches=mismatches,
        )
    finally:
        if staged_plan is not None:
            staged_plan.unlink(missing_ok=True)
        if staged_ticket is not None:
            staged_ticket.unlink(missing_ok=True)

    return LifecycleResult(
        workspace_root=str(root),
        ticket_id=ticket_id,
        operation=operation,
        classification="updated",
        durable_record_written=True,
        lifecycle_state=candidate_state,
        message="Root plan and ticket lifecycle records were updated and verified.",
        changed_control_artifacts=[
            records.plan_path.relative_to(root).as_posix(),
            records.ticket_path.relative_to(root).as_posix(),
        ],
    )


def render_text(result: LifecycleResult) -> str:
    lines = [
        f"LIFECYCLE {result.classification.upper()}: {result.ticket_id}",
        result.message or "",
    ]
    if result.code:
        lines.append(f"Code: {result.code}")
    if result.lifecycle_state:
        lines.append(f"State: {result.lifecycle_state}")
    for mismatch in result.mismatches:
        lines.append(f"Mismatch {mismatch.field}: {json.dumps(mismatch.values, sort_keys=True)}")
    return "\n".join(line for line in lines if line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate or atomically reconcile root-plan and ticket lifecycle records.",
    )
    parser.add_argument("workspace_root", nargs="?", default=".")
    parser.add_argument("--ticket", required=True, help="The WC-### ticket ID to validate or update.")
    parser.add_argument("--validate-only", action="store_true", help="Validate lifecycle parity without writing.")
    parser.add_argument("--outcome", choices=sorted(ALLOWED_OUTCOMES), help="Durable outcome to write.")
    parser.add_argument("--executed-action", action="append", dest="executed_actions")
    parser.add_argument("--verified-criterion", action="append", dest="verified_criteria")
    parser.add_argument("--changed-path", action="append", dest="changed_paths")
    parser.add_argument("--failed-criterion", action="append", dest="failed_criteria")
    parser.add_argument("--investigation-finding", action="append", dest="investigation_findings")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Emit machine-readable JSON.")
    args = parser.parse_args(argv)

    if args.validate_only == bool(args.outcome):
        parser.error("choose exactly one of --validate-only or --outcome")
    if args.validate_only:
        result = validate_lifecycle(Path(args.workspace_root), args.ticket)
    else:
        result = update_lifecycle(
            Path(args.workspace_root),
            args.ticket,
            outcome=args.outcome,
            executed_actions=args.executed_actions,
            verified_criteria=args.verified_criteria,
            changed_paths=args.changed_paths,
            failed_criteria=args.failed_criteria,
            investigation_findings=args.investigation_findings,
        )
    if args.json_output:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(result))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
