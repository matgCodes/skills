# Privacy Report (template)

Two outputs are produced:

- PRIVATE `privacy-report.private.md` - may reference real values/spans.
- safe-to-send `privacy-report.md` + `privacy-summary.json` - counts + categories only.

This template is the safe-to-send report. It never asserts the document is "safe";
it states residual risk honestly.

```
Document:     <public_slug>
Matter:       <matter_alias | none>
Run:          <run_id>
Privacy mode: <off | detect_only | redact | pseudonymize>
Alias scope:  <run | matter>
Alias map:    PRIVATE (not exported)

Detected (counts only):
  PERSON: <n>
  CHILD: <n>
  ADDRESS: <n>
  BANK_ACCOUNT: <n>
  COURT_CASE_ID: <n>
  ... (categories with counts, no real values)

Residual risk: <low | medium | high>
  not_redacted:       <categories intentionally kept, e.g. dates, amounts>
  low_confidence:     <count of spans below the confidence floor>
  ocr_flagged:        <count of OCR-derived spans needing human verification>
  unresolved_markers: <count of leftover privacy markers>

Recommendation:
- <next step: manual review of flagged spans, etc.>
```

privacy-summary.json carries the same `residual_risk` structure as machine-readable
fields. No real values appear in either SAFE artifact.
