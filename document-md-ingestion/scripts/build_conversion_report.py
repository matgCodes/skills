#!/usr/bin/env python3
"""
build_conversion_report.py - render the conversion report in two variants (M4-E).

Reads (PRIVATE):
  - plan.private.conversion_meta_private
  - plan.private.validation_findings_private  (optional; for the private variant)
Reads (safe-to-send):
  - plan.export.validation_summary             (residual risk + status)

Writes:
  - PRIVATE  plan.private.conversion_report_private  (full detail, raw paths/values OK)
  - SAFE     plan.export.conversion_report           (scrubbed, no raw paths/filenames)

This script does NOT re-run conversion. It renders the audit trail from the
artifacts M4-A and M4-D already produced.

Wording rule (enforced by a final scan on the SAFE report only; the script exits
non-zero if any banned phrase slips into the safe output):
  Banned: "safe" (bare), "anonymous", "anonymized", "guaranteed private", "fully sanitized"
  Allowed: "sanitized", "pseudonymized", "safe-to-send for the configured boundary",
           "residual risk: low|medium|high", "review required: true|false"

Stdout policy:
  --json emits the PRIVATE report contents as JSON to stdout, wrapped with
  _zone: PRIVATE. Do NOT pipe into cloud-model context, public reports, or
  safe-to-send artifacts.

Exit codes:
  0  reports written
  2  usage error / required input missing
  3  banned wording slipped into the safe-to-send report (defensive halt)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

BANNED_PATTERNS = [
    (re.compile(r"(?i)\banonymous\b"), "'anonymous'"),
    (re.compile(r"(?i)\banonymi[sz]ed\b"), "'anonymized'"),
    (re.compile(r"(?i)guaranteed\s+priv"), "'guaranteed private'"),
    (re.compile(r"(?i)fully\s+saniti[sz]ed"), "'fully sanitized'"),
    # bare "safe" - allow "safe-to-send", reject bare adjective use
    (re.compile(r"(?i)\bsafe\b(?!-to-send)"), "bare 'safe' (use 'safe-to-send for the configured boundary')"),
]


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


def banned_words_in(text: str) -> list[str]:
    return [label for pat, label in BANNED_PATTERNS if pat.search(text)]


# --- rendering ----------------------------------------------------------------

def _h(s): return f"## {s}\n\n"
def _kv(k, v): return f"- **{k}**: {v}\n"
def _list(items): return "".join(f"- {x}\n" for x in items) if items else "- (none)\n"


def render_private(meta: dict, val_summary: dict, val_findings: dict, plan: dict) -> str:
    matter = plan.get("matter", {})
    out = []
    out.append(f"# Conversion Report (PRIVATE)\n\n")
    out.append(f"> PRIVATE - may reference real source paths, filenames, and matter ids. "
               f"Do not move into the safe-to-send zone or send to any cloud model.\n\n")
    out.append(_h("Run"))
    out.append(_kv("run_id", plan.get("run_id")))
    out.append(_kv("public_slug", plan.get("export", {}).get("public_slug")))
    out.append(_kv("matter_id (PRIVATE)", matter.get("matter_id") or "(none)"))
    out.append(_kv("matter_alias", matter.get("matter_alias") or "(none)"))
    out.append(_kv("alias_scope", matter.get("alias_scope")))
    out.append(_kv("created_at", now_iso()))
    out.append("\n")

    out.append(_h("Source (PRIVATE)"))
    out.append(_kv("source_path", meta.get("source_path") or "(unknown)"))
    out.append(_kv("source_file_type", meta.get("source_file_type")))
    out.append(_kv("source_hash", meta.get("source_hash") or "(unknown)"))
    out.append(_kv("output_raw_markdown_path", meta.get("output_raw_markdown_path") or "(unknown)"))
    out.append("\n")

    out.append(_h("Converter"))
    out.append(_kv("converter_name", meta.get("converter_name")))
    out.append(_kv("converter_version", meta.get("converter_version")))
    out.append(_kv("conversion_mode", meta.get("conversion_mode")))
    out.append(_kv("mcp_server_name", meta.get("mcp_server_name") or "(none)"))
    out.append("\n")

    out.append(_h("Text origin and trust"))
    out.append(_kv("text_origin", meta.get("text_origin")))
    out.append(_kv("ocr_used", meta.get("ocr_used")))
    out.append(_kv("ocr_pages", meta.get("ocr_pages") or []))
    out.append(_kv("confidence", meta.get("confidence")))
    out.append(_kv("requires_review", meta.get("requires_review")))
    out.append(_kv("ocr_floor_chars_per_page", meta.get("ocr_floor_chars_per_page")))
    out.append(_kv("hard_empty_floor_chars_per_page", meta.get("hard_empty_floor_chars_per_page")))
    out.append("\n")

    out.append(_h("Status"))
    out.append(_kv("conversion_status", meta.get("conversion_status")))
    out.append("**Known conversion warnings:**\n")
    out.append(_list(meta.get("known_conversion_warnings") or []))
    out.append("\n")

    if val_summary:
        out.append(_h("Validation summary (reference)"))
        out.append(_kv("validation_status", val_summary.get("status")))
        out.append(_kv("residual_privacy_risk", val_summary.get("residual_privacy_risk")))
        out.append(_kv("review_required", val_summary.get("review_required")))
        out.append("\n")

    if val_findings:
        out.append(_h("Validation findings (PRIVATE excerpts allowed)"))
        for f in val_findings.get("findings", []):
            ev = f.get("evidence") or ""
            ev = f" - evidence: `{ev}`" if ev else ""
            out.append(f"- [{f.get('severity')}] **{f.get('class')}** at {f.get('location') or '(unspecified)'} - {f.get('detail')}{ev}\n")
        out.append("\n")
    return "".join(out)


def render_safe(meta: dict, val_summary: dict, plan: dict) -> str:
    matter = plan.get("matter", {})
    public_slug = plan.get("export", {}).get("public_slug")
    out = []
    out.append("# Conversion Report\n\n")
    out.append("> Sanitized report. Real source paths, filenames, and matter ids are not included. "
               "Residual risk is stated explicitly; this report makes no de-identification guarantee.\n\n")
    out.append(_h("Document"))
    out.append(_kv("public_slug", public_slug or "(unknown)"))
    out.append(_kv("matter_alias", matter.get("matter_alias") or "(none)"))
    out.append(_kv("alias_scope", matter.get("alias_scope")))
    out.append(_kv("source_file_type", meta.get("source_file_type")))
    out.append("\n")

    out.append(_h("Converter"))
    out.append(_kv("converter_name", meta.get("converter_name")))
    out.append(_kv("conversion_mode", meta.get("conversion_mode")))
    out.append("\n")

    out.append(_h("Text origin"))
    out.append(_kv("text_origin", meta.get("text_origin")))
    out.append(_kv("ocr_used", bool(meta.get("ocr_used"))))
    out.append(_kv("ocr_pages_count", len(meta.get("ocr_pages") or [])))
    out.append(_kv("requires_review", meta.get("requires_review")))
    out.append("\n")

    # scrub warnings: known_conversion_warnings are generic enough by construction;
    # if a warning string contains a raw value, it would leak - we filter conservatively
    # by length and pattern (paths, emails, long digit runs).
    warnings = meta.get("known_conversion_warnings") or []
    scrubbed = [w for w in warnings if not _looks_sensitive(w)]
    out.append(_h("Known conversion warnings (scrubbed)"))
    out.append(_list(scrubbed))
    out.append("\n")

    out.append(_h("Status"))
    out.append(_kv("conversion_status", meta.get("conversion_status")))
    out.append(_kv("validation_status", (val_summary or {}).get("status") or "(unknown)"))
    out.append(_kv("residual_privacy_risk", (val_summary or {}).get("residual_privacy_risk") or "unknown"))
    out.append(_kv("review_required", (val_summary or {}).get("review_required")))
    out.append("\n")

    out.append(_h("Disposition"))
    disp = (val_summary or {}).get("disposition")
    out.append(disp + "\n" if disp else "review required before the configured boundary\n")
    return "".join(out)


_SENSITIVE_HINT = re.compile(r"(?:/|\\|@|\b\d{6,}\b)")


def _looks_sensitive(s: str) -> bool:
    return bool(_SENSITIVE_HINT.search(s))


# --- main --------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render private and safe-to-send conversion reports.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--json", action="store_true",
                    help="Print the PRIVATE report content as JSON. _zone: PRIVATE. Do NOT pipe.")
    args = ap.parse_args(argv)

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    try:
        meta_path = Path(plan["private"]["conversion_meta_private"])
        val_priv_path = Path(plan["private"]["validation_findings_private"])
        val_safe_path = Path(plan["export"]["validation_summary"])
        out_priv = Path(plan["private"]["conversion_report_private"])
        out_safe = Path(plan["export"]["conversion_report"])
    except KeyError as e:
        return fail(2, f"plan missing required path: {e}")

    if not meta_path.is_file():
        return fail(2, f"conversion meta not found (run M4-A first): {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    val_summary = json.loads(val_safe_path.read_text(encoding="utf-8")) if val_safe_path.is_file() else {}
    val_findings = json.loads(val_priv_path.read_text(encoding="utf-8")) if val_priv_path.is_file() else {}

    priv_md = render_private(meta, val_summary, val_findings, plan)
    safe_md = render_safe(meta, val_summary, plan)

    # Wording check on SAFE report only (the PRIVATE report intentionally uses 'PRIVATE'
    # paths and arbitrary detail; the banned phrasing only matters for what gets sent).
    offenders = banned_words_in(safe_md)
    if offenders:
        return fail(3, "BANNED wording in safe conversion report (refused to write): "
                       + ", ".join(offenders))

    out_priv.parent.mkdir(parents=True, exist_ok=True)
    out_priv.write_text(priv_md, encoding="utf-8")
    out_safe.parent.mkdir(parents=True, exist_ok=True)
    out_safe.write_text(safe_md, encoding="utf-8")

    if args.json:
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. Contains real source path/values.",
            "private_report_path": str(out_priv),
            "safe_report_path": str(out_safe),
            "private_report_markdown": priv_md,
        }, indent=2) + "\n")
    else:
        sys.stdout.write(
            f"conversion reports written: PRIVATE -> {out_priv}, SAFE -> {out_safe} "
            f"(status={meta.get('conversion_status')}, residual_risk="
            f"{val_summary.get('residual_privacy_risk', 'unknown')})\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
