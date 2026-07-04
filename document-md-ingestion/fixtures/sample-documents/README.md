# Fixtures: sample-documents

Non-sensitive, fake input files for controlled checks. Use ONLY synthetic content.

Rules:
- No real names, addresses, account numbers, case numbers, or minors.
- Use obviously fake values (e.g. `John Doe`, `Case TEST-000`, `account ending 0000`).
- Cover the v1 conversion paths over time: a text PDF, a scanned/image PDF (for OCR),
  a DOCX, a PPTX with speaker notes, an XLSX with multiple sheets, and a CSV.

Real documents and any private artifacts never go here. They belong only in the local
private workspace (`~/Library/Application Support/document-md-ingestion/private/`).
