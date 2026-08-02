# compare_instruction_chain.py Interface Contract

Use this contract when handing output from `scripts/compare_instruction_chain.py` to `instruction-chain-reviewer`.

## Contract Boundary

`scripts/compare_instruction_chain.py` emits evidence and candidate findings only.

It must not be treated as a final semantic review.

`instruction-chain-reviewer` consumes the candidate findings, reads or inspects the actual files, and decides whether each candidate should be accepted, rejected, narrowed, expanded, moved, or ignored.

```text
script = evidence
subagent = judgment
skill = orchestration
```

## Preferred Invocation

Use JSON for reviewer handoff:

```bash
scripts/compare_instruction_chain.py /path/to/AGENTS.md --target-dir /path/to/target --anchor /path/to/workspace --json
```

Markdown output is for humans. JSON output is the stable reviewer input.

Use `fixtures/compare_instruction_chain/` for controlled checks of duplicate, local refinement, conflict, misplaced workflow content, missing file-safety guard, excessive instruction weight, unsafe file-operation guidance, anchored traversal, unanchored traversal, and no-upstream-source cases.

## JSON Schema Version

The script emits:

```json
{
  "schema": "agents-md-architect.compare_instruction_chain.v3",
  "generated_at": "2026-07-30T00:00:00Z",
  "tool": "compare_instruction_chain.py",
  "tool_version": "3.0.0",
  "target_path": "",
  "reviewed_file": "",
  "has_upstream_sources": true,
  "chain_complete": true,
  "expected_layers": [],
  "found_layers": [],
  "missing_layers": [],
  "instruction_chain": [],
  "candidate_findings": [],
  "candidate_summary": {}
}
```

If `schema` is missing or different, the reviewer should say the contract is unverified before relying on the fields.

## Top-Level Fields

Required metadata fields:

- `schema` - contract identifier. Current value: `agents-md-architect.compare_instruction_chain.v3`.
- `generated_at` - UTC timestamp when the script generated the payload.
- `tool` - tool name. Current value: `compare_instruction_chain.py`.
- `tool_version` - tool contract implementation version. Current value: `3.0.0`.
- `producer` - script identity. Current value: `scripts/compare_instruction_chain.py`.
- `contract` - machine-readable role statement.
- `target_path` - absolute path to the directory where the instruction file applies.
- `reviewed_file` - absolute path to the proposed or existing instruction file being reviewed.
- `has_upstream_sources` - `true` when `instruction_chain` contains at least one readable broader source after excluding the reviewed file.
- `chain_complete` - `true` only when the caller supplied `--anchor` and the scanner successfully inspected every expected directory layer from that anchor through `target_path`. It does not require every directory to contain an instruction file.
- `expected_layers` - ordered directory layers the scanner planned to inspect, using the explicit anchor or the auto-detected scan root.
- `found_layers` - expected directory layers successfully inspected. Each item includes any instruction sources found there; an empty source list is valid.
- `missing_layers` - expected directory layers the scanner could not inspect, with a bounded reason code.
- `instruction_chain` - ordered broader instruction sources found by the script.
- `candidate_findings` - normalized candidate finding objects for reviewer adjudication.
- `candidate_summary` - compact counts and booleans for triage.
- `software_project` - detection summary with `detected` and `signals` for software-project coverage checks.
- `proposed` - compatibility alias for `reviewed_file`.
- `file_kind` - one of `agents`, `claude`, `instruction`, or `other`.
- `target_dir` - compatibility alias for `target_path`.
- `anchor` - absolute workspace anchor used for chain scanning, or `null`.
- `upstream_sources` - compatibility source list.
- `candidate_counts` - count of findings in each candidate array.
- `has_review_points` - `true` when any candidate array is non-empty.
- `has_revision_risk_candidates` - `true` when any non-refinement candidate array is non-empty.

## Chain Coverage Semantics

Keep source availability separate from traversal completeness:

```text
has_upstream_sources = readable broader instruction sources were loaded
chain_complete = explicit anchor supplied and every expected directory was inspected
```

