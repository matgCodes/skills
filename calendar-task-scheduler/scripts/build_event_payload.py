#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a calendar task event payload.")
    parser.add_argument("--task", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--start", required=True, help="ISO datetime, e.g. 2026-05-19T10:00:00")
    parser.add_argument("--end", required=True, help="ISO datetime, e.g. 2026-05-19T11:30:00")
    parser.add_argument("--timezone", default="America/Los_Angeles")
    parser.add_argument("--title", default=None)
    parser.add_argument("--out", default=None, help="Optional JSON output path.")
    parser.add_argument("--ics", default=None, help="Optional ICS output path.")
    args = parser.parse_args()

    timezone = ZoneInfo(args.timezone)
    start = parse_datetime(args.start, timezone)
    end = parse_datetime(args.end, timezone)
    file_path = Path(args.file).expanduser()
    title = args.title or f"Work block: {short_task(args.task)}"
    notes = build_notes(args.task, file_path)

    payload = {
        "title": title,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "timezone": args.timezone,
        "status": "busy",
        "notes": notes,
        "file_exists": file_path.exists(),
        "file_path": str(file_path),
    }

    text = json.dumps(payload, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)

    if args.ics:
        Path(args.ics).write_text(build_ics(payload, start, end), encoding="utf-8")

    return 0


def parse_datetime(value: str, timezone: ZoneInfo) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone)
    return parsed.astimezone(timezone)


def short_task(task: str) -> str:
    clean = " ".join(task.strip().split())
    return clean[:57] + "..." if len(clean) > 60 else clean


def build_notes(task: str, file_path: Path) -> str:
    return "\n".join(
        [
            f"Task: {task}",
            f"File: {file_path}",
            "Outcome: Work the task during this calendar block.",
        ]
    )


def build_ics(payload: dict, start: datetime, end: datetime) -> str:
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    uid = f"calendar-task-{stamp}@codex.local"
    return "\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Codex//Calendar Task Scheduler//EN",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{escape_ics(payload['title'])}",
            f"DESCRIPTION:{escape_ics(payload['notes'])}",
            "TRANSP:OPAQUE",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )


def escape_ics(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


if __name__ == "__main__":
    raise SystemExit(main())

