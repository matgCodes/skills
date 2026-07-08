# document-md-ingestion MCP server

A thin, local, stdlib-only stdio MCP server that exposes the verified ingestion
scripts as tools an AI client can call. It is a doorway, not the engine: every
tool shells out to `../scripts/` and preserves their contracts and fail-loud
behavior.

## Doctrine

```
deterministic scripts produce artifacts and candidate evidence
reviewer subagents judge boundary safety and fidelity
the skill orchestrates the sequence and records the audit trail
```

The MCP server is the safe-to-send zone exposed as tool calls. If your AI client
is cloud-hosted, whatever a tool returns enters cloud context - so the tools
return safe-to-send content only.

## Tools

| Tool | Returns |
|------|---------|
| `inspect_document(source_path)` | Dry-run plan: predicted converter, file type, sync-guard status. Creates nothing. |
| `ingest_document(source_path, privacy_mode="pseudonymize", alias_scope="run", matter_id?)` | Scrubbed run status + the NAMES of safe-to-send artifacts. **Not** the document body. |
| `get_safe_artifact(run_id, artifact_name)` | Content of ONE whitelisted safe artifact. Body artifacts withheld on a failed run. |
| `export_safe_artifacts(run_id, output_root)` | Copies safe artifacts to a folder (never the PRIVATE zone). |
| `review_safe_artifacts(run_id)` | Placeholder - reviewers are agent subagents, not server tools. |

Two-step retrieval is deliberate: `ingest_document` never puts the document body
in the response; the client must explicitly call `get_safe_artifact` for content.

### Whitelisted safe artifacts (the only things `get_safe_artifact` will serve)

```
sanitized_markdown   canonical_markdown   conversion_report
privacy_report       validation_summary   privacy_summary   manifest_public
```

Never served: raw markdown, alias map/registry, sensitive spans, private
findings, source-ref, private reports, reviewer transcripts, absolute private paths.

## Security boundary (enforced)

- **Allowed source roots**: `DMI_ALLOWED_SOURCE_ROOTS` (colon-separated; default `$HOME`).
  Sources outside are refused.
- **Path containment**: `run_id`, `source_path`, and resolved artifact paths are
  `resolve()` + `relative_to()` checked; `..`, absolute override, and symlink
  escape are refused. `run_id` must also match `^[A-Za-z0-9._-]+$`.
- **Independent body gate (status AND mode)**: `get_safe_artifact` re-reads the
  run's `validation-summary.json` and withholds the BODY artifacts
  (sanitized/canonical) when **either** `status: failed` / `hard_fail` **or**
  `privacy_mode: off`. Off-mode output is unredacted by design; it may sit in the
  export zone by storage consent, but it is never returned to a model.
- **Error channel scrubbed**: subprocess `stderr` (which can contain absolute
  private paths) is logged to the server's own stderr, never forwarded to the
  client. Tool errors are generic.
- **Outgoing backstop**: a single chokepoint scans every tool result (success and
  error) for private markers (the private-root path, the `_zone: PRIVATE` marker)
  and downgrades any match to a generic refusal. Allowlist construction is the
  primary guarantee; this is defense-in-depth.
- **No raw private content or absolute private paths** appear in any tool result.
- **stdout hygiene**: only JSON-RPC frames on stdout; all logs on stderr.

The MCP **return channel** is a distinct boundary from the filesystem one: "file
is in the safe-to-send zone" is not the same predicate as "safe to return to a
model" (off-mode and failed-validation are where they diverge).

## Run it standalone (verify before wiring)

```bash
# It speaks newline-delimited JSON-RPC 2.0 on stdio.
DMI_ALLOWED_SOURCE_ROOTS="/Users/mag_station/Documents" python3 mcp/server.py
# then paste, one per line:
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"inspect_document","arguments":{"source_path":"/absolute/path/to/file.pdf"}}}
```

## Wire into a client

### Claude / generic MCP client
Copy the block in `config.example.json` into your client's `mcpServers` map.

### Codex (`~/.codex/config.toml`)
```toml
[mcp_servers.document-md-ingestion]
command = "python3"
args = ["/Users/mag_station/.agents/skills/document-md-ingestion/mcp/server.py"]
env = { DMI_ALLOWED_SOURCE_ROOTS = "/Users/mag_station/Documents" }
```

## Boundary test

`tests/mcp_boundary_test.py` is the adversarial proof: it plants known private
values (`John Doe`, `john.doe@example.com`, the absolute source path, the alias
map), drives every tool through the real `handle()`, and asserts none of them
leak into any response or error. It also checks the discriminating cases:
off-mode body withheld, failed-validation body withheld, hostile `run_id`
(`..`/absolute) refused, error channel scrubbed, and the outgoing backstop.

```bash
python3 tests/mcp_boundary_test.py    # exit 0 = boundary held
```

## Known-open item

The one thing that can only be confirmed at wiring time is that a real MCP client
negotiates the handshake and lists/calls tools - the stdlib server pins
`protocolVersion` `2024-11-05`. If a client fails to connect, that is a
protocol-negotiation issue, not a logic issue; the official `mcp` SDK is the
fallback if a client needs a newer negotiated version. Note: do not name the
fallback package dir `mcp/` next to this server - a local `mcp/` shadows the real
SDK on import from the skill root.

## Recommended first-contact flow (matches SKILL.md)

```
inspect_document        -> see the plan
ingest_document mode=detect_only  -> see categories, no body produced
(review PRIVATE findings locally)
ingest_document mode=pseudonymize -> produce sanitized body
get_safe_artifact ...sanitized_markdown
(agent runs privacy-reviewer on the safe artifacts)
```
