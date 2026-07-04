# File-Type Rules

Per-type adapter selection and known fidelity risks. v1 backends only.

## PDF

- Text-first. Use `pdftotext` when a text layer is present.
- Fall back to `tesseract` OCR only when the text layer is absent or below the
  characters-per-page floor.
- Mixed PDFs: extract text per page; OCR only the low-text pages. Record `ocr_pages`.
- Risks: missing pages, broken reading order, flattened tables, lost exhibit labels,
  OCR errors in names/dates/accounts/amounts.

## Scanned PDF / image

- OCR via `tesseract`. `text_origin: ocr`, `requires_review: true`, lower confidence.
- v1 uses the installed OCR binary. No custom OCR engine, no error-correction model.

## DOCX / PPTX / XLSX

- `soffice` (LibreOffice headless).
- PPTX: preserve speaker notes. XLSX: preserve sheet boundaries; do not merge sheets.
- Risks: lost speaker notes, merged columns, dropped sheets, duplicated headers/footers.

## CSV / JSON / XML / HTML

- Direct text adapter to Markdown (tables/code/structure as appropriate).
- Risks: incorrect numeric formatting, flattened structure.

## Optional

- `markitdown` / `markitdown-mcp` adapters when installed/connected. Same contract,
  same downstream privacy + validation. Never required.
