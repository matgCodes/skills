# Operator Run Report (template)

The standard operator-facing summary emitted by the skill at the end of every
substantive run. Locked after M6 - this is the audit-trail shape.

```
Mode:              <inspect-only | convert-only | ingest | export | install-runtime-assets>
Target:            <scrubbed reference - public_slug, run_id, matter_alias if any>
Scope:             <one-line description of what this run did>
Scripts run:       <ordered list of scripts invoked + per-step rc>
Reviewer used:     <none | privacy-reviewer | document-fidelity-reviewer | both>
Files changed:     <PRIVATE + safe-to-send artifact CLASSES created, not raw paths>
Findings accepted: <reviewer or human findings that were acted on>
Findings rejected: <findings the orchestrator deliberately did not act on, and why>
Open risks:        <residual risk items, especially v2 limitations>
Next action:       <recommended next step or "done">
```

Followed by the Reviewer Endorsement block when reviewers were invoked - see
`reviewer-endorsement.md` for the exact shape and the PRIVATE-vs-SAFE rules.

## Wording rules (mirror the report scripts)

- Never use "safe", "anonymous", "anonymized", "guaranteed private", "fully sanitized".
- Use "sanitized", "pseudonymized", "safe-to-send for the configured boundary",
  "residual risk: low | medium | high", "review required: true | false".
- "Files changed" lists artifact CLASSES (e.g. `raw_markdown`, `sanitized_markdown`,
  `validation_summary`) - never raw private values, never absolute paths from the
  PRIVATE zone.
