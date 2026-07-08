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
  - path: "notes.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations:
  - "Parent directory intentionally not scanned."
```

## Workspace Thesis

The active workspace is the nested `child` folder, not its parent.

## Competing Interpretations

None found inside the active root.

## Source-of-Truth Map

```yaml
candidates:
  - claim: "Active nested workspace root"
    scope: "workspace"
    path: "notes.md"
    evidence:
      - path: "notes.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "Only the child note was deep-read; parent context was intentionally out of scope."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Nested child workspace"
    path: "."
  - id: "file:notes.md"
    type: file
    label: "notes.md"
    path: "notes.md"
edges:
  - from: "workspace:root"
    to: "file:notes.md"
    label: contains
    evidence:
      path: "notes.md"
      locator: "directory inventory"
    confidence: high
```

## Relationship Inventory

```yaml
relationships:
  - subject: "."
    relation: contains
    object: "notes.md"
    evidence:
      path: "notes.md"
      locator: "directory inventory"
    confidence: high
```

## Overlap Classification

```yaml
findings: []
```

## Stale or Conflicting Material

None found.

## Structural Opportunities

None found.

## Action Candidates

```yaml
candidates:
  - action: keep
    target: "notes.md"
    evidence:
      - path: "notes.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "The note is in the active nested root."
```

## Evidence Checked

```yaml
records:
  - path: "notes.md"
    read_depth: deep_read
    evidence_type: "workspace note"
    locator: "full file"
```

## Notes for Downstream Skills

All paths are relative to the nested child workspace. Do not climb into the parent folder unless the user expands scope.
