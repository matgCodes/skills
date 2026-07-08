---
artifact_type: workspace_synthesis
schema_version: "1.0"
generated_support: true
canonical: false
workspace_root: "__WORKSPACE_ROOT__"
discovery_mode: bounded_recursive
synthesis_state: complete
cleanup_plan_ready: true
---

## Coverage

```yaml
scanned:
  - path: "."
    read_depth: filename_only
deep_read:
  - path: "README.md"
  - path: "src/app.py"
  - path: "docs/status.md"
  - path: "docs/summary.md"
  - path: "records/city-request.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations: []
```

## Workspace Thesis

This is a mixed code and document workspace for an intake dashboard and related public works notes.

## Competing Interpretations

None found.

## Source-of-Truth Map

```yaml
candidates:
  - claim: "Workspace purpose"
    scope: "workspace"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README declares both the script and notes as workspace scope."
  - claim: "Active status"
    scope: "current work"
    path: "docs/status.md"
    evidence:
      - path: "docs/status.md"
        locator: "line 3"
    confidence: high
    confidence_reason: "Status note explicitly says the dashboard is active."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Intake dashboard workspace"
    path: "."
  - id: "file:README.md"
    type: file
    label: "README.md"
    path: "README.md"
  - id: "file:src/app.py"
    type: file
    label: "app.py"
    path: "src/app.py"
  - id: "file:docs/status.md"
    type: file
    label: "status.md"
    path: "docs/status.md"
edges:
  - from: "workspace:root"
    to: "file:README.md"
    label: contains
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
  - from: "file:docs/status.md"
    to: "file:src/app.py"
    label: references
    evidence:
      path: "docs/status.md"
      locator: "line 3"
    confidence: medium
  - from: "file:docs/summary.md"
    to: "file:records/city-request.md"
    label: summarizes
    evidence:
      path: "docs/summary.md"
      locator: "full file"
    confidence: medium
```

## Relationship Inventory

```yaml
relationships:
  - subject: "."
    relation: contains
    object: "src/app.py"
    evidence:
      path: "src/app.py"
      locator: "directory inventory"
    confidence: high
  - subject: "docs/status.md"
    relation: references
    object: "src/app.py"
    evidence:
      path: "docs/status.md"
      locator: "line 3"
    confidence: medium
  - subject: "docs/summary.md"
    relation: summarizes
    object: "records/city-request.md"
    evidence:
      path: "docs/summary.md"
      locator: "full file"
    confidence: medium
```

## Overlap Classification

```yaml
findings:
  - overlap_class: useful_summary
    summary: "Summary note restates city request context for a shorter audience."
    evidence:
      - path: "docs/summary.md"
        locator: "full file"
      - path: "records/city-request.md"
        locator: "full file"
    confidence: medium
```

## Stale or Conflicting Material

None found.

## Structural Opportunities

Consider cross-linking the code entry point and status note in a later cleanup plan.

## Action Candidates

```yaml
candidates:
  - action: cross_link
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
      - path: "docs/status.md"
        locator: "line 3"
    confidence: medium
    confidence_reason: "README and status note define related code/document scope."
  - action: keep
    target: "docs/summary.md"
    evidence:
      - path: "docs/summary.md"
        locator: "full file"
      - path: "records/city-request.md"
        locator: "full file"
    confidence: medium
    confidence_reason: "The overlap appears to be useful summary rather than bloat."
```

## Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "full file"
  - path: "src/app.py"
    read_depth: deep_read
    evidence_type: "code"
    locator: "full file"
  - path: "docs/status.md"
    read_depth: deep_read
    evidence_type: "status"
    locator: "full file"
  - path: "docs/summary.md"
    read_depth: deep_read
    evidence_type: "summary"
    locator: "full file"
  - path: "records/city-request.md"
    read_depth: deep_read
    evidence_type: "record"
    locator: "full file"
```

## Notes for Downstream Skills

The artifact includes enough cited paths for cleanup planning to verify code/document relationships without rediscovering the whole workspace.
