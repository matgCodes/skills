#!/usr/bin/env python3
"""Scan ordered AGENTS instruction sources for a target directory."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable


AGENTS_FILENAMES = ("AGENTS.override.md", "AGENTS.md")


@dataclass(frozen=True)
class InstructionSource:
    scope: str
    path: str
    bytes: int
    chars: int


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _non_empty_file(path: Path) -> bool:
    return path.is_file() and _read_text(path).strip() != ""


def _source_for_directory(directory: Path) -> Path | None:
    for name in AGENTS_FILENAMES:
        candidate = directory / name
        if _non_empty_file(candidate):
            return candidate
    return None


def _source_record(scope: str, path: Path) -> InstructionSource:
    content = _read_text(path)
    return InstructionSource(
        scope=scope,
        path=str(path),
        bytes=len(content.encode("utf-8")),
        chars=len(content),
    )


def active_global_agents_path() -> Path | None:
    codex_home = Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser()
    for name in AGENTS_FILENAMES:
        candidate = codex_home / name
        if _non_empty_file(candidate):
            return candidate
    return None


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
    except ValueError as exc:
        raise ValueError(f"target is not under anchor: {target_dir} not under {anchor}") from exc

    yield anchor
    current = anchor
    for part in relative.parts:
        current = current / part
        yield current


def scan_chain(target: Path, anchor: Path | None = None) -> list[InstructionSource]:
    target_dir = _target_directory(target)
    root = anchor.expanduser().resolve() if anchor else _project_root_from_target(target_dir)

    records: list[InstructionSource] = []
    global_path = active_global_agents_path()
    if global_path is not None:
        records.append(_source_record("global", global_path))

    directories = list(_walk_down(root, target_dir))
    for directory in directories:
        path = _source_for_directory(directory)
        if path is None:
            continue
        if directory == root:
            scope = "workspace"
        elif directory == target_dir:
            scope = "local"
        else:
            scope = "parent"
        records.append(_source_record(scope, path))

    return records


def emit_text(records: list[InstructionSource], target: Path, anchor: Path | None) -> None:
    print(f"target: {_target_directory(target)}")
    print(f"anchor: {anchor.expanduser().resolve() if anchor else 'auto'}")
    print(f"sources: {len(records)}")
    for index, record in enumerate(records, start=1):
        print(f"{index}. [{record.scope}] {record.path}")
        print(f"   bytes: {record.bytes}")
        print(f"   chars: {record.chars}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan applicable AGENTS.md sources.")
    parser.add_argument("target", nargs="?", default=".", help="Target directory or file.")
    parser.add_argument("--anchor", help="Workspace anchor to scan downward from.")
    parser.add_argument("--json", action="store_true", help="Emit JSON.")
    args = parser.parse_args()

    target = Path(args.target)
    anchor = Path(args.anchor) if args.anchor else None
    records = scan_chain(target, anchor)

    if args.json:
        print(json.dumps([asdict(record) for record in records], indent=2, ensure_ascii=True))
    else:
        emit_text(records, target, anchor)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
