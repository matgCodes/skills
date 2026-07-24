# Reviewer Blueprint: privacy-reviewer

Purpose: judge whether the sanitized Markdown is safe enough for the intended
AI/context boundary.

## Skill interaction

The [`document-md-ingestion` skill](../SKILL.md#reviewer-routing) invokes this
reviewer after deterministic privacy detection and sanitization produce SAFE
candidate evidence. The skill supplies only the artifacts allowed by the
[reviewer contract](reviewer-contract.md) and
[privacy contract](privacy-contract.md).

The reviewer returns judgment and residual-risk findings to the skill. It does not
invoke the skill, access PRIVATE alias maps or raw Markdown, run sanitization,
export artifacts, or install runtime assets.

## Inputs

- candidate privacy leakage findings
- sanitized/canonical Markdown (SAFE)
- privacy summary (counts only) and residual-risk assessment
- privacy mode + alias scope

The privacy reviewer must NOT be given the alias map, the private sensitive spans
with real values, or raw private Markdown. It judges the SAFE artifacts.

## Checks

```
unredacted names / addresses / account numbers / child identifiers / case ids
alias consistency (same entity -> same alias)
over-redaction that damages meaning
under-redaction of personal identifiers
privacy mode applied correctly
public-path leakage (real paths / filenames in safe output)
matter-id leakage (raw matter id in safe output)
residual risk reasonableness
```

## Output

```
verdict: acceptable | needs_revision | failed
privacy_leakage_findings: [ ... ]
alias_consistency_findings: [ ... ]
recommended_changes: [ ... ]
residual_risk: low | medium | high
safe_to_send: true | false
```

## Reviewer rule

Candidate findings are evidence, not conclusions. Never assert the document is "safe"
in absolute terms; state residual risk. Flag, do not silently merge, ambiguous entity
matches.

Runtime install: shipped as a blueprint. Tool-native templates:
`assets/agent-templates/claude/privacy-reviewer.md`,
`assets/agent-templates/codex/privacy-reviewer.toml`.
