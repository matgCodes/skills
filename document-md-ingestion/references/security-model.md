# Security Model

The project is judged not by whether it can convert one file, but by whether it
creates a repeatable, inspectable, privacy-aware ingestion loop without leaking
sensitive identifiers.

## Threats

1. Cloud-storage leakage - private artifacts (raw Markdown, alias map, sensitive
   spans) written into an iCloud/Dropbox/Drive/OneDrive/Box/Obsidian/git-tracked
   folder auto-upload without anyone deciding to share them.
2. Cloud-model exposure - raw, unsanitized text sent into a cloud model's context.
3. Alias-map exposure - the `real value <-> alias` mapping reaching a safe zone,
   an MCP return, or a model. This single file defeats pseudonymization if leaked.
4. Path / matter-id leakage - real filenames, source paths, or matter ids embedded
   in otherwise-safe outputs.
5. OCR corruption - recognition errors in names, dates, account numbers, or amounts
   silently treated as truth.
6. MCP overreach - an MCP server reading local files or exposing content if
   misconfigured, or becoming the whole workflow so privacy runs too late.

## Enforcement points

- `resolve_workspace.py` allocates all paths. Private artifacts resolve under the
  local-only `PRIVATE_ROOT`. The public/safe zone gets opaque slug + matter alias.
- Cloud-sync write guard: `privacy_write_policy: strict` (default) refuses a private
  write under a synced/shared/VCS path. Matching is on path COMPONENTS, not
  substrings. Override requires `--allow-unsafe-private`.
- Default private root: `~/Library/Application Support/document-md-ingestion/private/`.
  This is outside iCloud "Desktop & Documents" and outside typical sync roots.
- Source files are read + hashed, never copied by default.
- Sanitization runs before any cloud-model step when mode is redact/pseudonymize.
- `detect_only`: Markdown stays in the PRIVATE zone - no safe-to-send export.
- `off`: cloud-model use of the Markdown requires EXPLICIT user confirmation.
- Stubs fail loud: a not-yet-implemented privacy step exits non-zero rather than
  emitting a passthrough that looks sanitized.
- Reports state residual risk and never assert "safe".
- Script `--json` flags emit PRIVATE output to stdout. Each payload carries an
  in-band `_zone: PRIVATE` marker plus a `_warning` field. Do NOT pipe `--json`
  output into cloud-model context, public reports, or safe-to-send artifacts.
  Disk artifacts are self-marked by `.private.json` suffix and PRIVATE-zone path.

## MCP return-channel boundary (mcp/server.py)

The optional MCP server adds a NEW boundary the filesystem model does not cover:
a tool's JSON-RPC response. "File is in the safe-to-send zone" is NOT the same
predicate as "safe to return to a model". Enforcement:

- Tool results are built from an explicit allowlist of safe fields; only the
  literal bytes of a safe-to-send-zone file cross as free text (allowlist by
  construction, not denylist scan).
- BODY artifacts (sanitized/canonical) are withheld when validation `status` is
  `failed`/`hard_fail` OR `privacy_mode` is `off` (unredacted by design).
- Retrieval tools take an opaque `run_id`/`public_slug`, never an artifact path;
  `run_id` is regex- and containment-checked (`..`/absolute/symlink escape refused).
- The error channel is scrubbed: subprocess stderr (which may carry private paths)
  is logged server-side, never returned to the client.
- A single outgoing chokepoint refuses any result containing a private marker
  (private-root path, `_zone: PRIVATE`) as defense-in-depth.
- Reviewer subagents are NOT server tools (the server cannot spawn agents); the
  AI agent runs them against the safe-to-send artifacts.

Proven by `tests/mcp_boundary_test.py` (adversarial: plants known private values,
calls every tool, asserts zero leakage).

## Guard decision table

```
decision = safe                  private root has no sync/VCS markers
decision = blocked               markers + policy strict + no override  -> exit 3
decision = allowed_with_warning  markers + policy warn
decision = unchecked             policy off
```

## Boundary, restated

"Safe-to-send" = safe for the configured boundary (typically a cloud AI model)
given the active privacy mode. Not "public" or "anonymized."

```
raw.md                          -> PRIVATE
conversion-meta.private.json    -> PRIVATE
sensitive-spans.private.json    -> PRIVATE
alias-map.local.json            -> PRIVATE
alias-registry.local.json       -> PRIVATE
validation-findings.private.json -> PRIVATE
source-ref.private.json         -> PRIVATE
reviewer prompts / transcripts  -> PRIVATE (operational trace)
sanitized.md                    -> safe-to-send (in redact/pseudonymize)
canonical.md                    -> safe-to-send (in redact/pseudonymize)
conversion-report.md            -> safe-to-send (scrubbed)
privacy-report.md               -> safe-to-send (no real values)
validation-summary.json         -> safe-to-send (counts only)
privacy-summary.json            -> safe-to-send (counts only)
manifest.public.json            -> safe-to-send (scrubbed)
```
