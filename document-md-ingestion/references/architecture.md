# Architecture Decision Record - document-md-ingestion v1

Status: locked for v1 (design partner engagement). Adapted from `agents-md-architect`.

## v1 Doctrine (locked after M6)

```
deterministic scripts produce artifacts and candidate evidence
reviewer subagents judge boundary safety and fidelity
the skill orchestrates the sequence and records the audit trail
```

Reviewer subagents review script-produced artifacts; they do not replace scripts.
In M6 the `privacy-reviewer` caught a public-manifest `export_base` path leak the
scripts had missed and the second pass confirmed the fix. That loop is the
architecture working as designed - and the proof that this is a real reusable
skill, not just a folder of scripts.

## Decision

The ingestion system uses a split workspace.

- Private artifacts are written only to a local app-data private root by default.
- Safe artifacts may be exported to project folders.

Converter tools are adapter-based. MarkItDown is optional. MCP is optional.
`pdftotext` / `soffice` / `tesseract` may be used as local converter backends when
available. OCR is included in v1 as an adapter path, not as a custom OCR engine.

Core architecture: `source = truth`, `script = evidence`, `reviewer = judgment`,
`skill = orchestration`, `report = audit trail`, `rules = learning`.

## Drivers (priority order)

1. Privacy boundary first - private artifacts must never auto-sync to cloud storage
   or reach a cloud model.
2. Testable and auditable without an AI client - scripts are the engine.
3. Serves the real use case - multi-document legal/financial matters with recurring
   parties.
4. No overbuild - v1 protects identifiers; it does not interpret the domain.

## Options considered

- A. MCP-first skill - rejected (untestable, privacy too late).
- B. CLI/script-first skill - recommended core.
- C. Custom ingestion MCP server - deferred to v2/v3.
- D. Hybrid staged (script engine + optional MarkItDown adapter + future MCP) -
  adopted as the staging path.

## Runtime assumptions (verified 2026-06-21)

- Python 3.13.1 present.
- MarkItDown not installed; converter is abstract, so this is config, not a blocker.
- Local backends present: `pdftotext`, `soffice`, `tesseract`. v1 runs end-to-end
  with zero installs.
- No MarkItDown MCP connected; documented as optional only.
- `~/Documents` and `~/Desktop` are likely iCloud-synced; writing private artifacts
  there is a leak vector. Reading sources from there is fine.

## Locked decisions

- Name: `document-md-ingestion`.
- Workspace: two-zone (PRIVATE local-only root + SAFE export zone), enforced in
  `resolve_workspace.py`, with a `strict` cloud-sync write guard by default.
- Privacy default: `pseudonymize`.
- Categories: general + legal/court + financial detection labels are in v1
  (Tier 1 required, Tier 2 best-effort). Domain interpretation is v2.
- Aliases: run-scoped by default, matter-scoped when a matter id is declared.
  Automatic entity resolution is v2.
- Reviewers: two (`document-fidelity-reviewer`, `privacy-reviewer`); v1 ships
  blueprints only; live install is a separate `install-runtime-assets` step.
- MCP: optional adapter, documented; scripts primary. Custom MCP server is v2+.
- v1 file types: PDF, DOCX, PPTX, XLSX, CSV, JSON, XML, HTML, plus scanned
  PDFs/images via OCR adapter.

## Constraint deltas (locked before implementation)

1. Converter priority is text-first; OCR is a fallback, never the default for PDFs.
2. OCR-derived text carries lower confidence and is flagged for review; trust
   propagates downstream (header banner, validator flags, lower span confidence).
3. The private root is enforced in code, not merely documented.
4. Safe-zone outputs are scrubbed: no real filename, source path, or matter id.

## Scope fence

Use installed OCR tools in v1. Do not build OCR intelligence in v1. v2 owns OCR
error-correction, table/layout OCR, language tuning, entity resolution, legal/financial
domain profiles, and any custom MCP server.

## v1 / v2 boundary

- v1 protects sensitive identifiers and produces an auditable, repeatable loop.
- v2 understands the domain (custody roles, court-form classification, transaction
  reconstruction, cross-document identity, matter-level intelligence).
