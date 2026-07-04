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
