#!/usr/bin/env python3
"""Deterministic safety checks shared by destructive cleanup entry points.

This module is intentionally mutation-free.  The command-line verifier owns the
actual unlink step, while preflight and lifecycle completion reuse the same
checks so that the three gates cannot drift apart.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


ALLOWED_OVERLAP_CLASSES = {"bloating", "conflicting"}
ALLOWED_DELETION_RATIONALES = {
    "duplicate",
    "superseded",
    "generated_export",
    "cache",
    "empty_or_placeholder",
    "obsolete_draft",
}
ALLOWED_RECOVERY_MECHANISMS = {"archive", "version_history", "backup", "regeneration"}
ALLOWED_SOURCE_ACTIONS = {"preserve", "mark_stale", "cross_link", "delete"}
DELETION_FIELDS = {
    "superseded_by",
    "safe_recovery_path",
    "recovery_verification",
    "deletion_rationale",
    "target_identities",
}
CONSOLIDATION_SAFETY_FIELDS = {
    "source_handling",
    "source_identities",
    "preservation_checks",
}
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
FULL_GIT_OBJECT_PATTERN = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
SHELL_CONTROL_TOKENS = {";", "&&", "||", "|", ">", ">>", "<", "<<"}
SHELL_EXECUTABLES = {"bash", "csh", "dash", "fish", "ksh", "sh", "tcsh", "zsh"}

PHASE_PREFLIGHT = "preflight"
PHASE_BEFORE_SOURCE_HANDLING = "before_source_handling"
PHASE_BEFORE_DELETE = "before_delete"
PHASE_POST_EXECUTION = "post_execution"
ALLOWED_PHASES = {
    PHASE_PREFLIGHT,
    PHASE_BEFORE_SOURCE_HANDLING,
    PHASE_BEFORE_DELETE,
    PHASE_POST_EXECUTION,
}


@dataclass(frozen=True)
class SafetyIssue:
    code: str
    message: str


@dataclass(frozen=True)
class TargetIdentity:
    path: str
    kind: str
    sha256: str


@dataclass
class SafetyValidation:
    phase: str
    cleanup_type: str | None
    checks: list[str] = field(default_factory=list)
    issues: list[SafetyIssue] = field(default_factory=list)
    deletion_targets: list[str] = field(default_factory=list)
    source_actions: dict[str, str] = field(default_factory=dict)
    target_identities: dict[str, TargetIdentity] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return not self.issues

    @property
    def issue_codes(self) -> list[str]:
        return [item.code for item in self.issues]

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "cleanup_type": self.cleanup_type,
            "passed": self.passed,
            "checks": self.checks,
            "issues": [asdict(item) for item in self.issues],
            "deletion_targets": self.deletion_targets,
            "source_actions": self.source_actions,
            "target_identities": {
                path: asdict(identity) for path, identity in self.target_identities.items()
            },
        }


def add_issue(validation: SafetyValidation, code: str, message: str) -> None:
    if code not in validation.issue_codes:
        validation.issues.append(SafetyIssue(code=code, message=message))


def add_check(validation: SafetyValidation, check: str) -> None:
    if check not in validation.checks:
        validation.checks.append(check)


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_text_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(nonempty_text(item) for item in value)


def _lexical_absolute(root: Path, raw_path: str) -> Path:
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return Path(os.path.abspath(candidate))


def canonical_path(
    root: Path,
    raw_path: Any,
    *,
    require_exists: bool,
    field_name: str,
    reject_symlinks: bool = True,
) -> tuple[str | None, SafetyIssue | None]:
    if not nonempty_text(raw_path):
        return None, SafetyIssue(
            f"{field_name}_invalid",
            f"{field_name} must be a non-empty path string.",
        )
    lexical = _lexical_absolute(root, raw_path)
    resolved = lexical.resolve(strict=False)
    try:
        relative = resolved.relative_to(root)
    except ValueError:
        return None, SafetyIssue(
            f"{field_name}_workspace_escape",
            f"{field_name} {raw_path!r} resolves outside the active workspace root.",
        )
    if reject_symlinks and lexical != resolved:
        return None, SafetyIssue(
            f"{field_name}_symlink",
            f"{field_name} {raw_path!r} uses a symlinked path; destructive safety requires a direct path.",
        )
    if require_exists and not resolved.exists():
        return None, SafetyIssue(
            f"{field_name}_missing",
            f"{field_name} {raw_path!r} does not exist.",
        )
    return relative.as_posix() or ".", None


def canonical_path_list(
    root: Path,
    value: Any,
    *,
    require_exists: bool,
    field_name: str,
    validation: SafetyValidation,
) -> list[str]:
    if not isinstance(value, list) or not value:
        add_issue(validation, f"{field_name}_invalid", f"{field_name} must be a non-empty list of paths.")
        return []
    canonical: list[str] = []
    for raw_path in value:
        normalized, issue = canonical_path(
            root,
            raw_path,
            require_exists=require_exists,
            field_name=field_name,
        )
        if issue:
            add_issue(validation, issue.code, issue.message)
        elif normalized is not None:
            canonical.append(normalized)
    if len(canonical) != len(set(canonical)):
        add_issue(validation, f"{field_name}_duplicate", f"{field_name} contains duplicate canonical paths.")
    return canonical


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_regular_readable_file(
    root: Path,
    relative_path: str,
    *,
    field_name: str,
    validation: SafetyValidation,
) -> Path | None:
    path = root / relative_path
    try:
        mode = path.lstat().st_mode
    except OSError as exc:
        add_issue(validation, f"{field_name}_unreadable", f"Cannot inspect {relative_path}: {exc}")
        return None
    if not stat.S_ISREG(mode):
        add_issue(
            validation,
            f"{field_name}_not_regular_file",
            f"{relative_path} is not a regular file; destructive v1 refuses this target class.",
        )
        return None
    try:
        with path.open("rb") as handle:
            handle.read(1)
    except OSError as exc:
        add_issue(validation, f"{field_name}_unreadable", f"Cannot read {relative_path}: {exc}")
        return None
    return path


def parse_target_identities(
    root: Path,
    value: Any,
    *,
    expected_paths: set[str],
    verify_current: bool,
    field_name: str,
    validation: SafetyValidation,
) -> dict[str, TargetIdentity]:
    if not isinstance(value, list) or not value:
        add_issue(
            validation,
            f"{field_name}_invalid",
            f"{field_name} must be a non-empty list of path/kind/sha256 mappings.",
        )
        return {}
    identities: dict[str, TargetIdentity] = {}
    for item in value:
        if not isinstance(item, dict):
            add_issue(validation, f"{field_name}_invalid", f"Every {field_name} entry must be a mapping.")
            continue
        if set(item) != {"path", "kind", "sha256"}:
            add_issue(
                validation,
                f"{field_name}_invalid",
                f"Every {field_name} entry must contain exactly path, kind, and sha256.",
            )
            continue
        normalized, issue = canonical_path(
            root,
            item.get("path"),
            require_exists=verify_current,
            field_name=field_name,
        )
        if issue:
            add_issue(validation, issue.code, issue.message)
            continue
        kind = item.get("kind")
        digest = item.get("sha256")
        if kind != "file":
            add_issue(
                validation,
                "target_kind_unsupported",
                "Destructive v1 supports only target identity kind: file.",
            )
            continue
        if not isinstance(digest, str) or SHA256_PATTERN.fullmatch(digest) is None:
            add_issue(validation, f"{field_name}_sha256_invalid", f"{field_name} sha256 must be 64 lowercase hex characters.")
            continue
        assert normalized is not None
        if normalized in identities:
            add_issue(validation, f"{field_name}_duplicate", f"{field_name} repeats {normalized}.")
            continue
        identities[normalized] = TargetIdentity(path=normalized, kind=kind, sha256=digest)

    if set(identities) != expected_paths:
        add_issue(
            validation,
            f"{field_name}_scope_mismatch",
            f"{field_name} must identify exactly the approved target paths.",
        )
    if verify_current:
        for relative_path, identity in identities.items():
            path = _verify_regular_readable_file(
                root,
                relative_path,
                field_name="target_identity",
                validation=validation,
            )
            if path is None:
                continue
            try:
                current_digest = sha256_file(path)
            except OSError as exc:
                add_issue(validation, "target_identity_unreadable", f"Cannot hash {relative_path}: {exc}")
                continue
            if current_digest != identity.sha256:
                add_issue(
                    validation,
                    "target_identity_changed",
                    f"{relative_path} no longer matches its approved sha256 identity.",
                )
    if identities:
        add_check(validation, f"Verified {field_name} for {len(identities)} path(s).")
    return identities


def parse_source_actions(
    root: Path,
    value: Any,
    *,
    source_paths: set[str],
    validation: SafetyValidation,
) -> dict[str, str]:
    if not isinstance(value, list) or not value:
        add_issue(
            validation,
            "source_handling_invalid",
            "source_handling must explicitly assign one action to every consolidation source path.",
        )
        return {}
    actions: dict[str, str] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {"path", "action"}:
            add_issue(
                validation,
                "source_handling_invalid",
                "Every source_handling entry must contain exactly path and action.",
            )
            continue
        normalized, issue = canonical_path(
            root,
            item.get("path"),
            require_exists=False,
            field_name="source_handling",
        )
        if issue:
            add_issue(validation, issue.code, issue.message)
            continue
        action = item.get("action")
        if action not in ALLOWED_SOURCE_ACTIONS:
            add_issue(
                validation,
                "source_handling_action_unsupported",
                f"source_handling action must be one of {', '.join(sorted(ALLOWED_SOURCE_ACTIONS))}.",
            )
            continue
        assert normalized is not None
        if normalized in actions:
            add_issue(validation, "source_handling_duplicate", f"source_handling repeats {normalized}.")
            continue
        actions[normalized] = action
    if set(actions) != source_paths:
        add_issue(
            validation,
            "source_handling_scope_mismatch",
            "source_handling must cover every source_path exactly once and no other path.",
        )
    if actions:
        add_check(validation, "Verified explicit consolidation source handling.")
    return actions


def _parse_preservation_checks(
    root: Path,
    value: Any,
    *,
    requirements: list[str],
    source_paths: set[str],
    validation: SafetyValidation,
) -> list[tuple[str, str, str]]:
    if not isinstance(value, list) or not value:
        add_issue(
            validation,
            "preservation_checks_invalid",
            "preservation_checks must provide deterministic evidence for every preserve requirement.",
        )
        return []
    checks: list[tuple[str, str, str]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"requirement", "source_path", "literal"}:
            add_issue(
                validation,
                "preservation_checks_invalid",
                "Every preservation check must contain exactly requirement, source_path, and literal.",
            )
            continue
        requirement = item.get("requirement")
        literal = item.get("literal")
        source_path, issue = canonical_path(
            root,
            item.get("source_path"),
            require_exists=False,
            field_name="preservation_source_path",
        )
        if issue:
            add_issue(validation, issue.code, issue.message)
            continue
        if not nonempty_text(requirement) or not nonempty_text(literal):
            add_issue(
                validation,
                "preservation_checks_invalid",
                "Preservation requirement and literal must be non-empty strings.",
            )
            continue
        assert source_path is not None
        if source_path not in source_paths:
            add_issue(
                validation,
                "preservation_source_outside_scope",
                f"Preservation source {source_path} is not an approved source_path.",
            )
            continue
        checks.append((requirement, source_path, literal))
    checked_requirements = [item[0] for item in checks]
    if len(requirements) != len(set(requirements)):
        add_issue(validation, "preserve_requirements_duplicate", "preserve_requirements must not contain duplicates.")
    if checked_requirements != requirements:
        add_issue(
            validation,
            "preservation_checks_incomplete",
            "preservation_checks must cover every preserve_requirement exactly once and in approved order.",
        )
    return checks


def _read_text_for_literal(path: Path, *, code: str, validation: SafetyValidation) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        add_issue(validation, code, f"Cannot read {path}: {exc}")
        return None


def _verify_recovery_copy(
    root: Path,
    recovery: dict[str, Any],
    identities: dict[str, TargetIdentity],
    *,
    mechanism: str,
    validation: SafetyValidation,
) -> None:
    if set(recovery) != {"mechanism", "copies"} or not isinstance(recovery.get("copies"), list):
        add_issue(
            validation,
            "recovery_verification_invalid",
            f"{mechanism} recovery requires exactly mechanism and a copies list.",
        )
        return
    copies: dict[str, str] = {}
    for item in recovery["copies"]:
        if not isinstance(item, dict) or set(item) != {"target", "recovery_path"}:
            add_issue(
                validation,
                "recovery_verification_invalid",
                f"Every {mechanism} copy must contain exactly target and recovery_path.",
            )
            continue
        target, target_issue = canonical_path(
            root,
            item.get("target"),
            require_exists=False,
            field_name="recovery_target",
        )
        recovery_path, path_issue = canonical_path(
            root,
            item.get("recovery_path"),
            require_exists=True,
            field_name="recovery_path",
        )
        for issue in (target_issue, path_issue):
            if issue:
                add_issue(validation, issue.code, issue.message)
        if target is None or recovery_path is None:
            continue
        if target in copies:
            add_issue(validation, "recovery_copy_duplicate", f"Recovery copies repeat target {target}.")
            continue
        if recovery_path in identities:
            add_issue(validation, "recovery_copy_in_deletion_scope", "A recovery copy may not be a deletion target.")
            continue
        copies[target] = recovery_path
    if set(copies) != set(identities):
        add_issue(
            validation,
            "recovery_scope_mismatch",
            f"{mechanism} recovery must provide one readable copy for every deletion target.",
        )
    for target, recovery_path in copies.items():
        identity = identities.get(target)
        if identity is None:
            continue
        path = _verify_regular_readable_file(
            root,
            recovery_path,
            field_name="recovery_copy",
            validation=validation,
        )
        if path is None:
            continue
        try:
            digest = sha256_file(path)
        except OSError as exc:
            add_issue(validation, "recovery_copy_unreadable", f"Cannot hash {recovery_path}: {exc}")
            continue
        if digest != identity.sha256:
            add_issue(
                validation,
                "recovery_content_mismatch",
                f"{mechanism} copy {recovery_path} does not recover the approved content of {target}.",
            )
    if copies and not validation.issues:
        add_check(validation, f"Verified readable {mechanism} recovery content for every deletion target.")


def _git(
    repository: Path,
    *args: str,
) -> subprocess.CompletedProcess[bytes]:
    environment = os.environ.copy()
    environment.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
    return subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True,
        check=False,
        timeout=10,
        env=environment,
    )


def _verify_version_history(
    root: Path,
    recovery: dict[str, Any],
    identities: dict[str, TargetIdentity],
    *,
    validation: SafetyValidation,
) -> None:
    if set(recovery) != {"mechanism", "repository", "revision"}:
        add_issue(
            validation,
            "recovery_verification_invalid",
            "version_history recovery requires exactly mechanism, repository, and revision.",
        )
        return
    repository_relative, issue = canonical_path(
        root,
        recovery.get("repository"),
        require_exists=True,
        field_name="recovery_repository",
    )
    if issue:
        add_issue(validation, issue.code, issue.message)
        return
    revision = recovery.get("revision")
    if not isinstance(revision, str) or FULL_GIT_OBJECT_PATTERN.fullmatch(revision) is None:
        add_issue(
            validation,
            "recovery_revision_ambiguous",
            "version_history revision must be a full 40- or 64-character lowercase object ID.",
        )
        return
    assert repository_relative is not None
    repository = root / repository_relative
    if not repository.is_dir():
        add_issue(validation, "recovery_repository_invalid", "version_history repository must be a directory.")
        return
    if shutil.which("git") is None:
        add_issue(validation, "recovery_git_unavailable", "git is unavailable, so version-history recovery cannot be proved.")
        return
    try:
        top_level_result = _git(repository, "rev-parse", "--show-toplevel")
        commit_result = _git(repository, "rev-parse", "--verify", f"{revision}^{{commit}}")
    except (OSError, subprocess.TimeoutExpired) as exc:
        add_issue(validation, "recovery_version_history_unavailable", f"Cannot inspect version history: {exc}")
        return
    if top_level_result.returncode != 0:
        add_issue(validation, "recovery_repository_invalid", "Declared version-history repository is not a readable Git repository.")
        return
    try:
        top_level = Path(top_level_result.stdout.decode("utf-8").strip()).resolve(strict=True)
    except (OSError, UnicodeError):
        add_issue(validation, "recovery_repository_invalid", "Git returned an invalid repository root.")
        return
    if top_level != repository.resolve(strict=True):
        add_issue(
            validation,
            "recovery_repository_mismatch",
            "Declared repository must be the Git top level, not an implicit parent or nested path.",
        )
        return
    if commit_result.returncode != 0 or commit_result.stdout.decode("ascii", errors="ignore").strip() != revision:
        add_issue(validation, "recovery_revision_unavailable", "Declared version-history commit is not available exactly as approved.")
        return

    for target, identity in identities.items():
        target_path = root / target
        try:
            repository_path = target_path.relative_to(repository).as_posix()
        except ValueError:
            add_issue(validation, "recovery_target_outside_repository", f"{target} is outside the declared repository.")
            continue
        if ":" in repository_path or "\n" in repository_path:
            add_issue(validation, "recovery_target_path_unsupported", f"Git recovery refuses ambiguous target path {target!r}.")
            continue
        try:
            blob = _git(repository, "cat-file", "blob", f"{revision}:{repository_path}")
        except (OSError, subprocess.TimeoutExpired) as exc:
            add_issue(validation, "recovery_version_history_unavailable", f"Cannot read {target} from version history: {exc}")
            continue
        if blob.returncode != 0:
            add_issue(
                validation,
                "recovery_target_not_in_history",
                f"Approved target {target} is not recoverable from commit {revision}.",
            )
            continue
        if hashlib.sha256(blob.stdout).hexdigest() != identity.sha256:
            add_issue(
                validation,
                "recovery_content_mismatch",
                f"Version history does not contain the approved content identity for {target}.",
            )
    if identities and not validation.issues:
        add_check(validation, "Verified every deletion target at the approved immutable Git commit.")


def _verify_regeneration(
    root: Path,
    recovery: dict[str, Any],
    identities: dict[str, TargetIdentity],
    *,
    validation: SafetyValidation,
) -> None:
    required = {"mechanism", "working_directory", "expected_outputs"}
    allowed = required | {"command", "procedure_path", "procedure_locator"}
    if not required.issubset(recovery) or not set(recovery).issubset(allowed):
        add_issue(
            validation,
            "recovery_verification_invalid",
            "regeneration recovery requires working_directory, expected_outputs, and one concrete command or procedure.",
        )
        return
    has_command = "command" in recovery
    has_procedure = "procedure_path" in recovery or "procedure_locator" in recovery
    if has_command == has_procedure:
        add_issue(
            validation,
            "regeneration_procedure_ambiguous",
            "Declare exactly one regeneration command or documented procedure.",
        )
        return
    working_directory_relative, issue = canonical_path(
        root,
        recovery.get("working_directory"),
        require_exists=True,
        field_name="regeneration_working_directory",
    )
    if issue:
        add_issue(validation, issue.code, issue.message)
        return
    assert working_directory_relative is not None
    working_directory = root / working_directory_relative
    if not working_directory.is_dir():
        add_issue(validation, "regeneration_working_directory_invalid", "Regeneration working_directory must be a directory.")
        return
    outputs = canonical_path_list(
        root,
        recovery.get("expected_outputs"),
        require_exists=False,
        field_name="regeneration_expected_outputs",
        validation=validation,
    )
    if set(outputs) != set(identities):
        add_issue(
            validation,
            "regeneration_output_scope_mismatch",
            "Regeneration expected_outputs must identify every deletion target exactly.",
        )

    if has_command:
        command = recovery.get("command")
        if (
            not isinstance(command, list)
            or len(command) < 2
            or not all(nonempty_text(item) and "\x00" not in item and "\n" not in item for item in command)
            or any(item in SHELL_CONTROL_TOKENS for item in command)
            or any("<" in item or ">" in item or "{" in item or "}" in item for item in command)
        ):
            add_issue(
                validation,
                "regeneration_command_ambiguous",
                "Regeneration command must be a concrete direct argv list with an executable and explicit arguments.",
            )
            return
        executable = command[0]
        if Path(executable).name in SHELL_EXECUTABLES and "-c" in command[1:]:
            add_issue(
                validation,
                "regeneration_command_ambiguous",
                "Shell command strings are not concrete direct regeneration argv.",
            )
            return
        if any(
            not any(target == argument or argument.endswith(f"={target}") for argument in command[1:])
            for target in identities
        ):
            add_issue(
                validation,
                "regeneration_command_not_specific",
                "Regeneration command arguments must explicitly identify every expected output path.",
            )
            return
        if "/" in executable:
            executable_path = Path(executable)
            if not executable_path.is_absolute():
                executable_path = working_directory / executable_path
                executable_path = executable_path.resolve(strict=False)
                try:
                    executable_path.relative_to(root)
                except ValueError:
                    add_issue(validation, "regeneration_executable_workspace_escape", "Relative regeneration executable resolves outside the workspace.")
                    return
            if not executable_path.is_file() or not os.access(executable_path, os.X_OK):
                add_issue(validation, "regeneration_executable_unavailable", "Regeneration executable is not an available executable file.")
                return
        elif shutil.which(executable) is None:
            add_issue(validation, "regeneration_executable_unavailable", f"Regeneration executable {executable!r} is unavailable.")
            return
        add_check(validation, "Verified a concrete regeneration argv and available executable.")
    else:
        if set(recovery) != required | {"procedure_path", "procedure_locator"}:
            add_issue(
                validation,
                "recovery_verification_invalid",
                "Documented regeneration requires exactly procedure_path and procedure_locator in addition to common fields.",
            )
            return
        procedure_relative, procedure_issue = canonical_path(
            root,
            recovery.get("procedure_path"),
            require_exists=True,
            field_name="regeneration_procedure_path",
        )
        if procedure_issue:
            add_issue(validation, procedure_issue.code, procedure_issue.message)
            return
        locator = recovery.get("procedure_locator")
        if not nonempty_text(locator):
            add_issue(validation, "regeneration_procedure_ambiguous", "Regeneration procedure_locator must be specific text.")
            return
        assert procedure_relative is not None
        procedure_text = _read_text_for_literal(
            root / procedure_relative,
            code="regeneration_procedure_unreadable",
            validation=validation,
        )
        if procedure_text is None:
            return
        if locator not in procedure_text or any(target not in procedure_text for target in identities):
            add_issue(
                validation,
                "regeneration_procedure_not_specific",
                "Documented regeneration must contain the approved locator and every target path.",
            )
            return
        add_check(validation, "Verified a readable, target-specific regeneration procedure.")


def verify_recovery(
    root: Path,
    recovery: Any,
    identities: dict[str, TargetIdentity],
    *,
    validation: SafetyValidation,
) -> None:
    if not isinstance(recovery, dict):
        add_issue(
            validation,
            "recovery_verification_invalid",
            "recovery_verification must be a structured mapping; an unverified textual claim is insufficient.",
        )
        return
    mechanism = recovery.get("mechanism")
    if mechanism not in ALLOWED_RECOVERY_MECHANISMS:
        add_issue(
            validation,
            "recovery_mechanism_unsupported",
            f"Recovery mechanism must be one of {', '.join(sorted(ALLOWED_RECOVERY_MECHANISMS))}.",
        )
        return
    if mechanism in {"archive", "backup"}:
        _verify_recovery_copy(root, recovery, identities, mechanism=mechanism, validation=validation)
    elif mechanism == "version_history":
        _verify_version_history(root, recovery, identities, validation=validation)
    else:
        _verify_regeneration(root, recovery, identities, validation=validation)


def _require_exact_parity(
    ticket_index: dict[str, Any],
    payload: dict[str, Any],
    fields: set[str],
    *,
    code: str,
    label: str,
    validation: SafetyValidation,
) -> bool:
    missing = sorted(field_name for field_name in fields if field_name not in ticket_index or field_name not in payload)
    if missing:
        add_issue(validation, code, f"{label} is missing required fields in the plan or ticket: {', '.join(missing)}.")
        return False
    mismatched = sorted(field_name for field_name in fields if ticket_index.get(field_name) != payload.get(field_name))
    if mismatched:
        add_issue(
            validation,
            f"{code}_mismatch",
            f"{label} differs between the plan and ticket for: {', '.join(mismatched)}.",
        )
        return False
    return True


def _validate_consolidation(
    root: Path,
    ticket_index: dict[str, Any],
    payload: dict[str, Any],
    affected_paths: set[str],
    *,
    phase: str,
    validation: SafetyValidation,
) -> None:
    fields = {
        "overlap_class",
        "survivor_target",
        "source_paths",
        "preserve_requirements",
    } | CONSOLIDATION_SAFETY_FIELDS
    if not _require_exact_parity(
        ticket_index,
        payload,
        fields,
        code="consolidation_safety_incomplete",
        label="Consolidation safety scope",
        validation=validation,
    ):
        return
    if payload.get("overlap_class") not in ALLOWED_OVERLAP_CLASSES:
        add_issue(validation, "overlap_class_unsupported", "Consolidation overlap_class must be bloating or conflicting.")
    else:
        add_check(validation, f"Verified overlap class {payload['overlap_class']}.")

    survivor, survivor_issue = canonical_path(
        root,
        payload.get("survivor_target"),
        require_exists=True,
        field_name="survivor_target",
    )
    if survivor_issue:
        add_issue(validation, survivor_issue.code, survivor_issue.message)
    elif survivor is not None:
        _verify_regular_readable_file(root, survivor, field_name="survivor_target", validation=validation)
        if survivor not in affected_paths:
            add_issue(validation, "consolidation_scope_outside_affected_paths", "survivor_target is not in affected_paths.")
        else:
            add_check(validation, "Verified the canonical survivor target and approved scope.")

    require_sources = phase != PHASE_POST_EXECUTION
    source_paths_list = canonical_path_list(
        root,
        payload.get("source_paths"),
        require_exists=require_sources,
        field_name="source_paths",
        validation=validation,
    )
    source_paths = set(source_paths_list)
    if survivor is not None and survivor in source_paths:
        add_issue(validation, "consolidation_survivor_is_source", "survivor_target may not also be a source_path.")
    if not source_paths.issubset(affected_paths):
        add_issue(validation, "consolidation_scope_outside_affected_paths", "source_paths are not all in affected_paths.")

    requirements = payload.get("preserve_requirements")
    if not nonempty_text_list(requirements):
        add_issue(validation, "preserve_requirements_invalid", "Consolidation requires non-empty preserve_requirements.")
        requirements = []
    actions = parse_source_actions(
        root,
        payload.get("source_handling"),
        source_paths=source_paths,
        validation=validation,
    )
    validation.source_actions = actions
    checks = _parse_preservation_checks(
        root,
        payload.get("preservation_checks"),
        requirements=list(requirements),
        source_paths=source_paths,
        validation=validation,
    )

    verify_source_identity = phase in {
        PHASE_PREFLIGHT,
        PHASE_BEFORE_SOURCE_HANDLING,
        PHASE_BEFORE_DELETE,
    }
    source_identities = parse_target_identities(
        root,
        payload.get("source_identities"),
        expected_paths=source_paths,
        verify_current=verify_source_identity,
        field_name="source_identities",
        validation=validation,
    )

    if phase in {PHASE_PREFLIGHT, PHASE_BEFORE_SOURCE_HANDLING, PHASE_BEFORE_DELETE}:
        for _requirement, source_path, literal in checks:
            source_text = _read_text_for_literal(
                root / source_path,
                code="preservation_source_unreadable",
                validation=validation,
            )
            if source_text is not None and literal not in source_text:
                add_issue(
                    validation,
                    "preservation_source_missing",
                    f"Approved preservation literal is absent from source {source_path}.",
                )
        if checks:
            add_check(validation, "Verified every preserve requirement against its approved source literal.")

    if phase in {PHASE_BEFORE_SOURCE_HANDLING, PHASE_BEFORE_DELETE, PHASE_POST_EXECUTION} and survivor is not None:
        survivor_text = _read_text_for_literal(
            root / survivor,
            code="survivor_unreadable",
            validation=validation,
        )
        if survivor_text is not None:
            missing_literals = [literal for _requirement, _source_path, literal in checks if literal not in survivor_text]
            if missing_literals:
                add_issue(
                    validation,
                    "preservation_not_in_survivor",
                    "The survivor does not contain every approved preservation literal.",
                )
            elif checks:
                add_check(validation, "Verified every preserved literal in the survivor.")

    deletion_targets = sorted(path for path, action in actions.items() if action == "delete")
    validation.deletion_targets = deletion_targets
    if phase == PHASE_POST_EXECUTION:
        for source_path, action in actions.items():
            exists = (root / source_path).exists()
            if action == "delete" and exists:
                add_issue(validation, "approved_deletion_target_present", f"Approved deletion target {source_path} still exists.")
            elif action != "delete" and not exists:
                add_issue(
                    validation,
                    "implicit_source_deletion",
                    f"Consolidation source {source_path} disappeared without explicit delete authority.",
                )
            elif action != "delete":
                _verify_regular_readable_file(
                    root,
                    source_path,
                    field_name="preserved_source",
                    validation=validation,
                )
        if actions:
            add_check(validation, "Verified explicit source handling did not cause implicit deletion.")

    if deletion_targets:
        deletion_identity_specs = payload.get("target_identities")
        _validate_deletion(
            root,
            ticket_index,
            payload,
            affected_paths,
            deletion_targets=deletion_targets,
            phase=phase,
            validation=validation,
        )
        if isinstance(deletion_identity_specs, list) and source_identities:
            for target in deletion_targets:
                source_identity = source_identities.get(target)
                target_identity = validation.target_identities.get(target)
                if source_identity and target_identity and source_identity != target_identity:
                    add_issue(
                        validation,
                        "consolidation_deletion_identity_mismatch",
                        f"Deletion identity for {target} differs from its approved source identity.",
                    )
    elif any(field_name in payload or field_name in ticket_index for field_name in DELETION_FIELDS):
        add_issue(
            validation,
            "unscoped_deletion_authority",
            "Deletion safety fields are present but no consolidation source is explicitly approved for deletion.",
        )


def _validate_deletion(
    root: Path,
    ticket_index: dict[str, Any],
    payload: dict[str, Any],
    affected_paths: set[str],
    *,
    deletion_targets: list[str],
    phase: str,
    validation: SafetyValidation,
) -> None:
    if not _require_exact_parity(
        ticket_index,
        payload,
        DELETION_FIELDS,
        code="deletion_safety_incomplete",
        label="Deletion safety scope",
        validation=validation,
    ):
        if validation.cleanup_type == "consolidate":
            add_issue(
                validation,
                "consolidation_deletion_not_authorized",
                "Consolidation deletion is refused until every delete-candidate safety field passes.",
            )
        return
    target_set = set(deletion_targets)
    if not target_set or not target_set.issubset(affected_paths):
        add_issue(validation, "deletion_scope_outside_affected_paths", "Deletion targets must be approved affected_paths.")
    verify_current = phase != PHASE_POST_EXECUTION
    identities = parse_target_identities(
        root,
        payload.get("target_identities"),
        expected_paths=target_set,
        verify_current=verify_current,
        field_name="target_identities",
        validation=validation,
    )
    validation.target_identities = identities

    replacements = canonical_path_list(
        root,
        payload.get("superseded_by"),
        require_exists=True,
        field_name="superseded_by",
        validation=validation,
    )
    for replacement in replacements:
        if replacement in target_set:
            add_issue(validation, "replacement_in_deletion_scope", "superseded_by may not also be a deletion target.")
        else:
            _verify_regular_readable_file(root, replacement, field_name="superseded_by", validation=validation)
    if replacements:
        add_check(validation, "Verified readable replacement paths outside deletion scope.")

    if not nonempty_text(payload.get("safe_recovery_path")):
        add_issue(validation, "safe_recovery_path_invalid", "Deletion requires recorded recovery guidance.")
    if payload.get("deletion_rationale") not in ALLOWED_DELETION_RATIONALES:
        add_issue(validation, "deletion_rationale_unsupported", "Deletion rationale is not in the v1 vocabulary.")
    else:
        add_check(validation, f"Verified deletion rationale {payload['deletion_rationale']}.")
    verify_recovery(root, payload.get("recovery_verification"), identities, validation=validation)

    for target in deletion_targets:
        exists = (root / target).exists()
        if phase == PHASE_POST_EXECUTION and exists:
            add_issue(validation, "approved_deletion_target_present", f"Approved deletion target {target} still exists.")
        elif phase != PHASE_POST_EXECUTION and not exists:
            add_issue(validation, "deletion_target_missing", f"Approved deletion target {target} no longer exists.")
    if phase == PHASE_POST_EXECUTION and deletion_targets:
        add_check(validation, "Verified every approved deletion target is absent.")


def validate_destructive_scope(
    root: Path,
    ticket_index: dict[str, Any],
    payload: dict[str, Any],
    *,
    phase: str,
) -> SafetyValidation:
    root = root.expanduser().resolve(strict=False)
    cleanup_type = payload.get("cleanup_type") if isinstance(payload.get("cleanup_type"), str) else None
    validation = SafetyValidation(phase=phase, cleanup_type=cleanup_type)
    if phase not in ALLOWED_PHASES:
        add_issue(validation, "destructive_phase_unsupported", f"Unsupported destructive verification phase {phase!r}.")
        return validation
    if cleanup_type not in {"consolidate", "delete_candidate"}:
        add_issue(
            validation,
            "cleanup_type_not_destructive",
            "Destructive safety verification applies only to consolidate and delete_candidate tickets.",
        )
        return validation
    if ticket_index.get("cleanup_type") != cleanup_type:
        add_issue(validation, "cleanup_type_mismatch", "Plan and ticket cleanup_type do not agree.")
        return validation

    affected_paths_list = canonical_path_list(
        root,
        payload.get("affected_paths"),
        require_exists=False,
        field_name="affected_paths",
        validation=validation,
    )
    plan_affected_paths = canonical_path_list(
        root,
        ticket_index.get("affected_paths"),
        require_exists=False,
        field_name="plan_affected_paths",
        validation=validation,
    )
    affected_paths = set(affected_paths_list)
    if set(plan_affected_paths) != affected_paths:
        add_issue(validation, "affected_paths_mismatch", "Plan and ticket affected_paths do not agree canonically.")
    else:
        add_check(validation, "Verified canonical affected-path scope.")

    if cleanup_type == "consolidate":
        _validate_consolidation(
            root,
            ticket_index,
            payload,
            affected_paths,
            phase=phase,
            validation=validation,
        )
    else:
        validation.deletion_targets = sorted(affected_paths)
        _validate_deletion(
            root,
            ticket_index,
            payload,
            affected_paths,
            deletion_targets=validation.deletion_targets,
            phase=phase,
            validation=validation,
        )

    if phase == PHASE_POST_EXECUTION:
        rollback_notes = payload.get("rollback_notes")
        if not (nonempty_text(rollback_notes) or nonempty_text_list(rollback_notes)):
            add_issue(
                validation,
                "rollback_notes_missing_after_execution",
                "Rollback or recovery information is no longer recorded in the ticket.",
            )
        elif cleanup_type == "delete_candidate" or validation.deletion_targets:
            if not nonempty_text(payload.get("safe_recovery_path")) or not isinstance(
                payload.get("recovery_verification"), dict
            ):
                add_issue(
                    validation,
                    "recovery_record_missing_after_execution",
                    "Structured recovery information is no longer recorded after deletion.",
                )
            else:
                add_check(validation, "Verified rollback and recovery information remains recorded.")
        else:
            add_check(validation, "Verified rollback information remains recorded.")
    return validation


def recheck_target_identity(
    root: Path,
    identity: TargetIdentity,
) -> list[SafetyIssue]:
    """Recheck one approved regular-file identity immediately before unlink."""

    validation = SafetyValidation(
        phase=PHASE_BEFORE_DELETE,
        cleanup_type="delete_candidate",
    )
    normalized, issue = canonical_path(
        root,
        identity.path,
        require_exists=True,
        field_name="deletion_target",
    )
    if issue:
        add_issue(validation, issue.code, issue.message)
        return validation.issues
    if normalized != identity.path:
        add_issue(validation, "deletion_target_canonical_changed", "Deletion target canonical path changed.")
        return validation.issues
    path = _verify_regular_readable_file(
        root,
        identity.path,
        field_name="target_identity",
        validation=validation,
    )
    if path is None:
        return validation.issues
    try:
        before = path.lstat()
        digest = sha256_file(path)
        after = path.lstat()
    except OSError as exc:
        add_issue(validation, "target_identity_unreadable", f"Cannot recheck {identity.path}: {exc}")
        return validation.issues
    before_identity = (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
    after_identity = (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
    if before_identity != after_identity:
        add_issue(validation, "target_identity_changed_during_check", f"{identity.path} changed during identity verification.")
    elif digest != identity.sha256:
        add_issue(validation, "target_identity_changed", f"{identity.path} no longer matches its approved sha256 identity.")
    return validation.issues
