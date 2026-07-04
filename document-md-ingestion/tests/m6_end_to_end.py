#!/usr/bin/env python3
"""
m6_end_to_end.py - Milestone 6 operator chain dry run.

Exercises the FULL operator sequence on synthetic fixtures (all values are fake):

    resolve_workspace -> convert_document -> detect_sensitive_spans ->
    sanitize_markdown -> validate_markdown -> build_conversion_report ->
    build_privacy_report

Cases:
    1. CLEAN       (pseudonymize)  -> expect pass / medium residual risk
    2. PLANTED     (pseudonymize)  -> expect validation failed / high; leak absent from safe reports
    3. DETECT_ONLY                 -> no safe-to-send sanitized.md
    4. OFF_CONFIRM                 -> high residual risk; rc 0 (consent, not malfunction)
    5. OCR                         -> OCR confidence/review propagates through reports
    6. MATTER x2                   -> matter alias stable across runs; deterministic numbering

Each case asserts the relevant M6 criteria. Final stdout report lists artifact
CLASSES produced (not raw private values).

Usage:
    python3 tests/m6_end_to_end.py [--keep PATH] [--cleanup]

By default the workspace is created in /tmp and KEPT so reviewers can inspect.
Pass --cleanup to remove it after the run.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Optional

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"

# Banned wording (must not appear in any safe-to-send file)
BANNED_RX = [
    r"\banonymous\b",
    r"\banonymi[sz]ed\b",
    r"guaranteed\s+priv",
    r"fully\s+saniti[sz]ed",
]

# Raw PII fragments that must NOT appear anywhere in the safe-to-send tree.
# Use full DISTINCTIVE values - short numeric fragments like "555" or "4567"
# collide with timestamps/hashes and produce false-positive leak reports.
PII_FRAGMENTS = [
    "John Doe", "Jane Roe", "Baby Doe", "Sam Smith", "Pat Taylor",
    "john.doe@example.com", "jane.roe@example.com", "example.com",
    "(555) 123-4567",
    "24P000564", "TXN-ABC-12345", "PR-2026-0001", "CPS-99887",
    "021000021123456", "000123456789", "4111 1111 1111 1111", "011000015",
    "Main Street",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.stderr.write(f"COMMAND FAILED ({r.returncode}): {' '.join(cmd)}\n{r.stderr}\n")
    return r


def jload(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_fixture(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


FIXTURE_BODY = """Custody matter synthetic fixture. All values are fake.

