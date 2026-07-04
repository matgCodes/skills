#!/usr/bin/env python3
"""
sanitize_markdown.py - apply the privacy mode and produce sanitized Markdown (M4-C).

Reads (PRIVATE):
  - plan.private.raw_markdown
  - plan.private.sensitive_spans_private          (candidate evidence from M4-B)
  - plan.matter.alias_registry (optional, matter scope)

Writes:
  - sanitized Markdown -> SAFE-TO-SEND zone        (redact / pseudonymize only)
  - alias-map.local.json -> PRIVATE zone           (the reversible mapping)
  - alias-registry.local.json -> PRIVATE zone      (updated, matter scope only)

It owns alias ASSIGNMENT and replacement. It is NOT a reviewer and NOT an
entity-resolution engine: it does not infer roles, merge nicknames, or decide
whether two people are the same. Aliases are reused only on EXACT normalized-value
match (criterion 11).

Overlap-safe replacement (the core guardrail):
  M4-B emits cross-category overlaps as candidate evidence (e.g. an ACH number that
  also looks card-shaped). Each text region must be replaced ONCE. Overlapping spans
  are clustered; the winner is chosen by precedence:
    1. domain/labeled category over generic numeric (specific detection_method)
    2. higher confidence
    3. longer span
    4. tie -> detector order, and mark requires_review
  The winner's alias replaces the UNION region of the whole cluster, so no losing
  span's tail can survive. Replacements are applied right-to-left so offsets stay valid.

Privacy modes:
  pseudonymize (default) stable [CATEGORY_NNN] aliases -> SAFE-TO-SEND
  redact                 [REDACTED_CATEGORY] labels    -> SAFE-TO-SEND
  detect_only            no safe-to-send write; Markdown stays PRIVATE
  off                    no change; requires --confirm-off-mode to export raw

Fail-loud: in redact/pseudonymize, if ANY detected span cannot be replaced, status
is `failed`, nothing is written to the safe-to-send zone, and the exit code is non-zero.

Stdout policy:
  --json emits PRIVATE output (alias map includes normalized sensitive values). It
  carries a `_zone: PRIVATE` marker. Do NOT pipe it into cloud-model context, public
  reports, or safe-to-send artifacts. Non-JSON stdout is counts only.

Exit codes:
  0  sanitized (or detect_only / off declined cleanly)
  2  usage error / required input missing
  3  unreplaced span in redact/pseudonymize (potential leak) - failed
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Optional

SPECIFIC_METHODS = {"labeled_field", "checksum_validated", "regex_anchored"}
CONF_RANK = {"low": 0, "medium": 1, "high": 2}
SAFE_MODES = {"redact", "pseudonymize"}


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


# --- alias assignment ----------------------------------------------------------

class AliasBook:
    def __init__(self, mode: str, existing_map: Optional[dict] = None,
                 counters: Optional[dict] = None):
        self.mode = mode
        self.map = dict(existing_map or {})       # "CATEGORY|normalized" -> alias
        self.counters = dict(counters or {})      # category -> int
        self.entries: dict[str, dict] = {}        # audit: key -> {category, normalized, alias, occurrences, requires_review}

    def alias_for(self, category: str, normalized: str, requires_review: bool) -> str:
        if self.mode == "redact":
            alias = f"[REDACTED_{category}]"
        else:  # pseudonymize
            key = f"{category}|{normalized}"
            if key in self.map:
                alias = self.map[key]
            else:
                self.counters[category] = self.counters.get(category, 0) + 1
                alias = f"[{category}_{self.counters[category]:03d}]"
                self.map[key] = alias
        ekey = f"{category}|{normalized}"
        e = self.entries.setdefault(ekey, {
            "category": category, "normalized_value": normalized,
            "alias": alias, "occurrences": 0, "requires_review": False,
        })
        e["occurrences"] += 1
        e["requires_review"] = e["requires_review"] or requires_review
        return alias


# --- overlap resolution --------------------------------------------------------

def _span_index(s: dict) -> int:
    try:
        return int(str(s.get("id", "span-999999")).split("-")[-1])
    except ValueError:
        return 999999


def _rank(s: dict) -> tuple:
    spec = 2 if s["detection_method"] in SPECIFIC_METHODS else (
        1 if s["detection_method"] == "context_cued" else 0)
    return (spec, CONF_RANK.get(s["confidence"], 0), s["span_end"] - s["span_start"])


def cluster_overlaps(spans: list[dict]) -> list[list[dict]]:
    """Group spans on a line into clusters of (transitively) overlapping spans."""
    clusters: list[list[dict]] = []
    cur: list[dict] = []
    cur_end: Optional[int] = None
    for s in sorted(spans, key=lambda x: (x["span_start"], -(x["span_end"] - x["span_start"]))):
        if cur and s["span_start"] < cur_end:          # overlaps current cluster
            cur.append(s)
            cur_end = max(cur_end, s["span_end"])
        else:
            if cur:
                clusters.append(cur)
            cur = [s]
            cur_end = s["span_end"]
    if cur:
        clusters.append(cur)
    return clusters


def pick_winner(cluster: list[dict]) -> tuple[dict, bool]:
    ranked = sorted(cluster, key=lambda s: (_rank(s), -_span_index(s)), reverse=True)
    winner = ranked[0]
    tie = len(ranked) > 1 and _rank(ranked[0]) == _rank(ranked[1])
    return winner, tie


# --- sanitize one line ---------------------------------------------------------

def sanitize_line(line: str, spans: list[dict], book: AliasBook, audit: dict) -> tuple[str, int, list[dict]]:
    if not spans:
        return line, 0, []

    # Offset integrity: the union-replacement below relies on M4-B's offsets being
    # valid against this exact line. If any drift, we cannot guarantee a clean cut.
    offsets_ok = all(0 <= s["span_start"] <= s["span_end"] <= len(line)
                     and line[s["span_start"]:s["span_end"]] == s["raw_value"]
                     for s in spans)
    if not offsets_ok:
        # Don't attempt a partial replace; report every span as unreplaced so the
        # caller fails loud in redact/pseudonymize (BLOCKER 2).
        return line, 0, list(spans)

    regions = []
    replaced = 0
    for cluster in cluster_overlaps(spans):
        winner, tie = pick_winner(cluster)
        cats = {s["category"] for s in cluster}
        cross = len(cats) > 1
        review = cross or tie or winner.get("requires_review", False)
        alias = book.alias_for(winner["category"], winner["normalized_value"], review)
        start = min(s["span_start"] for s in cluster)   # UNION region - no tail survives
        end = max(s["span_end"] for s in cluster)
        regions.append((start, end, alias))
        replaced += len(cluster)
        if cross:
            audit["overlap_resolutions"].append({
                "line": winner["line_number"],
                "kept": winner["category"],
                "dropped": sorted(cats - {winner["category"]}),
                "region": [start, end],
            })

    # Apply right-to-left so earlier offsets remain valid.
    for start, end, alias in sorted(regions, key=lambda r: r[0], reverse=True):
        line = line[:start] + alias + line[end:]
    return line, replaced, []


# --- io / orchestration --------------------------------------------------------

SAFE_HEADER = """---
document: {slug}
matter: {matter}
privacy_mode: {mode}
alias_scope: {scope}
text_origin: {origin}
generated_by: document-md-ingestion
---

