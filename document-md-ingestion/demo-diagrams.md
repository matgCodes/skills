# document-md-ingestion - demo diagrams

## 1. The privacy boundary

```mermaid
flowchart LR
    D[Document] --> I[ingest]
    I --> P[PRIVATE<br/>raw values + alias map<br/>stays on your machine]
    I --> S[safe-to-send<br/>aliased Markdown]
    S --> AI[Cloud AI model]
```

Raw values never reach the model - only the aliased version does.

## 2. The pipeline

```mermaid
flowchart LR
    convert --> detect --> sanitize --> validate --> report
```

## 3. The MCP server

```mermaid
sequenceDiagram
    AI->>Server: ingest(document)
    Server->>Server: convert, detect, sanitize
    Server-->>AI: status + aliased text only
    Note over AI,Server: raw values + paths never cross
```

## 4. Detailed MCP privacy boundary

```mermaid
sequenceDiagram
    actor AI as AI client (cloud)
    participant MCP as MCP server (local, stdlib)
    participant SC as scripts pipeline
    participant PZ as PRIVATE root
    participant SZ as safe-to-send zone

    AI->>MCP: ingest_document(source, pseudonymize)
    MCP->>SC: resolve, convert, detect, sanitize, validate, report
    SC->>PZ: raw.md, sensitive-spans, alias-map (PRIVATE)
    SC->>SZ: sanitized.md, reports, summary (scrubbed)
    MCP-->>AI: status, residual_risk, public_slug, artifact NAMES
    Note right of AI: no document body, no PII

    AI->>MCP: get_safe_artifact(run_id, sanitized_markdown)
    MCP->>SZ: read sanitized.md
    MCP->>MCP: gate - status not failed AND mode not off
    MCP-->>AI: content with [PERSON_001] aliases only

    AI->>MCP: get_safe_artifact on a failed or off-mode run
    MCP->>MCP: body_withhold_reason() fires
    MCP-->>AI: REFUSED - body withheld

    Note over PZ,SZ: PRIVATE artifacts read server-side only.<br/>Raw values, alias map, source path never reach the AI client.
```
