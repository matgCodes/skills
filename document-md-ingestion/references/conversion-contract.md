# Conversion Contract

Defines how a source file becomes raw Markdown, and what the conversion records.
The converter is an adapter. Raw Markdown is always written to the PRIVATE zone.

## Converter adapter layer

```
markitdown adapter        (optional, when installed)
markitdown-mcp adapter    (optional, when connected)
pdftotext adapter         (PDF text layer)
tesseract OCR adapter     (scanned PDF / image fallback)
soffice adapter           (DOCX / PPTX / XLSX via LibreOffice headless)
direct text adapter       (CSV / JSON / XML / HTML)
```

Adapters are tried by file type and availability. MarkItDown and MCP are never
required; the local backends are sufficient for v1.

## PDF text-vs-OCR ladder (text-first)

```
PDF text layer >= threshold      -> pdftotext   (text_origin: embedded_text)
PDF text layer none / below floor -> tesseract    (text_origin: ocr, requires_review: true)
PDF mixed                         -> pdftotext per page; tesseract ONLY for pages
                                     below the floor (text_origin: mixed, ocr_pages: [...])
```

- Do not OCR every PDF by default. OCR is slower and introduces recognition errors.
- The "low text layer" test is a simple, configurable heuristic (characters-per-page
  floor). It is not layout analysis. Default floor is conservative and configurable.

## OCR floor defaults (v1)

Two thresholds drive per-page OCR routing (both configurable via CLI):

```
hard_empty_floor_chars_per_page = 25   # below this -> OCR (assume scanned/empty)
ocr_floor_chars_per_page        = 80   # below this -> OCR (sparse text, low trust)
```

Per-page decision:

```
chars < hard_empty_floor   -> OCR (assume scanned)
chars < ocr_floor          -> OCR (sparse, embedded text unreliable)
chars >= ocr_floor         -> use embedded text
```

Document-level outcome:

- all pages embedded -> `text_origin: embedded_text`, `confidence: high`
- all pages OCR      -> `text_origin: ocr`, `confidence: medium`, `requires_review: true`
- mixed              -> `text_origin: mixed`, `ocr_pages: [...]`, `confidence: medium`,
                        `requires_review: true`

Defaults chosen conservatively for legal/financial documents where missing text
on a page is worse than slow OCR.

## Contract fields (recorded per run)

```
source_path | source_uri        # PRIVATE only - never exported
source_hash                      # sha256 of source bytes
source_file_type
converter_name
converter_version
conversion_mode: cli | python | mcp | manual
mcp_server_name                  # when conversion_mode == mcp
text_origin: embedded_text | ocr | mixed
ocr_used: true | false
ocr_pages: []                    # page numbers OCR'd (mixed/ocr)
confidence: high | medium | low
requires_review: true | false
output_raw_markdown_path         # PRIVATE
conversion_status: pass | needs_review | failed
known_conversion_warnings: []
created_at
```

## Trust rules

- Embedded text is trusted higher than OCR text by default.
- Any OCR involvement sets `requires_review: true` and lowers `confidence`.
- The canonical Markdown header carries a text-origin banner (see
  `assets/templates/canonical-markdown-header.md`).
- Conversion never claims `pass` on a stub or unverified run.

## Boundaries

The converter is responsible for taking a source, running a configured backend,
producing raw Markdown, and recording converter metadata. It is not responsible for
privacy, canonical cleanup, semantic analysis, or legal/financial interpretation.

## Tooling output (privacy)

`convert_document.py --json` prints the full conversion meta to stdout. This
output is PRIVATE - it contains `source_path`, `source_hash`, the real filename,
and any private path strings. Do NOT pipe `--json` output into cloud-model
context, a public report, or any safe-to-send artifact.

The stdout payload carries an in-band `_zone: PRIVATE` marker and a `_warning`
field so downstream callers can detect and refuse it.

The on-disk sidecar at `plan.private.conversion_meta_private` is also PRIVATE
(self-marked by its `.private.json` suffix and PRIVATE-zone location).
Downstream scripts should read it from the PRIVATE zone, not from stdout pipes.
