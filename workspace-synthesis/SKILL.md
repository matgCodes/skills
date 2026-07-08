---
name: workspace-synthesis
description: Synthesize a messy active working directory into a generated, non-canonical WORKSPACE_SYNTHESIS.md support artifact before cleanup. Use when the user asks to understand, map, orient, summarize, synthesize, inventory, or prepare a software repo, document folder, mixed workspace, City/work folder, or under-oriented directory for later cleanup planning without moving, deleting, rewriting, creating issues, or treating generated analysis as source of truth.
---

# Workspace Synthesis

## Purpose

Generate `WORKSPACE_SYNTHESIS.md` at the active working directory root. Treat it as a machine-oriented support report for future agents and cleanup planning, not as canonical workspace truth.

This skill maps and understands. It does not plan cleanup, execute cleanup, create issues, move files, delete files, archive files, merge content, or rewrite canonical files.

## Workflow

1. Confirm the workspace root.
   - Use the current working directory as the root.
   - Do not climb to a parent directory or infer a broader workspace.
   - Ask only if the working directory is ambiguous, inaccessible, or cannot accept `WORKSPACE_SYNTHESIS.md`.

2. Load the contract.
   - Read `references/artifact-contract.md` before writing the artifact.
   - Use the fixed frontmatter, fixed section order, YAML block names, closed vocabularies, and response requirements from that file.

3. Inspect with bounded recursive discovery.
   - Inventory recursively before deep-reading large folders.
   - Skip obvious noise such as dependency directories, caches, build outputs, generated exports, virtualenvs, package manager stores, binary-heavy folders, and archives unless filenames or metadata are relevant.
   - Record skipped areas in Coverage.
   - Read orientation/control files as declared intent, then verify them against observed structure. Useful examples include `AGENTS.md`, `START_HERE.md`, `README*`, `CONTEXT.md`, trackers, runbooks, source maps, operating models, and project control documents.
   - If no orientation file exists, proceed from inventory and record that absence as evidence.

4. Classify evidence depth.
   - Use only these read-depth labels: `deep_read`, `sampled`, `metadata_only`, `filename_only`, `unreadable`.
   - Do not make content-level claims from `metadata_only`, `filename_only`, or `unreadable` files.
   - For sampled content, state the sampling limit and avoid overclaiming.

5. Synthesize relationships and authority.
   - Distinguish declared purpose, observed purpose, active purpose, and historical or residual purpose.
   - Treat source of truth as authority by local convention, explicit reference, evidence trail, or operational use. Do not infer authority from recency, polish, length, or repeated text alone.
   - Preserve competing interpretations when evidence conflicts.
   - Classify overlap before recommending cleanup-related actions.

6. Write the artifact.
   - Write exactly one root-level file: `WORKSPACE_SYNTHESIS.md`.
   - If it already exists, read it first as prior generated context, verify any useful findings against current workspace evidence, then overwrite it.
   - Do not create timestamped copies, deltas, synthesis histories, graph files, cleanup plans, deletion candidate files, issue drafts, or other generated artifacts without explicit approval.
   - Include all mandatory sections even when thin. Use `none found`, `not applicable`, or `insufficient evidence` where appropriate.

7. Validate after writing.
   - Reopen the written file from disk.
   - Run `python3 <skill-dir>/scripts/validate_workspace_synthesis.py <workspace-root>/WORKSPACE_SYNTHESIS.md`.
   - If validation fails, fix the artifact and rerun.
   - If the failure cannot be fixed from available evidence, mark `synthesis_state: incomplete`, set `cleanup_plan_ready: false`, preserve limitations in Coverage, and rerun validation.

8. Stop after synthesis.
   - Do not invoke or simulate `workspace-cleanup-plan`.
   - If `cleanup_plan_ready: true`, recommend `workspace-cleanup-plan` as the next step and wait for explicit approval.

## Optional Artifacts

Optional supporting artifacts must be proposed in the final response, not written automatically. Each proposal must include:

- `path`
- `type`
- `purpose`
- `reason`
- `approval_required: true`

Examples include a visual relationship graph, separate relationship inventory, or machine-readable extraction file. Keep v1 focused on the mandatory synthesis brief unless the user approves more.

## Response

After validation, respond with a concise run summary. Include:

- the written artifact path
- `synthesis_state`
- `cleanup_plan_ready`
- key findings
- coverage limitations
- optional supporting artifact approval queue, or `none`
- recommended next action

Do not paste the full `WORKSPACE_SYNTHESIS.md` unless the user asks.
