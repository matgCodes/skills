#!/usr/bin/env python3
"""
detect_sensitive_spans.py - rule-based sensitive-span detection (M4-B).

Reads ONLY the PRIVATE artifacts produced by M4-A:
  - plan.private.raw_markdown          (raw Markdown, may carry per-page OCR banners)
  - plan.private.conversion_meta_private (text_origin, ocr_used, ...)

Writes ONLY:
  - plan.private.sensitive_spans_private  (sensitive-spans.private.json, PRIVATE)

It writes NOTHING to the safe-to-send zone. It emits CANDIDATE EVIDENCE only:
no entity resolution, no alias assignment, no numbering. `replacement_hint` is a
bare category token (e.g. "[PERSON]") so M4-C has enough to pseudonymize later.

Detection is split by failure asymmetry (a missed span is a leak; an over-detected
span is merely pseudonymized needlessly):
  - structured categories  -> regex/checksum, high precision AND recall
  - free-text categories   -> context-cued only (titles, labeled fields), never bare
                              capitalization sweeps; lower confidence + review

OCR trust propagates per span: a span on an OCR'd page (or in an OCR'd document)
is downgraded one confidence level and flagged requires_review.

Stdout policy:
  --json emits PRIVATE output: it includes raw_value and surrounding context for
  every span. Do NOT pipe --json output into cloud-model context, a public report,
  or any safe-to-send artifact. Non-JSON stdout prints COUNTS ONLY (no raw values).
  The on-disk findings file is PRIVATE (self-marked by .private.json suffix and
  PRIVATE-zone location). The `_zone` marker on --json is a convenience for
  downstream refusal; it does NOT replace the storage boundary (private location,
  .private.json suffix, strict sync guard, no safe-to-send writes, no cloud piping).

Exit codes:
  0  detection complete (including the valid no-spans case)
  2  usage error / required input file missing
  3  unexpected detection error
"""

from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

DETECTOR_VERSION = "m4-b/v1"

# --- confidence model (pure function of detection_method + OCR) ----------------

LEVELS = ["low", "medium", "high"]
METHOD_BASE = {
    "regex_anchored": "high",       # self-identifying pattern (email, phone)
    "checksum_validated": "high",   # card passed Luhn / routing passed ABA
    "labeled_field": "high",        # value pulled from an explicit label
    "context_cued": "medium",       # free-text value near a strong cue
    "heuristic": "low",             # weaker free-text signal
    "regex_unvalidated": "low",     # right shape, failed checksum (kept as candidate)
}


def _downgrade(level: str) -> str:
    return LEVELS[max(0, LEVELS.index(level) - 1)]


def confidence_for(method: str, on_ocr_page: bool) -> str:
    base = METHOD_BASE[method]
    return _downgrade(base) if on_ocr_page else base


def requires_review_for(confidence: str, on_ocr_page: bool) -> bool:
    # High confidence only survives on a non-OCR page with a strong method.
    return on_ocr_page or confidence != "high"


# --- checksums -----------------------------------------------------------------

