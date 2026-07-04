---
name: document-intake
description: Shell-first document intake workflow for messy folders, PDFs, screenshots, notes, and coordination documents. Use when the user asks to review a folder, inspect documents, extract key facts, summarize PDFs, draft document-backed emails/memos/handoffs, create an inventory, reconcile file contents, or turn scattered files into concise next actions.
---

# Document Intake

## Purpose

Turn messy local files into usable outputs: inventories, summaries, tables, emails, memos, handoffs, open-question lists, and next actions.

## Core Rule

Verify files before drafting. Do not summarize, cite, or rely on a file that was not found, opened, or extracted.

## Default Workflow

1. Identify the target folder, files, or attachments. If no path is provided, use the current working directory.
2. Inventory files first with shell tools such as `rg --files`, `find`, `ls`, `file`, and `wc`.
3. For PDFs, extract text with `pdftotext` when available before summarizing.
4. For Word, Excel, images, or scanned PDFs, use the appropriate document/spreadsheet/OCR workflow when needed.
5. Pull out concrete facts: dates, names, amounts, deadlines, decisions, requirements, conflicts, and open questions.
6. Draft the requested output in concise Markdown/plain text unless the user asks for another format.
7. End with a short actionable instruction.

## When To Use Python

Use Python only when shell tools are not enough, such as:

- Structured extraction
- Side-by-side comparison
- Batch document analysis
- Tables or spreadsheets that need parsing
- Repeated extraction across many files

Do not build apps, frameworks, databases, or automations for ordinary document review unless the user asks.

## Common Output Shapes

### Folder Inventory

Return:

- Files found
- What each file appears to be for
- Files worth opening first
- Missing or confusing items
- Recommended next action

### Document Extraction

Return:

- Key points
- Important details table
- Conflicts or inconsistencies
- Open questions
- Recommended next action

### Clean Draft

Return:

- Subject line when drafting email
- Copy-ready draft
- Brief note on assumptions or missing facts, only when needed

### Handoff

Return:

- Brief summary
- Current status
- Decisions made
- Open items
- Owners or responsible parties if known
- Next actions

### Decision Support

Return:

- Recommendation
- Why it is strongest
- Risks
- What would change the recommendation
- Next 3 actions

## Guardrails

- Flag uncertainty instead of guessing.
- Keep project-specific facts scoped to the folder or files being reviewed.
- Do not turn one prior email/document task into a global rule.
- Prefer practical, plain-English outputs over polished but vague summaries.
- If no documents are found, say so and provide the narrowest next step.
