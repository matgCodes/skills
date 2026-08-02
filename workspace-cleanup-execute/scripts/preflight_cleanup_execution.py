#!/usr/bin/env python3
"""Read-only preflight for approved workspace-cleanup execution tickets."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

import yaml


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
if str(SCRIPT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIRECTORY))

import destructive_cleanup_safety  # noqa: E402


PLAN_FILENAME = "WORKSPACE_CLEANUP_PLAN.md"
SYNTHESIS_FILENAME = "WORKSPACE_SYNTHESIS.md"
TICKET_DIRECTORY = "tickets"
TICKET_ID_PATTERN = re.compile(r"^WC-\d{3}$")
TICKET_FILENAME_PATTERN = re.compile(r"^WC-\d{3}-[a-z0-9][a-z0-9-]*\.md$")

ALLOWED_STATUSES = {"proposed", "approved", "executed", "rejected"}
ALLOWED_CLEANUP_TYPES = {
    "keep",
    "cross_link",
    "mark_stale",
    "consolidate",
    "delete_candidate",
    "investigate",
}
ALLOWED_OVERLAP_CLASSES = destructive_cleanup_safety.ALLOWED_OVERLAP_CLASSES
ALLOWED_DELETION_RATIONALES = destructive_cleanup_safety.ALLOWED_DELETION_RATIONALES
INVESTIGATE_MUTATION_FIELDS = {
    "source_paths",
    "survivor_target",
    "preserve_requirements",
    "superseded_by",
    "safe_recovery_path",
    "deletion_rationale",
    "source_mutation",
    "source_mutations",
    "follow_on_cleanup",
}
INVESTIGATE_MUTATION_ACTION = re.compile(
    r"\b(delete|remove|rename|move|write|rewrite|edit|modify|append|merge|consolidate|cross[- ]?link|mark stale|supersede)\b",
    re.IGNORECASE,
)

REQUIRED_PLAN_INDEX_FIELDS = {
    "ticket_id",
    "path",
    "status",
    "execution_approved",
    "included_in_current_plan",
    "cleanup_type",
    "affected_paths",
    "prerequisites",
}
REQUIRED_TICKET_FRONTMATTER_FIELDS = {
    "artifact_type",
    "schema_version",
    "ticket_id",
    "status",
    "execution_approved",
    "included_in_current_plan",
    "cleanup_type",
    "affected_paths",
    "source_synthesis",
    "source_plan",
}
REQUIRED_TICKET_PAYLOAD_FIELDS = {
    "ticket_id",
    "status",
    "execution_approved",
    "included_in_current_plan",
    "cleanup_type",
    "affected_paths",
    "evidence",
    "proposed_action",
    "acceptance_criteria",
    "rollback_notes",
    "blocking_questions",
    "prerequisites",
    "source_synthesis",
    "source_plan",
}

DEPENDENCY_FIELD = "prerequisites"
UNSUPPORTED_DEPENDENCY_FIELDS = {"blocked_by", "blockers", "dependencies", "depends_on"}


@dataclass(frozen=True)
class Refusal:
    code: str
    message: str


@dataclass
class TicketReport:
    ticket_id: str
    path: str | None
    classification: str
    prerequisites: list[str] = field(default_factory=list)
    execution_result: str | None = None
    refusal_codes: list[str] = field(default_factory=list)
    refusals: list[Refusal] = field(default_factory=list)


@dataclass
class PreflightResult:
    workspace_root: str
    mode: str
    reports: list[TicketReport] = field(default_factory=list)
    fatal_refusals: list[Refusal] = field(default_factory=list)
    execution_order: list[str] = field(default_factory=list)

    @property
    def executable(self) -> list[str]:
        return list(self.execution_order)

    @property
    def refused(self) -> list[str]:
        return [report.ticket_id for report in self.reports if report.classification == "refused"]

    @property
    def skipped(self) -> list[str]:
        return [report.ticket_id for report in self.reports if report.classification == "skipped"]

    @property
    def passed(self) -> bool:
        return not self.fatal_refusals and not self.refused

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_root": self.workspace_root,
            "mode": self.mode,
            "passed": self.passed,
            "fatal_refusals": [asdict(refusal) for refusal in self.fatal_refusals],
            "summary": {
                "executable": self.executable,
                "refused": self.refused,
                "skipped": self.skipped,
            },
            "tickets": [
                {
                    **asdict(report),
                    "refusals": [asdict(refusal) for refusal in report.refusals],
                }
                for report in self.reports
            ],
        }


def refusal(code: str, message: str) -> Refusal:
    return Refusal(code=code, message=message)


def add_refusal(refusals: list[Refusal], code: str, message: str) -> None:
    if code not in {item.code for item in refusals}:
        refusals.append(refusal(code, message))


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, Refusal | None]:
    match = re.match(r"\A---\n(?P<yaml>.*?)\n---(?:\n|\Z)", text, re.DOTALL)
    if match is None:
        return None, refusal("frontmatter_missing", "Missing or invalid YAML frontmatter.")
    try:
        parsed = yaml.safe_load(match.group("yaml"))
    except yaml.YAMLError as exc:
        return None, refusal("frontmatter_malformed", f"Invalid YAML frontmatter: {exc}")
    if not isinstance(parsed, dict):
        return None, refusal("frontmatter_malformed", "YAML frontmatter must be a mapping.")
    return parsed, None


def parse_plan_ticket_index(text: str) -> tuple[list[Any] | None, Refusal | None]:
    sections = list(
        re.finditer(
            r"^## Proposed Cleanup Tickets\s*$\n(?P<body>.*?)(?=^## |\Z)",
            text,
            re.MULTILINE | re.DOTALL,
        )
    )
    if len(sections) != 1:
        return None, refusal(
            "plan_ticket_index_ambiguous",
            "The plan must contain exactly one Proposed Cleanup Tickets section.",
        )
    yaml_blocks = re.findall(r"```yaml\s*\n(.*?)\n```", sections[0].group("body"), re.DOTALL)
    if len(yaml_blocks) != 1:
        return None, refusal(
            "plan_ticket_index_ambiguous",
            "The Proposed Cleanup Tickets section must contain exactly one fenced YAML block.",
        )
    try:
        parsed = yaml.safe_load(yaml_blocks[0])
    except yaml.YAMLError as exc:
        return None, refusal("plan_ticket_index_malformed", f"Invalid ticket-index YAML: {exc}")
    if not isinstance(parsed, dict) or not isinstance(parsed.get("tickets"), list):
        return None, refusal(
            "plan_ticket_index_malformed",
            "Proposed Cleanup Tickets YAML must be a mapping with a tickets list.",
        )
    return parsed["tickets"], None


def parse_ticket_payload(text: str) -> tuple[dict[str, Any] | None, Refusal | None]:
    yaml_blocks = re.findall(r"```yaml\s*\n(.*?)\n```", text, re.DOTALL)
    if len(yaml_blocks) != 1:
        return None, refusal(
            "ticket_payload_ambiguous",
            "A cleanup ticket must contain exactly one fenced YAML payload.",
        )
    try:
        parsed = yaml.safe_load(yaml_blocks[0])
    except yaml.YAMLError as exc:
        return None, refusal("ticket_payload_malformed", f"Invalid ticket YAML payload: {exc}")
    if not isinstance(parsed, dict):
        return None, refusal("ticket_payload_malformed", "Ticket YAML payload must be a mapping.")
    return parsed, None


def missing_fields(data: dict[str, Any], fields: Iterable[str]) -> list[str]:
    return sorted(field_name for field_name in fields if field_name not in data)


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_text_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(nonempty_text(item) for item in value)


def notes_present(value: Any) -> bool:
    return nonempty_text(value) or nonempty_text_list(value)


def prerequisite_ids(value: Any, ticket_id: str, refusals: list[Refusal]) -> list[str]:
    if not isinstance(value, list):
        add_refusal(
            refusals,
            "prerequisites_invalid",
            "prerequisites must be a list of WC-### ticket IDs; use [] when there are none.",
        )
        return []
    if any(not isinstance(item, str) or not TICKET_ID_PATTERN.fullmatch(item) for item in value):
        add_refusal(
            refusals,
            "prerequisites_invalid",
            "Every prerequisites entry must be a WC-### ticket ID.",
        )
        return []
    if len(value) != len(set(value)):
        add_refusal(refusals, "prerequisites_duplicate", "prerequisites contains a duplicate ticket ID.")
    if ticket_id in value:
        add_refusal(refusals, "prerequisite_self_reference", "A ticket cannot name itself as a prerequisite.")
    return list(value)


def evidence_paths(value: Any) -> tuple[list[str], bool]:
    if not isinstance(value, list) or not value:
        return [], False
    paths: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            paths.append(item)
        elif isinstance(item, dict) and nonempty_text(item.get("path")):
            paths.append(item["path"])
        else:
            return [], False
    return paths, True


def canonical_path(
    workspace_root: Path,
    raw_path: Any,
    *,
    require_exists: bool,
    field_name: str,
) -> tuple[str | None, Refusal | None]:
    if not nonempty_text(raw_path):
        return None, refusal(f"{field_name}_invalid", f"{field_name} must be a non-empty path string.")
    candidate = Path(raw_path).expanduser()
    resolved = candidate.resolve(strict=False) if candidate.is_absolute() else (workspace_root / candidate).resolve(strict=False)
    try:
        relative = resolved.relative_to(workspace_root)
    except ValueError:
        return None, refusal(
            f"{field_name}_workspace_escape",
            f"{field_name} {raw_path!r} resolves outside the active workspace root.",
        )
    if require_exists and not resolved.exists():
        return None, refusal(f"{field_name}_missing", f"{field_name} {raw_path!r} does not exist.")
    return relative.as_posix() or ".", None


def canonical_path_list(
    workspace_root: Path,
    value: Any,
    *,
    require_exists: bool,
    field_name: str,
) -> tuple[tuple[str, ...] | None, list[Refusal]]:
    refusals: list[Refusal] = []
    if not isinstance(value, list) or not value:
        return None, [refusal(f"{field_name}_invalid", f"{field_name} must be a non-empty list of paths.")]
    canonical: list[str] = []
    for raw_path in value:
        normalized, path_refusal = canonical_path(
            workspace_root,
            raw_path,
            require_exists=require_exists,
            field_name=field_name,
        )
        if path_refusal:
            refusals.append(path_refusal)
        elif normalized is not None:
            canonical.append(normalized)
    if len(canonical) != len(set(canonical)):
        refusals.append(refusal(f"{field_name}_duplicate", f"{field_name} contains duplicate canonical paths."))
    return tuple(sorted(canonical)) if not refusals else None, refusals


def parity_value(
    sources: list[tuple[str, dict[str, Any]]],
    field_name: str,
    refusals: list[Refusal],
    *,
    code: str,
) -> Any:
    values = [(name, source.get(field_name)) for name, source in sources]
    if any(field_name not in source for _, source in sources):
        add_refusal(refusals, f"{field_name}_missing", f"{field_name} is missing from one or more control artifacts.")
        return None
    first = values[0][1]
    if any(value != first for _, value in values[1:]):
        rendered = ", ".join(f"{name}={value!r}" for name, value in values)
        add_refusal(refusals, code, f"{field_name} differs across control artifacts: {rendered}.")
        return None
    return first


def validate_plan_frontmatter(
    workspace_root: Path,
    plan_path: Path,
    frontmatter: dict[str, Any],
    fatal_refusals: list[Refusal],
) -> None:
    required = {"artifact_type", "schema_version", "workspace_root", "source_synthesis", "ticket_directory"}
    missing = missing_fields(frontmatter, required)
    if missing:
        add_refusal(
            fatal_refusals,
            "plan_schema_incomplete",
            f"Plan frontmatter is missing required fields: {', '.join(missing)}.",
        )
    if frontmatter.get("artifact_type") != "workspace_cleanup_plan":
        add_refusal(fatal_refusals, "plan_artifact_type_invalid", "Plan artifact_type must be workspace_cleanup_plan.")
    if frontmatter.get("schema_version") != "1.0":
        add_refusal(fatal_refusals, "plan_schema_version_unsupported", "Plan schema_version must be 1.0.")

    expected_paths = {
        "workspace_root": workspace_root,
        "source_synthesis": workspace_root / SYNTHESIS_FILENAME,
        "ticket_directory": workspace_root / TICKET_DIRECTORY,
    }
    for field_name, expected in expected_paths.items():
        raw_value = frontmatter.get(field_name)
        normalized, path_refusal = canonical_path(
            workspace_root,
            raw_value,
            require_exists=field_name == "ticket_directory",
            field_name=f"plan_{field_name}",
        )
        if path_refusal:
            fatal_refusals.append(path_refusal)
            continue
        expected_relative = expected.resolve(strict=False).relative_to(workspace_root).as_posix() or "."
        if normalized != expected_relative:
            add_refusal(
                fatal_refusals,
                f"plan_{field_name}_mismatch",
                f"Plan {field_name} does not identify the active workspace artifact.",
            )

    if plan_path.resolve(strict=False) != (workspace_root / PLAN_FILENAME).resolve(strict=False):
        add_refusal(fatal_refusals, "plan_path_invalid", "The cleanup plan must be root-level WORKSPACE_CLEANUP_PLAN.md.")


def validate_ticket_provenance(
    workspace_root: Path,
    plan_path: Path,
    plan_frontmatter: dict[str, Any],
    ticket_frontmatter: dict[str, Any],
    payload: dict[str, Any],
    refusals: list[Refusal],
) -> None:
    for field_name, expected in (
        ("source_plan", plan_path),
        ("source_synthesis", workspace_root / SYNTHESIS_FILENAME),
    ):
        normalized_values: list[str] = []
        for source_name, source in (
            ("ticket frontmatter", ticket_frontmatter),
            ("ticket payload", payload),
        ):
            normalized, path_refusal = canonical_path(
                workspace_root,
                source.get(field_name),
                require_exists=field_name == "source_plan",
                field_name=field_name,
            )
            if path_refusal:
                add_refusal(refusals, path_refusal.code, f"{source_name}: {path_refusal.message}")
            elif normalized is not None:
                normalized_values.append(normalized)
        expected_relative = expected.resolve(strict=False).relative_to(workspace_root).as_posix()
        if normalized_values and (
            len(set(normalized_values)) != 1 or normalized_values[0] != expected_relative
        ):
            add_refusal(
                refusals,
                f"{field_name}_mismatch",
                f"Ticket {field_name} must agree with the active plan provenance.",
            )

    plan_source, plan_source_refusal = canonical_path(
        workspace_root,
        plan_frontmatter.get("source_synthesis"),
        require_exists=False,
        field_name="plan_source_synthesis",
    )
    ticket_source, ticket_source_refusal = canonical_path(
        workspace_root,
        payload.get("source_synthesis"),
        require_exists=False,
        field_name="source_synthesis",
    )
    if plan_source_refusal:
        add_refusal(refusals, plan_source_refusal.code, plan_source_refusal.message)
    if ticket_source_refusal:
        add_refusal(refusals, ticket_source_refusal.code, ticket_source_refusal.message)
    if plan_source is not None and ticket_source is not None and plan_source != ticket_source:
        add_refusal(refusals, "source_synthesis_mismatch", "Plan and ticket synthesis provenance do not agree.")


def validate_plan_readiness(ticket_index: dict[str, Any], refusals: list[Refusal]) -> None:
    if "execution_readiness" not in ticket_index:
        return
    readiness = ticket_index["execution_readiness"]
    if not isinstance(readiness, dict):
        add_refusal(refusals, "plan_readiness_malformed", "execution_readiness must be a mapping when present.")
        return
    if readiness.get("ready") is not True:
        add_refusal(refusals, "plan_readiness_not_ready", "The plan execution-readiness block does not mark this ticket ready.")
    refusal_conditions = ticket_index.get("refusal_conditions", [])
    if not isinstance(refusal_conditions, list):
        add_refusal(refusals, "plan_refusal_conditions_malformed", "refusal_conditions must be a list.")
    elif refusal_conditions:
        add_refusal(refusals, "plan_refusal_conditions_present", "The plan still records refusal conditions for this ticket.")


def validate_type_specific_scope(
    workspace_root: Path,
    cleanup_type: Any,
    ticket_index: dict[str, Any],
    payload: dict[str, Any],
    affected_paths: tuple[str, ...] | None,
    require_exists: bool,
    refusals: list[Refusal],
) -> None:
    if cleanup_type == "consolidate":
        fields = {"overlap_class", "survivor_target", "source_paths", "preserve_requirements"}
        missing_plan = missing_fields(ticket_index, fields)
        missing_ticket = missing_fields(payload, fields)
        if missing_plan or missing_ticket:
            add_refusal(
                refusals,
                "consolidation_scope_incomplete",
                "Consolidation scope must be present in both the plan index and ticket payload.",
            )
            return
        if ticket_index.get("overlap_class") != payload.get("overlap_class"):
            add_refusal(refusals, "consolidation_scope_mismatch", "Consolidation overlap_class differs between plan and ticket.")
        if payload.get("overlap_class") not in ALLOWED_OVERLAP_CLASSES:
            add_refusal(refusals, "overlap_class_unsupported", "Consolidation overlap_class must be bloating or conflicting.")

        survivor_values: list[str] = []
        for source_name, source in (("plan", ticket_index), ("ticket", payload)):
            normalized, path_refusal = canonical_path(
                workspace_root,
                source.get("survivor_target"),
                require_exists=require_exists,
                field_name="survivor_target",
            )
            if path_refusal:
                add_refusal(refusals, path_refusal.code, f"{source_name}: {path_refusal.message}")
            elif normalized:
                survivor_values.append(normalized)
        if len(survivor_values) == 2 and survivor_values[0] != survivor_values[1]:
            add_refusal(refusals, "consolidation_scope_mismatch", "Consolidation survivor_target differs between plan and ticket.")

        plan_sources, plan_refusals = canonical_path_list(
            workspace_root,
            ticket_index.get("source_paths"),
            require_exists=require_exists,
            field_name="source_paths",
        )
        ticket_sources, ticket_refusals = canonical_path_list(
            workspace_root,
            payload.get("source_paths"),
            require_exists=require_exists,
            field_name="source_paths",
        )
        for item in plan_refusals + ticket_refusals:
            add_refusal(refusals, item.code, item.message)
        if plan_sources is not None and ticket_sources is not None and plan_sources != ticket_sources:
            add_refusal(refusals, "consolidation_scope_mismatch", "Consolidation source_paths differ between plan and ticket.")
        if ticket_index.get("preserve_requirements") != payload.get("preserve_requirements"):
            add_refusal(refusals, "consolidation_scope_mismatch", "Consolidation preserve_requirements differ between plan and ticket.")
        if not nonempty_text_list(payload.get("preserve_requirements")):
            add_refusal(refusals, "preserve_requirements_invalid", "Consolidation requires non-empty preserve_requirements.")

        scoped_paths = set(affected_paths or ())
        if survivor_values and survivor_values[-1] not in scoped_paths:
            add_refusal(refusals, "consolidation_scope_outside_affected_paths", "survivor_target is not in affected_paths.")
        if ticket_sources is not None and not set(ticket_sources).issubset(scoped_paths):
            add_refusal(refusals, "consolidation_scope_outside_affected_paths", "source_paths are not all in affected_paths.")

    elif cleanup_type == "delete_candidate":
        fields = {"superseded_by", "safe_recovery_path", "deletion_rationale"}
        if missing_fields(ticket_index, fields) or missing_fields(payload, fields):
            add_refusal(
                refusals,
                "deletion_scope_incomplete",
                "Deletion safety scope must be present in both the plan index and ticket payload.",
            )
            return
        for field_name in fields:
            if ticket_index.get(field_name) != payload.get(field_name):
                add_refusal(refusals, "deletion_scope_mismatch", f"Deletion field {field_name} differs between plan and ticket.")
        replacement_paths, replacement_refusals = canonical_path_list(
            workspace_root,
            payload.get("superseded_by"),
            require_exists=require_exists,
            field_name="superseded_by",
        )
        del replacement_paths
        for item in replacement_refusals:
            add_refusal(refusals, item.code, item.message)
        if not nonempty_text(payload.get("safe_recovery_path")):
            add_refusal(refusals, "safe_recovery_path_invalid", "Deletion requires a non-empty safe_recovery_path.")
        if payload.get("deletion_rationale") not in ALLOWED_DELETION_RATIONALES:
            add_refusal(refusals, "deletion_rationale_unsupported", "Deletion rationale is not in the v1 vocabulary.")

    elif cleanup_type == "investigate":
        for source_name, source in (("plan index", ticket_index), ("ticket payload", payload)):
            forbidden = sorted(field_name for field_name in INVESTIGATE_MUTATION_FIELDS if field_name in source)
            if forbidden:
                add_refusal(
                    refusals,
                    "investigate_source_mutation_authorized",
                    f"Investigate tickets may not authorize source cleanup fields in {source_name}: {', '.join(forbidden)}.",
                )
        if INVESTIGATE_MUTATION_ACTION.search(str(payload.get("proposed_action", ""))):
            add_refusal(
                refusals,
                "investigate_source_mutation_authorized",
                "Investigate proposed_action must be read-only; represent source cleanup as a separately approved ticket.",
            )

    if cleanup_type in {"consolidate", "delete_candidate"} and require_exists:
        destructive_validation = destructive_cleanup_safety.validate_destructive_scope(
            workspace_root,
            ticket_index,
            payload,
            phase=destructive_cleanup_safety.PHASE_PREFLIGHT,
        )
        for issue in destructive_validation.issues:
            add_refusal(refusals, issue.code, issue.message)


def classify_ticket(
    workspace_root: Path,
    plan_path: Path,
    plan_frontmatter: dict[str, Any],
    ticket_index: dict[str, Any],
) -> TicketReport:
    ticket_id = ticket_index.get("ticket_id") if isinstance(ticket_index.get("ticket_id"), str) else "<unknown>"
    raw_ticket_path = ticket_index.get("path")
    report = TicketReport(ticket_id=ticket_id, path=str(raw_ticket_path) if raw_ticket_path is not None else None, classification="refused")
    refusals: list[Refusal] = []

    missing_index = missing_fields(ticket_index, REQUIRED_PLAN_INDEX_FIELDS)
    if missing_index:
        add_refusal(refusals, "plan_ticket_schema_incomplete", f"Plan ticket index is missing: {', '.join(missing_index)}.")

    if not TICKET_ID_PATTERN.fullmatch(ticket_id):
        add_refusal(refusals, "ticket_id_invalid", f"Ticket ID {ticket_id!r} does not match WC-###.")

    ticket_relative, ticket_path_refusal = canonical_path(
        workspace_root,
        raw_ticket_path,
        require_exists=True,
        field_name="ticket_path",
    )
    ticket_path: Path | None = None
    if ticket_path_refusal:
        refusals.append(ticket_path_refusal)
    elif ticket_relative is not None:
        ticket_path = workspace_root / ticket_relative
        tickets_root = (workspace_root / TICKET_DIRECTORY).resolve(strict=False)
        try:
            ticket_path.resolve(strict=False).relative_to(tickets_root)
        except ValueError:
            add_refusal(refusals, "ticket_path_outside_ticket_directory", "Ticket path is not under the root tickets directory.")
        if not TICKET_FILENAME_PATTERN.fullmatch(ticket_path.name):
            add_refusal(refusals, "ticket_filename_invalid", "Ticket filename must match WC-###-short-slug.md.")
        elif not ticket_path.name.startswith(f"{ticket_id}-"):
            add_refusal(refusals, "ticket_identity_mismatch", "Ticket filename does not match the indexed ticket ID.")

    if ticket_path is not None and not ticket_path.is_file():
        add_refusal(refusals, "ticket_not_file", "Indexed ticket path does not identify a regular file.")
    if ticket_path is None or not ticket_path.is_file():
        report.refusals = refusals
        report.refusal_codes = [item.code for item in refusals]
        return report

    try:
        text = ticket_path.read_text(encoding="utf-8")
    except OSError as exc:
        add_refusal(refusals, "ticket_unreadable", f"Cannot read ticket file: {exc}")
        report.refusals = refusals
        report.refusal_codes = [item.code for item in refusals]
        return report

    frontmatter, frontmatter_refusal = parse_frontmatter(text)
    payload, payload_refusal = parse_ticket_payload(text)
    if frontmatter_refusal:
        refusals.append(frontmatter_refusal)
    if payload_refusal:
        refusals.append(payload_refusal)
    if not isinstance(frontmatter, dict) or not isinstance(payload, dict):
        report.refusals = refusals
        report.refusal_codes = [item.code for item in refusals]
        return report

    missing_frontmatter = missing_fields(frontmatter, REQUIRED_TICKET_FRONTMATTER_FIELDS)
    missing_payload = missing_fields(payload, REQUIRED_TICKET_PAYLOAD_FIELDS)
    if missing_frontmatter or missing_payload:
        details = []
        if missing_frontmatter:
            details.append(f"frontmatter: {', '.join(missing_frontmatter)}")
        if missing_payload:
            details.append(f"payload: {', '.join(missing_payload)}")
        add_refusal(refusals, "ticket_schema_incomplete", f"Ticket schema is incomplete ({'; '.join(details)}).")
    if frontmatter.get("artifact_type") != "workspace_cleanup_ticket":
        add_refusal(refusals, "ticket_artifact_type_invalid", "Ticket artifact_type must be workspace_cleanup_ticket.")
    if frontmatter.get("schema_version") != "1.0":
        add_refusal(refusals, "ticket_schema_version_unsupported", "Ticket schema_version must be 1.0.")

    sources = [("plan", ticket_index), ("ticket frontmatter", frontmatter), ("ticket payload", payload)]
    identity = parity_value(sources, "ticket_id", refusals, code="ticket_identity_mismatch")
    status = parity_value(sources, "status", refusals, code="lifecycle_state_mismatch")
    approval = parity_value(sources, "execution_approved", refusals, code="approval_state_mismatch")
    included = parity_value(sources, "included_in_current_plan", refusals, code="current_plan_state_mismatch")
    cleanup_type = parity_value(sources, "cleanup_type", refusals, code="cleanup_type_mismatch")
    prerequisites = parity_value(
        [("plan", ticket_index), ("ticket payload", payload)],
        DEPENDENCY_FIELD,
        refusals,
        code="prerequisites_mismatch",
    )
    if prerequisites is not None:
        report.prerequisites = prerequisite_ids(prerequisites, ticket_id, refusals)
    unsupported_fields = sorted(
        field_name
        for field_name in UNSUPPORTED_DEPENDENCY_FIELDS
        if field_name in ticket_index or field_name in payload
    )
    if unsupported_fields:
        add_refusal(
            refusals,
            "dependency_field_unsupported",
            "Use only prerequisites for dependency data; remove unsupported fields: "
            + ", ".join(unsupported_fields)
            + ".",
        )
    if DEPENDENCY_FIELD in frontmatter:
        add_refusal(
            refusals,
            "dependency_field_wrong_location",
            "prerequisites belongs only in the plan ticket index and ticket YAML payload, not ticket frontmatter.",
        )

    missing_outcome = object()
    plan_execution_result = ticket_index.get("execution_result", missing_outcome)
    ticket_execution_result = payload.get("execution_result", missing_outcome)
    if plan_execution_result != ticket_execution_result:
        add_refusal(
            refusals,
            "lifecycle_outcome_mismatch",
            "execution_result differs between the plan index and ticket payload.",
        )
    elif plan_execution_result is not missing_outcome:
        if not isinstance(plan_execution_result, str):
            add_refusal(refusals, "execution_result_invalid", "execution_result must be a string when present.")
        else:
            report.execution_result = plan_execution_result

    if identity is not None and identity != ticket_id:
        add_refusal(refusals, "ticket_identity_mismatch", "Indexed and ticket identities do not agree.")
    if status not in ALLOWED_STATUSES:
        add_refusal(refusals, "lifecycle_state_unsupported", f"Unsupported lifecycle status {status!r}.")
    if not isinstance(approval, bool):
        add_refusal(refusals, "approval_state_invalid", "execution_approved must be a boolean.")
    if not isinstance(included, bool):
        add_refusal(refusals, "current_plan_state_invalid", "included_in_current_plan must be a boolean.")
    elif included is not True:
        add_refusal(refusals, "ticket_stale", "Ticket is not included in the current plan.")
    if cleanup_type not in ALLOWED_CLEANUP_TYPES:
        add_refusal(refusals, "cleanup_type_unsupported", f"Unsupported cleanup_type {cleanup_type!r}.")

    lifecycle_skipped = status == "executed" and approval is True and included is True
    lifecycle_executable = status == "approved" and approval is True and included is True
    if status == "approved" and approval is not True:
        add_refusal(refusals, "approval_state_invalid", "status: approved requires execution_approved: true.")
    elif status in {"proposed", "rejected"}:
        if approval is not False:
            add_refusal(refusals, "approval_state_invalid", "Only approved or executed tickets may retain execution approval.")
        add_refusal(refusals, "approval_not_granted", f"Ticket status {status!r} is not executable.")
    elif status == "executed" and approval is not True:
        add_refusal(refusals, "approval_state_invalid", "Executed tickets must preserve execution_approved: true.")

    plan_affected, plan_affected_refusals = canonical_path_list(
        workspace_root,
        ticket_index.get("affected_paths"),
        require_exists=not lifecycle_skipped,
        field_name="affected_paths",
    )
    frontmatter_affected, frontmatter_affected_refusals = canonical_path_list(
        workspace_root,
        frontmatter.get("affected_paths"),
        require_exists=not lifecycle_skipped,
        field_name="affected_paths",
    )
    payload_affected, payload_affected_refusals = canonical_path_list(
        workspace_root,
        payload.get("affected_paths"),
        require_exists=not lifecycle_skipped,
        field_name="affected_paths",
    )
    for item in plan_affected_refusals + frontmatter_affected_refusals + payload_affected_refusals:
        add_refusal(refusals, item.code, item.message)
    affected_sets = [item for item in (plan_affected, frontmatter_affected, payload_affected) if item is not None]
    if len(affected_sets) == 3 and len(set(affected_sets)) != 1:
        add_refusal(refusals, "affected_paths_mismatch", "Canonical affected_paths differ between plan and ticket.")

    evidence, evidence_valid = evidence_paths(payload.get("evidence"))
    if not evidence_valid:
        add_refusal(refusals, "evidence_invalid", "evidence must be a non-empty list of path references.")
    else:
        for raw_path in evidence:
            _normalized, evidence_refusal = canonical_path(
                workspace_root,
                raw_path,
                require_exists=False,
                field_name="evidence_path",
            )
            if evidence_refusal:
                add_refusal(refusals, evidence_refusal.code, evidence_refusal.message)

    if not nonempty_text(payload.get("proposed_action")):
        add_refusal(refusals, "proposed_action_invalid", "proposed_action must be a non-empty string.")
    if not nonempty_text_list(payload.get("acceptance_criteria")):
        add_refusal(refusals, "acceptance_criteria_invalid", "acceptance_criteria must be a non-empty list of measurable conditions.")
    if not notes_present(payload.get("rollback_notes")):
        add_refusal(refusals, "rollback_notes_invalid", "rollback_notes must contain recovery or undo guidance.")
    if not isinstance(payload.get("blocking_questions"), list):
        add_refusal(refusals, "blocking_questions_invalid", "blocking_questions must be a list.")
    elif payload.get("blocking_questions"):
        add_refusal(refusals, "blocking_questions_present", "Ticket has unresolved blocking questions.")

    validate_ticket_provenance(
        workspace_root,
        plan_path,
        plan_frontmatter,
        frontmatter,
        payload,
        refusals,
    )
    validate_plan_readiness(ticket_index, refusals)
    validate_type_specific_scope(
        workspace_root,
        cleanup_type,
        ticket_index,
        payload,
        payload_affected,
        not lifecycle_skipped,
        refusals,
    )

    if refusals:
        report.classification = "refused"
    elif lifecycle_skipped:
        report.classification = "skipped"
    elif lifecycle_executable:
        report.classification = "executable"
    else:
        add_refusal(refusals, "approval_not_granted", "Ticket is not approved and current for execution.")
        report.classification = "refused"
    report.refusals = refusals
    report.refusal_codes = [item.code for item in refusals]
    return report


def refuse_report(report: TicketReport, code: str, message: str) -> None:
    add_refusal(report.refusals, code, message)
    report.refusal_codes = [item.code for item in report.refusals]
    report.classification = "refused"


def apply_dependency_frontier(
    result: PreflightResult,
    selected_reports: list[TicketReport],
    all_reports: dict[str, TicketReport],
    plan_order: dict[str, int],
) -> None:
    """Project a safe serial order; runtime must still re-preflight each ticket."""
    selected_ids = {report.ticket_id for report in selected_reports if report.ticket_id in all_reports}

    relevant_ids: set[str] = set()
    closure_pending = list(selected_ids)
    while closure_pending:
        ticket_id = closure_pending.pop()
        if ticket_id in relevant_ids:
            continue
        relevant_ids.add(ticket_id)
        report = all_reports[ticket_id]
        closure_pending.extend(
            item
            for item in report.prerequisites
            if item in all_reports and item not in relevant_ids
        )

    visit_state: dict[str, int] = {}
    visit_stack: list[str] = []
    cycle_ids: set[str] = set()

    def visit(ticket_id: str) -> None:
        visit_state[ticket_id] = 1
        visit_stack.append(ticket_id)
        for prerequisite_id in all_reports[ticket_id].prerequisites:
            if prerequisite_id not in relevant_ids:
                continue
            if visit_state.get(prerequisite_id, 0) == 0:
                visit(prerequisite_id)
            elif visit_state.get(prerequisite_id) == 1:
                cycle_ids.update(visit_stack[visit_stack.index(prerequisite_id):])
        visit_stack.pop()
        visit_state[ticket_id] = 2

    for ticket_id in sorted(relevant_ids, key=lambda item: plan_order[item]):
        if visit_state.get(ticket_id, 0) == 0:
            visit(ticket_id)
    if cycle_ids:
        rendered = ", ".join(sorted(cycle_ids, key=lambda item: plan_order[item]))
        for ticket_id in cycle_ids:
            refuse_report(
                all_reports[ticket_id],
                "prerequisite_cycle",
                f"Prerequisite cycle prevents a dependency frontier: {rendered}.",
            )

    changed = True
    while changed:
        changed = False
        for ticket_id in sorted(relevant_ids, key=lambda item: plan_order[item]):
            report = all_reports[ticket_id]
            if report.classification != "skipped":
                continue
            for prerequisite_id in report.prerequisites:
                prerequisite = all_reports.get(prerequisite_id)
                if prerequisite is None:
                    refuse_report(
                        report,
                        "prerequisite_unknown",
                        f"Prerequisite {prerequisite_id} is not present in the current plan index.",
                    )
                    changed = True
                    break
                if prerequisite.classification != "skipped":
                    refuse_report(
                        report,
                        "executed_prerequisite_unsatisfied",
                        f"Ticket is recorded executed but prerequisite {prerequisite_id} is not consistently executed.",
                    )
                    changed = True
                    break

    satisfied = {
        ticket_id
        for ticket_id, report in all_reports.items()
        if report.classification == "skipped"
    }
    pending = {
        report.ticket_id
        for report in selected_reports
        if report.classification == "executable" and report.ticket_id in all_reports
    }
    scheduled: list[str] = []

    while pending:
        ready: list[str] = []
        blocked_any = False
        for ticket_id in sorted(pending, key=lambda item: plan_order[item]):
            report = all_reports[ticket_id]
            waiting = False
            blocker: tuple[str, str] | None = None
            for prerequisite_id in report.prerequisites:
                prerequisite = all_reports.get(prerequisite_id)
                if prerequisite is None:
                    blocker = (
                        "prerequisite_unknown",
                        f"Prerequisite {prerequisite_id} is not present in the current plan index.",
                    )
                    break
                if prerequisite_id in satisfied or prerequisite_id in scheduled:
                    continue
                if prerequisite_id not in selected_ids:
                    if prerequisite.execution_result == "post_mutation_failed":
                        blocker = (
                            "prerequisite_failed",
                            f"Prerequisite {prerequisite_id} has a recorded post-mutation failure and is not selected for rerun.",
                        )
                    elif prerequisite.classification == "refused":
                        blocker = (
                            "prerequisite_refused",
                            f"Prerequisite {prerequisite_id} is refused and cannot satisfy this ticket.",
                        )
                    else:
                        blocker = (
                            "prerequisite_unselected",
                            f"Prerequisite {prerequisite_id} is still approved but unexecuted and is not in the selected batch.",
                        )
                    break
                if prerequisite.classification == "refused":
                    blocker = (
                        "prerequisite_refused",
                        f"Selected prerequisite {prerequisite_id} is refused and cannot satisfy this ticket.",
                    )
                    break
                if prerequisite_id in pending:
                    waiting = True
                    continue
                blocker = (
                    "prerequisite_unsatisfied",
                    f"Prerequisite {prerequisite_id} did not execute successfully earlier in this batch.",
                )
                break

            if blocker is not None:
                refuse_report(report, *blocker)
                blocked_any = True
            elif not waiting:
                ready.append(ticket_id)

        pending = {ticket_id for ticket_id in pending if all_reports[ticket_id].classification == "executable"}
        if ready:
            next_ticket = min(ready, key=lambda item: plan_order[item])
            scheduled.append(next_ticket)
            pending.remove(next_ticket)
            continue
        if blocked_any:
            continue

        cycle_ids = sorted(pending, key=lambda item: plan_order[item])
        rendered = ", ".join(cycle_ids)
        for ticket_id in cycle_ids:
            refuse_report(
                all_reports[ticket_id],
                "prerequisite_cycle",
                f"Prerequisite cycle prevents a dependency frontier: {rendered}.",
            )
        pending.clear()

    result.execution_order = scheduled


def preflight(
    workspace_root: Path,
    *,
    ticket_ids: list[str] | None = None,
    mode: str = "execute",
) -> PreflightResult:
    root = workspace_root.expanduser().resolve(strict=False)
    result = PreflightResult(workspace_root=str(root), mode=mode)
    if mode not in {"execute", "dry-run"}:
        result.fatal_refusals.append(refusal("mode_unsupported", f"Unsupported preflight mode {mode!r}."))
        return result
    if not root.is_dir():
        result.fatal_refusals.append(refusal("workspace_root_missing", f"Workspace root does not exist: {root}."))
        return result

    plan_path = root / PLAN_FILENAME
    ticket_directory = root / TICKET_DIRECTORY
    if not plan_path.is_file():
        result.fatal_refusals.append(refusal("plan_missing", f"Missing root cleanup plan at {plan_path}."))
    if not ticket_directory.is_dir():
        result.fatal_refusals.append(refusal("ticket_directory_missing", f"Missing root ticket directory at {ticket_directory}."))
    if result.fatal_refusals:
        return result

    try:
        plan_text = plan_path.read_text(encoding="utf-8")
    except OSError as exc:
        result.fatal_refusals.append(refusal("plan_unreadable", f"Cannot read cleanup plan: {exc}"))
        return result

    plan_frontmatter, frontmatter_refusal = parse_frontmatter(plan_text)
    ticket_indexes, index_refusal = parse_plan_ticket_index(plan_text)
    if frontmatter_refusal:
        result.fatal_refusals.append(frontmatter_refusal)
    if index_refusal:
        result.fatal_refusals.append(index_refusal)
    if not isinstance(plan_frontmatter, dict) or ticket_indexes is None:
        return result
    validate_plan_frontmatter(root, plan_path, plan_frontmatter, result.fatal_refusals)

    malformed_entries = [entry for entry in ticket_indexes if not isinstance(entry, dict)]
    if malformed_entries:
        result.fatal_refusals.append(refusal("plan_ticket_index_malformed", "Every ticket-index entry must be a mapping."))
        return result

    identities = [entry.get("ticket_id") for entry in ticket_indexes]
    duplicate_ids = sorted(str(value) for value, count in Counter(identities).items() if count > 1)
    indexed_paths: list[str] = []
    for entry in ticket_indexes:
        normalized_path, _path_refusal = canonical_path(
            root,
            entry.get("path"),
            require_exists=False,
            field_name="ticket_path",
        )
        if normalized_path is not None:
            indexed_paths.append(normalized_path)
    duplicate_paths = sorted(str(value) for value, count in Counter(indexed_paths).items() if count > 1)
    if duplicate_ids:
        result.fatal_refusals.append(refusal("duplicate_ticket_id", f"Duplicate ticket IDs in plan index: {', '.join(duplicate_ids)}."))
    if duplicate_paths:
        result.fatal_refusals.append(refusal("duplicate_ticket_path", f"Duplicate ticket paths in plan index: {', '.join(duplicate_paths)}."))
    if result.fatal_refusals:
        return result

    by_id = {entry.get("ticket_id"): entry for entry in ticket_indexes}
    classified = [
        classify_ticket(root, plan_path, plan_frontmatter, ticket_index)
        for ticket_index in ticket_indexes
    ]
    all_reports = {report.ticket_id: report for report in classified}
    plan_order = {
        str(ticket_index.get("ticket_id")): position
        for position, ticket_index in enumerate(ticket_indexes)
    }
    selected_reports: list[TicketReport] = []
    if ticket_ids:
        seen_selection: set[str] = set()
        for ticket_id in ticket_ids:
            if ticket_id in seen_selection:
                selected_reports.append(
                    TicketReport(
                        ticket_id=ticket_id,
                        path=None,
                        classification="refused",
                        refusal_codes=["duplicate_ticket_selection"],
                        refusals=[refusal("duplicate_ticket_selection", "Ticket ID was selected more than once.")],
                    )
                )
                continue
            seen_selection.add(ticket_id)
            ticket_index = by_id.get(ticket_id)
            if ticket_index is None:
                selected_reports.append(
                    TicketReport(
                        ticket_id=ticket_id,
                        path=None,
                        classification="refused",
                        refusal_codes=["ticket_not_found"],
                        refusals=[refusal("ticket_not_found", "Named ticket ID does not exist in the current plan index.")],
                    )
                )
            else:
                selected_reports.append(all_reports[ticket_id])
    else:
        # Default execution selects approved/current work and consistently
        # executed records only.  Clean proposed and rejected records are inert;
        # they are still classified when explicitly named.  A plan entry that
        # claims approval (or retains execution approval) remains selected so a
        # malformed or mismatched ticket cannot hide behind default selection.
        selected_reports = [
            report
            for ticket_index, report in zip(ticket_indexes, classified)
            if report.classification in {"executable", "skipped"}
            or ticket_index.get("status") in {"approved", "executed"}
            or ticket_index.get("execution_approved") is True
        ]

    result.reports.extend(selected_reports)
    apply_dependency_frontier(result, selected_reports, all_reports, plan_order)
    return result


def render_text(result: PreflightResult) -> str:
    lines = [
        f"PREFLIGHT {'PASSED' if result.passed else 'REFUSED'} ({result.mode})",
        f"Workspace root: {result.workspace_root}",
    ]
    for item in result.fatal_refusals:
        lines.append(f"- FATAL {item.code}: {item.message}")
    for report in result.reports:
        lines.append(f"- {report.ticket_id}: {report.classification}")
        lines.extend(f"  - {item.code}: {item.message}" for item in report.refusals)
    lines.extend(
        [
            f"Executable: {', '.join(result.executable) if result.executable else 'none'}",
            f"Skipped: {', '.join(result.skipped) if result.skipped else 'none'}",
            f"Refused: {', '.join(result.refused) if result.refused else 'none'}",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate cleanup tickets before any source or lifecycle mutation.")
    parser.add_argument("workspace_root", nargs="?", default=".")
    parser.add_argument("--ticket", action="append", dest="ticket_ids", help="Narrow preflight to a WC-### ID; repeatable.")
    parser.add_argument("--dry-run", action="store_true", help="Label the report as dry-run; gate logic is identical.")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Emit machine-readable JSON.")
    args = parser.parse_args(argv)

    result = preflight(
        Path(args.workspace_root),
        ticket_ids=args.ticket_ids,
        mode="dry-run" if args.dry_run else "execute",
    )
    if args.json_output:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(result))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