> Sanitized output. Sensitive values were replaced with category aliases. The
> alias map is PRIVATE and is not included here. Residual risk is reported
> separately (see the privacy report).

"""


def write_alias_map(path: Path, plan: dict, mode: str, scope: str, book: AliasBook) -> None:
    matter = plan.get("matter", {})
    payload = {
        "run_id": plan.get("run_id"),
        "privacy_mode": mode,
        "alias_scope": scope,
        "matter_id": matter.get("matter_id"),       # PRIVATE
        "matter_alias": matter.get("matter_alias"),
        "entries": sorted(book.entries.values(), key=lambda e: (e["category"], e["alias"])),
        "overlap_resolutions": [],  # filled by caller via audit if desired
        "created_at": now_iso(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Apply the privacy mode and produce sanitized Markdown.")
    ap.add_argument("--plan", required=True, help="manifest.private.json from resolve_workspace.py.")
    ap.add_argument("--privacy-mode", choices=["off", "detect_only", "redact", "pseudonymize"],
                    default="pseudonymize")
    ap.add_argument("--confirm-off-mode", action="store_true",
                    help="Required to export UNMODIFIED Markdown to the safe-to-send zone in off mode.")
    ap.add_argument("--json", action="store_true",
                    help="Print summary + alias map as JSON. PRIVATE OUTPUT (includes normalized "
                         "sensitive values). Do NOT pipe into cloud-model context, public reports, "
                         "or safe-to-send artifacts.")
    args = ap.parse_args(argv)
    mode = args.privacy_mode

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    try:
        raw_md_path = Path(plan["private"]["raw_markdown"])
        spans_path = Path(plan["private"]["sensitive_spans_private"])
        alias_map_path = Path(plan["private"]["alias_map_local"])
        sanitized_path = Path(plan["export"]["sanitized_markdown"])
        public_slug = plan["export"]["public_slug"]
    except KeyError as e:
        return fail(2, f"plan missing required path: {e}")

    if not raw_md_path.is_file():
        return fail(2, f"raw markdown not found (run M4-A): {raw_md_path}")

    raw_md = raw_md_path.read_text(encoding="utf-8", errors="replace")
    matter = plan.get("matter", {})
    scope = matter.get("alias_scope", "run")

    # --- off mode: no change; gated export ---
    if mode == "off":
        if not args.confirm_off_mode:
            sys.stdout.write(
                "off mode: Markdown NOT written to safe-to-send. Off-mode output is "
                "unredacted; re-run with --confirm-off-mode to export it explicitly.\n")
            return 0
        header = SAFE_HEADER.format(slug=public_slug, matter=matter.get("matter_alias") or "none",
                                    mode="off", scope=scope, origin="(see conversion meta)")
        sanitized_path.parent.mkdir(parents=True, exist_ok=True)
        sanitized_path.write_text(header + raw_md, encoding="utf-8")
        sys.stdout.write(f"off mode (confirmed): UNMODIFIED Markdown exported -> {sanitized_path}\n")
        return 0

    # --- need spans for the remaining modes ---
    if not spans_path.is_file():
        return fail(2, f"sensitive spans not found (run M4-B): {spans_path}")
    spans_doc = json.loads(spans_path.read_text(encoding="utf-8"))
    spans = spans_doc.get("spans", [])
    text_origin = spans_doc.get("text_origin")

    # --- detect_only: report; keep Markdown PRIVATE (no safe-to-send write) ---
    if mode == "detect_only":
        from collections import Counter
        counts = Counter(s["category"] for s in spans)
        sys.stdout.write(
            f"detect_only: {len(spans)} spans across {len(counts)} categories. "
            f"Markdown remains PRIVATE - no safe-to-send output written.\n")
        return 0

    # --- redact / pseudonymize ---
    existing_map, counters = {}, {}
    registry_path = None
    if scope == "matter" and matter.get("alias_registry"):
        registry_path = Path(matter["alias_registry"])
        if registry_path.is_file():
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            existing_map = reg.get("map", {})
            counters = reg.get("counters", {})

    book = AliasBook(mode, existing_map, counters)
    audit = {"overlap_resolutions": []}

    spans_by_line: dict[int, list[dict]] = {}
    for s in spans:
        spans_by_line.setdefault(s["line_number"], []).append(s)

    out_lines = []
    total_replaced = 0
    unreplaced: list[dict] = []
    for line_no, line in enumerate(raw_md.splitlines(), start=1):
        new_line, n, miss = sanitize_line(line, spans_by_line.get(line_no, []), book, audit)
        out_lines.append(new_line)
        total_replaced += n
        unreplaced.extend(miss)

    # BLOCKER 2: any unreplaced detected span is a potential leak -> fail loud.
    if unreplaced:
        return fail(3, f"FAILED: {len(unreplaced)} detected span(s) could not be replaced "
                       f"(offset drift?). Nothing written to safe-to-send. "
                       f"First: line {unreplaced[0]['line_number']} {unreplaced[0]['category']}.")

    sanitized = "\n".join(out_lines)
    if raw_md.endswith("\n") and not sanitized.endswith("\n"):
        sanitized += "\n"
    header = SAFE_HEADER.format(slug=public_slug, matter=matter.get("matter_alias") or "none",
                                mode=mode, scope=scope, origin=text_origin or "unknown")

    # write sanitized -> SAFE-TO-SEND
    sanitized_path.parent.mkdir(parents=True, exist_ok=True)
    sanitized_path.write_text(header + sanitized, encoding="utf-8")

    # write alias map -> PRIVATE
    write_alias_map(alias_map_path, plan, mode, scope, book)

    # update matter registry -> PRIVATE (matter scope only)
    if registry_path is not None:
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        reg_runs = []
        if registry_path.is_file():
            reg_runs = json.loads(registry_path.read_text(encoding="utf-8")).get("runs", [])
        if plan.get("run_id") not in reg_runs:
            reg_runs.append(plan.get("run_id"))
        registry_path.write_text(json.dumps({
            "matter_id": matter.get("matter_id"),
            "matter_alias": matter.get("matter_alias"),
            "alias_scope": "matter",
            "map": book.map,
            "counters": book.counters,
            "runs": reg_runs,
            "updated_at": now_iso(),
        }, indent=2) + "\n", encoding="utf-8")

    from collections import Counter
    cat_counts = Counter(e["category"] for e in book.entries.values())
    summary = {
        "run_id": plan.get("run_id"),
        "privacy_mode": mode,
        "alias_scope": scope,
        "spans_replaced": total_replaced,
        "distinct_aliases": len(book.entries),
        "categories": dict(sorted(cat_counts.items())),
        "overlap_resolutions": audit["overlap_resolutions"],
        "sanitized_path": str(sanitized_path),
        "alias_map_path": str(alias_map_path),
        "status": "sanitized",
    }

    if args.json:
        # PRIVATE: includes the alias map (normalized sensitive values).
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. "
                        "Includes the alias map (real-value <-> alias).",
            **summary,
            "alias_map_entries": sorted(book.entries.values(), key=lambda e: e["alias"]),
        }, indent=2) + "\n")
    else:
        cats = " ".join(f"{k}={v}" for k, v in summary["categories"].items()) or "(none)"
        sys.stdout.write(
            f"{mode}: replaced {total_replaced} spans, {len(book.entries)} distinct aliases "
            f"[{cats}] -> {sanitized_path} (SAFE); alias map -> {alias_map_path} (PRIVATE)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
