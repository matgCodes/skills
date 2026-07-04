# tests

Script implementations exist under `../scripts/`; this directory is still a placeholder
for automated tests.

Before adding tests, read `../references/architecture.md` and the relevant contract in
`../references/`.

## First tests to add

### `resolve_workspace.py`

- default private root resolves as `safe`
- an iCloud / Documents / git path resolves as `blocked` under strict policy
- `--allow-unsafe-private` flips a blocked path to a write
- public slug + matter alias are opaque (no real filename / matter id substring)
- public manifest contains no real source path

### Pipeline scripts

Exercise against synthetic fixtures under `../fixtures/`:

- `convert_document.py` - text-first ladder, OCR fallback flags, fail-loud on missing tools
- `detect_sensitive_spans.py` - candidate spans only; no alias assignment
- `sanitize_markdown.py` - safe-zone scrubbing; alias map stays private
- `validate_markdown.py` - privacy leak detection; scrubbed export summary
- `build_conversion_report.py` / `build_privacy_report.py` - report contracts

### End-to-end

- dry run over a synthetic fixture through resolve -> convert -> detect -> sanitize ->
  validate -> reports (Milestone 6)

Verify behavior with `python3 ../scripts/<script>.py --help` and fixture runs; do not
assume pass/fail from this README alone.
