#!/usr/bin/env python3
"""Validate WORKSPACE_CLEANUP_PLAN.md and simulate executor readiness."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


PLAN_FILENAME = "WORKSPACE_CLEANUP_PLAN.md"

PLAN_SECTIONS = [
    "Planning Status",
    "Source Synthesis",
    "Verification Scope",
    "Out-of-Scope Boundaries",
    "Candidate Disposition",
    "Proposed Cleanup Tickets",
    "Risks and Cautions",
    "Next Action",
]

REQUIRED_PLAN_FRONTMATTER = {
    "artifact_type": "workspace_cleanup_plan",
    "schema_version": "1.0",
    "authority": "generated_planning_only",
    "verification_mode": "targeted_candidate_verification",
    "plan_status": "draft",
    "execution_approved": False,
}
REQUIRED_PLAN_FRONTMATTER_FIELDS = set(REQUIRED_PLAN_FRONTMATTER) | {
    "workspace_root",
    "source_synthesis",
    "ticket_directory",
}

REQUIRED_PLAN_TICKET_FIELDS = {
    "ticket_id",
    "path",
    "status",
    "execution_approved",
    "cleanup_type",
    "affected_paths",
    "source_candidate_id",
    "created_now",
    "refreshed_now",
    "included_in_current_plan",
    "execution_readiness",
    "refusal_conditions",
}
REQUIRED_TICKET_FRONTMATTER_FIELDS = {
    "artifact_type",
    "schema_version",
    "ticket_id",
    "status",
    "execution_approved",
    "cleanup_type",
    "affected_paths",
    "source_synthesis",
    "source_plan",
    "source_candidate_id",
    "fingerprint",
}
REQUIRED_TICKET_PAYLOAD_FIELDS = {
    "ticket_id",
    "status",
    "execution_approved",
    "cleanup_type",
    "affected_paths",
    "evidence",
    "proposed_action",
    "acceptance_criteria",
    "rollback_notes",
    "blocking_questions",
    "source_synthesis",
    "source_plan",
    "source_candidate_id",
    "workspace_root",
    "fingerprint",
}


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    yaml_sections: dict[str, Any] = field(default_factory=dict)
    executor_reports: list[dict[str, Any]] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str | None]:
    match = re.match(r"\A---\n(?P<yaml>.*?)\n---\n?", text, re.DOTALL)
    if match is None:
        return None, "missing or invalid YAML frontmatter"
    try:
        frontmatter = yaml.safe_load(match.group("yaml"))
    except yaml.YAMLError as exc:
        return None, f"invalid YAML frontmatter: {exc}"
    if not isinstance(frontmatter, dict):
        return None, "frontmatter must be a YAML mapping"
    return frontmatter, None


def parse_plan_yaml_sections(text: str) -> tuple[dict[str, Any], list[str]]:
    parsed_sections: dict[str, Any] = {}
    errors: list[str] = []
    section_pattern = re.compile(
        r"^## (?P<section>[^\n]+?)\n\n```yaml\n(?P<yaml>.*?)\n```",
        re.MULTILINE | re.DOTALL,
    )
    for match in section_pattern.finditer(text):
        section = match.group("section")
        try:
            data = yaml.safe_load(match.group("yaml"))
        except yaml.YAMLError as exc:
            errors.append(f"section {section!r} has invalid YAML: {exc}")
            continue
        if data is None:
            data = {}
        if not isinstance(data, dict):
            errors.append(f"section {section!r} YAML must parse to a mapping")
            continue
        parsed_sections[section] = data

    for section in PLAN_SECTIONS:
        if section not in parsed_sections:
            errors.append(f"section {section!r} is missing a parseable fenced yaml block")
    return parsed_sections, errors


def parse_ticket_payload(ticket_text: str) -> tuple[dict[str, Any] | None, str | None]:
    match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", ticket_text, re.DOTALL)
    if match is None:
        return None, "missing ticket fenced yaml block"
    try:
        payload = yaml.safe_load(match.group("yaml"))
    except yaml.YAMLError as exc:
        return None, f"invalid ticket YAML payload: {exc}"
    if not isinstance(payload, dict):
        return None, "ticket YAML payload must be a mapping"
    return payload, None


def missing_fields(data: dict[str, Any], required_fields: set[str]) -> list[str]:
    return sorted(field for field in required_fields if field not in data)


def normalize_plan_path(workspace_root: Path, raw_path: Any) -> tuple[Path | None, str | None]:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "ticket path must be a non-empty string"
    path = Path(raw_path)
    resolved = path if path.is_absolute() else workspace_root / path
    resolved = resolved.resolve(strict=False)
    try:
        resolved.relative_to(workspace_root)
    except ValueError:
        return resolved, f"ticket path {raw_path!r} resolves outside workspace root"
    return resolved, None


def validate_frontmatter(frontmatter: dict[str, Any], result: ValidationResult) -> None:
    for field_name in missing_fields(frontmatter, REQUIRED_PLAN_FRONTMATTER_FIELDS):
        result.errors.append(f"plan frontmatter missing required field {field_name!r}")
    for field_name, expected in REQUIRED_PLAN_FRONTMATTER.items():
        if frontmatter.get(field_name) != expected:
            result.errors.append(
                f"plan frontmatter {field_name!r} must be {expected!r}; found {frontmatter.get(field_name)!r}"
            )


def validate_section_order(text: str, result: ValidationResult) -> None:
    sections = re.findall(r"^## (.+)$", text, re.MULTILINE)
    if sections != PLAN_SECTIONS:
        result.errors.append(f"plan sections must appear in fixed order {PLAN_SECTIONS!r}; found {sections!r}")


def read_ticket_docs(
    workspace_root: Path, ticket_index: dict[str, Any]
) -> tuple[Path | None, dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    ticket_id = ticket_index.get("ticket_id", "<unknown>")
    ticket_path, path_error = normalize_plan_path(workspace_root, ticket_index.get("path"))
    if path_error:
        return ticket_path, None, None, [f"ticket {ticket_id}: {path_error}"]
    assert ticket_path is not None
    if not ticket_path.is_file():
        return ticket_path, None, None, [f"ticket {ticket_id}: referenced ticket file does not exist at {ticket_path}"]

    text = ticket_path.read_text(encoding="utf-8")
    frontmatter, frontmatter_error = parse_frontmatter(text)
    payload, payload_error = parse_ticket_payload(text)
    if frontmatter_error:
        errors.append(f"ticket {ticket_id}: {frontmatter_error}")
    if payload_error:
        errors.append(f"ticket {ticket_id}: {payload_error}")
    return ticket_path, frontmatter, payload, errors


def validate_ticket_schema(
    workspace_root: Path,
    ticket_index: dict[str, Any],
    result: ValidationResult,
) -> None:
    ticket_id = ticket_index.get("ticket_id", "<unknown>")
    for field_name in missing_fields(ticket_index, REQUIRED_PLAN_TICKET_FIELDS):
        result.errors.append(f"plan ticket {ticket_id}: missing required index field {field_name!r}")

    _ticket_path, frontmatter, payload, read_errors = read_ticket_docs(workspace_root, ticket_index)
    result.errors.extend(read_errors)
    if not isinstance(frontmatter, dict) or not isinstance(payload, dict):
        return

    for field_name in missing_fields(frontmatter, REQUIRED_TICKET_FRONTMATTER_FIELDS):
        result.errors.append(f"ticket {ticket_id}: frontmatter missing required field {field_name!r}")
    for field_name in missing_fields(payload, REQUIRED_TICKET_PAYLOAD_FIELDS):
        result.errors.append(f"ticket {ticket_id}: payload missing required field {field_name!r}")

    if frontmatter.get("artifact_type") != "workspace_cleanup_ticket":
        result.errors.append(f"ticket {ticket_id}: frontmatter artifact_type must be 'workspace_cleanup_ticket'")
    if frontmatter.get("schema_version") != "1.0":
        result.errors.append(f"ticket {ticket_id}: frontmatter schema_version must be '1.0'")


def text_present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def text_list_present(value: Any) -> bool:
    return isinstance(value, list) and any(text_present(item) for item in value)


def has_blocking_questions(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(has_blocking_questions(item) for item in value)
    if isinstance(value, dict):
        return any(has_blocking_questions(item) for item in value.values())
    return bool(value)


def path_refusals(workspace_root: Path, affected_paths: Any) -> list[dict[str, str]]:
    if not isinstance(affected_paths, list) or not affected_paths:
        return [{"code": "affected_paths_missing", "message": "Ticket has no affected paths."}]

    refusals: list[dict[str, str]] = []
    for raw_path in affected_paths:
        if not isinstance(raw_path, str) or not raw_path.strip():
            refusals.append({"code": "affected_path_invalid", "message": "Affected path is not a non-empty string."})
            continue
        resolved = (workspace_root / raw_path).resolve(strict=False)
        try:
            resolved.relative_to(workspace_root)
        except ValueError:
            refusals.append(
                {"code": "affected_path_out_of_scope", "message": f"Affected path {raw_path!r} resolves outside workspace root."}
            )
            continue
        if not resolved.exists():
            refusals.append({"code": "affected_path_missing", "message": f"Affected path {raw_path!r} does not exist."})
    return refusals


def simulate_executor_readiness(
    workspace_root: Path,
    plan_sections: dict[str, Any],
) -> list[dict[str, Any]]:
    tickets = (plan_sections.get("Proposed Cleanup Tickets") or {}).get("tickets", [])
    if not isinstance(tickets, list):
        return [
            {
                "ticket_id": "<plan>",
                "path": None,
                "ready": False,
                "refusal_codes": ["ticket_index_invalid"],
                "refusal_conditions": [
                    {
                        "code": "ticket_index_invalid",
                        "message": "Proposed Cleanup Tickets.tickets must be a list.",
                    }
                ],
            }
        ]

    reports: list[dict[str, Any]] = []
    for ticket_index in tickets:
        if not isinstance(ticket_index, dict):
            reports.append(
                {
                    "ticket_id": "<unknown>",
                    "path": None,
                    "ready": False,
                    "refusal_codes": ["ticket_index_invalid"],
                    "refusal_conditions": [
                        {
                            "code": "ticket_index_invalid",
                            "message": "Ticket index entries must be mappings.",
                        }
                    ],
                }
            )
            continue

        ticket_id = ticket_index.get("ticket_id", "<unknown>")
        refusals: list[dict[str, str]] = []
        ticket_path, frontmatter, payload, read_errors = read_ticket_docs(workspace_root, ticket_index)
        for error in read_errors:
            refusals.append({"code": "ticket_file_invalid", "message": error})

        if ticket_index.get("included_in_current_plan") is not True:
            refusals.append(
                {
                    "code": "not_in_current_plan",
                    "message": "Ticket is not included in the current cleanup plan.",
                }
            )

        if isinstance(frontmatter, dict) and isinstance(payload, dict):
            statuses = [
                ticket_index.get("status"),
                frontmatter.get("status"),
                payload.get("status"),
            ]
            approval_flags = [
                ticket_index.get("execution_approved"),
                frontmatter.get("execution_approved"),
                payload.get("execution_approved"),
            ]
            approval_fields_present = all(isinstance(status, str) and status for status in statuses) and all(
                isinstance(flag, bool) for flag in approval_flags
            )
            if not approval_fields_present:
                refusals.append(
                    {
                        "code": "approval_state_missing",
                        "message": "Approval state is missing from the plan index, ticket frontmatter, or ticket payload.",
                    }
                )
            elif len(set(statuses)) != 1 or len(set(approval_flags)) != 1:
                refusals.append(
                    {
                        "code": "approval_state_mismatch",
                        "message": "Plan index, ticket frontmatter, and ticket payload approval state must match.",
                    }
                )
            else:
                status = statuses[0]
                execution_approved = approval_flags[0]
                if status == "approved" and execution_approved is not True:
                    refusals.append(
                        {
                            "code": "approval_state_invalid",
                            "message": "status: approved requires execution_approved: true.",
                        }
                    )
                elif status != "approved" and execution_approved is not False:
                    refusals.append(
                        {
                            "code": "approval_state_invalid",
                            "message": "Only status: approved may have execution_approved: true.",
                        }
                    )
                if not (status == "approved" and execution_approved is True):
                    refusals.append(
                        {
                            "code": "approval_not_granted",
                            "message": "Ticket is not approved for execution.",
                        }
                    )

            refusals.extend(path_refusals(workspace_root, payload.get("affected_paths")))
            if not text_present(payload.get("proposed_action")):
                refusals.append(
                    {
                        "code": "specific_action_missing",
                        "message": "Ticket payload lacks a specific proposed_action.",
                    }
                )
            if not text_list_present(payload.get("acceptance_criteria")):
                refusals.append(
                    {
                        "code": "acceptance_criteria_missing",
                        "message": "Ticket payload lacks acceptance criteria.",
                    }
                )
            if not text_list_present(payload.get("rollback_notes")):
                refusals.append(
                    {
                        "code": "rollback_notes_missing",
                        "message": "Ticket payload lacks rollback notes.",
                    }
                )
            if has_blocking_questions(payload.get("blocking_questions")):
                refusals.append(
                    {
                        "code": "blocking_questions_present",
                        "message": "Ticket still has blocking questions.",
                    }
                )

        reports.append(
            {
                "ticket_id": ticket_id,
                "path": str(ticket_path) if ticket_path is not None else None,
                "ready": not refusals,
                "refusal_codes": [refusal["code"] for refusal in refusals],
                "refusal_conditions": refusals,
            }
        )
    return reports


def validate(workspace_root: Path, plan_path: Path | None = None) -> ValidationResult:
    root = workspace_root.expanduser().resolve()
    plan = plan_path.expanduser().resolve() if plan_path else root / PLAN_FILENAME
    result = ValidationResult()
    if not plan.is_file():
        result.errors.append(f"missing cleanup plan at {plan}")
        return result

    try:
        text = plan.read_text(encoding="utf-8")
    except OSError as exc:
        result.errors.append(f"cannot read cleanup plan at {plan}: {exc}")
        return result

    frontmatter, frontmatter_error = parse_frontmatter(text)
    if frontmatter_error:
        result.errors.append(frontmatter_error)
    else:
        assert frontmatter is not None
        validate_frontmatter(frontmatter, result)

    validate_section_order(text, result)
    sections, section_errors = parse_plan_yaml_sections(text)
    result.yaml_sections = sections
    result.errors.extend(section_errors)

    proposed_ticket_section = sections.get("Proposed Cleanup Tickets", {})
    tickets = proposed_ticket_section.get("tickets", [])
    if not isinstance(tickets, list):
        result.errors.append("Proposed Cleanup Tickets.tickets must be a list")
        tickets = []
    for ticket_index in tickets:
        if not isinstance(ticket_index, dict):
            result.errors.append("Proposed Cleanup Tickets.tickets entries must be mappings")
            continue
        validate_ticket_schema(root, ticket_index, result)

    result.executor_reports = simulate_executor_readiness(root, sections)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate WORKSPACE_CLEANUP_PLAN.md and simulate future executor readiness."
    )
    parser.add_argument(
        "workspace_root",
        nargs="?",
        default=".",
        help="Workspace root containing WORKSPACE_CLEANUP_PLAN.md. Defaults to the current directory.",
    )
    parser.add_argument(
        "--plan",
        help="Optional explicit cleanup plan path. Defaults to WORKSPACE_CLEANUP_PLAN.md under the workspace root.",
    )
    args = parser.parse_args(argv)

    result = validate(Path(args.workspace_root), Path(args.plan) if args.plan else None)
    ready_count = sum(1 for report in result.executor_reports if report["ready"])
    refused_count = len(result.executor_reports) - ready_count
    if result.valid:
        print("VALID: WORKSPACE_CLEANUP_PLAN.md structure is consumer-compatible.")
    else:
        print("INVALID: WORKSPACE_CLEANUP_PLAN.md failed validation.")
        for error in result.errors:
            print(f"- {error}")
    print(f"Simulated executor ready tickets: {ready_count}")
    print(f"Simulated executor refused tickets: {refused_count}")
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
