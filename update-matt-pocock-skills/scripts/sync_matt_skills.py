#!/usr/bin/env python3
"""Check and refresh locally-vendored Matt Pocock engineering skills against upstream.

Read-only by default (`check`). Writing (`apply`) fast-forwards clean mirrors and
refuses to overwrite a *diverged* skill (one whose local copy carries content not
present upstream) unless it is named with --force.

Upstream: github.com/mattpocock/skills, path skills/engineering/<skill> plus the
human-facing doc at docs/engineering/<skill>.md.
"""

from __future__ import annotations

import argparse
import difflib
import json
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPO = "mattpocock/skills"
RAW = "https://raw.githubusercontent.com/" + REPO
API = "https://api.github.com/repos/" + REPO

# The main-flow skills this tool manages by default. `--all` widens to every
# upstream engineering skill that is also installed locally.
CORE_SKILLS = ["to-tickets", "to-spec", "wayfinder", "research", "ask-matt", "implement"]

# Per skill, the three artifacts kept in sync. `local` is relative to the skill
# folder; `remote` is relative to the upstream repo root. {s} = skill name.
ARTIFACTS = [
    ("SKILL.md", "skills/engineering/{s}/SKILL.md"),
    ("agents/openai.yaml", "skills/engineering/{s}/agents/openai.yaml"),
    ("references/{s}.md", "docs/engineering/{s}.md"),
]

# Artifact-level states, ordered least→most severe for roll-up.
IN_SYNC, BEHIND, DIVERGED = "in-sync", "behind", "diverged"
SEVERITY = {IN_SYNC: 0, BEHIND: 1, DIVERGED: 2}


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # optional; only if the env provides it

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_CTX = _ssl_context()


def _curl(url: str) -> str | None:
    """Fallback for hosts whose Python lacks a working cert trust store."""
    out = subprocess.run(
        ["curl", "-sSL", "-w", "\n%{http_code}", url],
        capture_output=True,
        text=True,
    )
    body, _, code = out.stdout.rpartition("\n")
    code = code.strip()
    if code == "404":
        return None
    if out.returncode != 0 or not code.startswith("2"):
        raise RuntimeError(f"curl failed for {url}: status {code or out.returncode}")
    return body