A directory does not need an `AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, or
`CLAUDE.local.md` file to count as found. Missing instruction files are normal;
`missing_layers` is reserved for directories that could not be reached or inspected.

When the caller omits `--anchor`, the script still reports the layers scanned from
its auto-detected root, but `chain_complete` remains `false` because the caller did
not establish the intended workspace boundary.

Each `expected_layers` item contains:

- `scope` - `workspace`, `parent`, or `local`.
- `directory` - absolute directory path.

Each `found_layers` item contains the expected-layer fields plus:

- `instruction_sources` - zero or more `{scope, path}` objects found in that directory.

Each `missing_layers` item contains the expected-layer fields plus:

- `reason` - `directory_not_found`, `not_a_directory`, `directory_unreadable`, or `directory_scan_failed`.

The `contract` object must include:

- `role`: `candidate_evidence`
- `final_judgment`: `false`
- `consumer`: `instruction-chain-reviewer`
- `primary_findings_field`: `candidate_findings`
- `source_of_truth`: `candidate_findings`
- `coverage_fields`: `has_upstream_sources`, `chain_complete`, `expected_layers`, `found_layers`, and `missing_layers`.
- `finding_arrays`: legacy grouped array names.
- `finding_object_fields`: expected fields on each normalized finding object.
- `adjudication_classes`: allowed final classes the reviewer may assign.

## Source Of Truth Rule

`candidate_findings` is the source of truth.

Legacy grouped arrays are derived compatibility views.

If `candidate_findings` conflicts with a legacy grouped array, reviewers and callers must trust `candidate_findings`.

## Instruction Chain Object

Each item in `instruction_chain` is evidence about a broader file:

- `scope` - source category, such as `global`, `workspace`, `parent`, `local`, `claude-parent`, or `claude-local`.
- `path` - absolute path.
- `bytes` - byte count.
- `sha256` - SHA-256 of the source text at scan time.
- `headings` - Markdown headings found in the source.

The reviewer should read the referenced files when possible before making final judgments.

## Finding Object

Each item in `candidate_findings` contains:

- `id` - stable candidate ID for this run, such as `CAND-001`.
- `candidate_type` - candidate classification emitted by the script.
- `subtype` - optional candidate subtype, used for coverage families such as `missing_software_project_coverage`.
- `severity` - heuristic triage value: `low`, `medium`, or `high`.
- `confidence` - heuristic confidence value: `low`, `medium`, or `high`.
- `reviewed_file_path` - path to the reviewed file.
- `reviewed_file_lines` - 1-based inclusive line range in `reviewed_file`; empty when line numbers are not available.
- `reviewed_file_excerpt` - line text or file-level summary from `reviewed_file`.
- `reviewed_file_line` - 1-based line number in `reviewed_file`; `0` means file-level.
- `upstream_source_path` - upstream path used as direct evidence, or an empty string.
- `upstream_source_lines` - 1-based inclusive line range in the upstream source; empty when line numbers are not available.
- `upstream_excerpt` - upstream line text when available, or an empty string.
- `candidate_action` - suggested review action key, not a final recommendation.
- `rationale` - short explanation of why the script flagged the candidate.
- `requires_semantic_review` - always `true` for candidate findings.
- `notes` - heuristic note explaining what needs review.

The reviewer must not treat `candidate_type`, `severity`, `candidate_action`, or `notes` as final. They are leads.

## Candidate Types

Current `candidate_type` values are:

- `duplicate_upstream_behavior`
- `possible_local_refinement`
- `possible_conflict`
- `misplaced_workflow_or_tool_native_content`
- `missing_file_safety_guard`
- `missing_software_project_coverage`
- `unsafe_file_operation_guidance`
- `excessive_instruction_weight`

For `missing_software_project_coverage`, current subtype values may include:

- `missing_project_purpose`
- `missing_source_of_truth_files`
- `missing_repo_map`
- `missing_working_agreements`
- `missing_setup_commands`
- `missing_verification_commands`
- `missing_migration_rules`
- `missing_ui_debugging_rules`
- `missing_security_rules`
- `missing_handoff_format`
- `missing_specialized_skill_routing`
- `missing_what_does_not_belong_here`

Legacy grouped arrays may still be present for compatibility, but `candidate_findings` is the primary reviewer input and source of truth.

## Candidate Summary

`candidate_summary` contains:

- `duplicates` - count of duplicate-upstream candidates.
- `possible_conflicts` - count of possible-conflict candidates.
- `missing_file_safety_guard` - boolean.
- `missing_software_project_coverage` - count of software-project coverage candidates.
- `excessive_instruction_weight` - boolean.

## Reviewer Consumption Rules

When `instruction-chain-reviewer` receives this JSON:

1. Confirm `schema` is `agents-md-architect.compare_instruction_chain.v3`.
2. Confirm `contract.role` is `candidate_evidence` and `contract.final_judgment` is `false`.
3. Confirm `contract.primary_findings_field` is `candidate_findings`.
4. Confirm `candidate_findings` is the source of truth. If it conflicts with any legacy grouped array, trust `candidate_findings`.
5. Use `candidate_summary` only for triage.
6. Treat `candidate_findings` as candidate evidence, not conclusions.
7. For each candidate finding:
   - Read the cited reviewed-file excerpt.
   - Read the cited upstream excerpt when available.
   - Inspect the actual file if available.
   - Decide whether the finding is valid, false positive, incomplete, or needs revision.
   - Return a keep / narrow / move / delete / verify recommendation.
8. Classify each candidate as one of:
   - valid local refinement
   - unnecessary repetition
   - conflict
   - misplaced content
   - missing local rule
   - missing software project coverage
   - excessive instruction weight
   - unsafe file-operation guidance
   - false positive
9. Assess chain coverage using the fields separately:
   - `has_upstream_sources` states whether broader source comparison was possible.
   - `chain_complete` states whether explicitly anchored directory traversal completed.
   - `expected_layers`, `found_layers`, and `missing_layers` show the traversal evidence.
10. State when no upstream sources were found, anchored traversal is incomplete, a directory layer is missing, or a source file could not be read.

## Compatibility Rule

Version 3 changes the meaning of `chain_complete` and adds separate source-availability and layer-coverage fields. Version 2 consumers must not silently interpret a version 3 payload using the old `chain_complete` meaning.

Future versions may add top-level fields or new candidate arrays. Consumers should ignore unknown fields, but should not silently trust a different `schema` value.