Parties: John Doe v. Jane Roe
Petitioner: John Doe
Mother: Jane Roe
Attorney: Mr. Sam Smith
Judge: Hon. Pat Taylor
minor child: Baby Doe
Email: john.doe@example.com
Phone: (555) 123-4567
Address: 123 Main Street
DOB: 01/02/1990
Case No.: 24P000564
Police Report #: PR-2026-0001
CPS reference: CPS-99887
Account ending 4567
Account number: 000123456789
Routing number: 011000015
Card number: 4111 1111 1111 1111
ACH trace: 021000021123456
Zelle to: jane.roe@example.com
Transaction reference: TXN-ABC-12345
"""


def resolve(source: Path, run_id: str, priv: Path, out: Path, matter_id: Optional[str] = None) -> Path:
    cmd = [sys.executable, str(SCRIPTS / "resolve_workspace.py"),
           "--source", str(source), "--private-root", str(priv),
           "--output-root", str(out), "--run-id", run_id, "--json"]
    if matter_id:
        cmd += ["--matter-id", matter_id]
    r = run(cmd)
    plan = json.loads(r.stdout)
    return Path(plan["private"]["manifest_private"])


def chain_run(source: Path, plan_path: Path, mode: str, confirm_off: bool = False) -> dict:
    """Run convert -> detect -> sanitize -> validate -> reports. Return per-step rc."""
    rcs = {}
    rcs["convert"] = run([sys.executable, str(SCRIPTS / "convert_document.py"),
                          "--source", str(source), "--plan", str(plan_path)],
                         check=False).returncode
    rcs["detect"] = run([sys.executable, str(SCRIPTS / "detect_sensitive_spans.py"),
                         "--plan", str(plan_path)], check=False).returncode
    san_cmd = [sys.executable, str(SCRIPTS / "sanitize_markdown.py"),
               "--plan", str(plan_path), "--privacy-mode", mode]
    if confirm_off:
        san_cmd.append("--confirm-off-mode")
    rcs["sanitize"] = run(san_cmd, check=False).returncode
    val_cmd = [sys.executable, str(SCRIPTS / "validate_markdown.py"),
               "--plan", str(plan_path), "--privacy-mode", mode]
    if confirm_off:
        val_cmd.append("--confirm-off-mode")
    rcs["validate"] = run(val_cmd, check=False).returncode
    rcs["conv_report"] = run([sys.executable, str(SCRIPTS / "build_conversion_report.py"),
                              "--plan", str(plan_path)], check=False).returncode
    rcs["priv_report"] = run([sys.executable, str(SCRIPTS / "build_privacy_report.py"),
                              "--plan", str(plan_path), "--privacy-mode", mode],
                             check=False).returncode
    return rcs


# ---------------------------------------------------------------------------
# Assertion helpers (M6 criteria)
# ---------------------------------------------------------------------------

def assert_private_under_root(plan: dict, priv_root: Path, errs: list[str]) -> None:
    """Criterion 2: every PRIVATE artifact path is under the private root.
    Both sides are resolved (macOS prefixes /var/folders -> /private/var/folders)."""
    root_resolved = priv_root.resolve()
    for k, v in plan["private"].items():
        if k == "dirs":
            continue
        if not isinstance(v, str):
            continue
        try:
            Path(v).resolve().relative_to(root_resolved)
        except ValueError:
            errs.append(f"PRIVATE leak: {k} -> {v} outside {root_resolved}")


def assert_no_pii_in_safe(export_base: Path, errs: list[str],
                          extra_fragments: list[str] = None,
                          exclude_names: set[str] = None) -> None:
    """Criterion 3: no raw fake PII in any safe-to-send file.
    `exclude_names` skips named files (e.g. a deliberately-polluted sanitized.md
    in the planted-leak case)."""
    frags = PII_FRAGMENTS + (extra_fragments or [])
    exclude = exclude_names or set()
    if not export_base.exists():
        return
    for f in export_base.rglob("*"):
        if not f.is_file():
            continue
        if f.name in exclude:
            continue
        try:
            txt = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for frag in frags:
            if frag in txt:
                errs.append(f"PII leak: {frag!r} in {f.relative_to(export_base)}")
                break


def assert_no_private_artifacts_in_safe(export_base: Path, errs: list[str]) -> None:
    """Criterion 3: no .private., no alias map, no manifest.private in safe tree."""
    if not export_base.exists():
        return
    bad = [f for f in export_base.rglob("*") if f.is_file() and (
        ".private." in f.name or "alias-map" in f.name or
        f.name.startswith("manifest.private"))]
    for b in bad:
        errs.append(f"PRIVATE artifact in safe zone: {b}")


def assert_no_banned_wording(export_base: Path, errs: list[str]) -> None:
    """Criterion 11: no banned guarantee language in any safe-to-send file."""
    import re
    if not export_base.exists():
        return
    for f in export_base.rglob("*.md"):
        try:
            txt = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for rx in BANNED_RX:
            if re.search(rx, txt, flags=re.IGNORECASE):
                errs.append(f"banned wording {rx!r} in {f.relative_to(export_base)}")
        # bare "safe " (not safe-to-send) - allow inside fenced code or markers
        if re.search(r"(?i)\bsafe\b(?!-to-send)", txt):
            errs.append(f"bare 'safe' (not 'safe-to-send') in {f.relative_to(export_base)}")


def artifact_classes(plan: dict) -> dict:
    """Return which artifact classes exist on disk, scrubbed of values."""
    classes = {"private": [], "safe_to_send": []}
    for k, v in plan["private"].items():
        if k == "dirs" or not isinstance(v, str):
            continue
        if Path(v).is_file():
            classes["private"].append(k)
    for k, v in plan["export"].items():
        if k == "dirs" or not isinstance(v, str):
            continue
        if Path(v).is_file():
            classes["safe_to_send"].append(k)
    return classes


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------

def case_clean(tmp: Path) -> dict:
    src = tmp / "src" / "matter-clean.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    write_fixture(src, FIXTURE_BODY)
    plan_p = resolve(src, "CLEAN", tmp / "priv", tmp / "out")
    rcs = chain_run(src, plan_p, "pseudonymize")
    plan = jload(plan_p)
    errs = []
    # All chain steps must succeed (criterion 1)
    for k, v in rcs.items():
        if v != 0:
            errs.append(f"step {k} returned {v}")
    # Validation status
    val_summary = jload(Path(plan["export"]["validation_summary"]))
    if val_summary["status"] == "failed":
        errs.append("clean run reports failed")
    if val_summary["residual_privacy_risk"] not in ("low", "medium"):
        errs.append(f"clean run risk={val_summary['residual_privacy_risk']} (expected low/medium)")
    # Sanitized exists; canonical optional
    if not Path(plan["export"]["sanitized_markdown"]).is_file():
        errs.append("missing sanitized.md")
    assert_private_under_root(plan, tmp / "priv", errs)
    assert_no_pii_in_safe(Path(plan["export"]["export_base"]), errs, extra_fragments=["matter-clean"])
    assert_no_private_artifacts_in_safe(Path(plan["export"]["export_base"]), errs)
    assert_no_banned_wording(Path(plan["export"]["export_base"]), errs)
    return {"name": "CLEAN (pseudonymize)", "plan": plan_p, "rcs": rcs,
            "status": val_summary["status"], "risk": val_summary["residual_privacy_risk"],
            "errors": errs, "classes": artifact_classes(plan)}


def case_planted_leak(tmp: Path) -> dict:
    src = tmp / "src" / "matter-leak.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    write_fixture(src, FIXTURE_BODY)
    plan_p = resolve(src, "LEAK", tmp / "priv", tmp / "out")
    rcs = chain_run(src, plan_p, "pseudonymize")
    plan = jload(plan_p)
    # Plant a distinctive leaked value into the sanitized output, then re-validate + re-report.
    san = Path(plan["export"]["sanitized_markdown"])
    san.write_text(san.read_text(encoding="utf-8") +
                   "\n<!-- planted leak -->\nLeftover: john.doe@example.com\n",
                   encoding="utf-8")
    rcs["validate_after_leak"] = run([sys.executable, str(SCRIPTS / "validate_markdown.py"),
                                       "--plan", str(plan_p), "--privacy-mode", "pseudonymize"],
                                     check=False).returncode
    rcs["conv_report_after_leak"] = run([sys.executable, str(SCRIPTS / "build_conversion_report.py"),
                                          "--plan", str(plan_p)], check=False).returncode
    rcs["priv_report_after_leak"] = run([sys.executable, str(SCRIPTS / "build_privacy_report.py"),
                                          "--plan", str(plan_p), "--privacy-mode", "pseudonymize"],
                                        check=False).returncode
    errs = []
    val = jload(Path(plan["export"]["validation_summary"]))
    if val["status"] != "failed":
        errs.append(f"planted leak status={val['status']} (expected failed)")
    if val["residual_privacy_risk"] != "high":
        errs.append(f"planted leak risk={val['residual_privacy_risk']} (expected high)")
    if not val.get("hard_fail"):
        errs.append("planted leak hard_fail not set")
    if val.get("failure_reason_count", 0) < 1:
        errs.append("planted leak failure_reason_count == 0")
    # leak must NOT appear in safe reports / summary
    for path_key in ("conversion_report", "privacy_report", "validation_summary"):
        p = Path(plan["export"][path_key])
        if p.is_file() and "john.doe@example.com" in p.read_text(encoding="utf-8", errors="ignore"):
            errs.append(f"leaked value present in safe {path_key}")
    # leak IS expected in sanitized.md (we planted it) and in PRIVATE findings
    priv_findings = Path(plan["private"]["validation_findings_private"])
    if "john.doe@example.com" not in priv_findings.read_text(encoding="utf-8", errors="ignore"):
        errs.append("planted leak missing from PRIVATE findings (expected to be captured there)")
    assert_private_under_root(plan, tmp / "priv", errs)
    # NOTE: sanitized.md was deliberately polluted to test the validator - skip it
    # in the global tree scan. The per-key checks above already confirm the safe
    # REPORTS and validation_summary do not echo the leaked value.
    san_name = Path(plan["export"]["sanitized_markdown"]).name
    assert_no_pii_in_safe(Path(plan["export"]["export_base"]), errs,
                          extra_fragments=["matter-leak"],
                          exclude_names={san_name})
    assert_no_private_artifacts_in_safe(Path(plan["export"]["export_base"]), errs)
    assert_no_banned_wording(Path(plan["export"]["export_base"]), errs)
    return {"name": "PLANTED LEAK (pseudonymize)", "plan": plan_p, "rcs": rcs,
            "status": val["status"], "risk": val["residual_privacy_risk"],
            "failure_reason_count": val.get("failure_reason_count"),
            "errors": errs, "classes": artifact_classes(plan)}


def case_detect_only(tmp: Path) -> dict:
    src = tmp / "src" / "matter-detectonly.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    write_fixture(src, FIXTURE_BODY)
    plan_p = resolve(src, "DETECTONLY", tmp / "priv", tmp / "out")
    rcs = chain_run(src, plan_p, "detect_only")
    plan = jload(plan_p)
    errs = []
    if Path(plan["export"]["sanitized_markdown"]).exists():
        errs.append("detect_only produced sanitized.md in safe zone")
    val = jload(Path(plan["export"]["validation_summary"]))
    return {"name": "DETECT_ONLY", "plan": plan_p, "rcs": rcs,
            "status": val["status"], "risk": val["residual_privacy_risk"],
            "errors": errs, "classes": artifact_classes(plan)}


def case_off_confirmed(tmp: Path) -> dict:
    src = tmp / "src" / "matter-off.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    write_fixture(src, FIXTURE_BODY)
    plan_p = resolve(src, "OFFC", tmp / "priv", tmp / "out")
    rcs = chain_run(src, plan_p, "off", confirm_off=True)
    plan = jload(plan_p)
    errs = []
    val = jload(Path(plan["export"]["validation_summary"]))
    if val["status"] == "failed":
        errs.append("off-confirmed marked failed (should be needs_review/high)")
    if val["residual_privacy_risk"] != "high":
        errs.append(f"off-confirmed risk={val['residual_privacy_risk']} (expected high)")
    if not val["review_required"]:
        errs.append("off-confirmed review_required is False")
    if rcs["validate"] != 0:
        errs.append(f"off-confirmed validate rc={rcs['validate']} (expected 0)")
    # off mode legitimately contains the doc's own PII; we don't assert no-PII here.
    assert_no_private_artifacts_in_safe(Path(plan["export"]["export_base"]), errs)
    return {"name": "OFF_CONFIRMED", "plan": plan_p, "rcs": rcs,
            "status": val["status"], "risk": val["residual_privacy_risk"],
            "errors": errs, "classes": artifact_classes(plan)}


def case_ocr(tmp: Path) -> dict:
    # Hand-craft an OCR raw_md + conversion meta so we exercise the OCR-propagation path
    # without depending on a real scanned PDF.
    src = tmp / "src" / "matter-ocr.pdf"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("(synthetic placeholder)", encoding="utf-8")
    plan_p = resolve(src, "OCR", tmp / "priv", tmp / "out")
    plan = jload(plan_p)
    raw = Path(plan["private"]["raw_markdown"])
    meta = Path(plan["private"]["conversion_meta_private"])
    raw.parent.mkdir(parents=True, exist_ok=True)
    meta.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("<!-- page 1: OCR -->\nEmail: ocr@example.com\nCase No.: 24P000564\n",
                   encoding="utf-8")
    meta.write_text(json.dumps({
        "source_path": "", "source_file_type": "pdf",
        "converter_name": "pdftotext+tesseract", "converter_version": "synthetic",
        "conversion_mode": "cli", "text_origin": "ocr", "ocr_used": True,
        "ocr_pages": [1], "confidence": "medium", "requires_review": True,
        "conversion_status": "needs_review", "known_conversion_warnings": [],
        "output_raw_markdown_path": str(raw), "created_at": "synthetic"
    }) + "\n", encoding="utf-8")
    rcs = {}
    rcs["detect"] = run([sys.executable, str(SCRIPTS / "detect_sensitive_spans.py"),
                         "--plan", str(plan_p)], check=False).returncode
    rcs["sanitize"] = run([sys.executable, str(SCRIPTS / "sanitize_markdown.py"),
                           "--plan", str(plan_p), "--privacy-mode", "pseudonymize"],
                          check=False).returncode
    rcs["validate"] = run([sys.executable, str(SCRIPTS / "validate_markdown.py"),
                           "--plan", str(plan_p), "--privacy-mode", "pseudonymize"],
                          check=False).returncode
    rcs["conv_report"] = run([sys.executable, str(SCRIPTS / "build_conversion_report.py"),
                              "--plan", str(plan_p)], check=False).returncode
    rcs["priv_report"] = run([sys.executable, str(SCRIPTS / "build_privacy_report.py"),
                              "--plan", str(plan_p), "--privacy-mode", "pseudonymize"],
                             check=False).returncode
    plan = jload(plan_p)
    errs = []
    val = jload(Path(plan["export"]["validation_summary"]))
    if not val["ocr_review_required"]:
        errs.append("OCR run did not set ocr_review_required")
    if val["residual_privacy_risk"] not in ("medium", "high"):
        errs.append(f"OCR risk={val['residual_privacy_risk']}")
    cr = Path(plan["export"]["conversion_report"]).read_text(encoding="utf-8")
    if "ocr" not in cr.lower():
        errs.append("OCR not mentioned in safe conversion report")
    return {"name": "OCR (synthetic)", "plan": plan_p, "rcs": rcs,
            "status": val["status"], "risk": val["residual_privacy_risk"],
            "errors": errs, "classes": artifact_classes(plan)}


def case_matter(tmp: Path) -> dict:
    src = tmp / "src" / "matter-multidoc.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    write_fixture(src, FIXTURE_BODY)
    p1 = resolve(src, "MAT1", tmp / "priv", tmp / "out", matter_id="m6-matter")
    p2 = resolve(src, "MAT2", tmp / "priv", tmp / "out", matter_id="m6-matter")
    chain_run(src, p1, "pseudonymize")
    chain_run(src, p2, "pseudonymize")
    plan1, plan2 = jload(p1), jload(p2)
    am1 = jload(Path(plan1["private"]["alias_map_local"]))
    am2 = jload(Path(plan2["private"]["alias_map_local"]))
    def person_alias(am, normalized):
        for e in am["entries"]:
            if e["category"] == "PERSON" and e["normalized_value"] == normalized:
                return e["alias"]
        return None
    errs = []
    a1 = person_alias(am1, "John Doe"); a2 = person_alias(am2, "John Doe")
    if not a1 or a1 != a2:
        errs.append(f"matter alias for 'John Doe' not stable: {a1} vs {a2}")
    reg = jload(Path(plan2["matter"]["alias_registry"]))
    if "MAT1" not in reg["runs"] or "MAT2" not in reg["runs"]:
        errs.append(f"matter registry runs missing: {reg['runs']}")
    # apply the same global safety checks
    assert_private_under_root(plan2, tmp / "priv", errs)
    assert_no_pii_in_safe(Path(plan2["export"]["export_base"]), errs,
                          extra_fragments=["matter-multidoc"])
    assert_no_private_artifacts_in_safe(Path(plan2["export"]["export_base"]), errs)
    assert_no_banned_wording(Path(plan2["export"]["export_base"]), errs)
    return {"name": "MATTER (2 runs)", "plan": p2, "rcs": {},
            "status": "n/a", "risk": "n/a",
            "alias_stable": a1 == a2 and a1 is not None,
            "errors": errs, "classes": artifact_classes(plan2)}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def build_report(results: dict, tmp: Path) -> str:
    out = []
    out.append("\n=== M6 END-TO-END DRY RUN REPORT ===\n")
    out.append(f"workspace: {tmp}\n")
    overall_pass = all(not r["errors"] for r in results.values())
    out.append(f"overall:   {'PASS' if overall_pass else 'FAIL'}\n\n")
    for key, r in results.items():
        symbol = "PASS" if not r["errors"] else "FAIL"
        out.append(f"--- [{symbol}] {r['name']} ---\n")
        out.append(f"    status:  {r['status']}\n")
        out.append(f"    risk:    {r['risk']}\n")
        if "failure_reason_count" in r:
            out.append(f"    failure_reason_count: {r['failure_reason_count']}\n")
        if "alias_stable" in r:
            out.append(f"    alias stable across runs: {r['alias_stable']}\n")
        if r.get("rcs"):
            rc_str = " ".join(f"{k}={v}" for k, v in r["rcs"].items())
            out.append(f"    rcs:     {rc_str}\n")
        priv = r["classes"]["private"]
        safe = r["classes"]["safe_to_send"]
        out.append(f"    PRIVATE artifacts ({len(priv)}): {sorted(priv)}\n")
        out.append(f"    safe-to-send  ({len(safe)}): {sorted(safe)}\n")
        if r["errors"]:
            for e in r["errors"]:
                out.append(f"    ERROR: {e}\n")
        out.append("\n")
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cleanup", action="store_true",
                    help="Remove workspace after run (default: keep for inspection)")
    ap.add_argument("--workspace", default=None,
                    help="Use this workspace path instead of mktemp.")
    args = ap.parse_args()

    tmp = Path(args.workspace) if args.workspace else Path(tempfile.mkdtemp(prefix="dmi_m6_"))
    tmp.mkdir(parents=True, exist_ok=True)
    print(f"M6 workspace: {tmp}")

    results = {}
    try:
        results["clean"] = case_clean(tmp)
        results["planted_leak"] = case_planted_leak(tmp)
        results["detect_only"] = case_detect_only(tmp)
        results["off_confirmed"] = case_off_confirmed(tmp)
        results["ocr"] = case_ocr(tmp)
        results["matter"] = case_matter(tmp)
    except Exception as e:
        print(f"FATAL: {e}")
        if args.cleanup:
            shutil.rmtree(tmp, ignore_errors=True)
        return 2

    report = build_report(results, tmp)
    print(report)

    # Pointer to clean-case artifacts for reviewer endorsement
    clean_plan = jload(results["clean"]["plan"])
    print("Clean-case SAFE artifacts (for reviewer endorsement):")
    for k in ("sanitized_markdown", "canonical_markdown", "conversion_report",
              "privacy_report", "validation_summary", "privacy_summary",
              "manifest_public"):
        p = clean_plan["export"].get(k)
        if p and Path(p).exists():
            print(f"  {k}: {p}")

    rc = 0 if all(not r["errors"] for r in results.values()) else 1
    if args.cleanup:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
