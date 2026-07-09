#!/usr/bin/env python3
"""Gate workspace cleanup planning on a ready WORKSPACE_SYNTHESIS.md."""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


SYNTHESIS_FILENAME = "WORKSPACE_SYNTHESIS.md"
SYNTHESIS_VALIDATOR = (
    Path(__file__).resolve().parents[2]
    / "workspace-synthesis"
    / "scripts"
    / "validate_workspace_synthesis.py"
)


@dataclass
class GateResult:
    ready: bool = False
    errors: list[str] = field(default_factory=list)


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str | None]:
    match = re.match(r"\A---\n(.*?)\n---\n?", text, re.DOTALL)
    if not match:
        return None, "missing or invalid YAML frontmatter"

    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return None, f"invalid YAML frontmatter: {exc}"

    if not isinstance(data, dict):
        return None, "frontmatter must be a YAML mapping"

    return data, None


def validate_synthesis_contract(synthesis_path: Path) -> list[str]:
    if not SYNTHESIS_VALIDATOR.is_file():
        return [f"cannot find workspace-synthesis validator at {SYNTHESIS_VALIDATOR}"]

    spec = importlib.util.spec_from_file_location(
        "validate_workspace_synthesis", SYNTHESIS_VALIDATOR
    )
    if spec is None or spec.loader is None:
        return [f"cannot load workspace-synthesis validator at {SYNTHESIS_VALIDATOR}"]

    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    validation = module.validate(synthesis_path)
    return list(validation.errors)


def check_cleanup_plan_readiness(workspace_root: Path) -> GateResult:
    root = workspace_root.expanduser()
    synthesis_path = root / SYNTHESIS_FILENAME
    result = GateResult()

    if not synthesis_path.exists():
        result.errors.append(f"missing required root-level {SYNTHESIS_FILENAME}")
        return result
    if not synthesis_path.is_file():
        result.errors.append(f"{SYNTHESIS_FILENAME} exists but is not a file")
        return result

    try:
        text = synthesis_path.read_text(encoding="utf-8")
    except OSError as exc:
        result.errors.append(f"cannot read {SYNTHESIS_FILENAME}: {exc}")
        return result

    frontmatter, error = parse_frontmatter(text)
    if error:
        result.errors.append(error)
        return result
    assert frontmatter is not None

    contract_errors = validate_synthesis_contract(synthesis_path)
    if contract_errors:
        result.errors.append("WORKSPACE_SYNTHESIS.md is malformed or not contract-valid")
        result.errors.extend(contract_errors)
        return result

    expected_values = {
        "artifact_type": "workspace_synthesis",
        "generated_support": True,
        "canonical": False,
    }
    for key, expected in expected_values.items():
        if frontmatter.get(key) != expected:
            result.errors.append(f"frontmatter {key} must be {expected!r}")

    cleanup_plan_ready = frontmatter.get("cleanup_plan_ready")
    if cleanup_plan_ready is not True:
        if isinstance(cleanup_plan_ready, bool):
            value = str(cleanup_plan_ready).lower()
        else:
            value = repr(cleanup_plan_ready)
        result.errors.append(f"frontmatter cleanup_plan_ready must be true; found {value}")

    result.ready = not result.errors
    return result


def stop_message(workspace_root: Path, result: GateResult) -> str:
    lines = [
        "STOP: workspace cleanup planning is not ready.",
        f"Workspace root: {workspace_root.expanduser()}",
        f"Required artifact: {workspace_root.expanduser() / SYNTHESIS_FILENAME}",
        "",
        "Why:",
    ]
    lines.extend(f"- {error}" for error in result.errors)
    lines.extend(
        [
            "",
            "Next action: run or rerun workspace-synthesis for this workspace, then retry workspace-cleanup-plan.",
            "No cleanup tickets or cleanup planning artifacts were created.",
            "No full recursive workspace scan was performed.",
        ]
    )
    return "\n".join(lines)


def ready_message(workspace_root: Path) -> str:
    return "\n".join(
        [
            "READY: workspace cleanup planning may proceed.",
            f"Workspace root: {workspace_root.expanduser()}",
            f"Validated gate artifact: {workspace_root.expanduser() / SYNTHESIS_FILENAME}",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check whether workspace-cleanup-plan may start from WORKSPACE_SYNTHESIS.md."
    )
    parser.add_argument(
        "workspace_root",
        nargs="?",
        default=".",
        help="Workspace root containing WORKSPACE_SYNTHESIS.md. Defaults to the current directory.",
    )
    args = parser.parse_args(argv)

    workspace_root = Path(args.workspace_root)
    result = check_cleanup_plan_readiness(workspace_root)
    if result.ready:
        print(ready_message(workspace_root))
        return 0

    print(stop_message(workspace_root, result))
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
