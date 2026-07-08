# WORKSPACE_SYNTHESIS.md Contract

Use this contract whenever writing or validating `WORKSPACE_SYNTHESIS.md`.

## Frontmatter

Use YAML frontmatter with these required fields:

```yaml
artifact_type: workspace_synthesis
schema_version: "1.0"
generated_support: true
canonical: false
workspace_root: "/absolute/path/to/current/workspace"
discovery_mode: bounded_recursive
synthesis_state: complete
cleanup_plan_ready: true
```

Allowed `synthesis_state` values: `complete`, `incomplete`.

Set `cleanup_plan_ready: true` only when required YAML blocks parse, required evidence paths exist, closed vocabulary values are valid, and coverage is sufficient for downstream cleanup planning to proceed with targeted verification rather than a full rescan. Otherwise set it to `false`.

## Fixed Section Order

Every artifact must include these H2 sections in this exact order:

```text
Coverage
Workspace Thesis
Competing Interpretations
Source-of-Truth Map
Relationship Graph Model
Relationship Inventory
Overlap Classification
Stale or Conflicting Material
Structural Opportunities
Action Candidates
Evidence Checked
Notes for Downstream Skills
```

Machine-critical sections require a fenced `yaml` block:

```text
Coverage
Source-of-Truth Map
Relationship Graph Model
Relationship Inventory
Overlap Classification
Action Candidates
Evidence Checked
```

Interpretive sections may use concise prose:

```text
Workspace Thesis
Competing Interpretations
Stale or Conflicting Material
Structural Opportunities
Notes for Downstream Skills
```

## Closed Vocabularies

Read depth:

```text
deep_read
sampled
metadata_only
filename_only
unreadable
```

Graph node types:

```text
workspace
directory
file
claim
concept_or_term
decision
tracker_item
external_reference
```

Relationship edge labels:

```text
contains
declares
controls
summarizes
derives_from
reinforces
duplicates
conflicts_with
supersedes
depends_on
implements
tests
blocks
needs_action
references
```

Overlap classes:

```text
reinforcing
useful_summary
bloating
conflicting
```

Action values:

```text
keep
cross_link
mark_stale
propose_consolidation
propose_archive
stage_deletion_candidate
create_cleanup_issue
investigate
```

Confidence values:

```text
high
medium
low
unknown
```

## YAML Block Shapes

Use these minimal shapes. Empty lists are valid when no evidence supports findings.

### Coverage

```yaml
scanned:
  - path: "."
    read_depth: filename_only
deep_read: []
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped:
  - path: "node_modules"
    reason: "dependency directory"
limitations: []
```

### Source-of-Truth Map

```yaml
candidates:
  - claim: "What this file appears to control"
    scope: "workspace purpose"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "Explicitly declares scope, but other files partially conflict."
```

### Relationship Graph Model

```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Workspace root"
    path: "."
edges:
  - from: "workspace:root"
    to: "file:README.md"
    label: contains
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```

Every edge must include evidence with `path`. Include `locator` when available. If no locator is practical, include `note`.

### Relationship Inventory

```yaml
relationships:
  - subject: "README.md"
    relation: summarizes
    object: "docs/"
    evidence:
      path: "README.md"
      locator: "section: Docs"
    confidence: medium
```

### Overlap Classification

```yaml
findings:
  - overlap_class: bloating
    summary: "Two files appear to cover the same-purpose status notes."
    evidence:
      - path: "status.md"
        locator: "heading: Current status"
      - path: "notes/status-copy.md"
        locator: "heading: Current status"
    confidence: low
```

### Action Candidates

```yaml
candidates:
  - action: investigate
    target: "notes/status-copy.md"
    evidence:
      - path: "notes/status-copy.md"
        locator: "heading: Current status"
    confidence: low
    confidence_reason: "Possible duplicate, but only sampled."
```

Action candidates are synthesis signals only. They do not authorize cleanup, deletion, moving, archiving, issue creation, or rewriting.

### Evidence Checked

```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "full file"
```

## Validation

Run:

```sh
python3 /path/to/workspace-synthesis/scripts/validate_workspace_synthesis.py /path/to/workspace/WORKSPACE_SYNTHESIS.md
```

The validator treats malformed structure as an error. It treats readiness-gating problems as errors when `cleanup_plan_ready: true` and as warnings when `cleanup_plan_ready: false`.
