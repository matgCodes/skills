#!/usr/bin/env python3
"""Validate a WORKSPACE_SYNTHESIS.md artifact."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


REQUIRED_SECTIONS = [
    "Coverage",
    "Workspace Thesis",
    "Competing Interpretations",
    "Source-of-Truth Map",
    "Relationship Graph Model",
    "Relationship Inventory",
    "Overlap Classification",
    "Stale or Conflicting Material",
    "Structural Opportunities",
    "Action Candidates",
    "Evidence Checked",
    "Notes for Downstream Skills",
]

YAML_SECTIONS = {
    "Coverage",
    "Source-of-Truth Map",
    "Relationship Graph Model",
    "Relationship Inventory",
    "Overlap Classification",
    "Action Candidates",
    "Evidence Checked",
}

NODE_TYPES = {
    "workspace",
    "directory",
    "file",
    "claim",
    "concept_or_term",
    "decision",
    "tracker_item",
    "external_reference",
}

EDGE_LABELS = {
    "contains",
    "declares",
    "controls",
    "summarizes",
    "derives_from",
    "reinforces",
    "duplicates",
    "conflicts_with",
    "supersedes",
    "depends_on",
    "implements",
    "tests",
    "blocks",
    "needs_action",
    "references",
}

OVERLAP_CLASSES = {
    "reinforcing",
    "useful_summary",
    "bloating",
    "conflicting",
}

ACTION_VALUES = {
    "keep",
    "cross_link",
    "mark_stale",
    "propose_consolidation",
    "propose_archive",
    "stage_deletion_candidate",
    "create_cleanup_issue",
    "investigate",
}

CONFIDENCE_VALUES = {
    "high",
    "medium",
    "low",
    "unknown",
}

READ_DEPTH_VALUES = {
    "deep_read",
    "sampled",
    "metadata_only",
    "filename_only",
    "unreadable",
}


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_artifact(path: Path) -> tuple[dict[str, Any] | None, dict[str, str], ValidationResult]:
    result = ValidationResult()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        result.errors.append(f"cannot read {path}: {exc}")
        return None, {}, result

    frontmatter, body = parse_frontmatter(text, result)
    sections = parse_sections(body, result)
    return frontmatter, sections, result


def parse_frontmatter(text: str, result: ValidationResult) -> tuple[dict[str, Any] | None, str]:
    match = re.match(r"\A---\n(.*?)\n---\n?", text, re.DOTALL)
    if not match:
        result.errors.append("missing or invalid YAML frontmatter")
        return None, text

    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        result.errors.append(f"invalid YAML frontmatter: {exc}")
        return None, text[match.end() :]

    if not isinstance(data, dict):
        result.errors.append("frontmatter must be a YAML mapping")
        return None, text[match.end() :]

    return data, text[match.end() :]


def parse_sections(body: str, result: ValidationResult) -> dict[str, str]:
    heading_matches = list(re.finditer(r"^## ([^\n]+?)\s*$", body, re.MULTILINE))
    headings = [match.group(1) for match in heading_matches]

    if headings != REQUIRED_SECTIONS:
        result.errors.append(
            "section order must be exactly: " + ", ".join(REQUIRED_SECTIONS)
        )
        return {}

    sections: dict[str, str] = {}
    for index, match in enumerate(heading_matches):
        start = match.end()
        end = heading_matches[index + 1].start() if index + 1 < len(heading_matches) else len(body)
        sections[match.group(1)] = body[start:end].strip()
    return sections


def parse_required_yaml_blocks(sections: dict[str, str], result: ValidationResult) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for section in REQUIRED_SECTIONS:
        if section not in YAML_SECTIONS:
            continue
        block = re.search(r"```yaml\s*\n(.*?)\n```", sections.get(section, ""), re.DOTALL)
        if not block:
            result.errors.append(f"{section}: missing required YAML block")
            continue
        try:
            value = yaml.safe_load(block.group(1))
        except yaml.YAMLError as exc:
            result.errors.append(f"{section}: invalid YAML block: {exc}")
            continue
        if value is None:
            value = {}
        if not isinstance(value, dict):
            result.errors.append(f"{section}: YAML block must be a mapping")
            continue
        parsed[section] = value
    return parsed


def validate(path: Path) -> ValidationResult:
    result = ValidationResult()
    if path.name != "WORKSPACE_SYNTHESIS.md":
        result.errors.append("artifact filename must be WORKSPACE_SYNTHESIS.md")
        return result

    frontmatter, sections, result = load_artifact(path)
    if frontmatter is None:
        return result

    cleanup_plan_ready = validate_frontmatter(frontmatter, result)
    if not sections:
        return result

    blocks = parse_required_yaml_blocks(sections, result)
    if result.errors:
        return result

    readiness_errors: list[str] = []
    validate_coverage(blocks["Coverage"], readiness_errors)
    validate_source_of_truth(blocks["Source-of-Truth Map"], readiness_errors)
    validate_graph_model(blocks["Relationship Graph Model"], readiness_errors)
    validate_relationship_inventory(blocks["Relationship Inventory"], readiness_errors)
    validate_overlap(blocks["Overlap Classification"], readiness_errors)
    validate_action_candidates(blocks["Action Candidates"], readiness_errors)
    validate_evidence_checked(blocks["Evidence Checked"], readiness_errors)

    if frontmatter.get("cleanup_plan_ready") is True and frontmatter.get("synthesis_state") != "complete":
        readiness_errors.append("cleanup_plan_ready true requires synthesis_state complete")

    if cleanup_plan_ready and readiness_errors:
        result.errors.extend(readiness_errors)
    elif readiness_errors:
        result.warnings.extend(readiness_errors)

    return result


def validate_frontmatter(frontmatter: dict[str, Any], result: ValidationResult) -> bool:
    required = [
        "artifact_type",
        "schema_version",
        "generated_support",
        "canonical",
        "workspace_root",
        "discovery_mode",
        "synthesis_state",
        "cleanup_plan_ready",
    ]
    for key in required:
        if key not in frontmatter:
            result.errors.append(f"frontmatter missing {key}")

    if result.errors:
        return False

    expected = {
        "artifact_type": "workspace_synthesis",
        "generated_support": True,
        "canonical": False,
        "discovery_mode": "bounded_recursive",
    }
    for key, value in expected.items():
        if frontmatter.get(key) != value:
            result.errors.append(f"frontmatter {key} must be {value!r}")

    if frontmatter.get("schema_version") != "1.0":
        result.errors.append("frontmatter schema_version must be '1.0'")
    workspace_root = frontmatter.get("workspace_root")
    if not isinstance(workspace_root, str) or not workspace_root:
        result.errors.append("frontmatter workspace_root must be a non-empty string")
    elif not Path(workspace_root).is_absolute():
        result.errors.append("frontmatter workspace_root must be an absolute path")
    if frontmatter.get("synthesis_state") not in {"complete", "incomplete"}:
        result.errors.append("frontmatter synthesis_state must be complete or incomplete")
    if not isinstance(frontmatter.get("cleanup_plan_ready"), bool):
        result.errors.append("frontmatter cleanup_plan_ready must be a boolean")

    return frontmatter.get("cleanup_plan_ready") is True and not result.errors


def validate_coverage(data: dict[str, Any], problems: list[str]) -> None:
    for key in [
        "scanned",
        "deep_read",
        "sampled",
        "metadata_only",
        "filename_only",
        "unreadable",
        "skipped",
        "limitations",
    ]:
        if key not in data:
            problems.append(f"Coverage: missing {key}")

    for item in iter_mappings(data):
        if "read_depth" in item and item["read_depth"] not in READ_DEPTH_VALUES:
            problems.append(f"Coverage: invalid read_depth {item['read_depth']!r}")


def validate_source_of_truth(data: dict[str, Any], problems: list[str]) -> None:
    candidates = expect_list(data, "candidates", "Source-of-Truth Map", problems)
    for index, item in enumerate(candidates):
        prefix = f"Source-of-Truth Map candidate {index}"
        require_fields(item, ["claim", "scope", "path", "evidence", "confidence", "confidence_reason"], prefix, problems)
        validate_confidence(item, prefix, problems)
        require_evidence_paths(item.get("evidence"), prefix, problems)


def validate_graph_model(data: dict[str, Any], problems: list[str]) -> None:
    nodes = expect_list(data, "nodes", "Relationship Graph Model", problems)
    edges = expect_list(data, "edges", "Relationship Graph Model", problems)

    for index, node in enumerate(nodes):
        prefix = f"Relationship Graph Model node {index}"
        require_fields(node, ["id", "type", "label"], prefix, problems)
        if node.get("type") not in NODE_TYPES:
            problems.append(f"{prefix}: invalid node type {node.get('type')!r}")

    for index, edge in enumerate(edges):
        prefix = f"Relationship Graph Model edge {index}"
        require_fields(edge, ["from", "to", "label", "evidence", "confidence"], prefix, problems)
        if edge.get("label") not in EDGE_LABELS:
            problems.append(f"{prefix}: invalid edge label {edge.get('label')!r}")
        validate_confidence(edge, prefix, problems)
        require_evidence_paths(edge.get("evidence"), prefix, problems)
        require_locator_or_note(edge.get("evidence"), prefix, problems)


def validate_relationship_inventory(data: dict[str, Any], problems: list[str]) -> None:
    relationships = expect_list(data, "relationships", "Relationship Inventory", problems)
    for index, item in enumerate(relationships):
        prefix = f"Relationship Inventory relationship {index}"
        require_fields(item, ["subject", "relation", "object", "evidence", "confidence"], prefix, problems)
        if item.get("relation") not in EDGE_LABELS:
            problems.append(f"{prefix}: invalid relation {item.get('relation')!r}")
        validate_confidence(item, prefix, problems)
        require_evidence_paths(item.get("evidence"), prefix, problems)
        require_locator_or_note(item.get("evidence"), prefix, problems)


def validate_overlap(data: dict[str, Any], problems: list[str]) -> None:
    findings = expect_list(data, "findings", "Overlap Classification", problems)
    for index, item in enumerate(findings):
        prefix = f"Overlap Classification finding {index}"
        require_fields(item, ["overlap_class", "summary", "evidence", "confidence"], prefix, problems)
        if item.get("overlap_class") not in OVERLAP_CLASSES:
            problems.append(f"{prefix}: invalid overlap_class {item.get('overlap_class')!r}")
        validate_confidence(item, prefix, problems)
        require_evidence_paths(item.get("evidence"), prefix, problems)


def validate_action_candidates(data: dict[str, Any], problems: list[str]) -> None:
    candidates = expect_list(data, "candidates", "Action Candidates", problems)
    for index, item in enumerate(candidates):
        prefix = f"Action Candidates candidate {index}"
        require_fields(item, ["action", "target", "evidence", "confidence", "confidence_reason"], prefix, problems)
        if item.get("action") not in ACTION_VALUES:
            problems.append(f"{prefix}: invalid action {item.get('action')!r}")
        validate_confidence(item, prefix, problems)
        require_evidence_paths(item.get("evidence"), prefix, problems)


def validate_evidence_checked(data: dict[str, Any], problems: list[str]) -> None:
    records = expect_list(data, "records", "Evidence Checked", problems)
    for index, item in enumerate(records):
        prefix = f"Evidence Checked record {index}"
        require_fields(item, ["path", "read_depth"], prefix, problems)
        if item.get("read_depth") not in READ_DEPTH_VALUES:
            problems.append(f"{prefix}: invalid read_depth {item.get('read_depth')!r}")


def expect_list(data: dict[str, Any], key: str, section: str, problems: list[str]) -> list[dict[str, Any]]:
    value = data.get(key)
    if value is None:
        problems.append(f"{section}: missing {key}")
        return []
    if not isinstance(value, list):
        problems.append(f"{section}: {key} must be a list")
        return []
    mappings: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            problems.append(f"{section}: {key}[{index}] must be a mapping")
        else:
            mappings.append(item)
    return mappings


def require_fields(item: dict[str, Any], fields: list[str], prefix: str, problems: list[str]) -> None:
    for field_name in fields:
        if field_name not in item or item[field_name] in (None, ""):
            problems.append(f"{prefix}: missing {field_name}")


def validate_confidence(item: dict[str, Any], prefix: str, problems: list[str]) -> None:
    if item.get("confidence") not in CONFIDENCE_VALUES:
        problems.append(f"{prefix}: invalid confidence {item.get('confidence')!r}")


def require_evidence_paths(evidence: Any, prefix: str, problems: list[str]) -> None:
    evidence_items = normalize_evidence(evidence)
    if not evidence_items:
        problems.append(f"{prefix}: missing evidence path")
        return
    for index, item in enumerate(evidence_items):
        if not item.get("path"):
            problems.append(f"{prefix}: evidence {index} missing path")


def require_locator_or_note(evidence: Any, prefix: str, problems: list[str]) -> None:
    for index, item in enumerate(normalize_evidence(evidence)):
        if not item.get("locator") and not item.get("note"):
            problems.append(f"{prefix}: evidence {index} needs locator or note")


def normalize_evidence(evidence: Any) -> list[dict[str, Any]]:
    if isinstance(evidence, dict):
        return [evidence]
    if isinstance(evidence, list):
        return [item for item in evidence if isinstance(item, dict)]
    return []


def iter_mappings(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from iter_mappings(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_mappings(child)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: validate_workspace_synthesis.py <WORKSPACE_SYNTHESIS.md>")
        return 2

    result = validate(Path(argv[1]))
    if result.errors:
        print("WORKSPACE_SYNTHESIS.md is invalid")
        for error in result.errors:
            print(f"error: {error}")
        for warning in result.warnings:
            print(f"warning: {warning}")
        return 1

    print("WORKSPACE_SYNTHESIS.md is valid")
    for warning in result.warnings:
        print(f"warning: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
