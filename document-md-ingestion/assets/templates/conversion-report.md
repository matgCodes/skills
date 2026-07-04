# Conversion Report (template)

Safe-to-send report. Scrubbed: no real source path, filename, or matter id.

```
Document:        <public_slug>
Matter:          <matter_alias | none>
Run:             <run_id>
File type:       <source_file_type>
Converter:       <converter_name> <converter_version> (mode: <conversion_mode>)
Text origin:     <embedded_text | ocr | mixed>
OCR used:        <true | false>   pages: <ocr_pages>
Confidence:      <high | medium | low>
Requires review: <true | false>
Status:          <pass | needs_review | failed>

Warnings:
- <known_conversion_warnings...>

Notes:
- <manual review needed, structural caveats...>
```

`pass` must not appear unless validation confirmed it. Stub or unverified runs report
`needs_review` or `failed`.
