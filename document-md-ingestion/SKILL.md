---
name: document-md-ingestion
description: Convert files (PDF, DOCX, PPTX, XLSX, CSV, JSON, XML, HTML, scanned PDFs/images) into privacy-aware, validated, canonical Markdown through a repeatable local-first workflow that separates private and safe artifacts, detects sensitive material before any cloud model sees it, and records deterministic conversion and privacy reports.
---

# Document Markdown Ingestion

## Purpose

Convert documents into clean, trustworthy Markdown while protecting sensitive
information before the content is used by an AI model. Converted text is treated as
draft material, not as automatically trustworthy output.

This skill is a sibling to `agents-md-architect`. It applies the same doctrine to
files: source = truth, script = evidence, reviewer = judgment, skill = orchestration,
report = audit trail, rules = externalized learning.

## v1 Doctrine (locked after M6)

```
deterministic scripts produce artifacts and candidate evidence
reviewer subagents judge boundary safety and fidelity
the skill orchestrates the sequence and records the audit trail
```

Reviewer subagents (`document-fidelity-reviewer`, `privacy-reviewer`) do NOT
replace deterministic scripts. They review script-produced artifacts and catch
semantic issues scripts are bad at seeing - exactly what the privacy-reviewer
did in M6 when it flagged a manifest path leak the scripts had missed. This
split is what makes the skill auditable instead of just functional.

## Trigger Boundary

Use this skill when the task is to convert a file into Markdown for AI analysis,
ingest documents into a notes/knowledge workflow, or prepare legal, financial, or
otherwise sensitive documents for review without leaking identities.

## Non-Triggers

Do not activate this skill for ordinary writing, editing, or coding tasks. Do not
activate it merely because a file is mentioned. Do not use it as a general document
manager, a legal-analysis engine, or a financial-reconstruction tool - those are out
of scope.

## Run Modes

Classify the run mode before doing anything that writes:

- `inspect-only` - examine the source and report the plan (chosen converter,
  predicted text origin, privacy mode, resolved paths). No writes.
- `convert-only` - produce raw Markdown into the PRIVATE zone; stop before privacy.
- `ingest` - the full loop (default for a real run).
- `export` - copy already-produced SAFE artifacts to an explicit output root.
- `install-runtime-assets` - install reviewer blueprints into tool-native subagent
  directories.

`privacy_mode` is a separate axis: `off | detect_only | redact | pseudonymize`.
Default is `pseudonymize`.

## Core Loop

```
source file
  -> local conversion        (text-first; OCR only when needed)
  -> raw Markdown            (PRIVATE)
  -> privacy detection       (candidate sensitive spans)
  -> sanitized Markdown      (SAFE; alias map stays PRIVATE)
  -> validation              (candidate findings)
  -> reviewer judgment       (fidelity reviewer + privacy reviewer)
  -> canonical Markdown      (SAFE)
  -> conversion + privacy reports
  -> reusable ingestion rules
```

## Two-Zone Workspace (enforced, not advised)

Zone meaning is set by the active privacy mode, not by anonymization:

- PRIVATE root (local-only): `~/Library/Application Support/document-md-ingestion/private/`
  Holds raw Markdown, conversion metadata sidecar, sensitive spans, alias
  maps/registries, private reports, private logs, and the real source reference.
- safe-to-send / export zone: app-support `exports/` by default, or
  `<output-root>/.ingestion/` on explicit export. Populated only with artifacts
  safe to send to the configured boundary under the active mode. Under
  `pseudonymize`/`redact`: sanitized + canonical Markdown, scrubbed reports,
  counts-only summaries. Under `detect_only`: empty (Markdown stays PRIVATE).
  Under `off`: populated only after explicit confirmation.

Scrubbing: no safe-to-send artifact contains real source paths, raw matter ids,
or sensitive filenames (filenames that include a person, child, or case id).

`scripts/resolve_workspace.py` enforces this: private artifacts always resolve under
the private root, and a sync guard (`privacy_write_policy: strict` by default) refuses
private writes under iCloud / Documents / Desktop / Dropbox / Drive / OneDrive / Box /
Obsidian / git paths unless explicitly overridden. See `references/security-model.md`.

## Converter Adapter Layer

The converter is an adapter, not a hard dependency. v1 backends, in priority order:

```
PDF text layer present  -> pdftotext         (text_origin: embedded_text)
PDF no/low text layer   -> tesseract OCR      (text_origin: ocr, requires_review)
PDF mixed               -> text per page; OCR only low-text pages (text_origin: mixed)
DOCX / PPTX / XLSX      -> soffice (LibreOffice headless)
CSV / JSON / XML / HTML -> direct text adapter
markitdown / markitdown-mcp -> optional adapters when installed
```

OCR is included as an adapter, not as a custom OCR engine. OCR-derived text carries
lower confidence and is flagged for review. See `references/conversion-contract.md`
and `references/file-type-rules.md`.

## Privacy Modes

"Safe-to-send" means "safe to send to the configured boundary (typically a cloud
AI model), given the active privacy mode." Not "public" or "anonymized."

- `off` - no detection or change. Cloud-model use of the Markdown requires
  EXPLICIT confirmation; the workflow does not assume off-mode output is
  safe-to-send.
