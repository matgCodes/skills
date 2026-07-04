#!/usr/bin/env python3
"""
build_privacy_report.py - render the privacy report in two variants (M4-E).

Reads (PRIVATE):
  - plan.private.sensitive_spans_private
  - plan.private.alias_map_local                  (optional; absent in detect_only/off)
  - plan.private.validation_findings_private      (optional; for the private report)
Reads (safe-to-send):
  - plan.export.validation_summary
  - plan.export.privacy_summary                   (optional)

Writes:
  - PRIVATE  plan.private.privacy_report_private  (alias map, raw values, full findings)
  - SAFE     plan.export.privacy_report           (counts/categories/risk only)

The script does NOT re-detect or re-sanitize - it renders the audit trail.

Wording rule (enforced by a final scan on the SAFE report only):
  Banned: "safe" (bare), "anonymous", "anonymized", "guaranteed private", "fully sanitized"
  Allowed: "sanitized", "pseudonymized", "safe-to-send for the configured boundary",
           "residual risk: low|medium|high", "review required: true|false"

Known limitations are surfaced in BOTH reports (so the safe-to-send report never
implies a guarantee it cannot make):
  - caption-form and standalone-form names may receive different aliases in v1
    because automatic entity resolution is out of scope (this is deterministic
    and intentional, not a defect)
  - PERSON/CHILD detection is context-cued; names without cues may not be detected
  - pseudonymization preserves relationships and does not anonymize - context can
    still re-identify
  - OCR errors in names/dates/accounts/amounts may persist on OCR-derived content

Stdout policy:
  --json emits the PRIVATE report content. _zone: PRIVATE. Do NOT pipe.

Exit codes:
  0  reports written (or detect_only/off variant produced)
  2  usage error / required input missing
  3  banned wording slipped into the safe-to-send report
"""

from __future__ import annotations

import argparse
import collections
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
    (re.compile(r"(?i)\bsafe\b(?!-to-send)"), "bare 'safe' (use 'safe-to-send for the configured boundary')"),
]

KNOWN_LIMITATIONS = [
    "Caption-form and standalone-form names may receive different aliases in v1; "
    "automatic entity resolution is out of scope (deterministic, not a defect).",
    "PERSON / CHILD detection is context-cued; names appearing in free prose without "
    "a label or title may not be detected. Residual risk, not proof of safety.",
    "Pseudonymization preserves relationships; it does not remove identifiability. "
    "Dates, amounts, and combinations of quasi-identifiers can still re-identify a party.",
    "OCR-derived content may contain recognition errors in names, dates, account numbers, "
    "and amounts. Verify against the source before relying on those values.",
]


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


def banned_words_in(text: str) -> list[str]:
    return [label for pat, label in BANNED_PATTERNS if pat.search(text)]


def _h(s): return f"## {s}\n\n"
def _kv(k, v): return f"- **{k}**: {v}\n"
def _list(items): return "".join(f"- {x}\n" for x in items) if items else "- (none)\n"


# --- rendering ---------------------------------------------------------------

