# Canonical Markdown Header (template)

Prepended to canonical (and sanitized) Markdown in the safe-to-send zone. Carries
the text-origin banner so downstream readers know how much to trust the text.
Scrubbed: no real source path/name/matter id.

```
---
document: <public_slug>
matter: <matter_alias | none>
run: <run_id>
text_origin: <embedded_text | ocr | mixed>
ocr_pages: <[] | [3,4,7]>
confidence: <high | medium | low>
requires_review: <true | false>
privacy_mode: <off | detect_only | redact | pseudonymize>
residual_risk: <low | medium | high>
generated_by: document-md-ingestion
---

> Conversion note: this Markdown was generated from a source document. Where
> text_origin is `ocr` or `mixed`, names, dates, account numbers, and amounts may
> contain recognition errors and should be verified against the source.
```
