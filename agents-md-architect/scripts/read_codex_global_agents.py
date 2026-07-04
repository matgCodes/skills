#!/usr/bin/env python3
"""Print the active Codex global AGENTS guidance source and literal content."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _non_empty_file(path: Path) -> bool:
    return path.is_file() and _read_text(path).strip() != ""


def resolve_codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser()


def active_global_agents() -> dict[str, Any]:
    codex_home = resolve_codex_home()
    candidates = [
        codex_home / "AGENTS.override.md",
        codex_home / "AGENTS.md",
    ]
    chosen = next((path for path in candidates if _non_empty_file(path)), None)

    if chosen is None:
        return {
            "codex_home": str(codex_home),
            "path": None,
            "bytes": 0,
            "chars": 0,
            "content": "",
        }

    content = _read_text(chosen)
    return {
        "codex_home": str(codex_home),
        "path": str(chosen),
        "bytes": len(content.encode("utf-8")),
        "chars": len(content),
        "content": content,
    }


def emit_text(data: dict[str, Any], *, content_only: bool = False) -> None:
    if content_only:
        print(data["content"], end="" if data["content"].endswith("\n") else "\n")
        return

    print(f"codex_home: {data['codex_home']}")
    print(f"active_global_agents: {data['path'] or 'none'}")
    print(f"bytes: {data['bytes']}")
    print(f"chars: {data['chars']}")
    print("--- content ---")
    if data["content"]:
        print(data["content"], end="" if data["content"].endswith("\n") else "\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read the active global Codex AGENTS guidance."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON.")
    parser.add_argument(
        "--content-only",
        action="store_true",
        help="Print only literal content.",
    )
    args = parser.parse_args()

    data = active_global_agents()
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=True))
    else:
        emit_text(data, content_only=args.content_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
