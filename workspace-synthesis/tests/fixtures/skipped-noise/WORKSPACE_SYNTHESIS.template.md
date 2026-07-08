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
  - path: "src/main.py"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped:
  - path: "node_modules"
    reason: "dependency directory"
  - path: "dist"
    reason: "generated build output"
  - path: ".venv"
    reason: "virtual environment"
limitations:
  - "Skipped dependency and generated output folders."
```

## Workspace Thesis

This is a small source workspace with obvious dependency and generated noise skipped.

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
    confidence_reason: "README declares the fixture purpose."
```

## Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Skipped noise fixture"
    path: "."
  - id: "directory:src"
    type: directory
    label: "src"
    path: "src"
  - id: "file:src/main.py"
    type: file
    label: "main.py"
    path: "src/main.py"
edges:
  - from: "workspace:root"
    to: "directory:src"
    label: contains
    evidence:
      path: "src"
      locator: "directory inventory"
    confidence: high
  - from: "directory:src"
    to: "file:src/main.py"
    label: contains
    evidence:
      path: "src/main.py"
      locator: "directory inventory"
    confidence: high
```

## Relationship Inventory

```yaml
relationships:
  - subject: "."
    relation: contains
    object: "src/main.py"
    evidence:
      path: "src/main.py"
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
    target: "src/main.py"
    evidence:
      - path: "src/main.py"
        locator: "full file"
    confidence: high
    confidence_reason: "The source file was deep-read and is outside skipped areas."
```

## Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "full file"
  - path: "src/main.py"
    read_depth: deep_read
    evidence_type: "source"
    locator: "full file"
  - path: "node_modules"
    read_depth: filename_only
    evidence_type: "skipped directory"
    locator: "directory inventory"
  - path: "dist"
    read_depth: filename_only
    evidence_type: "skipped directory"
    locator: "directory inventory"
  - path: ".venv"
    read_depth: filename_only
    evidence_type: "skipped directory"
    locator: "directory inventory"
```

## Notes for Downstream Skills

Do not inspect skipped dependency or generated folders unless a cleanup-planning task explicitly needs targeted verification there.
