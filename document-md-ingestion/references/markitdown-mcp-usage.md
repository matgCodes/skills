# MarkItDown / MCP Usage (optional adapter)

MCP is a tool interface an AI client can call. In this skill it is an optional
adapter, not the core. The workflow must remain usable from a terminal, testable
without an AI client, and auditable from saved artifacts.

## Where MCP fits

```
AI client -> calls local MCP tool -> local server converts file -> raw Markdown returned
```

The returned raw Markdown then continues through the same privacy + validation loop
as any other converter output. MCP changes the conversion backend only.

## Important boundaries

- Local conversion does not mean local AI. If the model is cloud-hosted, the converted
  text may still enter cloud context - so the privacy layer runs before cloud analysis.
- MCP must never return or receive the alias map, sensitive spans, or raw private
  Markdown into model context.
- Set `conversion_mode: mcp` and record `mcp_server_name` in the conversion contract.

## Risks

- An MCP server can read local files depending on permissions.
- It can expose sensitive content if misconfigured.
- It can make workflow behavior implicit and hard to test if treated as the core.

## v1 stance

Document MarkItDown MCP as an optional adapter. Keep scripts primary. A custom
ingestion MCP server (wrapping the full workflow) is a v2+ consideration, after the
core contracts stabilize.
