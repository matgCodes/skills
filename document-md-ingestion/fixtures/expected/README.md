# Fixtures: expected

Expected outputs for the sample documents, used to regression-check scripts.

For each sample, capture the SAFE-zone expectations:
- sanitized / canonical Markdown shape
- conversion contract fields (text_origin, ocr_used, status)
- privacy summary (category counts, residual_risk)
- validation findings (status, key finding types)

Expected outputs are scrubbed and synthetic only - no real values, because the inputs
are synthetic. Suggested first end-to-end check: a single non-sensitive file proving
the artifact loop (raw -> sanitized -> canonical -> reports -> findings) without using
private data.
