# Reviewer Contract

Mirrors the existing `instruction-chain-reviewer` / `compare_instruction_chain.py`
pattern: scripts produce candidate evidence; reviewers provide judgment.

## Script output contract

```
role: candidate_evidence
final_judgment: false
consumer: document-fidelity-reviewer | privacy-reviewer
primary_findings_field: candidate_findings
```

## Reviewer rule

Candidate findings are evidence, not conclusions. A reviewer judges them against the
actual artifacts (and source excerpts when available), confirms or rejects each, and
issues a verdict with cited evidence.

## Reviewers (v1: blueprints only)

- `document-fidelity-reviewer` - does the Markdown represent the source well enough
  for the requested use? (see `references/document-fidelity-reviewer.md`)
- `privacy-reviewer` - is the sanitized Markdown safe enough for the intended
  boundary? (see `references/privacy-reviewer.md`)

## Verdict shape

```
verdict: acceptable | needs_revision | failed
findings: [ ... confirmed/rejected with evidence ... ]
recommended_repairs: [ ... ]
known_limitations: [ ... ]
second_pass_recommendation: true | false
```

Reviewers do not run conversion, do not silently modify private artifacts, and do not
invent missing source content. v1 ships blueprints; installing live subagents is an
`install-runtime-assets` step.

## Reviewer operational trace (PRIVATE)

When a live reviewer subagent is invoked, the prompt typically contains absolute
artifact paths so the reviewer can read the files. Reviewer-side transcripts may
include excerpts of the artifacts (including raw values when the reviewer is allowed
to read PRIVATE files - e.g. `document-fidelity-reviewer` reading raw markdown).

Treat these as PRIVATE operational trace:

```
reviewer prompt text         -> PRIVATE
absolute paths in the prompt -> PRIVATE (host directory leakage otherwise)
reviewer transcript          -> PRIVATE (may include excerpts of artifacts)
reviewer-side tool calls     -> PRIVATE
```

Safe-to-send reports may record ONLY the reviewer's:

```
reviewer_name
pass number (if multiple passes)
verdict           # acceptable | needs_revision | failed
residual_risk     # low | medium | high
safe_to_send      # true | false
one-line rationale (scrubbed - no paths, no raw values)
```

Never paste the full reviewer prompt or transcript into a safe-to-send artifact.
