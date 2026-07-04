#!/usr/bin/env python3
"""
validate_markdown.py - validation safety net (M4-D).

Proves the privacy layer did not leak and the conversion is structurally usable.
This is NOT just structure validation - its primary job is privacy safety.

Reads (PRIVATE):
  - plan.private.raw_markdown
  - plan.private.sensitive_spans_private
  - plan.private.conversion_meta_private
  - plan.private.alias_map_local            (optional; absent in detect_only / off)
Reads (safe-to-send, to inspect it):
  - plan.export.sanitized_markdown          (optional; absent in detect_only)
  - the export tree

Writes:
  - plan.private.validation_findings_private  (detailed: raw excerpts, line refs, diffs)
  - plan.export.validation_summary            (counts / status / residual risk only, scrubbed)

Two distinct events (do not conflate):
  - A DETECTED span's raw value surviving in sanitized output (redact/pseudonymize) is a
    pipeline MALFUNCTION -> hard fail (rc 3), residual_privacy_risk: high. Hard-fail is
    gated on DISTINCTIVE values (emails, >=2-token names, long digit runs, case ids) so a
    short fragment coincidentally reappearing ("page 4567") does not brittle-fail.
  - A remaining PII-like PATTERN never detected by M4-B is a known RECALL limitation ->
    elevate residual risk + review_required, but do NOT hard-fail.

The remaining-pattern scan is intentionally BROADER than M4-B's detector (it does the
bare capitalized-bigram sweep M4-B refused) because here over-flagging only raises a
warning - it never corrupts output.

Never claims "safe" or "anonymous". Uses "safe-to-send for the configured boundary" or
"sanitized", and always reports residual risk honestly.

Stdout policy:
  --json emits PRIVATE output (includes raw excerpts). Carries _zone: PRIVATE. Do NOT
  pipe into cloud-model context, public reports, or safe-to-send artifacts.

Exit codes:
  0  validation complete (passed or passed-with-findings)
  2  usage error / required input missing
  3  FAILED: a detected raw value leaked into safe-to-send (malfunction)
"""

from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import re
import sys
from pathlib import Path

ALIAS_TOKEN_RE = re.compile(r"\[(?:REDACTED_)?[A-Z][A-Z_]*?(?:_\d{3})?\]")
DISTINCTIVE_CATEGORIES = {"COURT_CASE_ID", "CPS_REFERENCE", "POLICE_REPORT_NUMBER",
                          "TRANSACTION_REFERENCE", "ROUTING_NUMBER", "CARD_NUMBER",
                          "ACH_TRACE", "BANK_ACCOUNT"}

# Remaining-pattern scan - intentionally broader/noisier than M4-B.
REMAINING_PATTERNS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"),
    "long_digit_run": re.compile(r"(?<!\d)\d{7,}(?!\d)"),
    "cap_bigram": re.compile(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b"),               # bare sweep
    "title_surname": re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Judge|Hon|Atty|Officer|Det|Sgt)\.?\s+[A-Z][a-z]+\b"),
    "v_caption": re.compile(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\s+v\.?\s+[A-Z][a-z]+"),
    "label_name": re.compile(r"(?i)\b(?:mother|father|petitioner|respondent|plaintiff|defendant|attorney|guardian)\s*[:#]\s*[A-Z][a-z]+"),
}


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


def is_distinctive(span: dict) -> bool:
    raw = span.get("raw_value", "")
    cat = span.get("category", "")
    norm = span.get("normalized_value", raw)
    if "@" in raw:
        return True
    if cat in ("PERSON", "CHILD") and len(raw.split()) >= 2:
        return True
    digits = re.sub(r"\D", "", norm)
    if len(digits) >= 7:
        return True
    if cat in DISTINCTIVE_CATEGORIES and len(re.sub(r"\s", "", raw)) >= 6:
        return True
    return False


