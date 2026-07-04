# Privacy Contract

Privacy is a first-class stage, not a bolt-on. The privacy layer runs before any
cloud-model analysis whenever the mode is `redact` or `pseudonymize`.

## Privacy modes

```
off           no detection or change
              cloud-model use of the Markdown requires EXPLICIT confirmation
              the workflow does not assume off-mode output is safe-to-send

detect_only   find + report sensitive material; do not modify Markdown
              the Markdown stays in the PRIVATE zone - no safe-to-send export
              produces sensitive-spans.private.json + privacy-report.private.md only

redact        replace sensitive values with generic labels
              sanitized Markdown is safe-to-send

pseudonymize  replace with stable, category-specific aliases (DEFAULT)
              sanitized Markdown is safe-to-send
```

"Safe-to-send" means "safe for the configured boundary (typically a cloud AI
model), given the active privacy mode." Not "public" or "fully anonymized."

`default_privacy_mode: pseudonymize` - it protects identity while preserving
relationships and document logic, which legal/financial reasoning needs.

## Category tiers (v1)

Tier 1 - must detect in v1:

```
PERSON  CHILD/MINOR_CHILD  ADDRESS  PHONE  EMAIL  DATE_OF_BIRTH
BANK_ACCOUNT  ROUTING_NUMBER  CARD_NUMBER
COURT_CASE_ID  POLICE_REPORT_NUMBER  CPS_REFERENCE  ZELLE_RECIPIENT  ACH_TRACE
```

Tier 2 - detect if practical, otherwise flag as possible:

```
PROTECTED_PARTY  RESTRAINING_ORDER_ID  LOAN_ACCOUNT  TRANSACTION_REFERENCE
SCHOOL_OR_DAYCARE  EMPLOYER  VEHICLE_PLATE  VIN  ATTORNEY_NAME  JUDGE_NAME
```

Tier 3 - deferred to v2 (domain understanding, not detection): custody role
classification, court-form classification, exhibit relationship mapping, bank
transaction reconstruction, expense categorization, automatic entity resolution.

Each v1 category supports: detect, classify, assign confidence, pseudonymize/redact,
report count, preserve a private alias map locally. It does NOT support deep
interpretation, legal conclusion, or a cross-document truth model.

## sensitive_span schema (PRIVATE)

```
category          # Tier 1/2 label
text              # original span (PRIVATE)
start, end        # offsets
page | location
confidence: high | medium | low   # lowered when text_origin is ocr/mixed
replacement       # alias or label
requires_review
```

Written to `metadata/<slug>.sensitive-spans.private.json` (PRIVATE). The safe zone
gets only counts (see residual risk + privacy-summary).

## Alias model

Two scopes:

- `alias_scope: run` (default) - aliases stable only within one ingestion run.
- `alias_scope: matter` - aliases stable across all documents in a declared matter.
  Required for legal/financial workflows with recurring parties.

No global aliases across unrelated matters in v1. Ambiguous matches (`J. Garcia`,
`Father`, `Petitioner`) are FLAGGED for review, not silently merged. An explicit
private seed list may pre-bind known variants. Use category-specific counters
(`[PERSON_001]`, `[CHILD_001]`, `[BANK_ACCOUNT_001]`), never a single `[ENTITY_001]`.

Two artifacts (PRIVATE only):

```
alias-map.local.json        # run-level snapshot of what this run used
alias-registry.local.json   # matter-level source of truth, lives under matters/<matter-id>/
```

The alias map/registry is the most sensitive artifact. It must never be written to a
project folder, cloud folder, Obsidian vault, git repo, safe export directory, MCP
return value, or AI model context.

## Public-path scrubbing

No safe-to-send artifact may contain:

- a real filesystem path or any substring of the source location
- the raw filename or any substring of it (filenames themselves can be sensitive,
  e.g. `Violette-custody-declaration.pdf`)
- a sensitive filename component (a person, child, or case identifier in the name)

Safe-to-send artifacts reference the document only by the opaque `public_slug`
(`doc-<hash>`). Reports, summaries, manifests, and Markdown bodies in the
safe-to-send zone are scrubbed of absolute paths and original filenames. The
`public_slug <-> real name` mapping exists only in the private source reference.

## Matter-id leakage controls

A raw matter id can itself be identifying (e.g. it may name a child or a case). Safe
artifacts use the opaque `matter_alias` (`matter-<hash>`), never the raw matter id.
The `matter_id <-> matter_alias` mapping lives only in the private matter registry.
Public manifests carry `matter_alias` and `alias_scope`, never `matter_id`.

## Residual privacy risk (honest reporting)

The privacy report and `privacy-summary.json` must include a structured residual-risk
assessment. The report must never assert the document is "safe"; it states residual
risk honestly.

```
residual_risk: low | medium | high
not_redacted: []        # categories/spans intentionally kept (e.g. dates, amounts)
low_confidence: []      # spans below the confidence floor
ocr_flagged: []         # spans from OCR text needing human verification
unresolved_markers: []  # privacy markers the validator still sees
```

`residual_risk` rises with OCR involvement, low-confidence spans, kept quasi-identifiers
(unique date+amount combinations can re-identify), and any unresolved markers.

## Source-path separation

The real source path, name, size, mtime, and hash live only in
`runs/<run-id>/source-ref.private.json` (PRIVATE). The source file is not copied by
default; if copied for reproducibility, the copy goes only to the private workspace.
Nothing in the safe zone reveals where the source came from.

## Private vs safe-to-send artifacts (summary)

```
PRIVATE:        raw.md, conversion-meta.private.json,
                sensitive-spans.private.json, alias-map.local.json,
                alias-registry.local.json, validation-findings.private.json,
                privacy-report.private.md, source-ref.private.json,
                manifest.private.json, private logs

safe-to-send:   sanitized.md, canonical.md, conversion-report.md (scrubbed),
                privacy-report.md (no real values), validation-summary.json (counts only),
                privacy-summary.json (counts only), manifest.public.json (scrubbed)
```

Under `detect_only` and `off` modes the safe-to-send Markdown set is empty
(detect_only keeps it private; off requires explicit confirmation).

## Cloud-sync write guard

`privacy_write_policy: strict | warn | off` (default `strict`). Strict refuses to
write private artifacts under a likely synced/shared/VCS path. See
`references/security-model.md` and `scripts/resolve_workspace.py`.
