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
  - path: "docs/current.md"
  - path: "tracker.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations: []
```

## Workspace Thesis

The README declares a legacy archived tool, but current notes and tracker evidence indicate active public works intake work.

## Competing Interpretations

One interpretation is an archived import-tool repo from `README.md`; another is an active public works notes folder from `docs/current.md` and `tracker.md`. The active interpretation is better supported by multiple current work files, while the README remains declared intent that may be stale.

## Source-of-Truth Map

```yaml
candidates:
  - claim: "Declared historical purpose"
    scope: "workspace purpose"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "README declares purpose, but observed work conflicts with it."
  - claim: "Observed active purpose"
    scope: "active work"
    path: "tracker.md"
    evidence:
      - path: "tracker.md"
        locator: "Active item"
    confidence: medium
    confidence_reason: "Tracker and current notes both point to intake work."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Stale orientation fixture"
    path: "."
  - id: "file:README.md"
    type: file
    label: "README.md"
    path: "README.md"
  - id: "file:tracker.md"
    type: file
    label: "tracker.md"
    path: "tracker.md"
edges:
  - from: "file:README.md"
    to: "workspace:root"
    label: declares
    evidence:
      path: "README.md"
      locator: "line 1"
    confidence: medium
  - from: "file:tracker.md"
    to: "file:README.md"
    label: conflicts_with
    evidence:
      path: "tracker.md"
      locator: "Active item"
    confidence: medium
```

## Relationship Inventory

```yaml
relationships:
  - subject: "README.md"
    relation: declares
    object: "legacy archived purpose"
    evidence:
      path: "README.md"
      locator: "line 1"
    confidence: medium
  - subject: "tracker.md"
    relation: conflicts_with
    object: "README.md"
    evidence:
      path: "tracker.md"
      locator: "Active item"
    confidence: medium
```

## Overlap Classification

```yaml
findings:
  - overlap_class: conflicting
    summary: "README says archived legacy tool while tracker says active public works intake."
    evidence:
      - path: "README.md"
        locator: "line 1"
      - path: "tracker.md"
        locator: "Active item"
    confidence: medium
```

## Stale or Conflicting Material

`README.md` may be stale relative to `tracker.md` and `docs/current.md`.

## Structural Opportunities

Review whether README should remain historical context or be replaced by a current orientation file in a later workflow.

## Action Candidates

```yaml
candidates:
  - action: mark_stale
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
      - path: "tracker.md"
        locator: "Active item"
    confidence: medium
    confidence_reason: "Declared purpose conflicts with active tracker evidence."
```

## Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "full file"
  - path: "docs/current.md"
    read_depth: deep_read
    evidence_type: "current work note"
    locator: "full file"
  - path: "tracker.md"
    read_depth: deep_read
    evidence_type: "tracker"
    locator: "full file"
```

## Notes for Downstream Skills

Verify both the README and tracker before planning any orientation cleanup.
