#!/usr/bin/env python3
"""Flag candidate issues in a local instruction file against broader instruction layers."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scan_agents_chain import InstructionSource, scan_chain  # noqa: E402


MIN_DUPLICATE_CHARS = 24
EXCESSIVE_BYTES = 12_000
EXCESSIVE_LINES = 220
SCHEMA = "agents-md-architect.compare_instruction_chain.v3"
TOOL = "compare_instruction_chain.py"
TOOL_VERSION = "3.0.0"
PRODUCER = f"scripts/{TOOL}"
CANDIDATE_ARRAYS = (
    "candidate_duplicates",
    "candidate_local_refinements",
    "candidate_conflicts",
    "candidate_misplaced_content",
    "candidate_missing_local_rules",
    "candidate_missing_software_project_coverage",
    "candidate_unsafe_file_operations",
    "candidate_excessive_instruction_weight",
)
CANDIDATE_CLASSES = (
    "valid local refinement",
    "unnecessary repetition",
    "conflict",
    "misplaced content",
    "missing local rule",
    "missing software project coverage",
    "excessive instruction weight",
    "unsafe file-operation guidance",
    "false positive",
)
CLAUDE_FILENAMES = ("CLAUDE.md", "CLAUDE.local.md")
INSTRUCTION_SUFFIXES = (".md", ".toml", ".yaml", ".yml")

LOCAL_REFINEMENT_TERMS = (
    "this directory",
    "this folder",
    "this subtree",
    "this file adds",
    "broader guidance",
    "parent agents.md",
    "nearest parent",
    "closest relevant",
    "unless the user",
)
PRECEDENCE_RISK_TERMS = (
    "ignore parent",
    "ignore broader",
    "do not read parent",
    "parent guidance does not apply",
    "replace all broader guidance",
)
MISPLACED_SCOPE_TERMS = (
    "exhibit",
    "hearing",
    "fl-",
    "pos-",
    "detailed smartsheet",
    "smartsheet procedure",
    "build command",
    "npm ",
    "pytest",
    "draft email",
    "pleading",
    "service rule",
    "case timeline",
)
SOFTWARE_ROOT_ALLOWED_WORKFLOW_TERMS = (
    "build command",
    "npm ",
    "pytest",
)
TOOL_NATIVE_TERMS = (
    "developer_instructions",
    "model_reasoning_effort",
    "sandbox_mode",
    "nickname_candidates",
    "mcp_servers",
)
WORKFLOW_TERMS = (
    "step-by-step procedure",
    "repeatable workflow",
    "full runbook",
    "long procedure",
)
FILE_OPERATION_TERMS = (
    "delete",
    "rename",
    "move",
    "merge",
    "flatten",
    "reorganize",
)
SAFETY_QUALIFIERS = (
    "do not",
    "unless",
    "verify",
    "confirm",
    "clearly asked",
    "user asks",
    "explicitly asks",
    "approval",
)
BOUNDARY_SECTIONS = (
    "what does not belong here",
    "what belongs deeper",
)
SOFTWARE_PROJECT_FILE_SIGNALS = (
    ".git",
    "pyproject.toml",
    "package.json",
    "manage.py",
    "Makefile",
    "Dockerfile",
    "docker-compose.yml",
    "requirements.txt",
    "uv.lock",
    "poetry.lock",
    "pnpm-lock.yaml",
)
SOFTWARE_PROJECT_DIR_SIGNALS = (
    "src",
    "apps",
    "tests",
    "templates",
    "static",
    "docs",
)
DATABASE_SIGNALS = (
    "manage.py",
    "alembic.ini",
    "prisma",
    "migrations",
    "db",
)
FRONTEND_SIGNALS = (
    "package.json",
    "templates",
    "static",
    "frontend",
    "assets",
    "vite.config.js",
    "vite.config.ts",
    "next.config.js",
    "tailwind.config.js",
)
SECURITY_SIGNALS = (
    ".env",
    ".env.example",
    "config",
    "settings.py",
    "Dockerfile",
    "docker-compose.yml",
)


@dataclass(frozen=True)
class Finding:
    kind: str
    line: int
    text: str
    source: str | None = None
    candidate_action: str | None = None
    subtype: str | None = None
    rationale: str | None = None
    confidence: str | None = None
    severity: str | None = None


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _line_items(text: str) -> Iterable[tuple[int, str]]:
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped:
            yield number, stripped


def _normalize(line: str) -> str:
    lowered = line.lower().strip()
    lowered = re.sub(r"^[-*]\s+", "", lowered)
    lowered = re.sub(r"^#+\s*", "", lowered)
    lowered = re.sub(r"`", "", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered


def _is_comparable(norm: str) -> bool:
    if len(norm) < MIN_DUPLICATE_CHARS:
        return False
    if norm.startswith("source") or "http://" in norm or "https://" in norm:
        return False
    return True


def _target_directory(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    return resolved if resolved.is_dir() else resolved.parent


def _project_root_from_target(target_dir: Path) -> Path:
    for current in [target_dir, *target_dir.parents]:
        if (current / ".git").exists():
            return current
    return target_dir


def _walk_down(anchor: Path, target_dir: Path) -> Iterable[Path]:
    anchor = anchor.expanduser().resolve()
    target_dir = target_dir.expanduser().resolve()
    try:
        relative = target_dir.relative_to(anchor)
    except ValueError:
        return

    yield anchor
    current = anchor
    for part in relative.parts:
        current = current / part
        yield current


def _source_record(scope: str, path: Path) -> InstructionSource:
    content = _read_text(path)
    return InstructionSource(
        scope=scope,
        path=str(path),
        bytes=len(content.encode("utf-8")),
        chars=len(content),
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _headings(text: str) -> list[str]:
    headings = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match:
            headings.append(match.group(2))
    return headings


def _line_excerpt(text: str, line_number: int) -> str:
    if line_number <= 0:
        return ""
    lines = text.splitlines()
    if line_number > len(lines):
        return ""
    return lines[line_number - 1].strip()


def _parse_source_ref(source: str | None) -> tuple[str, int] | tuple[None, None]:
    if not source:
        return None, None
    first = source.split(", ", 1)[0]
    path, sep, line = first.rpartition(":")
    if not sep:
        return first, None
    try:
        return path, int(line)
    except ValueError:
        return first, None


def _line_range(line_number: int | None) -> list[int]:
    if not line_number or line_number <= 0:
        return []
    return [line_number, line_number]


def _candidate_summary(candidate_findings: list[dict[str, object]]) -> dict[str, object]:
    counts: dict[str, int] = {}
    for finding in candidate_findings:
        candidate_type = str(finding["candidate_type"])
        counts[candidate_type] = counts.get(candidate_type, 0) + 1
    return {
        "duplicates": counts.get("duplicate_upstream_behavior", 0),
        "possible_conflicts": counts.get("possible_conflict", 0),
        "missing_file_safety_guard": counts.get("missing_file_safety_guard", 0) > 0,
        "missing_software_project_coverage": counts.get("missing_software_project_coverage", 0),
        "excessive_instruction_weight": counts.get("excessive_instruction_weight", 0) > 0,
    }


def _claude_sources(target_dir: Path, anchor: Path | None) -> list[InstructionSource]:
    root = anchor.expanduser().resolve() if anchor else _project_root_from_target(target_dir)
    records: list[InstructionSource] = []
    for directory in _walk_down(root, target_dir):
        for filename in CLAUDE_FILENAMES:
            candidate = directory / filename
            if candidate.is_file() and _read_text(candidate).strip():
                scope = "claude-local" if directory == target_dir else "claude-parent"
                records.append(_source_record(scope, candidate))
    return records


def _load_upstream_sources(
    proposed: Path,
    target_dir: Path,
    anchor: Path | None,
) -> list[tuple[InstructionSource, str]]:
    records = scan_chain(target_dir, anchor)
    records.extend(_claude_sources(target_dir, anchor))

    proposed_resolved = proposed.expanduser().resolve()
    loaded: list[tuple[InstructionSource, str]] = []
    seen: set[str] = set()
    for record in records:
        source_path = Path(record.path).expanduser().resolve()
        if source_path == proposed_resolved or str(source_path) in seen:
            continue
        seen.add(str(source_path))
        loaded.append((record, _read_text(source_path)))
    return loaded


def _layer_scope(directory: Path, root: Path, target_dir: Path) -> str:
    if directory == root:
        return "workspace"
    if directory == target_dir:
        return "local"
    return "parent"


def _chain_layer_coverage(
    target_dir: Path,
    anchor: Path | None,
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    target_dir = target_dir.expanduser().resolve()
    root = anchor.expanduser().resolve() if anchor else _project_root_from_target(target_dir)
    directories = list(_walk_down(root, target_dir))

    records = scan_chain(target_dir, anchor)
    records.extend(_claude_sources(target_dir, anchor))
    sources_by_directory: dict[str, list[dict[str, str]]] = {}
    for record in records:
        source_path = Path(record.path).expanduser().resolve()
        sources_by_directory.setdefault(str(source_path.parent), []).append(
            {"scope": record.scope, "path": str(source_path)}
        )

    expected_layers: list[dict[str, object]] = []
    found_layers: list[dict[str, object]] = []
    missing_layers: list[dict[str, object]] = []
    for directory in directories:
        layer = {
            "scope": _layer_scope(directory, root, target_dir),
            "directory": str(directory),
        }
        expected_layers.append(layer)
        try:
            with os.scandir(directory):
                pass
        except FileNotFoundError:
            missing_layers.append({**layer, "reason": "directory_not_found"})
        except NotADirectoryError:
            missing_layers.append({**layer, "reason": "not_a_directory"})
        except PermissionError:
            missing_layers.append({**layer, "reason": "directory_unreadable"})
        except OSError:
            missing_layers.append({**layer, "reason": "directory_scan_failed"})
        else:
            found_layers.append(
                {
                    **layer,
                    "instruction_sources": sources_by_directory.get(
                        str(directory), []
                    ),
                }
            )

    return expected_layers, found_layers, missing_layers


def _is_boundary_context(section: str, lower: str) -> bool:
    return (
        section in BOUNDARY_SECTIONS
        or "do not put" in lower
        or "does not belong" in lower
        or "what does not belong" in lower
        or "put those details" in lower
    )


def _looks_unsafe_file_operation(lower: str) -> bool:
    if "move back" in lower or "keep / move / delete" in lower or "split/moved" in lower:
        return False
    if not re.search(r"\b(delete|rename|move|merge|flatten|reorganize|remove|removed)\b", lower):
        return False
    object_terms = (
        "file",
        "files",
        "document",
        "documents",
        "folder",
        "folders",
        "directory",
        "directories",
        "record",
        "records",
        "queue",
        "tosort",
        "content",
    )
    if not any(term in lower for term in object_terms):
        return False
    return not any(term in lower for term in SAFETY_QUALIFIERS)


def _direct_signal_names(target_dir: Path, names: tuple[str, ...]) -> list[str]:
    signals: list[str] = []
    for name in names:
        candidate = target_dir / name
        if candidate.exists():
            signals.append(f"{name}/" if candidate.is_dir() else name)
    return signals


def _has_nested_migration_dir(target_dir: Path) -> bool:
    candidates = (
        target_dir / "migrations",
        target_dir / "apps",
    )
    if candidates[0].is_dir():
        return True
    apps_dir = candidates[1]
    if not apps_dir.is_dir():
        return False
    try:
        return any(path.is_dir() and path.name == "migrations" for path in apps_dir.glob("*/migrations"))
    except OSError:
        return False


def _software_project_context(target_dir: Path) -> dict[str, object]:
    file_signals = _direct_signal_names(target_dir, SOFTWARE_PROJECT_FILE_SIGNALS)
    dir_signals = _direct_signal_names(target_dir, SOFTWARE_PROJECT_DIR_SIGNALS)
    detected = bool(file_signals) or len(dir_signals) >= 2
    return {
        "detected": detected,
        "signals": file_signals + dir_signals,
    }


def _has_any(lowered_text: str, terms: tuple[str, ...]) -> bool:
    return any(term in lowered_text for term in terms)


def _coverage_is_intentionally_omitted(lowered_text: str, terms: tuple[str, ...]) -> bool:
    omission_terms = (
        "intentionally omit",
        "intentionally omits",
        "not applicable",
        "does not apply",
        "not relevant",
        "no database",
        "no migrations",
        "no frontend",
        "no ui",
        "no pr",
    )
    return any(omission in lowered_text for omission in omission_terms) and _has_any(lowered_text, terms)


def _has_software_coverage(lowered_text: str, terms: tuple[str, ...]) -> bool:
    return _has_any(lowered_text, terms) or _coverage_is_intentionally_omitted(lowered_text, terms)


def _category_relevance(target_dir: Path, signals: list[str], lowered_text: str) -> dict[str, bool]:
    normalized_signals = {signal.rstrip("/") for signal in signals}
    has_database = (
        bool(normalized_signals.intersection(DATABASE_SIGNALS))
        or _has_nested_migration_dir(target_dir)
        or "django" in lowered_text
        or "database" in lowered_text
    )
    has_frontend = bool(normalized_signals.intersection(FRONTEND_SIGNALS)) or any(
        (target_dir / name).exists()
        for name in ("templates", "static", "frontend", "assets")
    )
    has_security = bool(normalized_signals.intersection(SECURITY_SIGNALS)) or any(
        (target_dir / name).exists()
        for name in (".env", ".env.example", "config")
    )
    return {
        "migration": has_database,
        "ui": has_frontend,
        "security": True,
        "handoff": True,
        "specialized_skill": has_frontend or has_database or has_security or bool(normalized_signals),
    }


def _missing_software_project_coverage(
    text: str,
    target_dir: Path,
    software_project: dict[str, object],
) -> list[Finding]:
    lowered_text = text.lower()
    signals = [str(signal) for signal in software_project.get("signals", [])]
    relevance = _category_relevance(target_dir, signals, lowered_text)
    categories = [
        {
            "subtype": "missing_project_purpose",
            "label": "project purpose",
            "terms": ("project:", "purpose", "overview", "current context", "what this is", "architecture"),
            "action": "consider_adding_project_purpose",
            "relevant": True,
        },
        {
            "subtype": "missing_source_of_truth_files",
            "label": "source-of-truth files",
            "terms": ("source-of-truth", "source of truth", "first files", "readme", "runbook", "adr", "docs/"),
            "action": "consider_adding_source_of_truth_files",
            "relevant": True,
        },
        {
            "subtype": "missing_repo_map",
            "label": "repo map",
            "terms": ("repo map", "workspace map", "project map", "code map", "apps/", "src/", "config/"),
            "action": "consider_adding_repo_map",
            "relevant": True,
        },
        {
            "subtype": "missing_working_agreements",
            "label": "working agreements",
            "terms": ("working agreements", "architecture rules", "project conventions", "code style", "keep views thin", "services.py", "selectors.py", "import linter"),
            "action": "consider_adding_working_agreements",
            "relevant": True,
        },
        {
            "subtype": "missing_setup_commands",
            "label": "setup commands",
            "terms": ("setup", "quick start", "install", "uv sync", "npm install", "pip install", "make install", "source .venv", "docker"),
            "action": "consider_adding_setup_commands",
            "relevant": True,
        },
        {
            "subtype": "missing_verification_commands",
            "label": "test and verification commands",
            "terms": ("verification", "test", "pytest", "ruff", "lint", "check", "make test", "npm test", "go test"),
            "action": "consider_adding_verification_commands",
            "relevant": True,
        },
        {
            "subtype": "missing_migration_rules",
            "label": "database and migration rules",
            "terms": ("database", "migration", "migrate", "makemigrations", "schema", "alembic", "prisma"),
            "action": "consider_adding_migration_rules",
            "relevant": relevance["migration"],
        },
        {
            "subtype": "missing_ui_debugging_rules",
            "label": "frontend/UI debugging rules",
            "terms": ("frontend", "ui", "browser", "debug", "playwright", "screenshot", "localhost", "127.0.0.1"),
            "action": "consider_adding_ui_debugging_rules",
            "relevant": relevance["ui"],
        },
        {
            "subtype": "missing_security_rules",
            "label": "security rules",
            "terms": ("security", "secret", ".env", "credential", "token", "api key", "password", "auth", "admin", "payment", "stripe", "do not print secrets"),
            "action": "consider_adding_security_rules",
            "relevant": relevance["security"],
        },
        {
            "subtype": "missing_handoff_format",
            "label": "PR/handoff format",
            "terms": ("handoff format", "updated:", "verified:", "notes:", "next:", "pull request", "change summary", "final response"),
            "action": "consider_adding_handoff_format",
            "relevant": relevance["handoff"],
        },
        {
            "subtype": "missing_specialized_skill_routing",
            "label": "specialized skill routing",
            "terms": ("specialized skill", "skill routing", "use the browser", "product-design", "openai-docs", "documents skill", "pdf skill", "spreadsheets skill"),
            "action": "consider_adding_specialized_skill_routing",
            "relevant": relevance["specialized_skill"],
        },
        {
            "subtype": "missing_what_does_not_belong_here",
            "label": "what does not belong here",
            "terms": ("what does not belong here", "what belongs deeper", "does not belong", "belongs deeper", "not here"),
            "action": "consider_adding_what_does_not_belong_here",
            "relevant": True,
        },
    ]
    missing: list[Finding] = []
    signal_text = ", ".join(signals) if signals else "software project signals"
    for category in categories:
        terms = category["terms"]
        if not category["relevant"] or _has_software_coverage(lowered_text, terms):
            continue
        label = str(category["label"])
        missing.append(
            Finding(
                kind="candidate-missing-software-project-coverage",
                line=0,
                text=f"Target appears to be a software project ({signal_text}), but repo-root coverage for {label} was not found.",
                candidate_action=str(category["action"]),
                subtype=str(category["subtype"]),
                rationale=f"Software project roots should be checked for {label}; add a small repo-specific note if this category is relevant.",
                confidence="high" if label in {"setup commands", "test and verification commands", "security rules"} else "medium",
                severity="medium",
            )
        )
    return missing


def _file_kind(path: Path) -> str:
    name = path.name
    if name in ("AGENTS.md", "AGENTS.override.md"):
        return "agents"
    if name in CLAUDE_FILENAMES:
        return "claude"
    if path.suffix in INSTRUCTION_SUFFIXES:
        return "instruction"
    return "other"


def analyze(proposed: Path, target_dir: Path, anchor: Path | None) -> dict[str, object]:
    proposed = proposed.expanduser().resolve()
    target_dir = target_dir.expanduser().resolve()
    text = _read_text(proposed)
    lines = text.splitlines()
    upstream = _load_upstream_sources(proposed, target_dir, anchor)
    expected_layers, found_layers, missing_layers = _chain_layer_coverage(
        target_dir, anchor
    )
    kind = _file_kind(proposed)
    is_anchor_scope = anchor is not None and target_dir == anchor.expanduser().resolve()
    software_project = _software_project_context(target_dir)

    upstream_lines: dict[str, list[str]] = {}
    upstream_text_by_path: dict[str, str] = {}
    for record, source_text in upstream:
        upstream_text_by_path[record.path] = source_text
        for line_no, line in _line_items(source_text):
            norm = _normalize(line)
            if _is_comparable(norm):
                upstream_lines.setdefault(norm, []).append(f"{record.path}:{line_no}")

    duplicates: list[Finding] = []
    refinements: list[Finding] = []
    conflicts: list[Finding] = []
    misplaced: list[Finding] = []
    unsafe: list[Finding] = []
    excessive: list[Finding] = []
    missing: list[Finding] = []
    missing_software_project_coverage: list[Finding] = []

    byte_count = len(text.encode("utf-8"))
    if byte_count > EXCESSIVE_BYTES or len(lines) > EXCESSIVE_LINES:
        excessive.append(
            Finding(
                kind="candidate-excessive-instruction-weight",
                line=0,
                text=f"{byte_count} bytes, {len(lines)} lines",
                candidate_action="review whether local detail should be split into nested AGENTS.md files, references, runbooks, or skills",
            )
        )

    if kind == "agents":
        lowered_text = text.lower()
        if "file safety" not in lowered_text and "do not delete" not in lowered_text:
            missing.append(
                Finding(
                    kind="candidate-missing-local-rule",
                    line=0,
                    text="No obvious file-safety section or delete/move guard found.",
                    candidate_action="review whether a short file-safety rule is needed for this subtree",
                )
            )
        if software_project["detected"]:
            missing_software_project_coverage.extend(
                _missing_software_project_coverage(text, target_dir, software_project)
            )

    current_section = ""
    for line_no, line in _line_items(text):
        norm = _normalize(line)
        lower = line.lower()
        if line.startswith("#"):
            current_section = norm

        if norm in upstream_lines and _is_comparable(norm):
            duplicates.append(
                Finding(
                    kind="candidate-duplicated-upstream-behavior",
                    line=line_no,
                    text=line,
                    source=", ".join(upstream_lines[norm][:3]),
                    candidate_action="review whether this should be kept as local emphasis, narrowed, or deleted",
                )
            )

        if any(term in lower for term in LOCAL_REFINEMENT_TERMS):
            refinements.append(
                Finding(
                    kind="candidate-local-refinement",
                    line=line_no,
                    text=line,
                    candidate_action="review whether this accurately narrows broader guidance for this target",
                )
            )

        if any(term in lower for term in PRECEDENCE_RISK_TERMS):
            conflicts.append(
                Finding(
                    kind="candidate-conflict",
                    line=line_no,
                    text=line,
                    candidate_action="review whether this conflicts with broader guidance or just clarifies local precedence",
                )
            )

        boundary_context = _is_boundary_context(current_section, lower)
        misplaced_scope_terms = MISPLACED_SCOPE_TERMS
        if software_project["detected"] and is_anchor_scope:
            misplaced_scope_terms = tuple(
                term
                for term in MISPLACED_SCOPE_TERMS
                if term not in SOFTWARE_ROOT_ALLOWED_WORKFLOW_TERMS
            )
        scope_specific_in_root = is_anchor_scope and any(term in lower for term in misplaced_scope_terms)
        workflow_detail = any(term in lower for term in WORKFLOW_TERMS)
        tool_native_in_agents = kind == "agents" and any(term in lower for term in TOOL_NATIVE_TERMS)
        if (
            (scope_specific_in_root or workflow_detail or tool_native_in_agents)
            and not boundary_context
        ):
            misplaced.append(
                Finding(
                    kind="candidate-misplaced-content",
                    line=line_no,
                    text=line,
                    candidate_action="review whether this belongs in the closest project, matter, README, tracker, runbook, skill, subagent, or tool-native config",
                )
            )

        if _looks_unsafe_file_operation(lower):
            unsafe.append(
                Finding(
                    kind="candidate-unsafe-file-operation-guidance",
                    line=line_no,
                    text=line,
                    candidate_action="review whether verification, explicit user request, or approval language is needed",
                )
            )

    candidate_duplicates = [asdict(item) for item in duplicates]
    candidate_local_refinements = [asdict(item) for item in refinements[:20]]
    candidate_conflicts = [asdict(item) for item in conflicts]
    candidate_misplaced_content = [asdict(item) for item in misplaced]
    candidate_missing_local_rules = [asdict(item) for item in missing]
    candidate_missing_software_project_coverage = [
        asdict(item) for item in missing_software_project_coverage
    ]
    candidate_unsafe_file_operations = [asdict(item) for item in unsafe]
    candidate_excessive_instruction_weight = [asdict(item) for item in excessive]
    candidate_counts = {
        "candidate_duplicates": len(candidate_duplicates),
        "candidate_local_refinements": len(candidate_local_refinements),
        "candidate_conflicts": len(candidate_conflicts),
        "candidate_misplaced_content": len(candidate_misplaced_content),
        "candidate_missing_local_rules": len(candidate_missing_local_rules),
        "candidate_missing_software_project_coverage": len(candidate_missing_software_project_coverage),
        "candidate_unsafe_file_operations": len(candidate_unsafe_file_operations),
        "candidate_excessive_instruction_weight": len(candidate_excessive_instruction_weight),
    }
    has_revision_risk_candidates = any(
        candidate_counts[name]
        for name in CANDIDATE_ARRAYS
        if name != "candidate_local_refinements"
    )
    has_review_points = any(candidate_counts.values())
    instruction_chain = [
        {
            "scope": record.scope,
            "path": record.path,
            "bytes": record.bytes,
            "sha256": _sha256(source_text),
            "headings": _headings(source_text),
        }
        for record, source_text in upstream
    ]
    has_upstream_sources = bool(instruction_chain)
    chain_complete = (
        anchor is not None
        and bool(expected_layers)
        and len(found_layers) == len(expected_layers)
        and not missing_layers
    )
    source_groups = [
        ("candidate_duplicates", "duplicate_upstream_behavior", "medium", "review_for_narrowing_or_deletion", candidate_duplicates),
        ("candidate_local_refinements", "possible_local_refinement", "low", "review_for_valid_local_refinement", candidate_local_refinements),
        ("candidate_conflicts", "possible_conflict", "high", "review_for_conflict_or_precedence_risk", candidate_conflicts),
        ("candidate_misplaced_content", "misplaced_workflow_or_tool_native_content", "medium", "review_for_correct_surface", candidate_misplaced_content),
        ("candidate_missing_local_rules", "missing_file_safety_guard", "medium", "review_for_missing_local_rule", candidate_missing_local_rules),
        ("candidate_missing_software_project_coverage", "missing_software_project_coverage", "medium", "review_for_missing_software_project_coverage", candidate_missing_software_project_coverage),
        ("candidate_unsafe_file_operations", "unsafe_file_operation_guidance", "high", "review_for_safety_qualifier", candidate_unsafe_file_operations),
        ("candidate_excessive_instruction_weight", "excessive_instruction_weight", "low", "review_for_split_or_move", candidate_excessive_instruction_weight),
    ]
    candidate_findings = []
    counter = 1
    for _, candidate_type, severity, action, items in source_groups:
        for item in items:
            upstream_source_path, upstream_line = _parse_source_ref(item.get("source"))
            upstream_excerpt = ""
            if upstream_source_path and upstream_line:
                upstream_excerpt = _line_excerpt(upstream_text_by_path.get(upstream_source_path, ""), upstream_line)
            candidate_findings.append(
                {
                    "id": f"CAND-{counter:03d}",
                    "candidate_type": candidate_type,
                    "subtype": item.get("subtype") or "",
                    "severity": item.get("severity") or severity,
                    "confidence": item.get("confidence") or "medium",
                    "reviewed_file_path": str(proposed),
                    "reviewed_file_lines": _line_range(item["line"]),
                    "reviewed_file_excerpt": item["text"],
                    "reviewed_file_line": item["line"],
                    "upstream_source_path": upstream_source_path or "",
                    "upstream_source_lines": _line_range(upstream_line),
                    "upstream_excerpt": upstream_excerpt,
                    "candidate_action": item.get("candidate_action") or action,
                    "rationale": item.get("rationale") or item.get("candidate_action") or "",
                    "requires_semantic_review": True,
                    "notes": item.get("rationale") or item.get("candidate_action") or "",
                    "legacy_kind": item["kind"],
                    "legacy_source": item.get("source") or "",
                }
            )
            counter += 1
    candidate_summary = _candidate_summary(candidate_findings)

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "tool": TOOL,
        "tool_version": TOOL_VERSION,
        "producer": PRODUCER,
        "contract": {
            "role": "candidate_evidence",
            "final_judgment": False,
            "consumer": "instruction-chain-reviewer",
            "primary_findings_field": "candidate_findings",
            "source_of_truth": "candidate_findings",
            "coverage_fields": [
                "has_upstream_sources",
                "chain_complete",
                "expected_layers",
                "found_layers",
                "missing_layers",
            ],
            "finding_arrays": list(CANDIDATE_ARRAYS),
            "finding_object_fields": [
                "id",
                "candidate_type",
                "subtype",
                "severity",
                "confidence",
                "reviewed_file_path",
                "reviewed_file_lines",
                "reviewed_file_excerpt",
                "reviewed_file_line",
                "upstream_source_path",
                "upstream_source_lines",
                "upstream_excerpt",
                "candidate_action",
                "rationale",
                "requires_semantic_review",
                "notes",
            ],
            "adjudication_classes": list(CANDIDATE_CLASSES),
        },
        "target_path": str(target_dir.expanduser().resolve()),
        "reviewed_file": str(proposed),
        "has_upstream_sources": has_upstream_sources,
        "chain_complete": chain_complete,
        "expected_layers": expected_layers,
        "found_layers": found_layers,
        "missing_layers": missing_layers,
        "instruction_chain": instruction_chain,
        "candidate_findings": candidate_findings,
        "candidate_summary": candidate_summary,
        "software_project": software_project,
        "proposed": str(proposed),
        "file_kind": kind,
        "target_dir": str(target_dir.expanduser().resolve()),
        "anchor": str(anchor.expanduser().resolve()) if anchor else None,
        "upstream_sources": [asdict(record) for record, _ in upstream],
        "candidate_counts": candidate_counts,
        "has_review_points": has_review_points,
        "has_revision_risk_candidates": has_revision_risk_candidates,
        "candidate_duplicates": candidate_duplicates,
        "candidate_local_refinements": candidate_local_refinements,
        "candidate_conflicts": candidate_conflicts,
        "candidate_misplaced_content": candidate_misplaced_content,
        "candidate_missing_local_rules": candidate_missing_local_rules,
        "candidate_missing_software_project_coverage": candidate_missing_software_project_coverage,
        "candidate_unsafe_file_operations": candidate_unsafe_file_operations,
        "candidate_excessive_instruction_weight": candidate_excessive_instruction_weight,
    }


def _bullet_findings(items: list[dict[str, object]], empty: str) -> str:
    if not items:
        return f"- {empty}"
    rows = []
    for item in items:
        where = "File" if item["line"] == 0 else f"Line {item['line']}"
        subtype = f" [{item['subtype']}]" if item.get("subtype") else ""
        source = f" Source: {item['source']}." if item.get("source") else ""
        action = f" Candidate action: {item['candidate_action']}." if item.get("candidate_action") else ""
        rows.append(f"- {where}{subtype}: {item['text']}{source}{action}")
    return "\n".join(rows)


def emit_markdown(result: dict[str, object]) -> None:
    duplicates = result["candidate_duplicates"]
    refinements = result["candidate_local_refinements"]
    conflicts = result["candidate_conflicts"]
    misplaced = result["candidate_misplaced_content"]
    missing = result["candidate_missing_local_rules"]
    software_missing = result["candidate_missing_software_project_coverage"]
    unsafe = result["candidate_unsafe_file_operations"]
    excessive = result["candidate_excessive_instruction_weight"]
    upstream = result["upstream_sources"]

    issues = duplicates or conflicts or misplaced or missing or software_missing or unsafe or excessive
    review_points = refinements or issues
    if issues:
        status = "Candidate revision issues flagged for reviewer judgment."
    elif refinements:
        status = "Candidate local-refinement review points flagged; no revision-risk issues flagged by this read-only heuristic."
    else:
        status = "No candidate findings flagged by this read-only heuristic."

    print("# Instruction Chain Candidate Findings")
    print()
    print("## Heuristic Status")
    print()
    print(f"- Schema: `{result['schema']}`")
    print(f"- Contract role: `{result['contract']['role']}`; final judgment: `{str(result['contract']['final_judgment']).lower()}`")
    print(f"- {status}")
    print("- This script is not the final semantic reviewer. Send candidate findings and source files to `instruction-chain-reviewer` for judgment.")
    print(f"- Proposed file: {result['proposed']}")
    print(f"- File kind: {result['file_kind']}")
    print()
    print("## Chain Assessment")
    print()
    print(f"- Explicit anchor: {result['anchor'] or 'none'}")
    print(f"- Anchored traversal complete: `{str(result['chain_complete']).lower()}`")
    print(f"- Has upstream sources: `{str(result['has_upstream_sources']).lower()}`")
    print(f"- Directory layers expected: {len(result['expected_layers'])}")
    print(f"- Directory layers found: {len(result['found_layers'])}")
    print(f"- Directory layers missing: {len(result['missing_layers'])}")
    for layer in result["missing_layers"]:
        print(f"  - [{layer['scope']}] {layer['directory']} ({layer['reason']})")
    print(f"- Upstream sources checked: {len(upstream)}")
    if upstream:
        for source in upstream:
            print(f"  - [{source['scope']}] {source['path']} ({source['bytes']} bytes)")
    else:
        print("- No upstream sources were found. Source comparison is limited even when directory traversal completed.")
    print()
    print("## Candidate Findings")
    print()
    print("### Possible Local Refinements")
    print()
    print(_bullet_findings(refinements, "No explicit local-refinement lines detected."))
    print()
    print("### Possible Duplicated Upstream Behavior")
    print()
    print(_bullet_findings(duplicates, "No exact duplicate behavior lines found."))
    print()
    print("### Possible Conflicts")
    print()
    print(_bullet_findings(conflicts, "No obvious precedence-risk phrases found."))
    print()
    print("### Possible Misplaced Content")
    print()
    print(_bullet_findings(misplaced, "No obvious misplaced project, workflow, or tool-native content found."))
    print()
    print("### Possible Missing Local Rules")
    print()
    print(_bullet_findings(missing, "No obvious missing local-rule heuristic fired."))
    print()
    print("### Possible Missing Software Project Coverage")
    print()
    print(_bullet_findings(software_missing, "No missing software-project coverage heuristic fired."))
    print()
    print("### Possible Unsafe File-Operation Guidance")
    print()
    print(_bullet_findings(unsafe, "No unsafe file-operation guidance found."))
    print()
    print("### Possible Excessive Instruction Weight")
    print()
    print(_bullet_findings(excessive, "File size is within this script's heuristic threshold."))
    print()
    print("## Candidate Actions For Reviewer")
    print()
    if duplicates:
        print("- Decide whether exact duplicates are unnecessary repetition, valid local emphasis, or should be narrowed.")
    if conflicts:
        print("- Decide whether precedence-risk language is an actual conflict or acceptable local clarification.")
    if misplaced:
        print("- Decide whether project, legal, build, workflow, subagent, or tool-native detail belongs in another surface.")
    if missing:
        print("- Decide whether a missing local guard actually applies to this directory.")
    if software_missing:
        print("- Decide whether missing software-project coverage categories are clearly relevant to this repo.")
    if unsafe:
        print("- Decide whether file-operation wording needs explicit verification or user-approval language.")
    if excessive:
        print("- Decide whether long instruction content should be split into nested files, references, runbooks, or skills.")
    if refinements and not issues:
        print("- Review whether possible local refinements are accurate; no revision-risk action was flagged by this heuristic.")
    if not review_points:
        print("- No candidate action required by this heuristic. Still read the file manually before relying on it.")
    print()
    print("## Candidate Keep / Move / Delete Table")
    print()
    print("| Action | Lines | Reason |")
    print("| --- | --- | --- |")
    if refinements:
        lines = ", ".join(str(item["line"]) for item in refinements[:20])
        print(f"| Review keep | {lines} | Local-scope wording may be intentional. |")
    if duplicates:
        lines = ", ".join(str(item["line"]) for item in duplicates)
        print(f"| Review delete or narrow | {lines} | Exact overlap with broader instruction sources. |")
    if misplaced:
        lines = ", ".join(str(item["line"]) for item in misplaced)
        print(f"| Review move | {lines} | Content may belong in a nested file, README, runbook, skill, subagent, or tool-native config. |")
    if conflicts:
        lines = ", ".join(str(item["line"]) for item in conflicts)
        print(f"| Review revise | {lines} | Phrasing may conflict with broader/closer instruction precedence. |")
    if missing:
        print("| Review add if applicable | n/a | A local guard may be missing. |")
    if software_missing:
        subtypes = ", ".join(str(item["subtype"]) for item in software_missing if item.get("subtype"))
        print(f"| Review add if applicable | n/a | Missing software-project coverage: {subtypes}. |")
    if unsafe:
        lines = ", ".join(str(item["line"]) for item in unsafe)
        print(f"| Review revise | {lines} | File-operation guidance lacks a safety qualifier. |")
    if excessive:
        print("| Review split | n/a | Instruction file is heavy enough to consider moving detail elsewhere. |")
    if not review_points:
        print("| No candidate action | all | No heuristic issues found. |")
    print()
    print("## Second-Pass Recommendation")
    print()
    print("- Send these candidate findings to `instruction-chain-reviewer` for semantic judgment before treating them as final." if review_points else "- No second pass required unless the file changes.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Flag candidate issues in a local instruction file against upstream instruction layers."
    )
    parser.add_argument("proposed_file", help="Proposed or local instruction file.")
    parser.add_argument("--target-dir", help="Directory where this file applies.")
    parser.add_argument("--anchor", help="Workspace anchor for chain scanning.")
    parser.add_argument("--json", action="store_true", help="Emit JSON.")
    args = parser.parse_args()

    proposed = Path(args.proposed_file)
    target_dir = Path(args.target_dir) if args.target_dir else proposed.parent
    anchor = Path(args.anchor) if args.anchor else None
    result = analyze(proposed, target_dir, anchor)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=True))
    else:
        emit_markdown(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
