#!/usr/bin/env python3
"""Create WORKSPACE_CLEANUP_PLAN.md from a ready WORKSPACE_SYNTHESIS.md."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from check_cleanup_plan_readiness import (
    SYNTHESIS_FILENAME,
    check_cleanup_plan_readiness,
    parse_frontmatter,
    stop_message,
)


PLAN_FILENAME = "WORKSPACE_CLEANUP_PLAN.md"
TICKET_DIRECTORY = "tickets"

CLEANUP_ACTIONS = {
    "keep",
    "cross_link",
    "mark_stale",
    "propose_consolidation",
    "propose_archive",
    "stage_deletion_candidate",
    "create_cleanup_issue",
    "investigate",
}

ALLOWED_CLEANUP_TYPES = {
    "keep",
    "cross_link",
    "mark_stale",
    "consolidate",
    "delete_candidate",
    "investigate",
}
PROTECTED_TICKET_STATES = {"approved", "executed", "rejected"}
APPROVED_STATUS = "approved"

NO_DEFAULT_CONSOLIDATION_OVERLAP_CLASSES = {"useful_summary", "reinforcing"}
REQUIRED_CONSOLIDATION_OVERLAP_CLASSES = {"bloating", "conflicting"}
ARCHIVE_DELETE_OVERLAP_CLASSES = {"bloating", "duplicate", "exact_duplicate", "near_duplicate"}
SURVIVOR_TARGET_KEYS = (
    "survivor_target",
    "survivor",
    "canonical_target",
    "keep_target",
    "target_survivor",
    "destination",
)
PRESERVE_REQUIREMENT_KEYS = (
    "preserve_requirements",
    "preservation_requirements",
    "must_preserve",
    "preserve",
)
DELETION_REPLACEMENT_KEYS = (
    "replacement",
    "replacement_target",
    "replacement_path",
    "superseded_by",
    "canonical_replacement",
)
DELETION_RECOVERY_KEYS = (
    "recovery_path",
    "restore_from",
    "backup_path",
    "source_backup",
    "recover_from",
)
GENERATED_EXPORT_CACHE_RATIONALE_KEYS = (
    "generated_export_cache_rationale",
    "deletion_rationale",
    "delete_rationale",
    "rationale",
)
GENERATED_EXPORT_CACHE_FLAG_KEYS = (
    "generated_artifact",
    "export_artifact",
    "cache_artifact",
    "generated",
    "export",
    "cache",
)
GENERATED_EXPORT_CACHE_TOKENS = (
    "generated",
    "export",
    "cache",
    "cached",
    "derived",
    "build output",
    "temporary",
)
GENERATED_EXPORT_CACHE_PATH_PARTS = {
    ".cache",
    "__pycache__",
    ".pytest_cache",
    "cache",
    "cached",
    "exports",
    "export",
    "generated",
    "build",
    "dist",
    "tmp",
    "temp",
}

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


def yaml_block(data: Any) -> str:
    return "```yaml\n" + yaml.safe_dump(data, sort_keys=False).strip() + "\n```"


def canonical_yaml(data: Any) -> str:
    return yaml.safe_dump(data, sort_keys=True)


def load_synthesis_text(synthesis_path: Path) -> str:
    return synthesis_path.read_text(encoding="utf-8")


def load_synthesis_frontmatter(synthesis_text: str) -> dict[str, Any]:
    frontmatter, error = parse_frontmatter(synthesis_text)
    if error or frontmatter is None:
        raise ValueError(error or "missing synthesis frontmatter")
    return frontmatter


def parse_yaml_sections(synthesis_text: str) -> dict[str, Any]:
    sections: dict[str, Any] = {}
    for match in re.finditer(
        r"^## (?P<section>[^\n]+?)\n\n```yaml\n(?P<yaml>.*?)\n```",
        synthesis_text,
        re.MULTILINE | re.DOTALL,
    ):
        try:
            parsed = yaml.safe_load(match.group("yaml"))
        except yaml.YAMLError as exc:
            parsed = {"_parse_error": str(exc)}
        sections[match.group("section")] = parsed if parsed is not None else {}
    return sections


def dedupe_dicts(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[tuple[str, Any], ...]] = set()
    deduped: list[dict[str, Any]] = []
    for item in items:
        key = tuple(sorted(item.items()))
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def evidence_refs_from(value: Any) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []

    def collect(node: Any) -> None:
        if isinstance(node, dict):
            path = node.get("path")
            if isinstance(path, str) and path:
                ref = {"path": path}
                for key in ("locator", "note"):
                    if isinstance(node.get(key), str) and node[key]:
                        ref[key] = node[key]
                refs.append(ref)
            for child in node.values():
                collect(child)
        elif isinstance(node, list):
            for child in node:
                collect(child)

    collect(value)
    return dedupe_dicts(refs)


def normalize_ref_path(workspace_root: Path, raw_path: str) -> tuple[Path | None, str | None]:
    candidate = Path(raw_path).expanduser()
    resolved = (
        candidate.resolve(strict=False)
        if candidate.is_absolute()
        else (workspace_root / candidate).resolve(strict=False)
    )
    try:
        resolved.relative_to(workspace_root)
    except ValueError:
        return resolved, "path resolves outside workspace root"
    return resolved, None


def verification_record(workspace_root: Path, ref: dict[str, str]) -> dict[str, Any]:
    raw_path = ref["path"]
    resolved, boundary_error = normalize_ref_path(workspace_root, raw_path)
    record: dict[str, Any] = {"path": raw_path, "opened": False}
    if "locator" in ref:
        record["locator"] = ref["locator"]
    if "note" in ref:
        record["note"] = ref["note"]

    if boundary_error:
        record.update({"result": "out_of_scope", "reason": boundary_error})
        return record
    assert resolved is not None

    if not resolved.exists():
        record.update({"result": "missing", "resolved_path": str(resolved)})
        return record

    if resolved.is_file():
        try:
            text = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            record.update(
                {
                    "result": "unreadable",
                    "resolved_path": str(resolved),
                    "reason": str(exc),
                }
            )
            return record
        record.update(
            {
                "result": "opened_file",
                "opened": True,
                "resolved_path": str(resolved),
                "line_count": len(text.splitlines()),
            }
        )
        return record

    if resolved.is_dir():
        try:
            direct_children = sorted(child.name for child in resolved.iterdir())
        except OSError as exc:
            record.update(
                {
                    "result": "unreadable",
                    "resolved_path": str(resolved),
                    "reason": str(exc),
                }
            )
            return record
        record.update(
            {
                "result": "opened_directory_direct_children_only",
                "opened": True,
                "resolved_path": str(resolved),
                "direct_child_count": len(direct_children),
            }
        )
        return record

    record.update({"result": "unsupported_path_type", "resolved_path": str(resolved)})
    return record


def path_set(refs: list[dict[str, str]]) -> set[str]:
    return {ref["path"] for ref in refs if isinstance(ref.get("path"), str)}


def path_value_from(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        path = value.get("path") or value.get("target")
        if isinstance(path, str) and path.strip():
            return path.strip()
    return None


def text_value_from(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        for key in ("requirement", "rationale", "reason", "note", "summary", "description"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return text.strip()
    return None


def candidate_refs(candidate: dict[str, Any]) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []
    target = candidate.get("target")
    if isinstance(target, str) and target:
        refs.append({"path": target, "note": "action candidate target"})
    for key in SURVIVOR_TARGET_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            refs.append({"path": path, "note": f"action candidate {key}"})
    for key in DELETION_REPLACEMENT_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            refs.append({"path": path, "note": f"action candidate {key}"})
    for key in DELETION_RECOVERY_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            refs.append({"path": path, "note": f"action candidate {key}"})
    refs.extend(evidence_refs_from(candidate.get("evidence", [])))
    return dedupe_dicts(refs)


def relevant_source_truth_refs(
    candidate_evidence_refs: list[dict[str, str]], sections: dict[str, Any]
) -> list[dict[str, str]]:
    candidate_paths = path_set(candidate_evidence_refs)
    refs: list[dict[str, str]] = []
    for item in (sections.get("Source-of-Truth Map") or {}).get("candidates", []) or []:
        if not isinstance(item, dict):
            continue
        item_refs = evidence_refs_from(item)
        item_path = item.get("path")
        item_paths = path_set(item_refs)
        if isinstance(item_path, str) and item_path:
            item_paths.add(item_path)
            item_refs.insert(0, {"path": item_path, "note": "source-of-truth candidate"})
        if candidate_paths & item_paths:
            refs.extend(item_refs)
    return dedupe_dicts(refs)


def relevant_overlap_refs(
    candidate_evidence_refs: list[dict[str, str]], sections: dict[str, Any]
) -> list[dict[str, str]]:
    candidate_paths = path_set(candidate_evidence_refs)
    refs: list[dict[str, str]] = []
    for item in (sections.get("Overlap Classification") or {}).get("findings", []) or []:
        if not isinstance(item, dict):
            continue
        item_refs = evidence_refs_from(item)
        if candidate_paths & path_set(item_refs):
            refs.extend(item_refs)
    return dedupe_dicts(refs)


def relevant_overlap_findings(
    candidate_evidence_refs: list[dict[str, str]], sections: dict[str, Any]
) -> list[dict[str, Any]]:
    candidate_paths = path_set(candidate_evidence_refs)
    findings: list[dict[str, Any]] = []
    for item in (sections.get("Overlap Classification") or {}).get("findings", []) or []:
        if not isinstance(item, dict):
            continue
        if candidate_paths & path_set(evidence_refs_from(item)):
            finding: dict[str, Any] = {}
            for key in ("overlap_class", "summary", "confidence"):
                value = item.get(key)
                if isinstance(value, str) and value:
                    finding[key] = value
            if finding:
                findings.append(finding)
    return dedupe_dicts(findings)


def status_for_candidate(
    candidate: dict[str, Any], verification_records: list[dict[str, Any]]
) -> tuple[str, str]:
    action = candidate.get("action")
    if action not in CLEANUP_ACTIONS:
        return "rejected", f"Action {action!r} is not a cleanup-planning candidate."
    if not verification_records:
        return "rejected", "Candidate has no target or evidence path to verify."

    failed = [
        record
        for record in verification_records
        if record["result"] in {"missing", "out_of_scope", "unreadable", "unsupported_path_type"}
    ]
    if failed:
        failed_paths = ", ".join(record["path"] for record in failed)
        return "rejected", f"Targeted verification could not confirm required path(s): {failed_paths}."

    confidence = candidate.get("confidence", "unknown")
    if confidence in {"low", "unknown"}:
        return (
            "deferred",
            f"Targeted evidence exists, but synthesis confidence is {confidence}; keep for later review before ticket generation.",
        )
    if action == "investigate":
        return (
            "deferred",
            "Candidate is an investigation prompt, not a coherent cleanup decision ready for a proposed ticket.",
        )

    return (
        "deferred",
        "Targeted verification passed; candidate is eligible for proposed ticket generation.",
    )


def disposition_candidates(
    workspace_root: Path, sections: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    candidates = (sections.get("Action Candidates") or {}).get("candidates", []) or []
    dispositions: list[dict[str, Any]] = []
    all_opened_records: list[dict[str, Any]] = []
    synthesis_feedback: dict[str, Any] = {
        "for_future_synthesis_pass": [],
        "not_written_to_source_synthesis": True,
    }

    for index, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, dict):
            continue
        candidate_id = f"cleanup-candidate-{index:03d}"
        direct_refs = candidate_refs(candidate)
        source_truth_refs = relevant_source_truth_refs(direct_refs, sections)
        overlap_refs = relevant_overlap_refs(direct_refs, sections)
        overlap_findings = relevant_overlap_findings(direct_refs, sections)
        verification_refs = dedupe_dicts(direct_refs + source_truth_refs + overlap_refs)
        verification_records = [verification_record(workspace_root, ref) for ref in verification_refs]
        all_opened_records.extend(record for record in verification_records if record.get("opened"))
        status, reason = status_for_candidate(candidate, verification_records)
        evidence_refs = [
            {key: ref[key] for key in ("path", "locator", "note") if key in ref}
            for ref in verification_refs
        ]

        disposition: dict[str, Any] = {
            "id": candidate_id,
            "action": candidate.get("action"),
            "target": candidate.get("target"),
            "status": status,
            "reason": reason,
            "confidence": candidate.get("confidence", "unknown"),
            "evidence_refs": evidence_refs,
            "verification": verification_records,
        }
        if source_truth_refs:
            disposition["source_of_truth_refs_checked"] = source_truth_refs
        if overlap_refs:
            disposition["overlap_refs_checked"] = overlap_refs
        if overlap_findings:
            disposition["overlap_findings"] = overlap_findings
        dispositions.append(disposition)

        if status in {"rejected", "deferred"}:
            synthesis_feedback["for_future_synthesis_pass"].append(
                {
                    "candidate_id": candidate_id,
                    "status": status,
                    "reason": reason,
                    "evidence_refs": evidence_refs,
                }
            )

    opened_paths = dedupe_dicts(
        [
            {
                "path": record["path"],
                "result": record["result"],
                "resolved_path": record.get("resolved_path"),
            }
            for record in all_opened_records
        ]
    )
    verification_scope = {
        "mode": "targeted_candidate_verification",
        "opened_paths": opened_paths,
        "bounds": [
            "Only paths named by Action Candidates, relevant Source-of-Truth Map candidates, and relevant Overlap Classification findings are opened.",
            "Directories are listed at direct-child depth only.",
            "No recursive workspace rediscovery is performed.",
        ],
    }
    summary = {
        "total_action_candidates": len(candidates),
        "dispositioned_candidates": len(dispositions),
        "statuses": {
            status: sum(1 for disposition in dispositions if disposition["status"] == status)
            for status in ("ticket_created", "combined_into_ticket", "rejected", "deferred")
        },
    }
    synthesis_feedback["summary"] = summary
    return dispositions, verification_scope, synthesis_feedback


def plan_frontmatter(workspace_root: Path, synthesis_path: Path) -> dict[str, Any]:
    return {
        "artifact_type": "workspace_cleanup_plan",
        "schema_version": "1.0",
        "authority": "generated_planning_only",
        "workspace_root": str(workspace_root),
        "source_synthesis": str(synthesis_path),
        "verification_mode": "targeted_candidate_verification",
        "ticket_directory": TICKET_DIRECTORY,
        "plan_status": "draft",
        "execution_approved": False,
    }


def ticket_slug(candidate: dict[str, Any], fallback: str, cleanup_type: str | None = None) -> str:
    target = candidate.get("target")
    target_text = target if isinstance(target, str) and target else fallback
    label = cleanup_type or str(candidate.get("action") or "cleanup")
    raw = f"{label}-{target_text}"
    raw = raw.replace("/", "-").replace("_", "-")
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", raw).strip("-").lower()
    slug = re.sub(r"-{2,}", "-", slug)
    if not slug:
        slug = fallback
    parts = slug.split("-")
    return "-".join(parts[:6])[:64].strip("-") or fallback


def overlap_classes_for(disposition: dict[str, Any]) -> set[str]:
    classes: set[str] = set()
    for finding in disposition.get("overlap_findings", []):
        if isinstance(finding, dict):
            overlap_class = finding.get("overlap_class")
            if isinstance(overlap_class, str) and overlap_class:
                classes.add(overlap_class)
    return classes


def source_truth_paths_for(disposition: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for ref in disposition.get("source_of_truth_refs_checked", []):
        if isinstance(ref, dict) and isinstance(ref.get("path"), str) and ref["path"]:
            paths.append(ref["path"])
    return sorted(set(paths))


def survivor_target_for(candidate: dict[str, Any], disposition: dict[str, Any]) -> str | None:
    for key in SURVIVOR_TARGET_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            return path

    target = candidate.get("target")
    source_truth_paths = [path for path in source_truth_paths_for(disposition) if path != target]
    if len(source_truth_paths) == 1:
        return source_truth_paths[0]
    return None


def preserve_requirements_for(candidate: dict[str, Any]) -> list[str]:
    requirements: list[str] = []
    for key in PRESERVE_REQUIREMENT_KEYS:
        value = candidate.get(key)
        if isinstance(value, list):
            for item in value:
                text = text_value_from(item)
                if text:
                    requirements.append(text)
        else:
            text = text_value_from(value)
            if text:
                requirements.append(text)
    return sorted(set(requirements))


def overlap_evidence_paths_for(disposition: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for ref in disposition.get("overlap_refs_checked", []):
        if isinstance(ref, dict) and isinstance(ref.get("path"), str) and ref["path"]:
            paths.append(ref["path"])
    return sorted(set(paths))


def deletion_replacement_for(candidate: dict[str, Any], disposition: dict[str, Any]) -> str | None:
    for key in DELETION_REPLACEMENT_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            return path

    target = candidate.get("target")
    overlap_classes = overlap_classes_for(disposition)
    if overlap_classes & ARCHIVE_DELETE_OVERLAP_CLASSES:
        replacement_paths = [path for path in overlap_evidence_paths_for(disposition) if path != target]
        if len(replacement_paths) == 1:
            return replacement_paths[0]
    return None


def deletion_recovery_path_for(candidate: dict[str, Any]) -> str | None:
    for key in DELETION_RECOVERY_KEYS:
        path = path_value_from(candidate.get(key))
        if path:
            return path
    return None


def path_has_generated_export_cache_part(path: str) -> bool:
    normalized_parts = {part.lower() for part in Path(path).parts}
    return bool(normalized_parts & GENERATED_EXPORT_CACHE_PATH_PARTS)


def generated_export_cache_rationale_for(
    candidate: dict[str, Any], disposition: dict[str, Any]
) -> str | None:
    for key in GENERATED_EXPORT_CACHE_RATIONALE_KEYS:
        text = text_value_from(candidate.get(key))
        if text and any(token in text.lower() for token in GENERATED_EXPORT_CACHE_TOKENS):
            return text

    for key in GENERATED_EXPORT_CACHE_FLAG_KEYS:
        value = candidate.get(key)
        if value is True:
            return f"Synthesis marks {key} as true for the deletion candidate."
        text = text_value_from(value)
        if text and any(token in text.lower() for token in GENERATED_EXPORT_CACHE_TOKENS):
            return text

    for path in affected_paths_for(disposition):
        if path_has_generated_export_cache_part(path):
            return f"Target path {path!r} is under a generated/export/cache-style location."
    return None


def deletion_safety_for(candidate: dict[str, Any], disposition: dict[str, Any]) -> dict[str, str | None]:
    return {
        "replacement": deletion_replacement_for(candidate, disposition),
        "recovery_path": deletion_recovery_path_for(candidate),
        "generated_export_cache_rationale": generated_export_cache_rationale_for(
            candidate, disposition
        ),
    }


def text_fragments_for(candidate: dict[str, Any], disposition: dict[str, Any]) -> str:
    fragments: list[str] = []
    for key in ("target", "confidence_reason"):
        value = candidate.get(key)
        if isinstance(value, str) and value:
            fragments.append(value)
    for ref in disposition.get("evidence_refs", []):
        if isinstance(ref, dict):
            for key in ("path", "note", "locator"):
                value = ref.get(key)
                if isinstance(value, str) and value:
                    fragments.append(value)
    for finding in disposition.get("overlap_findings", []):
        if isinstance(finding, dict):
            for key in ("overlap_class", "summary"):
                value = finding.get(key)
                if isinstance(value, str) and value:
                    fragments.append(value)
    return " ".join(fragments).lower()


def resolve_archive_cleanup_type(candidate: dict[str, Any], disposition: dict[str, Any]) -> str:
    overlap_classes = overlap_classes_for(disposition)
    text = text_fragments_for(candidate, disposition)
    if overlap_classes & ARCHIVE_DELETE_OVERLAP_CLASSES or any(
        token in text for token in ("duplicate", "duplicative", "redundant", "backup copy", "copy of")
    ):
        return "delete_candidate"
    if any(
        token in text
        for token in (
            "stale",
            "superseded",
            "obsolete",
            "outdated",
            "deprecated",
            "historical",
            "reference only",
            "archive",
            "archived",
        )
    ):
        return "mark_stale"
    return "investigate"


def resolve_cleanup_type(candidate: dict[str, Any], disposition: dict[str, Any]) -> str | None:
    action = candidate.get("action")
    if action == "cross_link":
        return "cross_link"
    if action == "mark_stale":
        return "mark_stale"
    if action == "propose_consolidation":
        if overlap_classes_for(disposition) & NO_DEFAULT_CONSOLIDATION_OVERLAP_CLASSES:
            return None
        return "consolidate"
    if action == "propose_archive":
        return resolve_archive_cleanup_type(candidate, disposition)
    if action == "stage_deletion_candidate":
        return "delete_candidate"
    if action == "create_cleanup_issue":
        return "investigate"
    return None


def ticket_fingerprint(candidate: dict[str, Any], disposition: dict[str, Any]) -> str:
    cleanup_type = resolve_cleanup_type(candidate, disposition)
    payload = {
        "action": candidate.get("action"),
        "target": candidate.get("target"),
        "cleanup_type": cleanup_type,
        "evidence_refs": disposition.get("evidence_refs", []),
        "survivor_target": survivor_target_for(candidate, disposition),
        "preserve_requirements": preserve_requirements_for(candidate),
        "deletion_safety": deletion_safety_for(candidate, disposition),
    }
    return hashlib.sha256(canonical_yaml(payload).encode("utf-8")).hexdigest()[:16]


def parse_ticket_frontmatter(ticket_path: Path) -> dict[str, Any]:
    try:
        text = ticket_path.read_text(encoding="utf-8")
    except OSError:
        return {}
    frontmatter, error = parse_frontmatter(text)
    if error or frontmatter is None:
        return {}
    return frontmatter


def parse_ticket_yaml_payload(ticket_path: Path) -> dict[str, Any]:
    try:
        text = ticket_path.read_text(encoding="utf-8")
    except OSError:
        return {}

    match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", text, re.DOTALL)
    if match is None:
        return {}
    try:
        payload = yaml.safe_load(match.group("yaml"))
    except yaml.YAMLError:
        return {}
    return payload if isinstance(payload, dict) else {}


def lifecycle_status(frontmatter: dict[str, Any], payload: dict[str, Any]) -> str:
    statuses = [frontmatter.get("status"), payload.get("status")]
    for status in statuses:
        if status in PROTECTED_TICKET_STATES:
            return status
    for status in statuses:
        if isinstance(status, str) and status:
            return status
    return "unknown"


def lifecycle_execution_approved(frontmatter: dict[str, Any], payload: dict[str, Any]) -> bool:
    approvals = [frontmatter.get("execution_approved"), payload.get("execution_approved")]
    if any(approval is True for approval in approvals):
        return True
    return False


def approval_file_fields(frontmatter: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "frontmatter_status": frontmatter.get("status"),
        "frontmatter_execution_approved": frontmatter.get("execution_approved"),
        "payload_status": payload.get("status"),
        "payload_execution_approved": payload.get("execution_approved"),
    }


def ticket_state_from_path(path: Path) -> dict[str, Any] | None:
    frontmatter = parse_ticket_frontmatter(path)
    payload = parse_ticket_yaml_payload(path)
    ticket_id = frontmatter.get("ticket_id") or payload.get("ticket_id")
    fingerprint = frontmatter.get("fingerprint") or payload.get("fingerprint")
    if not isinstance(ticket_id, str) or not isinstance(fingerprint, str):
        return None

    cleanup_type = frontmatter.get("cleanup_type") or payload.get("cleanup_type")
    affected_paths = frontmatter.get("affected_paths") or payload.get("affected_paths") or []
    source_candidate_id = frontmatter.get("source_candidate_id") or payload.get("source_candidate_id")
    status = lifecycle_status(frontmatter, payload)
    execution_approved = lifecycle_execution_approved(frontmatter, payload)
    return {
        "ticket_id": ticket_id,
        "path": str(path),
        "fingerprint": fingerprint,
        "status": status,
        "execution_approved": execution_approved,
        **approval_file_fields(frontmatter, payload),
        "cleanup_type": cleanup_type if isinstance(cleanup_type, str) else None,
        "affected_paths": affected_paths if isinstance(affected_paths, list) else [],
        "source_candidate_id": source_candidate_id if isinstance(source_candidate_id, str) else None,
        "payload": payload,
    }


def can_refresh_existing_ticket(ticket_state: dict[str, Any]) -> bool:
    return (
        ticket_state.get("status") == "proposed"
        and ticket_state.get("execution_approved") is False
    )


def existing_ticket_state(ticket_dir: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], int]:
    by_fingerprint: dict[str, dict[str, Any]] = {}
    existing_tickets: list[dict[str, Any]] = []
    max_id = 0
    if not ticket_dir.is_dir():
        return by_fingerprint, existing_tickets, max_id

    for path in sorted(ticket_dir.glob("WC-*.md")):
        id_match = re.match(r"WC-(\d{3,})-", path.name)
        if id_match:
            max_id = max(max_id, int(id_match.group(1)))

        ticket_state = ticket_state_from_path(path)
        if ticket_state is None:
            continue
        existing_tickets.append(ticket_state)
        by_fingerprint.setdefault(ticket_state["fingerprint"], ticket_state)

    return by_fingerprint, existing_tickets, max_id


def affected_paths_for(disposition: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    target = disposition.get("target")
    if isinstance(target, str) and target:
        paths.append(target)
    for ref in disposition.get("evidence_refs", []):
        if isinstance(ref, dict) and isinstance(ref.get("path"), str):
            paths.append(ref["path"])
    return sorted(set(paths))


def is_workspace_wide_target(target: Any) -> bool:
    if not isinstance(target, str):
        return True
    normalized = target.strip()
    return normalized in {"", ".", "./", "/"}


def ticket_deferral_reason(
    candidate: dict[str, Any], disposition: dict[str, Any], cleanup_type: str | None
) -> str | None:
    if disposition.get("status") != "deferred":
        return "Only verified deferred candidates can become proposed tickets."
    if cleanup_type is None:
        if candidate.get("action") == "investigate":
            return "Candidate action is an investigation prompt, so it stays in the plan without a ticket."
        if overlap_classes_for(disposition) & NO_DEFAULT_CONSOLIDATION_OVERLAP_CLASSES:
            return "Useful-summary or reinforcing overlap is preserved by default, so consolidation stays deferred."
        return "Candidate action does not resolve to an allowed cleanup_type."
    if is_workspace_wide_target(candidate.get("target")):
        return "Candidate target is workspace-wide or missing; keep in the plan until narrowed."
    if candidate.get("confidence", "unknown") in {"low", "unknown"}:
        return "Candidate confidence is too weak for ticket emission."
    if not disposition.get("evidence_refs"):
        return "Candidate has no evidence references for a complete ticket."
    if cleanup_type == "consolidate":
        overlap_classes = overlap_classes_for(disposition)
        if not overlap_classes & REQUIRED_CONSOLIDATION_OVERLAP_CLASSES:
            return "Consolidation requires overlap classified as bloating or conflicting."
        if not survivor_target_for(candidate, disposition):
            return "Consolidation requires a survivor target before a proposed ticket can be emitted."
        if not preserve_requirements_for(candidate):
            return "Consolidation requires preserve requirements before a proposed ticket can be emitted."
    if cleanup_type == "delete_candidate":
        deletion_safety = deletion_safety_for(candidate, disposition)
        if not any(deletion_safety.values()):
            return (
                "Delete-candidate tickets require a replacement, recovery path, or generated/export/cache rationale."
            )
    return None


def proposed_action_for(candidate: dict[str, Any], cleanup_type: str) -> str:
    action = candidate.get("action")
    target = candidate.get("target")
    confidence_reason = candidate.get("confidence_reason")
    base = f"Review and execute the {cleanup_type} cleanup decision for {target!r}."
    if action == "create_cleanup_issue":
        base = f"Investigate the verified cleanup issue candidate for {target!r} and decide the follow-on cleanup action."
    if action == "propose_archive" and cleanup_type == "mark_stale":
        base = f"Treat the archive-like candidate for {target!r} as stale material and review whether it should be marked stale instead of archived."
    if action == "propose_archive" and cleanup_type == "delete_candidate":
        base = f"Review whether the archive-like candidate for {target!r} is actually a deletion candidate backed by duplicate evidence."
    if action == "propose_archive" and cleanup_type == "investigate":
        base = f"Investigate the archive-like candidate for {target!r}; do not archive by default."
    if isinstance(confidence_reason, str) and confidence_reason:
        return f"{base} Basis from synthesis: {confidence_reason}"
    return base


def is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_nonempty_text_list(value: Any) -> bool:
    return isinstance(value, list) and any(is_nonempty_text(item) for item in value)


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


def approval_pair_is_approved(status: Any, execution_approved: Any) -> bool:
    return status == APPROVED_STATUS and execution_approved is True


def approval_pair_is_valid(status: Any, execution_approved: Any) -> bool:
    if not isinstance(status, str) or not isinstance(execution_approved, bool):
        return False
    if status == APPROVED_STATUS:
        return execution_approved is True
    return execution_approved is False


def affected_path_refusals(workspace_root: Path, affected_paths: Any) -> list[dict[str, str]]:
    if not isinstance(affected_paths, list) or not affected_paths:
        return [
            {
                "code": "affected_paths_missing",
                "message": "Execution readiness requires at least one affected path.",
            }
        ]

    refusals: list[dict[str, str]] = []
    for path in affected_paths:
        if not isinstance(path, str) or not path.strip():
            refusals.append(
                {
                    "code": "affected_path_invalid",
                    "message": "Affected paths must be non-empty strings.",
                }
            )
            continue
        resolved, boundary_error = normalize_ref_path(workspace_root, path)
        if boundary_error:
            refusals.append(
                {
                    "code": "affected_path_out_of_scope",
                    "message": f"Affected path {path!r} resolves outside the workspace root.",
                }
            )
            continue
        assert resolved is not None
        if not resolved.exists():
            refusals.append(
                {
                    "code": "affected_path_missing",
                    "message": f"Affected path {path!r} does not exist.",
                }
            )
    return refusals


def execution_readiness_for_ticket(
    workspace_root: Path,
    ticket_index: dict[str, Any],
    ticket_state: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    refusals: list[dict[str, str]] = []
    ticket_payload_data = ticket_state.get("payload", {}) if ticket_state else {}
    payload = ticket_payload_data if isinstance(ticket_payload_data, dict) else {}

    approval_statuses = [
        ticket_index.get("status"),
        ticket_state.get("frontmatter_status") if ticket_state else None,
        ticket_state.get("payload_status") if ticket_state else None,
    ]
    approval_flags = [
        ticket_index.get("execution_approved"),
        ticket_state.get("frontmatter_execution_approved") if ticket_state else None,
        ticket_state.get("payload_execution_approved") if ticket_state else None,
    ]
    approval_fields_present = all(isinstance(status, str) and status for status in approval_statuses) and all(
        isinstance(flag, bool) for flag in approval_flags
    )
    approval_state_matches = (
        approval_fields_present
        and len(set(approval_statuses)) == 1
        and len(set(approval_flags)) == 1
    )
    approved_for_execution = approval_pair_is_approved(
        ticket_index.get("status"), ticket_index.get("execution_approved")
    )
    approval_state_valid = all(
        approval_pair_is_valid(status, flag)
        for status, flag in zip(approval_statuses, approval_flags, strict=True)
    )

    if not approval_fields_present:
        refusals.append(
            {
                "code": "approval_state_missing",
                "message": "Ticket approval state must be present in the plan index, ticket frontmatter, and ticket body.",
            }
        )
    elif not approval_state_matches:
        refusals.append(
            {
                "code": "approval_state_mismatch",
                "message": "Plan index, ticket frontmatter, and ticket body do not agree on status/execution_approved.",
            }
        )
    if approval_fields_present and not approval_state_valid:
        refusals.append(
            {
                "code": "approval_state_invalid",
                "message": "Execution approval is represented only by status: approved and execution_approved: true.",
            }
        )
    if approval_fields_present and not approved_for_execution:
        refusals.append(
            {
                "code": "approval_not_granted",
                "message": "Ticket is not approved for execution.",
            }
        )

    included_in_current_plan = ticket_index.get("included_in_current_plan") is True
    if not included_in_current_plan:
        refusals.append(
            {
                "code": "not_in_current_plan",
                "message": "Ticket is not included in the current cleanup plan.",
            }
        )

    path_refusals = affected_path_refusals(workspace_root, ticket_index.get("affected_paths"))
    refusals.extend(path_refusals)

    specific_action_present = is_nonempty_text(payload.get("proposed_action"))
    if not specific_action_present:
        refusals.append(
            {
                "code": "specific_action_missing",
                "message": "Ticket body must contain a specific proposed_action.",
            }
        )

    acceptance_criteria_present = is_nonempty_text_list(payload.get("acceptance_criteria"))
    if not acceptance_criteria_present:
        refusals.append(
            {
                "code": "acceptance_criteria_missing",
                "message": "Ticket body must contain acceptance criteria.",
            }
        )

    rollback_notes_present = is_nonempty_text_list(payload.get("rollback_notes"))
    if not rollback_notes_present:
        refusals.append(
            {
                "code": "rollback_notes_missing",
                "message": "Ticket body must contain rollback notes.",
            }
        )

    no_blocking_questions = not has_blocking_questions(payload.get("blocking_questions"))
    if not no_blocking_questions:
        refusals.append(
            {
                "code": "blocking_questions_present",
                "message": "Ticket has blocking questions that must be resolved before execution.",
            }
        )

    checks = {
        "approval_state_matches_ticket_file": approval_state_matches,
        "approved_for_execution": approved_for_execution,
        "included_in_current_plan": included_in_current_plan,
        "affected_paths_exist": not path_refusals,
        "specific_action_present": specific_action_present,
        "acceptance_criteria_present": acceptance_criteria_present,
        "rollback_notes_present": rollback_notes_present,
        "no_blocking_questions": no_blocking_questions,
    }
    return {"ready": not refusals, "checks": checks}, refusals


def attach_execution_readiness(
    workspace_root: Path,
    ticket_index: dict[str, Any],
    ticket_state: dict[str, Any] | None,
) -> None:
    readiness, refusals = execution_readiness_for_ticket(workspace_root, ticket_index, ticket_state)
    ticket_index["execution_readiness"] = readiness
    ticket_index["refusal_conditions"] = refusals


def ticket_payload(
    ticket_id: str,
    candidate_id: str,
    candidate: dict[str, Any],
    disposition: dict[str, Any],
    workspace_root: Path,
    synthesis_path: Path,
    plan_path: Path,
    fingerprint: str,
) -> dict[str, Any]:
    action = str(candidate.get("action"))
    cleanup_type = resolve_cleanup_type(candidate, disposition)
    if cleanup_type is None:
        raise ValueError(f"candidate {candidate_id} has no ticketable cleanup_type")
    if cleanup_type not in ALLOWED_CLEANUP_TYPES:
        raise ValueError(f"candidate {candidate_id} resolved to unsupported cleanup_type {cleanup_type!r}")
    affected_paths = affected_paths_for(disposition)
    ticket = {
        "ticket_id": ticket_id,
        "status": "proposed",
        "execution_approved": False,
        "cleanup_type": cleanup_type,
        "affected_paths": affected_paths,
        "evidence": disposition.get("evidence_refs", []),
        "proposed_action": proposed_action_for(candidate, cleanup_type),
        "acceptance_criteria": [
            "Cleanup reviewer confirms the affected paths still match the ticket evidence.",
            "The proposed action is executed only after explicit approval sets status to approved and execution_approved to true.",
            "The cleanup result is visible in the affected paths or the ticket is closed with a recorded reason.",
        ],
        "rollback_notes": [
            "Do not delete source evidence before approval.",
            "For content edits, preserve a copy or rely on version control before applying the cleanup.",
            "If review invalidates the evidence, leave files unchanged and mark the ticket rejected in a later workflow.",
        ],
        "blocking_questions": [],
        "source_synthesis": str(synthesis_path),
        "source_plan": str(plan_path),
        "source_candidate_id": candidate_id,
        "workspace_root": str(workspace_root),
        "fingerprint": fingerprint,
    }
    if cleanup_type == "consolidate":
        survivor_target = survivor_target_for(candidate, disposition)
        preserve_requirements = preserve_requirements_for(candidate)
        if not survivor_target or not preserve_requirements:
            raise ValueError(f"candidate {candidate_id} lacks consolidation safety fields")
        ticket["survivor_target"] = survivor_target
        ticket["preserve_requirements"] = preserve_requirements
    if cleanup_type == "delete_candidate":
        deletion_safety = deletion_safety_for(candidate, disposition)
        if not any(deletion_safety.values()):
            raise ValueError(f"candidate {candidate_id} lacks delete-candidate safety fields")
        ticket.update(deletion_safety)
    return ticket


def render_ticket(ticket: dict[str, Any], slug: str) -> str:
    title = f"{ticket['ticket_id']}: {slug.replace('-', ' ').title()}"
    frontmatter = yaml.safe_dump(
        {
            "artifact_type": "workspace_cleanup_ticket",
            "schema_version": "1.0",
            "ticket_id": ticket["ticket_id"],
            "status": ticket["status"],
            "execution_approved": ticket["execution_approved"],
            "cleanup_type": ticket["cleanup_type"],
            "affected_paths": ticket["affected_paths"],
            "source_synthesis": ticket["source_synthesis"],
            "source_plan": ticket["source_plan"],
            "source_candidate_id": ticket["source_candidate_id"],
            "fingerprint": ticket["fingerprint"],
        },
        sort_keys=False,
    ).strip()
    return "\n".join(
        [
            "---",
            frontmatter,
            "---",
            "",
            f"# {title}",
            "",
            "<!-- generated by workspace-cleanup-plan; proposed only; not execution approval -->",
            "",
            yaml_block(ticket),
            "",
        ]
    )


def create_proposed_tickets(
    workspace_root: Path,
    synthesis_path: Path,
    plan_path: Path,
    candidates: list[Any],
    dispositions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    ticket_dir = workspace_root / TICKET_DIRECTORY
    existing_by_fingerprint, existing_tickets, max_id = existing_ticket_state(ticket_dir)
    next_id = max_id + 1
    tickets: list[dict[str, Any]] = []
    matched_ticket_paths: set[str] = set()
    emitted_by_fingerprint: dict[str, dict[str, Any]] = {}

    for candidate, disposition in zip(candidates, dispositions, strict=False):
        if not isinstance(candidate, dict):
            continue
        cleanup_type = resolve_cleanup_type(candidate, disposition)
        deferral_reason = ticket_deferral_reason(candidate, disposition, cleanup_type)
        if deferral_reason:
            disposition["ticket_generation"] = {
                "status": "not_emitted",
                "reason": deferral_reason,
            }
            continue

        fingerprint = ticket_fingerprint(candidate, disposition)
        emitted = emitted_by_fingerprint.get(fingerprint)
        if emitted:
            disposition.update(
                {
                    "status": "combined_into_ticket",
                    "reason": "Targeted verification matched an already emitted cleanup decision in this plan.",
                    "ticket_id": emitted["ticket_id"],
                    "ticket_path": emitted["path"],
                    "ticket_generation": {
                        "status": "combined_into_existing_ticket",
                        "fingerprint": fingerprint,
                    },
                }
            )
            continue

        existing = existing_by_fingerprint.get(fingerprint)
        if existing:
            ticket_id = existing["ticket_id"]
            ticket_path = Path(existing["path"])
            created_now = False
            matched_ticket_paths.add(str(ticket_path))
        else:
            ticket_id = f"WC-{next_id:03d}"
            next_id += 1
            slug = ticket_slug(candidate, disposition["id"], cleanup_type)
            ticket_path = ticket_dir / f"{ticket_id}-{slug}.md"
            created_now = True

        slug = ticket_path.stem.removeprefix(f"{ticket_id}-")
        ticket = ticket_payload(
            ticket_id,
            disposition["id"],
            candidate,
            disposition,
            workspace_root,
            synthesis_path,
            plan_path,
            fingerprint,
        )
        refreshed_now = False
        if created_now:
            ticket_dir.mkdir(parents=False, exist_ok=True)
            ticket_path.write_text(render_ticket(ticket, slug), encoding="utf-8")
        elif existing and can_refresh_existing_ticket(existing):
            ticket_path.write_text(render_ticket(ticket, slug), encoding="utf-8")
            refreshed_now = True

        if existing and not can_refresh_existing_ticket(existing):
            ticket_status = existing["status"]
            execution_approved = existing["execution_approved"]
            ticket_cleanup_type = existing.get("cleanup_type")
            ticket_affected_paths = existing.get("affected_paths", [])
            generation_status = "existing_lifecycle_preserved"
            ticket_file_state = existing
        else:
            ticket_status = ticket["status"]
            execution_approved = ticket["execution_approved"]
            ticket_cleanup_type = ticket["cleanup_type"]
            ticket_affected_paths = ticket["affected_paths"]
            generation_status = (
                "created"
                if created_now
                else "existing_proposed_ticket_refreshed"
                if refreshed_now
                else "existing_ticket_reused"
            )
            ticket_file_state = ticket_state_from_path(ticket_path)

        ticket_index = {
            "ticket_id": ticket_id,
            "path": str(ticket_path.relative_to(workspace_root)),
            "status": ticket_status,
            "execution_approved": execution_approved,
            "cleanup_type": ticket_cleanup_type,
            "affected_paths": ticket_affected_paths,
            "source_candidate_id": disposition["id"],
            "created_now": created_now,
            "refreshed_now": refreshed_now,
            "included_in_current_plan": True,
        }
        attach_execution_readiness(workspace_root, ticket_index, ticket_file_state)
        tickets.append(ticket_index)
        disposition.update(
            {
                "status": "ticket_created",
                "reason": "Targeted verification passed and a proposed cleanup ticket was recorded.",
                "ticket_id": ticket_id,
                "ticket_path": ticket_index["path"],
                "ticket_generation": {
                    "status": generation_status,
                    "fingerprint": fingerprint,
                },
            }
        )
        emitted_by_fingerprint[fingerprint] = ticket_index

    for existing in existing_tickets:
        if str(existing["path"]) in matched_ticket_paths:
            continue
        if existing.get("status") != "proposed":
            continue
        ticket_path = Path(existing["path"])
        ticket_index = {
            "ticket_id": existing["ticket_id"],
            "path": str(ticket_path.relative_to(workspace_root)),
            "status": existing["status"],
            "execution_approved": existing["execution_approved"],
            "cleanup_type": existing.get("cleanup_type"),
            "affected_paths": existing.get("affected_paths", []),
            "source_candidate_id": existing.get("source_candidate_id"),
            "created_now": False,
            "refreshed_now": False,
            "included_in_current_plan": False,
        }
        attach_execution_readiness(workspace_root, ticket_index, existing)
        tickets.append(ticket_index)

    return tickets


def refresh_synthesis_feedback(
    dispositions: list[dict[str, Any]], synthesis_feedback: dict[str, Any]
) -> None:
    synthesis_feedback["for_future_synthesis_pass"] = [
        {
            "candidate_id": disposition["id"],
            "status": disposition["status"],
            "reason": disposition["reason"],
            "evidence_refs": disposition.get("evidence_refs", []),
        }
        for disposition in dispositions
        if disposition["status"] in {"rejected", "deferred"}
    ]
    synthesis_feedback["summary"]["statuses"] = {
        status: sum(1 for disposition in dispositions if disposition["status"] == status)
        for status in ("ticket_created", "combined_into_ticket", "rejected", "deferred")
    }


def render_plan(workspace_root: Path) -> str:
    synthesis_path = workspace_root / SYNTHESIS_FILENAME
    plan_path = workspace_root / PLAN_FILENAME
    synthesis_text = load_synthesis_text(synthesis_path)
    synthesis_frontmatter = load_synthesis_frontmatter(synthesis_text)
    synthesis_sections = parse_yaml_sections(synthesis_text)
    dispositions, verification_scope, synthesis_feedback = disposition_candidates(
        workspace_root, synthesis_sections
    )
    action_candidates = (synthesis_sections.get("Action Candidates") or {}).get("candidates", []) or []
    tickets = create_proposed_tickets(
        workspace_root,
        synthesis_path,
        plan_path,
        action_candidates,
        dispositions,
    )
    refresh_synthesis_feedback(dispositions, synthesis_feedback)
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    frontmatter = yaml.safe_dump(
        plan_frontmatter(workspace_root, synthesis_path),
        sort_keys=False,
    ).strip()

    sections: list[str] = [
        "---",
        frontmatter,
        "---",
        "",
        "# Workspace Cleanup Plan",
        "",
        "<!-- generated by workspace-cleanup-plan; planning only; not execution approval -->",
        "",
    ]

    section_blocks = {
        "Planning Status": {
            "status": "draft",
            "generated_at": generated_at,
            "planning_only": True,
            "execution_approved": False,
            "approval_note": "This artifact does not authorize cleanup execution.",
        },
        "Source Synthesis": {
            "path": str(synthesis_path),
            "artifact_type": synthesis_frontmatter.get("artifact_type"),
            "schema_version": synthesis_frontmatter.get("schema_version"),
            "workspace_root": synthesis_frontmatter.get("workspace_root"),
            "cleanup_plan_ready": synthesis_frontmatter.get("cleanup_plan_ready"),
            "synthesis_state": synthesis_frontmatter.get("synthesis_state"),
        },
        "Verification Scope": {
            **verification_scope,
            "completed": [
                {
                    "check": "readiness_gate",
                    "result": "passed",
                    "source": str(synthesis_path),
                },
                {
                    "check": "targeted_candidate_verification",
                    "result": "completed",
                },
            ],
        },
        "Out-of-Scope Boundaries": {
            "boundaries": [
                "No cleanup execution is approved by this plan.",
                "No files are moved, renamed, archived, deleted, or rewritten by plan creation.",
                "No full workspace rediscovery is performed after the readiness gate.",
                "Cleanup ticket files are proposed and unapproved; they do not authorize execution.",
                "No separate execution manifest, hidden planning directory, or connection-update artifact is created by default.",
            ]
        },
        "Candidate Disposition": {
            "dispositions": dispositions,
            "status": "completed",
            "synthesis_feedback": synthesis_feedback,
        },
        "Proposed Cleanup Tickets": {
            "ticket_directory": TICKET_DIRECTORY,
            "tickets": tickets,
            "status": "created" if tickets else "none_created",
        },
        "Risks and Cautions": {
            "risks": [
                {
                    "risk": "The source synthesis is treated as the planning entry contract.",
                    "caution": "Weak or stale synthesis evidence must be handled by later targeted verification before ticket creation.",
                },
                {
                    "risk": "Execution approval is intentionally false.",
                    "caution": "A later approval workflow must set approval state before any executor acts.",
                },
            ]
        },
        "Next Action": {
            "next_action": "Review proposed cleanup tickets and keep execution approval false until an explicit approval workflow exists.",
            "blocked_until": "explicit_cleanup_ticket_approval",
        },
    }

    for section in PLAN_SECTIONS:
        sections.append(f"## {section}")
        sections.append("")
        sections.append(yaml_block(section_blocks[section]))
        sections.append("")

    return "\n".join(sections)


def create_cleanup_plan(workspace_root: Path) -> Path:
    root = workspace_root.expanduser().resolve()
    result = check_cleanup_plan_readiness(root)
    if not result.ready:
        raise RuntimeError(stop_message(root, result))

    plan_path = root / PLAN_FILENAME
    plan_path.write_text(render_plan(root), encoding="utf-8")
    return plan_path


def cleanup_plan_cli_summary(plan_path: Path) -> str:
    plan_text = plan_path.read_text(encoding="utf-8")
    sections = parse_yaml_sections(plan_text)
    dispositions = (sections.get("Candidate Disposition") or {}).get("dispositions", []) or []
    tickets = (sections.get("Proposed Cleanup Tickets") or {}).get("tickets", []) or []
    synthesis_feedback = (sections.get("Candidate Disposition") or {}).get(
        "synthesis_feedback", {}
    )
    next_action = (sections.get("Next Action") or {}).get("next_action")

    created = [ticket for ticket in tickets if ticket.get("created_now") is True]
    refreshed = [ticket for ticket in tickets if ticket.get("refreshed_now") is True]
    reused = [
        ticket
        for ticket in tickets
        if ticket.get("included_in_current_plan") is True
        and ticket.get("created_now") is False
        and ticket.get("refreshed_now") is False
    ]
    rejected = [item for item in dispositions if item.get("status") == "rejected"]
    deferred = [item for item in dispositions if item.get("status") == "deferred"]
    feedback_items = synthesis_feedback.get("for_future_synthesis_pass", [])
    feedback_count = len(feedback_items) if isinstance(feedback_items, list) else 0

    written_artifacts = [str(plan_path)]
    written_artifacts.extend(ticket.get("path") for ticket in created + refreshed if ticket.get("path"))
    lines = [
        f"WROTE: {plan_path}",
        "Summary:",
        f"- Artifacts written: {', '.join(written_artifacts)}",
        (
            "- Tickets created/updated/reused: "
            f"created={len(created)}, updated={len(refreshed)}, reused={len(reused)}"
        ),
        f"- Rejected/deferred candidates: rejected={len(rejected)}, deferred={len(deferred)}",
        (
            "- Synthesis feedback: "
            f"items={feedback_count}, not_written_to_source_synthesis="
            f"{synthesis_feedback.get('not_written_to_source_synthesis') is True}"
        ),
        f"- Next action: {next_action or 'Review WORKSPACE_CLEANUP_PLAN.md.'}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create WORKSPACE_CLEANUP_PLAN.md from a ready WORKSPACE_SYNTHESIS.md."
    )
    parser.add_argument(
        "workspace_root",
        nargs="?",
        default=".",
        help="Workspace root containing WORKSPACE_SYNTHESIS.md. Defaults to the current directory.",
    )
    args = parser.parse_args(argv)

    try:
        plan_path = create_cleanup_plan(Path(args.workspace_root))
    except RuntimeError as exc:
        print(exc)
        return 1

    print(cleanup_plan_cli_summary(plan_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
