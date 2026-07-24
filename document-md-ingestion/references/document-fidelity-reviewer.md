# Reviewer Blueprint: document-fidelity-reviewer

Purpose: judge whether the Markdown accurately represents the source document well
enough for the requested use.

## Skill interaction

The [`document-md-ingestion` skill](../SKILL.md#reviewer-routing) invokes this
reviewer after deterministic conversion and validation produce candidate evidence.
The skill supplies only the artifacts allowed by the
[reviewer contract](reviewer-contract.md); see the
[conversion contract](conversion-contract.md) and
[validation contract](validation-contract.md) for the upstream evidence.

The reviewer returns judgment to the skill. It does not invoke the skill, run
conversion or sanitization, export artifacts, or install runtime assets.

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
