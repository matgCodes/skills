# document-md-ingestion Instructions

## Local Instruction

This file adds local operating rules for the `document-md-ingestion` skill and its
subtree. Broader guidance from parent `AGENTS.md` files and Codex global defaults
still applies.

If local context is unclear, read `references/architecture.md` and `SKILL.md` before
assuming v1 status or calling the workflow complete.

## Project Purpose

Build and maintain a local-first skill that converts documents into validated,
privacy-aware Markdown while keeping sensitive artifacts out of synced folders and
cloud-model context until sanitized.

Converted Markdown is draft material, not automatically trustworthy output. The skill
is actively under construction; treat `references/architecture.md` as the locked v1
design record and verify script behavior against the repo, not memory.

## Source-of-Truth Files

Read these before changing behavior or claiming a milestone is done:

- `SKILL.md` - orchestration, run modes, privacy modes, done criteria
- `references/architecture.md` - locked v1 decisions and scope fence
- `references/conversion-contract.md` - converter adapters and conversion fields
- `references/privacy-contract.md` - modes, categories, aliases, scrubbing
- `references/security-model.md` - threat model and enforcement points
- `references/validation-contract.md` - validation findings and status rules
- `references/file-type-rules.md` - per-type adapter rules
- `tests/README.md` - current test posture and first tests to add

## Repo Map

- `scripts/` - deterministic engine (`resolve_workspace.py` enforces the privacy
  boundary; other scripts implement convert, detect, sanitize, validate, report)
- `references/` - contracts and reviewer blueprints
- `assets/templates/` - report and canonical Markdown templates
- `assets/agent-templates/` - Codex and Claude reviewer blueprints (install separately)
- `agents/openai.yaml` - Codex skill metadata and optional CLI dependencies
- `CLAUDE.md` - thin Claude import bridge to this file
- `fixtures/` - sample documents and expected outputs for future tests
- `tests/` - validation harness (see `tests/README.md`)

Private runtime artifacts belong under
`~/Library/Application Support/document-md-ingestion/private/`, not in this repo.

## Working Agreements

- Privacy boundary first: resolve workspace paths before any write.
- `source = truth`, `script = evidence`, `reviewer = judgment`, `skill =
  orchestration`, `report = audit trail`.
- Default privacy mode is `pseudonymize`; default run mode for real work is `ingest`.
- Text-first conversion; OCR only when needed; OCR output is lower trust and must be
  flagged.
- Safe-to-send artifacts must be scrubbed: no real source paths, raw matter ids, or
  sensitive filenames.
- Do not pipe `--json` stdout from private scripts into cloud-model context or safe
  reports.
- MCP and MarkItDown are optional adapters; scripts remain primary.
- When uncertain about shipped behavior, read the script and contract; do not guess.

## Setup And Verification

Host assumptions are recorded in `references/architecture.md`. Typical local backends:

- `python3`
- `pdftotext`, `soffice`, `tesseract` when exercising conversion paths

Quick checks:

```bash
python3 scripts/resolve_workspace.py --help
python3 scripts/convert_document.py --help
python3 scripts/detect_sensitive_spans.py --help
python3 scripts/sanitize_markdown.py --help
python3 scripts/validate_markdown.py --help
```

Before claiming end-to-end ingestion works, run the applicable script against a
fixture or synthetic source and read back the private/safe paths from the workspace
manifest.

## Security Rules

- Private artifacts write only to the resolved private root unless the user explicitly
  overrides sync-guard policy.
- Do not store alias maps, raw Markdown, or private reports in iCloud, Documents,
  Desktop, Dropbox, Drive, OneDrive, Box, Obsidian vaults, or git paths.
- Under `detect_only`, Markdown stays private; do not export it as safe-to-send.
- Under `off`, do not treat output as safe for cloud models without explicit user
  confirmation.
- Reviewer subagents in `assets/agent-templates/` are blueprints until installed via
  `install-runtime-assets`.

## Skill Routing

- Use `SKILL.md` for the full ingestion loop and output shape.
- Use `agents-md-architect` for instruction-hierarchy work on this repo's agent docs.
- Route semantic judgment to `document-fidelity-reviewer` and `privacy-reviewer`
  blueprints when validation produces candidate findings.

## Handoff Notes

When pausing or handing off work, name:

- run mode and privacy mode assumed
- scripts touched or verified
- whether private vs safe zones were exercised
- open risks (OCR quality, stub steps, missing tests, residual privacy risk)

Do not mark ingestion "safe" in handoff text; report residual risk honestly.

## What Belongs Here

- Local constraints for building and operating this skill
- Pointers to contracts, scripts, and verification commands
- Privacy and workspace rules that must always apply in this subtree

## What Does Not Belong Here

- Full step-by-step ingestion procedure (keep in `SKILL.md`)
- Legal or financial analysis workflows
- Long architecture history or milestone chatter
- Codex reviewer install steps beyond a pointer
- Duplicate global file-safety prose

## File Safety

Do not delete, rename, move, or reorganize `fixtures/sample-documents/` or private
runtime data unless the user clearly asked and the target is verified.

Do not commit private ingestion artifacts, alias maps, or real source paths into this
repo.
