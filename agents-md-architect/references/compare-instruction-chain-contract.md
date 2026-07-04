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

Use `fixtures/compare_instruction_chain/` for controlled checks of duplicate, local refinement, conflict, misplaced workflow content, missing file-safety guard, excessive instruction weight, unsafe file-operation guidance, and incomplete-chain cases.

## JSON Schema Version

The script emits:

```json
{
  "schema": "agents-md-architect.compare_instruction_chain.v2",
  "generated_at": "2026-06-19T00:00:00Z",
  "tool": "compare_instruction_chain.py",
  "tool_version": "2.1.0",
  "target_path": "",
  "reviewed_file": "",
  "chain_complete": true,
  "instruction_chain": [],
  "candidate_findings": [],
  "candidate_summary": {}
}
```

If `schema` is missing or different, the reviewer should say the contract is unverified before relying on the fields.

## Top-Level Fields

Required metadata fields:

- `schema` - contract identifier. Current value: `agents-md-architect.compare_instruction_chain.v2`.
- `generated_at` - UTC timestamp when the script generated the payload.
- `tool` - tool name. Current value: `compare_instruction_chain.py`.
- `tool_version` - tool contract implementation version. Current value: `2.1.0`.
- `producer` - script identity. Current value: `scripts/compare_instruction_chain.py`.
- `contract` - machine-readable role statement.
- `target_path` - absolute path to the directory where the instruction file applies.
- `reviewed_file` - absolute path to the proposed or existing instruction file being reviewed.
- `chain_complete` - `true` when the script found at least one readable broader source in the scanned chain; `false` means the reviewer should treat chain coverage as incomplete.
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

The `contract` object must include:

- `role`: `candidate_evidence`
- `final_judgment`: `false`
- `consumer`: `instruction-chain-reviewer`
- `primary_findings_field`: `candidate_findings`
- `source_of_truth`: `candidate_findings`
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

1. Confirm `schema` is `agents-md-architect.compare_instruction_chain.v2`.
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
9. State when `chain_complete` is `false`, when the instruction chain is incomplete, or when a source file could not be read.

## Compatibility Rule

Future versions may add top-level fields or new candidate arrays. Consumers should ignore unknown fields, but should not silently trust a different `schema` value.
