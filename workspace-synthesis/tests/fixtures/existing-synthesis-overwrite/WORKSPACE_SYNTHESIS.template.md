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
  - path: "notes/current.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations:
  - "Prior generated synthesis, if any, is treated only as context and is not represented as history."
```

## Workspace Thesis

This is the current generated support report for the workspace.

## Competing Interpretations

None found.

## Source-of-Truth Map

```yaml
candidates:
  - claim: "Current workspace purpose"
    scope: "workspace"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README and current notes agree."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Current workspace"
    path: "."
  - id: "file:README.md"
    type: file
    label: "README.md"
    path: "README.md"
edges:
  - from: "workspace:root"
    to: "file:README.md"
    label: contains
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```

## Relationship Inventory

```yaml
relationships:
  - subject: "README.md"
    relation: reinforces
    object: "notes/current.md"
    evidence:
      path: "README.md"
      locator: "line 1"
    confidence: medium
```

## Overlap Classification

```yaml
findings:
  - overlap_class: reinforcing
    summary: "README and current notes agree about current-state orientation."
    evidence:
      - path: "README.md"
        locator: "line 1"
      - path: "notes/current.md"
        locator: "full file"
    confidence: medium
```

## Stale or Conflicting Material

None found in current source files.

## Structural Opportunities

None found.

## Action Candidates

```yaml
candidates:
  - action: keep
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Current source evidence supports the workspace purpose."
```

## Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "full file"
  - path: "notes/current.md"
    read_depth: deep_read
    evidence_type: "current note"
    locator: "full file"
```

## Notes for Downstream Skills

This file is current generated support only. It does not preserve a visible synthesis history.