- `detect_only` - find and report sensitive material; do not modify Markdown.
  The Markdown remains in the PRIVATE zone - there is no safe-to-send export
  under this mode.
- `redact` - replace sensitive values with generic labels; sanitized Markdown
  is safe-to-send.
- `pseudonymize` (default) - replace with stable, category-specific aliases
  that preserve relationships ([PERSON_001], [CHILD_001], [BANK_ACCOUNT_001]);
  sanitized Markdown is safe-to-send.

Aliases are run-scoped by default and matter-scoped when a matter id is declared.
Automatic entity resolution is out of scope for v1. See `references/privacy-contract.md`.

## Reviewer Routing

Two reviewers, each judging candidate findings (evidence, not conclusions):

- `document-fidelity-reviewer` - does the Markdown represent the source well enough?
- `privacy-reviewer` - is the sanitized Markdown safe enough for the intended boundary?

v1 ships reviewer blueprints (`references/` + `assets/agent-templates/`). Installing
them as live subagents is an `install-runtime-assets` step.

**Reviewer operational trace is PRIVATE.** The prompts used to invoke reviewers
contain absolute artifact paths, and reviewer-side transcripts may include excerpts;
these are local operational trace, not safe-to-send content. Safe-to-send reports
record only the reviewer's verdict, `residual_risk`, and `safe_to_send` boolean -
never the prompt text, absolute paths, or the full reviewer transcript.

## Workflow

1. Classify the run mode and the privacy mode.
2. Run `scripts/resolve_workspace.py` to resolve private/safe paths and pass the
   sync guard. Stop if the guard blocks.
3. Convert locally to raw Markdown in the PRIVATE zone (text-first; OCR only when
   needed; record text origin).
4. Detect candidate sensitive spans.
5. Apply the privacy mode; write sanitized Markdown to the SAFE zone; keep the alias
   map PRIVATE.
6. Validate structure and fidelity; produce candidate findings.
7. Route findings to the reviewers when judgment is needed.
8. Produce canonical Markdown (SAFE).
9. Produce conversion + privacy reports (private full report; scrubbed safe report).
10. Update or suggest reusable ingestion rules.
11. Read back changed artifacts; report paths, status, and residual risk.

## First-Contact Protocol (real documents)

Before treating a real legal or financial document like a routine fixture, run
this sequence so categories and recall risks surface BEFORE any sanitization
commits:

1. `inspect-only`  - see the resolved workspace plan and chosen converter
2. `detect_only`   - see categories and counts (no sanitized export)
3. Manual review of PRIVATE findings (`sensitive-spans.private.json`)
4. Only then run `pseudonymize` (or `redact`)
5. Invoke `privacy-reviewer` on the safe-to-send artifacts
6. Invoke `document-fidelity-reviewer` if the source was scanned/OCR/table-heavy

Do not jump straight to `pseudonymize` on the first ingestion of a new document
type. The detector's recall on a novel layout is unknown until you have seen one.

## Done Criteria

A run is complete when:

- the run mode and privacy mode were classified
- the workspace was resolved and the sync guard passed (or the run stopped)
- conversion recorded text origin and conversion warnings
- privacy detection ran (or was explicitly `off`) before any cloud-model step
- private and safe artifacts were written to the correct zones
- residual privacy risk was reported honestly (never claimed "safe")
- the final response names artifact paths, status, and unresolved risks

## Failure Modes To Prevent

Treating converted Markdown as trustworthy; sending raw sensitive text to a cloud
model; writing private artifacts to a synced/shared/VCS location; OCR errors silently
corrupting names/dates/accounts/amounts; over- or under-redaction; leaking real
filenames or matter ids into safe outputs; letting MCP become the whole workflow;
relying on hidden memory instead of reports and rules.

## Output Shape

Standard operator-facing run report (also in `assets/templates/run-report.md`):

```
Mode:
Target:
Scope:
Scripts run:
Reviewer used:
Files changed:
Findings accepted:
Findings rejected:
Open risks:
Next action:
```

Stable Reviewer Endorsement section when reviewer subagents were invoked
(template in `assets/templates/reviewer-endorsement.md`):

```
Reviewer Endorsement

privacy-reviewer:
  pass 1:
    verdict:
    finding:
    action:
  pass 2:
    verdict:
    residual_risk:
    safe_to_send:

document-fidelity-reviewer:
  verdict:
  second_pass_recommendation:
  residual limitation:
```

For safe-to-send REPORTS (privacy-report.md / conversion-report.md): record ONLY
the reviewer's verdict, `residual_risk`, and `safe_to_send` boolean. Never include
the reviewer prompt text, absolute paths used to invoke the reviewer, or the full
reviewer transcript - those are PRIVATE operational trace.

## References

- `references/architecture.md` - locked architecture decision record.
- `references/conversion-contract.md` - converter adapters, ladder, contract fields.
- `references/privacy-contract.md` - modes, categories, aliases, scrubbing, residual risk.
- `references/validation-contract.md` - findings and status contract.
- `references/reviewer-contract.md` - candidate-evidence reviewer pattern.
- `references/security-model.md` - threat model and enforcement points.
- `references/file-type-rules.md` - per-type adapter rules.
- `references/markitdown-mcp-usage.md` - optional MCP adapter notes.
- `references/document-fidelity-reviewer.md`, `references/privacy-reviewer.md` - blueprints.
