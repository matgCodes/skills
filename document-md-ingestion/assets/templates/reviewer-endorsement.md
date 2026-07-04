# Reviewer Endorsement (template)

The stable Reviewer Endorsement section appended to the operator run report when a
reviewer subagent was invoked. Locked after M6.

## Operator-facing shape (private-zone audit trail)

This is what the orchestrator records in its run report and in the PRIVATE
`validation-findings.private.json` / private reports. It documents the loop:
script evidence -> reviewer judgment -> action -> second-pass confirmation.

```
Reviewer Endorsement

privacy-reviewer:
  pass 1:
    verdict:           <acceptable | needs_revision | failed>
    finding:           <one-line summary of what the reviewer caught>
    action:            <what was changed in response>
  pass 2:
    verdict:           <acceptable | needs_revision | failed>
    residual_risk:     <low | medium | high>
    safe_to_send:      <true | false>

document-fidelity-reviewer:
  verdict:                       <acceptable | needs_revision | failed>
  second_pass_recommendation:    <true | false>
  residual limitation:           <documented v1 gap, if any>
```

## Safe-to-send shape (privacy-report.md / conversion-report.md)

Safe reports record ONLY the scrubbed reviewer verdict. They MUST NOT contain
reviewer prompt text, absolute paths used to invoke the reviewer, or the full
reviewer transcript - those are PRIVATE operational trace (see
`references/reviewer-contract.md`).

```
Reviewer endorsement:
  privacy-reviewer:           <acceptable | needs_revision | failed>
  residual_risk:              <low | medium | high>
  safe_to_send for the configured boundary:  <true | false>

  document-fidelity-reviewer: <acceptable | needs_revision | failed>
  second_pass_recommendation: <true | false>
```

## What never goes into safe-to-send

```
absolute paths used to invoke the reviewer
the full reviewer prompt text
reviewer-side tool calls or transcripts
raw artifact excerpts the reviewer was shown
```

These belong only in the PRIVATE operational trace.
