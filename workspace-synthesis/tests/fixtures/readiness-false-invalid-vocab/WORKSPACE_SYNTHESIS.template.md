---
artifact_type: workspace_synthesis
schema_version: "1.0"
generated_support: true
canonical: false
workspace_root: "__WORKSPACE_ROOT__"
discovery_mode: bounded_recursive
synthesis_state: incomplete
cleanup_plan_ready: false
---

## Coverage

```yaml
scanned:
  - path: "."
    read_depth: filename_only
deep_read:
  - path: "README.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations:
  - "Action candidate vocabulary needs correction before cleanup planning."
```

## Workspace Thesis

Incomplete synthesis retained for validation of readiness gating.

## Competing Interpretations

Insufficient evidence.

## Source-of-Truth Map

```yaml
candidates:
  - claim: "Fixture purpose"
    scope: "workspace"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: low
    confidence_reason: "Only one file was checked."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Incomplete fixture"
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
  - subject: "."
    relation: contains
    object: "README.md"
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```

## Overlap Classification

```yaml
findings: []
```

## Stale or Conflicting Material

Insufficient evidence.

## Structural Opportunities

Correct invalid action vocabulary before cleanup planning.

## Action Candidates

```yaml
candidates:
  - action: delete_now
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: low
    confidence_reason: "Intentional invalid vocabulary fixture."
```

## Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "fixture"
    locator: "full file"
```

## Notes for Downstream Skills

Treat this artifact as exploratory only because cleanup readiness is false.