def luhn_ok(num: str) -> bool:
    digits = [int(c) for c in num if c.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    total, parity = 0, len(digits) % 2
    for i, d in enumerate(digits):
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def aba_ok(num: str) -> bool:
    d = [int(c) for c in num if c.isdigit()]
    if len(d) != 9:
        return False
    checksum = (3 * (d[0] + d[3] + d[6]) + 7 * (d[1] + d[4] + d[7]) + (d[2] + d[5] + d[8]))
    return checksum % 10 == 0


# --- normalization -------------------------------------------------------------

def normalize(value: str, kind: str) -> str:
    if kind == "digits":
        return re.sub(r"\D", "", value)
    if kind == "lower":
        return value.lower().strip()
    if kind == "ref":
        return re.sub(r"\s", "", value).upper()
    if kind == "collapse":
        return re.sub(r"\s+", " ", value).strip()
    return value.strip()


# --- rules ---------------------------------------------------------------------

@dataclass
class Rule:
    category: str
    pattern: re.Pattern
    method: str
    group: int = 0
    norm: str = "none"
    checksum: Optional[str] = None          # 'luhn' | 'aba' | None
    drop_on_checksum_fail: bool = False     # routing: drop noisy 9-digit non-ABA


# Name fragment used by free-text PERSON/CHILD/JUDGE rules. Supports:
#   Title-Case  - "John Doe"
#   ALL-CAPS    - "MATHEW GARCIA"  (CA court minute orders use this)
#   Initials    - "B. WILLIAMS"
# 1-4 word parts. Negative lookahead blocks "VS"/"vs"/"V." from being consumed
# as a name part so caption parties stay separable. M6 first-real-doc trial
# (a CA Superior Court DV order) caught the original Title-Case-only patterns
# missing every party name; this fragment was added in response.
_NAME = (r"(?:(?!VS\b|vs\b|V\.\s)(?:[A-Z]{2,}|[A-Z][a-zA-Z.'-]+|[A-Z]\.))"
         r"(?:\s+(?!VS\b|vs\b|V\.\s)(?:[A-Z]{2,}|[A-Z][a-zA-Z.'-]+|[A-Z]\.)){0,3}")

# Ordered: structured/labeled (high) BEFORE free-text (lower) so that when two
# rules hit the SAME span the higher-confidence one is kept (see dedupe below).
# Cross-category overlaps are intentionally ALL emitted - candidate evidence;
# M4-C / the reviewer resolve which category wins. Never silently drop a category.
RULES: list[Rule] = [
    # --- structured, self-identifying ---
    Rule("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "regex_anchored", 0, "lower"),
    Rule("PHONE", re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"),
         "regex_anchored", 0, "digits"),

    # --- labeled financial / legal (explicit label -> high) ---
    Rule("BANK_ACCOUNT",
         re.compile(r"(?i)\b(?:account|acct)\.?\s*(?:no\.?|number|#|ending(?:\s+in)?)\s*[:#]?\s*(\d{4,17})\b"),
         "labeled_field", 1, "digits"),
    Rule("BANK_ACCOUNT", re.compile(r"(?i)\bending\s+(?:in\s+)?(\d{4})\b"), "context_cued", 1, "digits"),
    Rule("ROUTING_NUMBER",
         re.compile(r"(?i)\b(?:routing|aba|rtn)\s*(?:no\.?|number|#)?\s*[:#]?\s*(\d{9})\b"),
         "labeled_field", 1, "digits"),
    Rule("ROUTING_NUMBER", re.compile(r"(?<!\d)(\d{9})(?!\d)"), "checksum_validated", 1, "digits",
         checksum="aba", drop_on_checksum_fail=True),
    Rule("CARD_NUMBER",
         re.compile(r"(?i)\b(?:card|pan|visa|mastercard|amex)\s*(?:no\.?|number|#|ending)?\s*[:#]?\s*((?:\d[ -]?){12,19}\d)"),
         "labeled_field", 1, "digits", checksum="luhn"),
    Rule("CARD_NUMBER", re.compile(r"(?<!\d)((?:\d[ -]?){12,18}\d)(?!\d)"), "checksum_validated", 1, "digits",
         checksum="luhn", drop_on_checksum_fail=False),
    Rule("ACH_TRACE",
         re.compile(r"(?i)\b(?:ach\s*trace|trace)\s*(?:no\.?|number|#)?\s*[:#]?\s*([0-9]{6,})\b"),
         "labeled_field", 1, "digits"),
    Rule("ZELLE_RECIPIENT",
         re.compile(r"(?i)\bzelle\s*(?:payment\s*)?(?:to|recipient|from)?\s*[:#]?\s*([A-Za-z0-9.@+_-][A-Za-z0-9 .@+_-]{2,40})"),
         "context_cued", 1, "collapse"),
    Rule("TRANSACTION_REFERENCE",
         re.compile(r"(?i)\b(?:transaction|txn|confirmation)\s*(?:reference|ref|id|no\.?|number|#)?\s*[:#]\s*([A-Z0-9][A-Z0-9-]{3,})"),
         "labeled_field", 1, "ref"),

    # --- labeled legal identifiers ---
    Rule("COURT_CASE_ID",
         re.compile(r"(?i)\b(?:case|cause)\s*(?:no\.?|number|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{3,})"),
         "labeled_field", 1, "ref"),
    Rule("COURT_CASE_ID", re.compile(r"\b(\d{2}[A-Z]{1,2}\d{5,6})\b"), "regex_anchored", 1, "ref"),
    Rule("POLICE_REPORT_NUMBER",
         re.compile(r"(?i)\b(?:police\s+report|report|incident)\s*(?:no\.?|number|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{2,})"),
         "labeled_field", 1, "ref"),
    Rule("CPS_REFERENCE",
         re.compile(r"(?i)\bcps\s*(?:ref(?:erence)?|case|no\.?|#)?\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{2,})"),
         "labeled_field", 1, "ref"),
    Rule("DATE_OF_BIRTH",
         re.compile(r"(?i)\b(?:date\s+of\s+birth|d\.?o\.?b\.?|born(?:\s+on)?)\s*[:#]?\s*"
                    r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4})"),
         "labeled_field", 1, "collapse"),

    # --- free-text: context-cued ONLY (never bare capitalization) ---
    # PERSON: label BEFORE name. Includes Tier-1 roles + court personnel
    # (clerk/bailiff/reporter) and moving/responding/protected party variants.
    Rule("PERSON",
         re.compile(rf"(?i)\b(?:petitioner|respondent|plaintiff|defendant|"
                    rf"mother|father|parent|guardian|attorney|counsel|"
                    rf"witness|declarant|party|parties|clerk|bailiff|"
                    rf"reporter|moving\s+party|responding\s+party|"
                    rf"protected\s+party)\s*[:#]\s+({_NAME})"),
         "context_cued", 1, "collapse"),
    # PERSON: name BEFORE label (CA minute-order pattern: "NAME, PETITIONER").
    Rule("PERSON",
         re.compile(rf"\b({_NAME})\s*,\s*(?:PETITIONER|RESPONDENT|PLAINTIFF|"
                    rf"DEFENDANT|MOVING\s+PARTY|RESPONDING\s+PARTY|"
                    rf"PROTECTED\s+PARTY)\b"),
         "context_cued", 1, "collapse"),
    # PERSON: "By ROLE NAME" prefix (no colon required).
    Rule("PERSON",
         re.compile(rf"(?i)\bby\s+(?:respondent|petitioner|moving\s+party|responding\s+party)\s+({_NAME})"),
         "context_cued", 1, "collapse"),
    # PERSON: non-judicial title + name. Judge/Hon/Honorable belong to JUDGE_NAME.
    Rule("PERSON",
         re.compile(rf"\b(?:Mr|Mrs|Ms|Miss|Dr|Atty|Attorney|"
                    rf"Det|Detective|Officer|Sgt|Lt|Capt|Cmdr)\.?\s+({_NAME})"),
         "context_cued", 1, "collapse"),
    # PERSON: caption with v. / vs / VS. Captures the whole caption as one
    # span; entity-resolution splitting into two named spans is v2 scope.
    Rule("PERSON",
         re.compile(rf"\b({_NAME})\s+(?:v\.?|vs\.?|VS\.?)\s+({_NAME})\b"),
         "context_cued", 0, "collapse"),
    # JUDGE_NAME: own category (M6 split-out from PERSON for distinct alias).
    # Matches "Judge:", "Commissioner:", "Judge / Commissioner:", "Hon.", etc.
    Rule("JUDGE_NAME",
         re.compile(rf"\b(?:Judge(?:\s*/\s*Commissioner)?|Commissioner|Hon|Honorable)"
                    rf"\.?\s*[:#]?\s+({_NAME})"),
         "labeled_field", 1, "collapse"),
    # CHILD: label + name.
    Rule("CHILD",
         re.compile(rf"(?i)\b(?:minor\s+child(?:ren)?|minor|child|son|daughter)\s*[:#]\s*({_NAME})"),
         "context_cued", 1, "collapse"),
    # CHILD: "minor child Name" without colon.
    Rule("CHILD",
         re.compile(rf"(?i)\bminor\s+child(?:ren)?\s+(?:is\s+|named\s+)?({_NAME})"),
         "heuristic", 1, "collapse"),
    Rule("ADDRESS",
         re.compile(r"(?i)\baddress\s*[:#]\s*(.+\S)"), "labeled_field", 1, "collapse"),
    Rule("ADDRESS",
         re.compile(r"\b(\d{1,6}\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*\s+"
                    r"(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Ln|Lane|Dr|Drive|Ct|Court|"
                    r"Way|Pl|Place|Ter|Terrace|Cir|Circle))\.?\b"),
         "context_cued", 1, "collapse"),
]

CATEGORIES = sorted({r.category for r in RULES})
BANNER_RE = re.compile(r"<!--\s*page\s+(\d+):\s*(OCR(?:\s+failed)?|embedded)\s*-->", re.I)
CONTEXT_WINDOW = 40


# --- detection -----------------------------------------------------------------

_CONF_RANK = {"low": 0, "medium": 1, "high": 2}


def _better(a: dict, b: dict) -> dict:
    """Prefer higher confidence, then the longer span."""
    if _CONF_RANK[a["confidence"]] != _CONF_RANK[b["confidence"]]:
        return a if _CONF_RANK[a["confidence"]] > _CONF_RANK[b["confidence"]] else b
    la = a["span_end"] - a["span_start"]
    lb = b["span_end"] - b["span_start"]
    return a if la >= lb else b


def _merge_same_category_overlaps(spans: list[dict]) -> list[dict]:
    """Collapse overlapping spans of the SAME category on the SAME line.

    Two rules (e.g. a labeled-field rule and an unlabeled checksum rule) can match
    the same underlying value with slightly different boundaries; that is one
    identifier, not two. Distinct values (different lines or non-overlapping ranges)
    and cross-category overlaps are preserved - the latter are candidate evidence.
    """
    out: list[dict] = []
    for s in sorted(spans, key=lambda x: (x["category"], x["line_number"], x["span_start"])):
        for i, kept in enumerate(out):
            if (kept["category"] == s["category"]
                    and kept["line_number"] == s["line_number"]
                    and max(kept["span_start"], s["span_start"]) < min(kept["span_end"], s["span_end"])):
                out[i] = _better(kept, s)
                break
        else:
            out.append(s)
    return out


def detect(raw_md: str, doc_default_ocr: bool) -> list[dict]:
    spans: list[dict] = []
    seen: set[tuple] = set()  # (category, line_no, vstart, vend) -> dedupe identical spans
    current_on_ocr: Optional[bool] = None
    current_page: Optional[int] = None
    next_id = 1

    for line_no, line in enumerate(raw_md.splitlines(), start=1):
        banner = BANNER_RE.search(line)
        if banner:
            current_page = int(banner.group(1))
            current_on_ocr = banner.group(2).lower().startswith("ocr")
            continue  # banner lines carry no PII

        on_ocr = current_on_ocr if current_on_ocr is not None else doc_default_ocr

        for rule in RULES:
            for m in rule.pattern.finditer(line):
                try:
                    value = m.group(rule.group)
                except IndexError:
                    value = None
                if not value or not value.strip():
                    continue

                method = rule.method
                if rule.checksum:
                    digits = re.sub(r"\D", "", value)
                    ok = luhn_ok(digits) if rule.checksum == "luhn" else aba_ok(digits)
                    if ok:
                        method = "checksum_validated"
                    elif rule.drop_on_checksum_fail:
                        continue
                    else:
                        method = "regex_unvalidated"

                vstart, vend = m.start(rule.group), m.end(rule.group)
                key = (rule.category, line_no, vstart, vend)
                if key in seen:
                    continue
                seen.add(key)

                conf = confidence_for(method, on_ocr)
                spans.append({
                    "id": f"span-{next_id:04d}",
                    "category": rule.category,
                    "raw_value": value,
                    "normalized_value": normalize(value, rule.norm),
                    "line_number": line_no,
                    "page_number": current_page,
                    "span_start": vstart,
                    "span_end": vend,
                    "context_before": line[max(0, vstart - CONTEXT_WINDOW):vstart],
                    "context_after": line[vend:vend + CONTEXT_WINDOW],
                    "confidence": conf,
                    "text_origin": "ocr" if on_ocr else "embedded_text",
                    "on_ocr_page": on_ocr,
                    "requires_review": requires_review_for(conf, on_ocr),
                    "detection_method": method,
                    "replacement_hint": f"[{rule.category}]",  # NOT an alias; M4-C numbers it
                })
                next_id += 1

    # Collapse same-category overlaps, then re-id in document order.
    merged = _merge_same_category_overlaps(spans)
    merged.sort(key=lambda s: (s["line_number"], s["span_start"]))
    for i, s in enumerate(merged, start=1):
        s["id"] = f"span-{i:04d}"
    return merged


# --- io ------------------------------------------------------------------------

def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Detect candidate sensitive spans in raw Markdown (PRIVATE).")
    ap.add_argument("--plan", required=True, help="manifest.private.json from resolve_workspace.py.")
    ap.add_argument("--json", action="store_true",
                    help="Print findings as JSON to stdout. PRIVATE OUTPUT: includes raw_value + "
                         "context. Do NOT pipe into cloud-model context, public reports, or "
                         "safe-to-send artifacts.")
    args = ap.parse_args(argv)

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    try:
        raw_md_path = Path(plan["private"]["raw_markdown"])
        meta_path = Path(plan["private"]["conversion_meta_private"])
        out_path = Path(plan["private"]["sensitive_spans_private"])
    except KeyError as e:
        return fail(2, f"plan missing required PRIVATE path: {e}")

    if not raw_md_path.is_file():
        return fail(2, f"raw markdown not found (run M4-A first): {raw_md_path}")
    if not meta_path.is_file():
        return fail(2, f"conversion meta not found (run M4-A first): {meta_path}")

    try:
        raw_md = raw_md_path.read_text(encoding="utf-8", errors="replace")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read PRIVATE inputs: {e}")

    text_origin = meta.get("text_origin")
    doc_default_ocr = text_origin == "ocr"  # mixed PDFs are governed per-banner

    try:
        spans = detect(raw_md, doc_default_ocr)
    except Exception as e:  # pragma: no cover - defensive
        return fail(3, f"unexpected detection error: {e}")

    counts = collections.Counter(s["category"] for s in spans)
    findings = {
        "run_id": plan.get("run_id"),
        "public_slug": plan.get("export", {}).get("public_slug"),
        "source_file_type": meta.get("source_file_type"),
        "text_origin": text_origin,
        "ocr_used": meta.get("ocr_used"),
        "detector": "detect_sensitive_spans",
        "detector_version": DETECTOR_VERSION,
        "categories_scanned": CATEGORIES,
        "status": "spans_found" if spans else "no_spans",  # both are success (criterion 9)
        "match_count": len(spans),
        "counts": dict(sorted(counts.items())),
        "requires_review_count": sum(1 for s in spans if s["requires_review"]),
        "spans": spans,
        "created_at": now_iso(),
    }

    # Always write a valid PRIVATE findings file - even with zero spans.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(findings, indent=2) + "\n", encoding="utf-8")

    if args.json:
        # PRIVATE output (raw values + context). Wrap with zone marker for refusal.
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. "
                        "Contains raw sensitive values and surrounding context.",
            **findings,
        }, indent=2) + "\n")
    else:
        # COUNTS ONLY on plain stdout - never raw values.
        summary = " ".join(f"{k}={v}" for k, v in findings["counts"].items()) or "(none)"
        sys.stdout.write(
            f"{findings['match_count']} candidate spans, {len(counts)} categories "
            f"[{summary}], review_needed={findings['requires_review_count']} "
            f"-> {out_path} (PRIVATE)\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
