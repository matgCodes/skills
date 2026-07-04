# Validation Contract

Validation produces candidate findings about conversion fidelity AND privacy safety.
Findings are evidence for the reviewers, not final judgment. Validation is the safety
net that proves the privacy layer did not leak; it does not merely check structure.

## Output split (findings can themselves be sensitive)

Validation findings may contain raw line excerpts, suspicious remaining strings, and
source/sanitized diffs - so they use the same private/safe split as sensitive spans
and alias maps:

```
PRIVATE:       metadata/<slug>.validation-findings.private.json
               (raw excerpts, line references, suspicious strings, detailed diffs)

safe-to-send:  metadata/<slug>.validation-summary.json
               (counts, categories, status, residual_privacy_risk, scrubbed warnings only)
```

Never put actual flagged strings, raw excerpts, or source paths in the safe summary.

## Validation classes

```
artifact-zone validation            # right files in right zones
raw-fragment leakage validation     # detected raw values absent from sanitized MD
remaining-pattern validation        # PII-like patterns still present (possible recall misses)
ocr-risk validation                 # OCR-derived content carries review-required status
overlap/replacement integrity       # overlapping spans replaced once, no tail survivors
alias-map separation validation     # alias map never in safe-to-send
source-path / filename leakage       # no real path or filename in safe-to-send
safe-report leakage validation      # summaries/reports carry no real values
Markdown structure validation       # headings, tables, page/sheet/slide coverage
```

## Findings produced

```
completeness findings        # missing pages/sections vs source expectation
structure findings           # heading hierarchy, lists, ordering
table findings               # table integrity, merged columns, flattened tables
ocr findings                 # OCR-derived spans in names/dates/accounts/amounts
privacy leakage findings     # unresolved aliases, leftover real values, path/matter leakage
remaining-pattern findings   # possible_undetected_person_like_text, account-like numbers
page/sheet/slide coverage    # PDF pages, XLSX sheets, PPTX slides + speaker notes
```

## Recall-gap scanning (warn, do not re-detect)

Validation actively scans the sanitized Markdown for PII-like patterns that M4-B's
context-cued detector may have missed - to warn, not to replace the detector:

```
two capitalized words in free prose
title + capitalized surname
email local-part names
"v." caption names
mother/father/petitioner/respondent labels not already aliased
account-like / card-like digit runs
```

These produce PRIVATE findings (with the strings) and a safe summary like:

```
possible_remaining_identifier_patterns: 3
residual_privacy_risk: medium
review_required: true
```

The context-cued PERSON recall gap is residual risk, NOT proof of safety.

## residual_privacy_risk

```
residual_privacy_risk: low | medium | high
```

Rises with: any detected raw value still present in sanitized MD (-> high), remaining
PII-like patterns, OCR-derived content, kept quasi-identifiers, unresolved markers.

Never claim "safe" or "anonymous". Use "safe-to-send for the configured boundary" or
"sanitized".

## OCR flag rule

Any span derived from OCR text (`text_origin` of `ocr` or `mixed`) that falls in a
name, date, account number, or dollar amount is flagged `requires_review`. OCR errors
in these fields are high-impact for legal/financial documents.

## Status values

```
conversion_status / validation_status: pass | needs_review | failed
```

`pass` is never emitted off a stub or unverified input. When in doubt, `needs_review`.

## candidate_findings format

```
{
  "finding_id": "...",
  "type": "completeness | structure | table | ocr | privacy_leakage | coverage",
  "severity": "info | warn | error",
  "location": "page/section/cell",
  "detail": "...",
  "evidence": "...",
  "requires_review": true | false
}
```

## Reviewer handoff

Validation hands `candidate_findings` to the reviewers. It does not make final
semantic judgments and does not rewrite the document. See
`references/reviewer-contract.md`.
