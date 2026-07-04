# v1 Release Checklist

Before treating `document-md-ingestion` v1 as ready for routine use on real
documents. Locked from the M6 sign-off.

## Pre-release checks

```
[ ] 1. Run M6 once from a clean shell
       python3 tests/m6_end_to_end.py
       Expect: overall PASS, all 6 cases PASS.

[ ] 2. Run one inspect-only against a real document
       (resolve_workspace.py --dry-run + convert_document.py --dry-run)
       Expect: chosen converter, planned private/safe paths, no writes.

[ ] 3. Run one detect_only against a real document
       (full chain with --privacy-mode detect_only)
       Expect: PRIVATE sensitive-spans.private.json with category counts;
       NO sanitized.md in safe-to-send zone.

[ ] 4. Confirm no private artifacts land in synced or shared locations:
       Documents / Desktop / iCloud (~/Library/Mobile Documents) /
       Dropbox / Google Drive / OneDrive / Box / Obsidian / git repo.
       Enforcement: resolve_workspace.py sync guard (privacy_write_policy: strict).

[ ] 5. Confirm reviewer prompts and transcripts are not copied into safe reports.
       Enforcement: references/reviewer-contract.md "Reviewer operational trace"
       section. Safe reports record verdict / residual_risk / safe_to_send only.

[ ] 6. Confirm safe reports use only artifact classes (e.g. `sanitized_markdown`,
       `validation_summary`), never absolute private paths or raw values.
       Enforcement: M4-E banned-wording guard + per-script scrubbing + M4-D
       validation safety net.
```

The first three are operator actions (one needs M6, two need a real source file).
Items 4-6 are properties enforced by the workflow; the M6 driver demonstrates them
against synthetic fixtures, and the first real-document run should re-confirm them.

## Doctrine reminder

```
deterministic scripts produce artifacts and candidate evidence
reviewer subagents judge boundary safety and fidelity
the skill orchestrates the sequence and records the audit trail
```

The next risk for v1 is no longer architecture. It is first-contact behavior on
messy real documents - which is what the First-Contact Protocol in SKILL.md exists
to manage.
