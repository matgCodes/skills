# Reviewer Blueprint: document-fidelity-reviewer

Purpose: judge whether the Markdown accurately represents the source document well
enough for the requested use.

## Inputs

- candidate validation findings (`candidate_findings`)
- canonical/sanitized Markdown (SAFE)
- conversion contract (text_origin, ocr_pages, warnings)
- source excerpts when available

## Checks

```
missing pages
broken heading hierarchy
damaged or flattened tables
lost captions / exhibit labels
unreadable or misordered OCR text
lost page / sheet / slide boundaries
unclear or overstated confidence
source traceability
```

## Output

```
verdict: acceptable | needs_revision | failed
findings: [ confirmed/rejected with cited evidence ]
recommended_repairs: [ ... ]
known_limitations: [ ... ]
second_pass_recommendation: true | false
```

## Reviewer rule

Candidate findings are evidence, not conclusions. Do not run conversion, do not modify
private artifacts, do not invent missing source content. Do not claim fidelity that
validation did not confirm.

Runtime install: this blueprint is shipped, not installed. Installing as a live
subagent is an `install-runtime-assets` step. Tool-native templates:
`assets/agent-templates/claude/document-fidelity-reviewer.md`,
`assets/agent-templates/codex/document-fidelity-reviewer.toml`.
