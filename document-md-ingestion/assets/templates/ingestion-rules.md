# Ingestion Rules (template)

Reusable, externalized learning captured per document type or matter. This is the
"rules = learning" layer: write down conversion quirks instead of relying on memory.

```
Scope: <file type | matter_alias | converter>
Learned:
- <e.g. this bank's statements: account numbers appear as "ending NNNN"; map to BANK_ACCOUNT>
- <e.g. this court's PDFs: exhibit labels live in the footer; preserve them>
- <e.g. scanned declarations: OCR confuses 0/O in case numbers; flag COURT_CASE_ID>

Converter defaults:
- preferred_adapter: <pdftotext | soffice | tesseract | ...>
- ocr_floor: <chars-per-page>

Privacy defaults:
- privacy_mode: <pseudonymize>
- alias_scope: <run | matter>
- extra_categories_to_watch: [ ... ]
```

Rules live with the skill or matter, never embedded with real private values.