def fetch(url: str) -> str | None:
    """Return decoded body, or None on 404. Other HTTP errors raise."""
    req = urllib.request.Request(url, headers={"User-Agent": "sync-matt-skills"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    except urllib.error.URLError:
        # TLS trust or transport failure — retry via curl.
        return _curl(url)


def local_only_lines(upstream: str, local: str) -> list[str]:
    """Non-blank lines present in `local` but absent from `upstream`."""
    diff = difflib.ndiff(upstream.splitlines(), local.splitlines())
    return [ln[2:] for ln in diff if ln.startswith("+ ") and ln[2:].strip()]


@dataclass
class ArtifactResult:
    name: str
    remote: str
    status: str
    local_only: int = 0
    present_locally: bool = True
    present_upstream: bool = True


@dataclass
class SkillResult:
    skill: str
    status: str = IN_SYNC
    artifacts: list[ArtifactResult] = field(default_factory=list)
    error: str | None = None


def classify_artifact(skill: str, name_tmpl: str, remote_tmpl: str, skill_dir: Path) -> ArtifactResult:
    name = name_tmpl.format(s=skill)
    remote = remote_tmpl.format(s=skill)
    up = fetch(f"{RAW}/main/{remote}")
    local_path = skill_dir / name
    if up is None:
        # Upstream doesn't ship this artifact; nothing to sync.
        return ArtifactResult(name, remote, IN_SYNC, present_upstream=False)
    if not local_path.exists():
        return ArtifactResult(name, remote, BEHIND, present_locally=False)
    local = local_path.read_text(encoding="utf-8")
    if local == up:
        return ArtifactResult(name, remote, IN_SYNC)
    extra = local_only_lines(up, local)
    if extra:
        return ArtifactResult(name, remote, DIVERGED, local_only=len(extra))
    return ArtifactResult(name, remote, BEHIND)


def classify_skill(skill: str, skills_root: Path) -> SkillResult:
    skill_dir = skills_root / skill
    result = SkillResult(skill)
    # Confirm the skill exists upstream at all.
    if fetch(f"{RAW}/main/skills/engineering/{skill}/SKILL.md") is None:
        result.error = "not found in upstream skills/engineering"
        result.status = None
        return result
    for name_tmpl, remote_tmpl in ARTIFACTS:
        art = classify_artifact(skill, name_tmpl, remote_tmpl, skill_dir)
        result.artifacts.append(art)
    result.status = max(
        (a.status for a in result.artifacts), key=lambda s: SEVERITY[s], default=IN_SYNC
    )
    return result


def installed_matt_skills(skills_root: Path) -> list[str]:
    """Upstream engineering skills that also exist as local dirs."""
    listing = fetch(f"{API}/contents/skills/engineering?ref=main")
    upstream = {e["name"] for e in json.loads(listing) if e["type"] == "dir"}
    return sorted(s for s in upstream if (skills_root / s).is_dir())


def upstream_sha() -> str | None:
    body = fetch(f"{API}/commits?path=skills/engineering&sha=main&per_page=1")
    if not body:
        return None
    commits = json.loads(body)
    return commits[0]["sha"][:7] if commits else None


def resolve_skills(args, skills_root: Path) -> list[str]:
    if args.skills:
        return [s.strip() for s in args.skills.split(",") if s.strip()]
    if args.all:
        return installed_matt_skills(skills_root)
    return list(CORE_SKILLS)


def cmd_check(args, skills_root: Path) -> int:
    skills = resolve_skills(args, skills_root)
    results = [classify_skill(s, skills_root) for s in skills]
    payload = {
        "ref": "main",
        "sha": upstream_sha(),
        "skills": [
            {
                "skill": r.skill,
                "status": r.status,
                "error": r.error,
                "artifacts": [
                    {
                        "name": a.name,
                        "status": a.status,
                        "local_only_lines": a.local_only,
                        "present_locally": a.present_locally,
                        "present_upstream": a.present_upstream,
                    }
                    for a in r.artifacts
                ],
            }
            for r in results
        ],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print_report(payload)
    return 0


def print_report(payload: dict) -> None:
    print(f"upstream: {REPO}@main ({payload['sha'] or 'unknown'})\n")
    label = {IN_SYNC: "in sync", BEHIND: "behind", DIVERGED: "DIVERGED", None: "ERROR"}
    for s in payload["skills"]:
        head = f"  {s['skill']:<28} {label.get(s['status'], s['status'])}"
        if s["error"]:
            print(head + f"  ({s['error']})")
            continue
        print(head)
        for a in s["artifacts"]:
            if a["status"] == IN_SYNC:
                continue
            note = ""
            if not a["present_locally"]:
                note = "missing locally — will be added"
            elif a["status"] == DIVERGED:
                note = f"{a['local_only_lines']} local-only line(s) — protected"
            elif a["status"] == BEHIND:
                note = "upstream ahead — safe to refresh"
            print(f"      - {a['name']:<24} {a['status']:<9} {note}")
    diverged = [s["skill"] for s in payload["skills"] if s["status"] == DIVERGED]
    behind = [s["skill"] for s in payload["skills"] if s["status"] == BEHIND]
    print()
    print(f"  {len(behind)} refreshable, {len(diverged)} diverged (protected).")
    if diverged:
        print(f"  diverged: {', '.join(diverged)} — review the diff before any --force.")


def cmd_apply(args, skills_root: Path) -> int:
    skills = resolve_skills(args, skills_root)
    forced = {s.strip() for s in (args.force or "").split(",") if s.strip()}
    wrote, skipped = [], []
    for skill in skills:
        r = classify_skill(skill, skills_root)
        if r.error:
            print(f"  {skill}: ERROR — {r.error}", file=sys.stderr)
            continue
        if r.status == IN_SYNC:
            continue
        touched = False
        for art in r.artifacts:
            if art.status == IN_SYNC or not art.present_upstream:
                continue
            # Protection is per-artifact: only a locally-adapted file needs
            # explicit --force. Safe additions/fast-forwards always flow.
            if art.status == DIVERGED and skill not in forced:
                skipped.append(f"{skill}/{art.name}")
                print(f"  {skill}: {art.name} DIVERGED — kept (pass --force {skill} to overwrite).")
                continue
            body = fetch(f"{RAW}/main/{art.remote}")
            if body is None:
                continue
            dest = skills_root / skill / art.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body, encoding="utf-8")
            print(f"  {skill}: wrote {art.name}")
            touched = True
        if touched:
            wrote.append(skill)
    print(f"\n  updated {len(wrote)} skill(s); protected {len(skipped)} diverged file(s).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skills-root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="skills collection root (default: two levels above this script)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    grp = common.add_mutually_exclusive_group()
    grp.add_argument("--skills", help="comma-separated skill names")
    grp.add_argument("--all", action="store_true", help="every installed Matt engineering skill")

    p_check = sub.add_parser("check", parents=[common], help="report drift, write nothing")
    p_check.add_argument("--json", action="store_true", help="machine-readable output")

    sub.add_parser("apply", parents=[common], help="refresh clean mirrors, protect diverged").add_argument(
        "--force", help="comma-separated diverged skills to overwrite anyway"
    )

    args = parser.parse_args(argv)
    if args.cmd == "check":
        return cmd_check(args, args.skills_root)
    return cmd_apply(args, args.skills_root)


if __name__ == "__main__":
    raise SystemExit(main())