def render_private(spans_doc: dict, alias_doc: dict, val_findings: dict,
                   val_summary: dict, plan: dict, mode: str) -> str:
    matter = plan.get("matter", {})
    out = []
    out.append("# Privacy Report (PRIVATE)\n\n")
    out.append("> PRIVATE - includes alias map, raw values, line excerpts. "
               "Do not move into the safe-to-send zone or send to any cloud model.\n\n")

    out.append(_h("Run"))
    out.append(_kv("run_id", plan.get("run_id")))
    out.append(_kv("public_slug", plan.get("export", {}).get("public_slug")))
    out.append(_kv("matter_id (PRIVATE)", matter.get("matter_id") or "(none)"))
    out.append(_kv("matter_alias", matter.get("matter_alias") or "(none)"))
    out.append(_kv("alias_scope", matter.get("alias_scope")))
    out.append(_kv("privacy_mode", mode))
    out.append(_kv("created_at", now_iso()))
    out.append("\n")

    spans = spans_doc.get("spans", []) if spans_doc else []
    counts = collections.Counter(s["category"] for s in spans)
    out.append(_h("Detected sensitive spans (counts)"))
    out.append(_kv("match_count", len(spans)))
    out.append(_kv("categories", dict(sorted(counts.items()))))
    out.append("\n")

    out.append(_h("Alias map (PRIVATE)"))
    entries = (alias_doc or {}).get("entries", [])
    if not entries:
        out.append("- (no alias map; mode is detect_only/off or no detections)\n\n")
    else:
        for e in sorted(entries, key=lambda x: x["alias"]):
            review = " (REVIEW)" if e.get("requires_review") else ""
            out.append(f"- `{e['alias']}` <- {e['normalized_value']!r}  "
                       f"(category={e['category']}, occurrences={e.get('occurrences',1)}){review}\n")
        out.append("\n")

    out.append(_h("Detected spans (PRIVATE raw excerpts)"))
    if not spans:
        out.append("- (none)\n\n")
    else:
        for s in spans[:200]:
            out.append(f"- line {s.get('line_number')}: **{s['category']}** = "
                       f"`{s.get('raw_value')}` "
                       f"(confidence={s.get('confidence')}, "
                       f"method={s.get('detection_method')}, "
                       f"review={s.get('requires_review')})\n")
        if len(spans) > 200:
            out.append(f"- ... (+{len(spans) - 200} more)\n")
        out.append("\n")

    if val_findings:
        out.append(_h("Validation findings (PRIVATE)"))
        for f in val_findings.get("findings", []):
            ev = f.get("evidence") or ""
            ev = f" - evidence: `{ev}`" if ev else ""
            out.append(f"- [{f.get('severity')}] **{f.get('class')}** at "
                       f"{f.get('location') or '(unspecified)'} - {f.get('detail')}{ev}\n")
        out.append("\n")

    if val_summary:
        out.append(_h("Validation status"))
        out.append(_kv("validation_status", val_summary.get("status")))
        out.append(_kv("residual_privacy_risk", val_summary.get("residual_privacy_risk")))
        out.append(_kv("review_required", val_summary.get("review_required")))
        out.append("\n")

    out.append(_h("Known limitations"))
    out.append(_list(KNOWN_LIMITATIONS))
    return "".join(out)


def render_safe(spans_doc: dict, val_summary: dict, plan: dict, mode: str) -> str:
    matter = plan.get("matter", {})
    public_slug = plan.get("export", {}).get("public_slug")

    spans = spans_doc.get("spans", []) if spans_doc else []
    counts = collections.Counter(s["category"] for s in spans)
    review_needed = sum(1 for s in spans if s.get("requires_review"))

    val = val_summary or {}
    status = val.get("status") or "unknown"
    residual = val.get("residual_privacy_risk") or "unknown"
    review_required = val.get("review_required", False)
    disposition = val.get("disposition") or "review required before the configured boundary"

    out = []
    out.append("# Privacy Report\n\n")
    out.append("> Sanitized report. No raw values, source paths, alias map, real filenames, "
               "or private matter ids are included. Residual risk is stated explicitly; this "
               "report makes no de-identification guarantee.\n\n")

    out.append(_h("Document"))
    out.append(_kv("public_slug", public_slug or "(unknown)"))
    out.append(_kv("matter_alias", matter.get("matter_alias") or "(none)"))
    out.append(_kv("alias_scope", matter.get("alias_scope")))
    out.append(_kv("privacy_mode", mode))
    out.append("\n")

    out.append(_h("Detected (counts only)"))
    out.append(_kv("match_count", len(spans)))
    out.append(_kv("review_needed", review_needed))
    if counts:
        for cat, n in sorted(counts.items()):
            out.append(f"- {cat}: {n}\n")
    else:
        out.append("- (no detections)\n")
    out.append("\nNote: detection counts are CANDIDATE spans (evidence). Cross-category "
               "overlaps (e.g. an ACH number that also passes Luhn for a card) can collapse "
               "to fewer aliases after replacement; see the sanitized Markdown for the "
               "resolved aliases.\n\n")

    out.append(_h("Residual privacy risk"))
    out.append(_kv("residual_privacy_risk", residual))
    out.append(_kv("review_required", bool(review_required)))
    out.append(_kv("validation_status", status))
    out.append("\n")

    # mode-specific disposition statement
    if mode == "detect_only":
        boundary_statement = ("Mode is detect_only: no sanitized Markdown was produced for "
                              "the safe-to-send zone. Findings are reported only.")
    elif mode == "off":
        boundary_statement = ("Mode is off: any exported Markdown is unredacted. "
                              "Cloud-model use requires explicit confirmation.")
    elif mode == "redact":
        boundary_statement = ("Sanitized Markdown is safe-to-send for the configured boundary "
                              "under redact mode; identifying values were replaced with category labels.")
    else:  # pseudonymize
        boundary_statement = ("Sanitized Markdown is safe-to-send for the configured boundary "
                              "under pseudonymize mode; identifying values were replaced with "
                              "category-specific aliases. Pseudonymization preserves relationships; "
                              "it does not anonymize.")
    out.append(_h("Disposition"))
    out.append(boundary_statement + "\n\n")
    out.append(_kv("verdict", disposition))
    out.append("\n")

    out.append(_h("Known limitations"))
    out.append(_list(KNOWN_LIMITATIONS))
    return "".join(out)