def list_export_files(export_base: Path) -> list[Path]:
    if not export_base.exists():
        return []
    return [p for p in export_base.rglob("*") if p.is_file()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate sanitized output for privacy safety and structure.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--privacy-mode", choices=["off", "detect_only", "redact", "pseudonymize"],
                    default="pseudonymize")
    ap.add_argument("--confirm-off-mode", action="store_true",
                    help="Signals the off-mode export was explicitly confirmed (suppresses hard-fail, keeps high risk).")
    ap.add_argument("--json", action="store_true",
                    help="Print PRIVATE findings as JSON (raw excerpts). _zone: PRIVATE. Do NOT pipe to cloud/safe zones.")
    args = ap.parse_args(argv)
    mode = args.privacy_mode

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    try:
        priv = plan["private"]
        exp = plan["export"]
        raw_md_path = Path(priv["raw_markdown"])
        spans_path = Path(priv["sensitive_spans_private"])
        meta_path = Path(priv["conversion_meta_private"])
        findings_priv_path = Path(priv["validation_findings_private"])
        summary_path = Path(exp["validation_summary"])
        sanitized_path = Path(exp["sanitized_markdown"])
        export_base = Path(exp["export_base"])
        public_slug = exp["public_slug"]
    except KeyError as e:
        return fail(2, f"plan missing required path: {e}")

    findings: list[dict] = []           # PRIVATE (may contain raw excerpts)
    risk = "low"

    def bump(level: str):
        nonlocal risk
        order = {"low": 0, "medium": 1, "high": 2}
        if order[level] > order[risk]:
            risk = level

    def add(cls: str, severity: str, detail: str, evidence: str = "", location: str = ""):
        findings.append({"class": cls, "severity": severity, "detail": detail,
                         "evidence": evidence, "location": location})

    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    text_origin = meta.get("text_origin")
    source_path = meta.get("source_path") or ""
    source_name = Path(source_path).name if source_path else ""

    spans = []
    if spans_path.is_file():
        spans = json.loads(spans_path.read_text(encoding="utf-8")).get("spans", [])

    # Alias map (PRIVATE) - read so its real values are a second leak-scan source.
    alias_map_path = Path(priv.get("alias_map_local", ""))
    alias_entries = []
    if alias_map_path and alias_map_path.is_file():
        try:
            alias_entries = json.loads(alias_map_path.read_text(encoding="utf-8")).get("entries", [])
        except Exception:
            add("artifact-zone", "warn", "alias map present but unreadable", location=str(alias_map_path))
    elif mode in ("redact", "pseudonymize") and spans:
        add("alias-map-separation", "warn", "no alias map found for a mode that should produce one", location="")

    # --- class: detect_only must produce no safe-to-send sanitized.md (criterion 8) ---
    if mode == "detect_only":
        if sanitized_path.is_file():
            add("artifact-zone", "error", "detect_only produced a safe-to-send sanitized.md", location=str(sanitized_path))
            bump("high")
        # nothing else to validate against (no safe output by design)

    sanitized = sanitized_path.read_text(encoding="utf-8") if sanitized_path.is_file() else ""
    sanitized_stripped = ALIAS_TOKEN_RE.sub(" ", sanitized)  # remove aliases before scans

    hard_fail = False

    # --- class: raw-fragment leakage (criterion 4) ---
    # A detected span's raw value surviving in sanitized output.
    if mode in ("redact", "pseudonymize", "off") and sanitized:
        leaked_distinctive = 0
        leaked_fragment = 0
        for s in spans:
            raw = s.get("raw_value", "")
            if not raw or raw not in sanitized_stripped:
                continue
            if is_distinctive(s):
                leaked_distinctive += 1
                add("raw-fragment-leakage", "critical",
                    f"distinctive detected {s['category']} value survives in sanitized output",
                    evidence=raw, location=f"line {s.get('line_number')}")
            else:
                leaked_fragment += 1
                add("raw-fragment-leakage", "warn",
                    f"short {s['category']} fragment reappears (may be coincidental)",
                    evidence=raw, location=f"line {s.get('line_number')}")
        # Second source: alias-map real values (distinctive ones, literal survivors).
        seen_raw = {s.get("raw_value", "") for s in spans}
        for e in alias_entries:
            nv = e.get("normalized_value", "")
            if not nv or nv in seen_raw or nv not in sanitized_stripped:
                continue
            digits = re.sub(r"\D", "", nv)
            distinctive = ("@" in nv) or (len(digits) >= 7) or \
                (e.get("category") in ("PERSON", "CHILD") and len(nv.split()) >= 2)
            if distinctive:
                leaked_distinctive += 1
                add("raw-fragment-leakage", "critical",
                    f"distinctive alias-mapped {e.get('category')} value survives in sanitized output",
                    evidence=nv, location="alias-map")

        if leaked_distinctive:
            bump("high")
            # off-mode confirmed export is unredacted BY DESIGN -> high risk, but not a malfunction
            if mode == "off" and args.confirm_off_mode:
                add("mode", "info", "off mode (confirmed): output is unredacted by explicit consent", location="")
            else:
                hard_fail = True
        if leaked_fragment:
            bump("medium")

    # --- class: off-mode is unredacted by design ---
    if mode == "off":
        bump("high")
        add("mode", "warn", "off mode: output carries the document's own PII; review before any cloud-model use", location="")

    # --- class: alias-map separation (criteria 7) ---
    if re.search(r"\[[A-Z][A-Z_]*_\d{3}\]\s*=", sanitized):
        add("alias-map-separation", "critical", "alias->value mapping appears in safe-to-send Markdown", location="")
        bump("high"); hard_fail = True

    # --- class: source-path / filename leakage (criterion 7) ---
    export_files = list_export_files(export_base)
    for f in export_files:
        try:
            txt = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if source_path and source_path in txt:
            add("source-path-leakage", "critical", "source path present in safe-to-send file",
                evidence=source_path, location=str(f)); bump("high"); hard_fail = True
        if source_name and len(source_name) > 4 and source_name in txt:
            add("filename-leakage", "warn", "source filename present in safe-to-send file",
                evidence=source_name, location=str(f)); bump("medium")

    # --- class: artifact-zone validation (criteria 7) ---
    for f in export_files:
        n = f.name.lower()
        if "alias" in n or ".private." in n or n.startswith("manifest.private") or "validation-findings.private" in n:
            add("artifact-zone", "critical", "private artifact present in safe-to-send zone",
                location=str(f)); bump("high"); hard_fail = True

    # --- class: remaining-pattern (criterion 5) - broader than detector, WARN only ---
    remaining = collections.Counter()
    if sanitized:
        for name, pat in REMAINING_PATTERNS.items():
            for m in pat.finditer(sanitized_stripped):
                remaining[name] += 1
                add("remaining-pattern", "warn", f"possible undetected {name}",
                    evidence=m.group(0), location="")
    remaining_total = sum(remaining.values())
    if remaining_total:
        bump("medium")

    # --- class: context-cued PERSON recall gap (criterion 6) ---
    cued_person = sum(1 for s in spans if s.get("category") in ("PERSON", "CHILD")
                      and s.get("detection_method") in ("context_cued", "heuristic"))
    if cued_person:
        add("recall-gap", "info",
            "PERSON/CHILD detection is context-cued; names without cues may be undetected (residual risk, not proof of safety)",
            location="")
        bump("medium")

    # --- class: OCR-risk propagation (criterion 9) ---
    ocr_review_required = False
    if text_origin in ("ocr", "mixed"):
        ocr_review_required = True
        bump("medium")
        add("ocr-risk", "warn", f"text_origin={text_origin}: OCR content requires human verification", location="")
        # verify OCR-page spans carry requires_review
        bad = [s for s in spans if s.get("on_ocr_page") and not s.get("requires_review")]
        if bad:
            add("ocr-risk", "error", f"{len(bad)} OCR-page span(s) not marked requires_review", location="")
            bump("high")

    # --- class: Markdown structure (light) ---
    if sanitized:
        # unbalanced table rows
        for i, line in enumerate(sanitized.splitlines(), start=1):
            if line.strip().startswith("|") and line.count("|") < 2:
                add("structure", "warn", "possibly malformed table row", location=f"line {i}")

    # --- decide status ---
    if hard_fail:
        status = "failed"
        review_required = True
    elif risk in ("medium", "high"):
        status = "needs_review"
        review_required = True
    else:
        status = "sanitized"
        review_required = False

    # On hard fail, record a recommendation BEFORE writing PRIVATE findings so it persists.
    # The recommendation's `location` references sanitized_path (allowed in PRIVATE only).
    if hard_fail:
        add("recommendation", "critical",
            "quarantine sanitized.md; do NOT send to the configured boundary",
            location=str(sanitized_path))

    # --- write PRIVATE findings ---
    findings_doc = {
        "run_id": plan.get("run_id"),
        "public_slug": public_slug,
        "privacy_mode": mode,
        "text_origin": text_origin,
        "status": status,
        "residual_privacy_risk": risk,
        "review_required": review_required,
        "hard_fail": hard_fail,
        "findings": findings,   # may include raw excerpts -> PRIVATE
        "created_at": now_iso(),
        "note": "PRIVATE. Contains raw excerpts. Not safe-to-send.",
    }
    findings_priv_path.parent.mkdir(parents=True, exist_ok=True)
    findings_priv_path.write_text(json.dumps(findings_doc, indent=2) + "\n", encoding="utf-8")

    # --- write SAFE summary (counts only, scrubbed; ALWAYS written even on hard fail) ---
    # Reports must read failed/high status from the summary directly; never infer "unknown".
    sev_counts = collections.Counter(f["class"] for f in findings)
    scrubbed_warnings = sorted({
        f["detail"] for f in findings if f["severity"] in ("warn", "info")
    })  # detail strings are generic (no raw values) by construction
    if status == "failed":
        disposition = "DO NOT SEND; quarantine and review (hard fail)"
    elif status == "sanitized":
        disposition = f"safe-to-send for the configured boundary under {mode}"
    else:
        disposition = "review required before the configured boundary"
    summary = {
        "run_id": plan.get("run_id"),
        "public_slug": public_slug,
        "privacy_mode": mode,
        "status": status,                       # sanitized | needs_review | failed
        "disposition": disposition,
        "residual_privacy_risk": risk,          # low | medium | high
        "review_required": review_required,
        "hard_fail": hard_fail,
        "failure_reason_count": sum(1 for f in findings if f["severity"] == "critical"),
        "raw_value_leaks": sum(1 for f in findings if f["class"] == "raw-fragment-leakage"),
        "possible_remaining_identifier_patterns": remaining_total,
        "ocr_review_required": ocr_review_required,
        "finding_counts_by_class": dict(sorted(sev_counts.items())),
        "scrubbed_warnings": scrubbed_warnings,
        "created_at": now_iso(),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    if args.json:
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. Contains raw excerpts.",
            **findings_doc,
        }, indent=2) + "\n")
    else:
        sys.stdout.write(
            f"status={status} residual_privacy_risk={risk} review_required={review_required} "
            f"raw_value_leaks={summary['raw_value_leaks']} "
            f"remaining_patterns={remaining_total} ocr_review={ocr_review_required} "
            f"-> findings(PRIVATE)={findings_priv_path}\n")

    return 3 if hard_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
