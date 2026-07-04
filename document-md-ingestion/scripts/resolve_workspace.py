#!/usr/bin/env python3
"""
resolve_workspace.py - workspace + privacy path allocator for document-md-ingestion.

This is the ONLY script with a real implementation in the v1 skeleton, because it
enforces the privacy boundary the rest of the workflow depends on:

  1. Private artifacts ALWAYS resolve under a local-only PRIVATE_ROOT.
  2. The public/safe zone uses SCRUBBED, opaque names - never the real filename
     or raw matter id (public-path scrubbing + matter-id leakage control).
  3. The real source path lives only in the private zone (source-path separation).
  4. A cloud-sync write guard refuses private writes under likely synced / shared /
     version-controlled paths unless explicitly overridden.

It emits a JSON manifest of resolved paths that downstream scripts consume. It does
NOT convert, detect, sanitize, validate, or interpret. By default it does not copy
the source file; it records a private source reference instead.

Contracts: references/conversion-contract.md, references/privacy-contract.md,
references/security-model.md.

Stdout policy:
  --json emits the full PRIVATE plan (real source_path, real filename, private
  artifact paths, source_hash). Do NOT pipe --json output into cloud-model
  context, a public report, or any safe-to-send artifact.

Exit codes:
  0  resolved
  2  usage error
  3  sync guard blocked a private write (strict policy)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

APP_DIR = Path.home() / "Library" / "Application Support" / "document-md-ingestion"
DEFAULT_PRIVATE_ROOT = APP_DIR / "private"
DEFAULT_EXPORT_ROOT = APP_DIR / "exports"

# Cloud-sync / shared / VCS markers. Matched on PATH COMPONENTS (case-insensitive),
# never as raw substrings - so "sandbox" never matches "box", and "toolbox" never
# matches "box". These are the locations where a "private" file would silently leak.
SYNC_COMPONENT_MARKERS = {
    "mobile documents",  # iCloud Drive backing store (~/Library/Mobile Documents)
    "cloudstorage",      # ~/Library/CloudStorage/* (Dropbox, Google Drive, OneDrive, Box)
    "dropbox",
    "google drive",
    "onedrive",
    "obsidian",
    "box",
}


def _short_hash(value: str, n: int = 10) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:n]


def public_slug(source_name: str) -> str:
    """Opaque, deterministic public id. Reveals nothing about the real filename."""
    return "doc-" + _short_hash(source_name)


def matter_alias(matter_id: str) -> str:
    """Opaque public token for a matter. The real matter id stays private."""
    return "matter-" + _short_hash(matter_id)


def _home_synced(path: Path) -> bool:
    """True if path is under ~/Desktop or ~/Documents (macOS iCloud sync targets)."""
    home = Path.home()
    target = path.resolve()
    for sub in ("Desktop", "Documents"):
        base = (home / sub).resolve()
        try:
            target.relative_to(base)
            return True
        except ValueError:
            continue
    return False


def _in_git_repo(path: Path) -> bool:
    p = path.resolve()
    for parent in [p, *p.parents]:
        if (parent / ".git").exists():
            return True
    return False


def sync_risk(path: Path) -> list[str]:
    """Reasons the path looks cloud-synced / shared / version-controlled (component match)."""
    reasons: list[str] = []
    parts_lower = [c.lower() for c in path.resolve().parts]
    for marker in sorted(SYNC_COMPONENT_MARKERS):
        if marker in parts_lower:
            reasons.append(f"path component '{marker}'")
    if _home_synced(path):
        reasons.append("under ~/Desktop or ~/Documents (iCloud Desktop & Documents)")
    if _in_git_repo(path):
        reasons.append("inside a git repository")
    return reasons


def _source_ref(source: Path) -> dict:
    ref = {
        "source_path": str(source),
        "name": source.name,
        "exists": source.exists(),
        "size": None,
        "mtime": None,
        "sha256": None,
    }
    if source.exists() and source.is_file():
        ref["size"] = source.stat().st_size
        ref["mtime"] = _dt.datetime.fromtimestamp(source.stat().st_mtime).isoformat()
        h = hashlib.sha256()
        with source.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        ref["sha256"] = h.hexdigest()
    return ref


def build_plan(args) -> dict:
    source = Path(os.path.expanduser(args.source))
    private_root = Path(os.path.expanduser(args.private_root)).resolve()

    run_id = args.run_id or (
        _dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    )
    slug = public_slug(source.name)

    private_run = private_root / "runs" / run_id
    private_dirs = {
        "raw": private_run / "raw",
        "metadata": private_run / "metadata",
        "reports": private_run / "reports",
        "logs": private_run / "logs",
    }

    matter = None
    if args.matter_id:
        m_alias = matter_alias(args.matter_id)
        matter_dir = private_root / "matters" / args.matter_id  # readable name stays PRIVATE
        matter = {
            "matter_id": args.matter_id,            # PRIVATE
            "matter_alias": m_alias,                # safe to export
            "matter_dir": str(matter_dir),
            "alias_registry": str(matter_dir / "alias-registry.local.json"),
            "registry_manifest": str(matter_dir / "registry-manifest.private.json"),
            "alias_scope": "matter",
        }
    else:
        matter = {"alias_scope": "run"}

    if args.output_root:
        export_base = Path(os.path.expanduser(args.output_root)).resolve() / ".ingestion" / slug / run_id
    else:
        export_base = (DEFAULT_EXPORT_ROOT / slug / run_id).resolve()
    export_dirs = {
        "markdown": export_base / "markdown",
        "reports": export_base / "reports",
        "metadata": export_base / "metadata",
    }

    reasons = sync_risk(private_root)
    if reasons and args.privacy_write_policy == "strict" and not args.allow_unsafe_private:
        decision = "blocked"
    elif reasons and args.privacy_write_policy == "off":
        decision = "unchecked"
    elif reasons:
        decision = "allowed_with_warning"
    else:
        decision = "safe"

    plan = {
        "run_id": run_id,
        "privacy_write_policy": args.privacy_write_policy,
        "sync_guard": {
            "checked_path": str(private_root),
            "reasons": reasons,
            "decision": decision,
        },
        "private": {
            "private_root": str(private_root),
            "run_dir": str(private_run),
            "dirs": {k: str(v) for k, v in private_dirs.items()},
            "manifest_private": str(private_run / "manifest.private.json"),
            "source_ref_private": str(private_run / "source-ref.private.json"),
            "raw_markdown": str(private_dirs["raw"] / f"{slug}.raw.md"),
            "conversion_meta_private": str(private_dirs["metadata"] / f"{slug}.conversion-meta.private.json"),
            "sensitive_spans_private": str(private_dirs["metadata"] / f"{slug}.sensitive-spans.private.json"),
            "alias_map_local": str(private_dirs["metadata"] / f"{slug}.alias-map.local.json"),
            "validation_findings_private": str(private_dirs["metadata"] / f"{slug}.validation-findings.private.json"),
            "conversion_report_private": str(private_dirs["reports"] / f"{slug}.conversion-report.private.md"),
            "privacy_report_private": str(private_dirs["reports"] / f"{slug}.privacy-report.private.md"),
            "log": str(private_dirs["logs"] / "ingestion.private.log"),
        },
        "matter": matter,
        "export": {
            # SCRUBBED zone: opaque slug + matter_alias only, no real names.
            "public_slug": slug,
            "export_base": str(export_base),
            "dirs": {k: str(v) for k, v in export_dirs.items()},
            "manifest_public": str(export_base / "manifest.public.json"),
            "sanitized_markdown": str(export_dirs["markdown"] / f"{slug}.sanitized.md"),
            "canonical_markdown": str(export_dirs["markdown"] / f"{slug}.canonical.md"),
            "conversion_report": str(export_dirs["reports"] / f"{slug}.conversion-report.md"),
            "privacy_report": str(export_dirs["reports"] / f"{slug}.privacy-report.md"),
            "validation_summary": str(export_dirs["metadata"] / f"{slug}.validation-summary.json"),
            "privacy_summary": str(export_dirs["metadata"] / f"{slug}.privacy-summary.json"),
        },
        "source_ref": _source_ref(source),  # PRIVATE - real path lives here only
        "dry_run": bool(args.dry_run),
        "created": False,
    }
    return plan, private_run, private_dirs, export_base, export_dirs, matter


def public_view(plan: dict) -> dict:
    """The scrubbed manifest safe to place in the export zone (no real paths/ids).

    Does NOT include `export_base` - the manifest's own location IS the export base,
    so the absolute path would be redundant AND would leak host directory structure
    (e.g. `/Users/<name>/Documents/...` discloses the username). The privacy reviewer
    flagged this exact leak; safe-to-send artifacts must not carry absolute paths.
    """
    return {
        "run_id": plan["run_id"],
        "public_slug": plan["export"]["public_slug"],
        "matter_alias": plan["matter"].get("matter_alias"),
        "alias_scope": plan["matter"].get("alias_scope"),
        "status": "resolved",
        "note": "Scrubbed manifest. No real filename, source path, matter id, or absolute export path.",
    }


def _emit_private_json(plan: dict) -> None:
    """Emit the plan as JSON to stdout with a PRIVATE zone marker.

    The plan contains the real source path, filename, source_hash, and private
    artifact paths. This output is PRIVATE - do not pipe it into cloud-model
    context, a public report, or any safe-to-send artifact.
    """
    payload = {
        "_zone": "PRIVATE",
        "_warning": "Do not send to cloud model or safe-to-send zone. "
                    "Contains real source path, filename, source_hash, and private artifact paths.",
        **plan,
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Resolve private/safe workspace paths and enforce the privacy write guard.")
    ap.add_argument("--source", required=True, help="Path to the source document (read-only; not copied by default).")
    ap.add_argument("--output-root", default=None, help="Optional explicit root for SAFE exports. Default: app-support exports.")
    ap.add_argument("--private-root", default=str(DEFAULT_PRIVATE_ROOT), help="Override the local-only private root (guarded).")
    ap.add_argument("--matter-id", default=None, help="Declare a matter for matter-scoped aliases (kept private).")
    ap.add_argument("--privacy-write-policy", choices=["strict", "warn", "off"], default="strict")
    ap.add_argument("--allow-unsafe-private", action="store_true", help="Permit a private write under a synced/VCS path (strict only).")
    ap.add_argument("--run-id", default=None, help="Override the generated run id (for tests/reproducibility).")
    ap.add_argument("--dry-run", action="store_true", help="Print the plan; create nothing.")
    ap.add_argument("--json", action="store_true",
                    help="Print plan as JSON to stdout. PRIVATE OUTPUT: includes real "
                         "source_path/filename/source_hash and private artifact paths. "
                         "Do NOT pipe into cloud-model context, public reports, or "
                         "safe-to-send artifacts.")
    args = ap.parse_args(argv)

    plan, private_run, private_dirs, export_base, export_dirs, _matter = build_plan(args)

    guard = plan["sync_guard"]
    if guard["decision"] == "blocked":
        sys.stderr.write(
            "BLOCKED: refusing to write private artifacts to a likely synced/shared/VCS path.\n"
            f"  path:    {guard['checked_path']}\n"
            f"  reasons: {', '.join(guard['reasons'])}\n"
            "  fix:     use the default private root, pass a safe --private-root,\n"
            "           or re-run with --allow-unsafe-private (not recommended).\n"
        )
        if args.json:
            _emit_private_json(plan)
        return 3
    if guard["decision"] == "allowed_with_warning":
        sys.stderr.write(
            "WARNING: private root looks synced/shared: "
            + ", ".join(guard["reasons"]) + "\n"
        )

    if not args.dry_run:
        for d in private_dirs.values():
            d.mkdir(parents=True, exist_ok=True)
        for d in export_dirs.values():
            d.mkdir(parents=True, exist_ok=True)
        if plan["matter"].get("matter_dir"):
            Path(plan["matter"]["matter_dir"]).mkdir(parents=True, exist_ok=True)
        # source-ref + private manifest stay PRIVATE; public manifest is scrubbed.
        Path(plan["private"]["source_ref_private"]).write_text(
            json.dumps(plan["source_ref"], indent=2) + "\n", encoding="utf-8"
        )
        Path(plan["private"]["manifest_private"]).write_text(
            json.dumps(plan, indent=2) + "\n", encoding="utf-8"
        )
        Path(plan["export"]["manifest_public"]).write_text(
            json.dumps(public_view(plan), indent=2) + "\n", encoding="utf-8"
        )
        plan["created"] = True

    if args.json:
        _emit_private_json(plan)
    else:
        sys.stdout.write(
            f"run_id={plan['run_id']} slug={plan['export']['public_slug']} "
            f"guard={guard['decision']} created={plan['created']}\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