# --- main --------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render private and safe-to-send privacy reports.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--privacy-mode", choices=["off", "detect_only", "redact", "pseudonymize"],
                    default="pseudonymize")
    ap.add_argument("--json", action="store_true",
                    help="Print the PRIVATE report content as JSON. _zone: PRIVATE. Do NOT pipe.")
    args = ap.parse_args(argv)
    mode = args.privacy_mode

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    try:
        spans_path = Path(plan["private"]["sensitive_spans_private"])
        alias_path = Path(plan["private"]["alias_map_local"])
        val_priv = Path(plan["private"]["validation_findings_private"])
        val_safe = Path(plan["export"]["validation_summary"])
        out_priv = Path(plan["private"]["privacy_report_private"])
        out_safe = Path(plan["export"]["privacy_report"])
    except KeyError as e:
        return fail(2, f"plan missing required path: {e}")

    if not spans_path.is_file():
        return fail(2, f"sensitive spans not found (run M4-B first): {spans_path}")

    spans_doc = json.loads(spans_path.read_text(encoding="utf-8"))
    alias_doc = json.loads(alias_path.read_text(encoding="utf-8")) if alias_path.is_file() else {}
    val_findings = json.loads(val_priv.read_text(encoding="utf-8")) if val_priv.is_file() else {}
    val_summary = json.loads(val_safe.read_text(encoding="utf-8")) if val_safe.is_file() else {}

    priv_md = render_private(spans_doc, alias_doc, val_findings, val_summary, plan, mode)
    safe_md = render_safe(spans_doc, val_summary, plan, mode)

    offenders = banned_words_in(safe_md)
    if offenders:
        return fail(3, "BANNED wording in safe privacy report (refused to write): "
                       + ", ".join(offenders))

    out_priv.parent.mkdir(parents=True, exist_ok=True)
    out_priv.write_text(priv_md, encoding="utf-8")
    out_safe.parent.mkdir(parents=True, exist_ok=True)
    out_safe.write_text(safe_md, encoding="utf-8")

    if args.json:
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. Includes alias map and raw values.",
            "private_report_path": str(out_priv),
            "safe_report_path": str(out_safe),
            "private_report_markdown": priv_md,
        }, indent=2) + "\n")
    else:
        residual = (val_summary or {}).get("residual_privacy_risk", "unknown")
        sys.stdout.write(
            f"privacy reports written: PRIVATE -> {out_priv}, SAFE -> {out_safe} "
            f"(mode={mode}, residual_risk={residual})\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
