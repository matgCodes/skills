---
name: workspace-cleanup-execute
description: Execute only approved, current, structurally complete workspace cleanup tickets from a root WORKSPACE_CLEANUP_PLAN.md and tickets/WC-###-*.md files. Use when the user says execute in a workspace cleanup flow, asks to execute approved cleanup tickets, runs a cleanup dry run, or names WC ticket IDs for execution after workspace-cleanup-plan has created the root plan and ticket files.
---

# Workspace Cleanup Execute

## Purpose

Apply the mutation step of the cleanup workflow:

```text
workspace-synthesis -> workspace-cleanup-plan -> workspace-cleanup-execute
```

This skill is the strict execution boundary. It does not synthesize, plan,
approve, reject, create tickets, or broaden cleanup. It mutates source files only
when the mutation is explicitly authorized by an approved current ticket and the
root cleanup plan agrees.

## Required Inputs

Work from the active workspace root unless the user explicitly names another
root. Require both:

```text
WORKSPACE_CLEANUP_PLAN.md
tickets/WC-###-short-slug.md
```

Do not climb to a parent directory to find a plan. Do not use
`WORKSPACE_SYNTHESIS.md` during normal execution unless the approved plan or
ticket names it as evidence for a specific verification check. Never edit
`WORKSPACE_SYNTHESIS.md`.

If the plan or `tickets/` directory is missing, stop without mutation.

## Invocation

When the user says `execute` without ticket IDs, select every executable ticket
from `WORKSPACE_CLEANUP_PLAN.md`; the dependency frontier uses the plan's
recommended order only among tickets whose prerequisites are satisfied.

Supported narrowing:

```text
execute WC-001
execute WC-001 WC-003
execute all approved
execute dry run
execute all approved --continue-on-error
```

If the user names ticket IDs, select only those IDs for execution. The preflight
may read their declared prerequisite ticket records to prove dependency state,
but it must not execute an unselected prerequisite. If a named ID does not
exist, refuse that ID and do not infer a substitute.

Dry run validates the same gates and reports what would execute, but must not
mutate source files or lifecycle records.

## Execution Gates

Before any source or lifecycle mutation, run the canonical read-only preflight:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/preflight_cleanup_execution.py \
  /absolute/path/to/workspace --json
```

For named tickets, repeat `--ticket` in the user's requested order. For dry run,
add `--dry-run`; it changes only the report mode and uses the same gate logic.
Do not hand-reconstruct, weaken, or bypass these gates. A fatal refusal stops
execution before any mutation. A selected ticket classified
`refused` stops the batch by default. With explicit continue-on-error, keep that
ticket read-only and consider only independent tickets already classified
`executable`; fatal refusals still stop the entire batch. Only tickets classified `executable`
may enter the execution loop, in the exact order emitted by
`summary.executable`; those classified `skipped` are already executed and must
not be reapplied.

The preflight parses the root plan ticket index and selected ticket files. A
ticket is executable only when the plan index, ticket frontmatter, and ticket
payload agree:

```yaml
status: approved
execution_approved: true
included_in_current_plan: true
```

The ticket must also be structurally complete:

```yaml
ticket_id: WC-###
cleanup_type: keep | cross_link | mark_stale | consolidate | delete_candidate | investigate
affected_paths:
  - path
evidence:
  - path
proposed_action: specific action
acceptance_criteria:
  - measurable completion condition
rollback_notes: recovery or undo notes
blocking_questions: []
prerequisites: []
source_synthesis: WORKSPACE_SYNTHESIS.md
source_plan: WORKSPACE_CLEANUP_PLAN.md
```

The preflight compares canonical scope, not raw path spelling. It requires
agreement on ticket identity, lifecycle and approval state, current-plan
inclusion, cleanup type, affected paths, and type-specific mutation scope. It
refuses missing or duplicate identities, duplicate ticket paths, malformed or
ambiguous YAML payloads, unsupported values, stale tickets, material plan-ticket
drift, missing affected paths, workspace traversal, and symlink escapes.

For `consolidate` and `delete_candidate`, preflight also runs the shared
destructive-safety verifier. A recovery sentence by itself is not evidence. The
plan index and ticket payload must contain matching structured recovery,
identity, source-handling, and preservation evidence described below. Dry run
performs these same read-only checks.

Use the plan's execution-readiness block when present. Otherwise reconstruct the
checks from the ticket and current filesystem:

```yaml
affected_paths_exist: true
proposed_action_is_specific: true
acceptance_criteria_present: true
rollback_notes_present: true
blocking_questions: []
```

Refuse proposed, rejected, obsolete, malformed, missing, ambiguous, unsupported,
or approval-mismatched tickets. Skip tickets marked `executed` in both the plan
and ticket. If the plan and ticket disagree about executed versus approved state,
refuse until corrected.

## Prerequisite Contract

Use exactly one dependency field:

```yaml
prerequisites:
  - WC-001
  - WC-002
```

`prerequisites` is required in both the root plan ticket-index entry and the
ticket's fenced YAML payload. Use `prerequisites: []` when a ticket has no
prerequisites. Do not put it in ticket frontmatter and do not use alternate
fields such as `blocked_by`, `blockers`, `dependencies`, or `depends_on`.

The two lists must match exactly. Every value must be a unique current-plan
`WC-###` ID. Self-references, unknown IDs, duplicate IDs, malformed or missing
lists, alternate dependency fields, plan-ticket mismatches, and dependency
cycles are refusals. Do not infer dependencies from prose, plan order, cleanup
type, paths, or ticket numbering.

The preflight computes a serial dependency frontier. A prerequisite satisfies an
edge only when it is consistently `executed` in the plan and ticket, or when it
is selected and appears earlier in the preflight's projected execution order.
At each frontier, use plan order as the tie-breaker among currently eligible
tickets. Plan order never overrides a prerequisite edge; if a dependent ticket
appears first in the plan, schedule its ready prerequisite first.

Named-ticket narrowing cannot bypass a dependency. An unselected prerequisite
must already be consistently executed. A missing, unknown, refused, failed, or
still-approved-but-unexecuted prerequisite refuses the named dependent. This is
also the mandatory pre-mutation rule for `delete_candidate` and for any
consolidation that separately authorizes deletion.

## Scope Rules

Inspect only:

- `WORKSPACE_CLEANUP_PLAN.md`
- selected `tickets/WC-###-*.md`
- ticket control records named by selected tickets' `prerequisites`
- approved affected paths
- approved evidence paths
- directly necessary neighbors named by the approved ticket

Do not run a full workspace scan. Do not modify neighboring files merely because
they appear related.

Allowed writes are limited to:

- paths listed in the approved ticket's `affected_paths`
- approved `survivor_target` paths for consolidation
- approved `source_paths` only when the ticket explicitly authorizes their handling
- lifecycle records: `WORKSPACE_CLEANUP_PLAN.md` and selected `tickets/*.md`

Resolve paths relative to the active workspace root. Refuse paths that resolve
outside the workspace root, including symlink escapes, unless the ticket
explicitly approves the external path and the user separately confirms external
mutation.

Preserve unrelated user changes. If a file has changed in a way that makes the
approved action unsafe or materially different, stop and report the conflict.

## Cleanup Types

Allowed v1 cleanup types:

```text
keep
cross_link
mark_stale
consolidate
delete_candidate
investigate
```

Refuse `archive` and any other cleanup type.

For `keep`, perform no source-file mutation. Record the approved keep/protect
decision in lifecycle records after validation.

For `cross_link`, edit only approved affected paths to add the approved link,
reference, or navigation note. Keep the edit minimal and verify the link or
reference points to the intended path or concept.

For `mark_stale`, edit only approved affected paths to add the approved stale or
superseded notice. Preserve historical content and verify the notice references
the correct current source, survivor, or reason.

For `consolidate`, require:

```yaml
overlap_class: bloating | conflicting
survivor_target: path/to/file.md
source_paths:
  - path/to/source.md
preserve_requirements:
  - specific content that must not be lost
source_handling:
  - path: path/to/source.md
    action: preserve | mark_stale | cross_link | delete
source_identities:
  - path: path/to/source.md
    kind: file
    sha256: 64-lowercase-hex-characters
preservation_checks:
  - requirement: exact preserve_requirements entry
    source_path: path/to/source.md
    literal: exact UTF-8 text that must exist in the source and survivor
```

Every source path must have exactly one explicit handling action and approved
content identity. Every preserve requirement must have exactly one deterministic
literal check in the same order. Update the approved survivor, then run the
canonical verifier before touching any source path:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/verify_destructive_cleanup.py \
  /absolute/path/to/workspace \
  --ticket WC-001 \
  --phase before-source-handling \
  --json
```

The verifier proves the survivor and sources are direct readable regular files,
the overlap class and canonical scope still agree, each source still matches its
approved SHA-256 identity, each preservation literal remains in its source, and
all preservation literals are now in the survivor. Do not handle a source path
if this check fails. Normally handle sources by preserving, marking stale, or
cross-linking. `action: delete` is refused unless the same ticket passes every
delete-candidate gate below. Never infer deletion from words such as consolidate,
merge, retire, remove duplication, or clean up.

For `delete_candidate`, require and verify:

```yaml
superseded_by:
  - path/to/source-or-replacement
safe_recovery_path: human-readable recovery or regeneration guidance
deletion_rationale: duplicate | superseded | generated_export | cache | empty_or_placeholder | obsolete_draft
target_identities:
  - path: path/to/approved-deletion-target
    kind: file
    sha256: 64-lowercase-hex-characters
recovery_verification:
  mechanism: archive | version_history | backup | regeneration
  # mechanism-specific evidence described below
```

`target_identities` must cover exactly the approved deletion targets. Destructive
v1 supports only direct, non-symlink regular files and refuses directories,
devices, sockets, and ambiguous file classes. The approved SHA-256 identity must
still match immediately before unlink.

Use one concrete recovery mechanism:

```yaml
# archive or backup: each readable copy must exactly match the target identity
recovery_verification:
  mechanism: archive # or backup
  copies:
    - target: path/to/approved-deletion-target
      recovery_path: recovery/path/to-readable-copy

# version history: the full immutable commit must contain each exact target blob
recovery_verification:
  mechanism: version_history
  repository: .
  revision: 40-or-64-character-full-lowercase-commit-id

# regeneration command: direct argv only; it is inspected, never run by the verifier
recovery_verification:
  mechanism: regeneration
  working_directory: .
  expected_outputs:
    - path/to/approved-deletion-target
  command:
    - available-executable
    - explicit-argument
```

A regeneration mechanism may instead name a readable `procedure_path` and an
exact `procedure_locator`; that procedure must contain the locator and every
target path. The verifier refuses shell snippets, placeholders, unavailable
executables, symbolic Git revisions, unreadable copies, copies with different
content, targets absent from the approved commit, or recovery evidence that does
not cover every deletion target.

Never delete an approved cleanup target with `rm`, a file editor, or an ad hoc
script. The canonical verifier owns the unlink so the scope, control artifacts,
recovery, canonical path, regular-file class, existence, and SHA-256 identity are
rechecked immediately before every deletion:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/verify_destructive_cleanup.py \
  /absolute/path/to/workspace \
  --ticket WC-001 \
  --phase execute-deletion \
  --json
```

For a consolidation with explicitly authorized deletion, run this command after
the `before-source-handling` check and before any non-delete source handling.
The command deletes only the structured approved targets and immediately runs
post-execution verification. A nonzero exit stops execution. If any path was
already deleted, use the returned `deleted_paths` when recording the
post-mutation failure; do not continue.

For `investigate`, perform only the approved targeted inspection. Record findings
in the ticket and root plan through the lifecycle updater using
`--investigation-finding`. A finding must describe only the approved read-only
inspection. Refuse an investigate ticket that authorizes source cleanup (for
example edit, delete, consolidate, cross-link, or stale-marking); represent that
work as a separately approved cleanup ticket. Do not create new tickets or
execute follow-on cleanup unless those actions already exist as separately
approved tickets.

Invoke the finished end-to-end runner for all six cleanup types:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/execute_cleanup_ticket.py \
  /absolute/path/to/workspace \
  [--ticket WC-001] \
  [--dry-run] \
  [--continue-on-error] \
  --json
```

The executor runs canonical preflight, snapshots every approved affected and
evidence file, dispatches the approved `keep`, `cross_link`, `mark_stale`,
`consolidate`, `delete_candidate`, or `investigate` action, verifies acceptance,
updates lifecycle records through the lifecycle updater, and validates lifecycle
parity. Text changes are limited to exact approved edits, consolidation uses only
the approved survivor and source handling, and deletion remains owned by the
destructive verifier. `--dry-run` performs the same gates and read-only
inspection without source or lifecycle writes.

## Execution Loop

Execute selected tickets one at a time in the dependency-frontier order emitted
by the initial preflight:

1. Immediately before each ticket, rerun canonical preflight with only
   `--ticket WC-###` during real execution. This proves that every earlier projected prerequisite
   actually reached consistent executed state. A nonzero result forbids source
   and lifecycle mutation for that ticket. Dry run uses the initial projected
   frontier without pretending that projected tickets were durably executed.
2. Validate plan and ticket agreement, structure, path safety, and cleanup-type
   rules.
3. For consolidation, update the survivor and pass
   `--phase before-source-handling` before touching sources.
4. Apply only the approved action; route every approved deletion through
   `--phase execute-deletion`.
5. Reopen or re-read modified files and verify every acceptance criterion.
6. For consolidation or deletion, pass the canonical post-execution check:

   ```bash
   python3 ~/.agents/skills/workspace-cleanup-execute/scripts/verify_destructive_cleanup.py \
     /absolute/path/to/workspace \
     --ticket WC-001 \
     --phase post-execution \
     --json
   ```

7. Update lifecycle records only after all validation passes.

The destructive post-execution check proves every preservation literal exists
in the survivor, every explicitly deleted target is absent, every consolidation
source without delete authority still exists, the recovery mechanism remains
usable, and rollback/recovery information remains recorded. The lifecycle
updater repeats this deterministic check before it accepts `--outcome passed`;
echoing acceptance criteria cannot bypass it.

Stop the batch after any refusal, mutation failure, or validation failure unless
the user explicitly requested continue-on-error behavior.

Continue-on-error changes only whether independent remaining tickets are
considered after a failure. It never treats a failed ticket as satisfying a
prerequisite. For each remaining ticket, rerun the named-ticket preflight. Report
and do not mutate every ticket that is then refused; continue only with a ticket
whose prerequisites are independently satisfied. Never rely on the initial
projected order after an earlier ticket fails.

If no selected tickets are approved and execution-ready, stop and report that
nothing is approved to execute.

## Lifecycle Updates

Use the canonical lifecycle updater for the only two durable execution outcomes.
Do not hand-edit lifecycle fields. After every acceptance criterion passes, run:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/update_cleanup_lifecycle.py \
  /absolute/path/to/workspace \
  --ticket WC-001 \
  --outcome passed \
  --executed-action "compact description of the approved action performed" \
  --verified-criterion "exact first acceptance criterion from the ticket" \
  --verified-criterion "exact second acceptance criterion from the ticket" \
  --json
```

Repeat `--executed-action` for each compact action that materially helps the
handoff. Repeat `--verified-criterion` for every approved acceptance criterion,
exactly as written and in ticket order. A passed update writes and verifies the
same lifecycle outcome in the root plan index and ticket payload, while keeping
the ticket frontmatter lifecycle state aligned:

```yaml
status: executed
execution_approved: true
included_in_current_plan: true
execution_result: passed
executed_actions:
  - compact description
post_execution_verification:
  - acceptance criterion checked
```

For `investigate`, repeat `--investigation-finding` for each deterministic
read-only finding. The updater writes the same non-empty
`investigation_findings` list to the plan index and ticket payload and refuses
that field for every other cleanup type.

If acceptance validation fails after any approved source mutation, run:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/update_cleanup_lifecycle.py \
  /absolute/path/to/workspace \
  --ticket WC-001 \
  --outcome post_mutation_failed \
  --changed-path path/actually-changed.md \
  --failed-criterion "exact failed acceptance criterion from the ticket" \
  --json
```

Repeat `--changed-path` for every changed approved path and
`--failed-criterion` for every failed criterion. The updater records the same
compact failure outcome in the root plan index and ticket payload:

```yaml
status: approved
execution_approved: true
included_in_current_plan: true
execution_result: post_mutation_failed
changed_paths:
  - path/actually-changed.md
failed_acceptance_criteria:
  - exact failed acceptance criterion from the ticket
```

The updater stages and validates both control-artifact changes before replacing
either file. It verifies plan-ticket agreement again after replacement. If the
second replacement or post-write validation fails, it restores the original
records when possible. If restoration is not possible, its JSON result reports
the exact mismatched fields and source values. Stop execution on every nonzero
exit; do not continue the batch or report completion.

To validate lifecycle parity without writing, run:

```bash
python3 ~/.agents/skills/workspace-cleanup-execute/scripts/update_cleanup_lifecycle.py \
  /absolute/path/to/workspace \
  --ticket WC-001 \
  --validate-only \
  --json
```

Pre-mutation refusals and consistently executed skips are response-only. Do not
call the updater to persist them. If an update request finds either state, it
returns `refused` or `skipped` without changing either control artifact.

Preserve every non-lifecycle field, including ticket identity, approved scope,
evidence, proposed action, acceptance criteria, rollback notes, cleanup type,
provenance, `prerequisites`, and type-specific scope. The updater validates
plan-ticket prerequisite parity and refuses contradictory dependency records.
Do not introduce statuses beyond
`proposed`, `approved`, `executed`, and `rejected`. A later successful rerun may
replace `post_mutation_failed` fields with the compact passed record. A ticket
that is consistently `executed` with a valid passed record is skipped without
rewriting it.

If execution fails before mutation, leave lifecycle state unchanged and report
the refusal in the response only. If execution fails after partial mutation,
stop, use the failure command above, and leave `status: approved` unless every
acceptance criterion later passes.

Do not create a separate execution manifest, hidden directory, heavy audit log,
or new cleanup tickets by default.

## Response

Summarize concisely:

- tickets executed
- files changed
- tickets skipped
- tickets refused
- validation failures
- remaining approved tickets
- next action

With `--json`, return the same fields under `summary`, plus top-level readiness,
fatal refusals, mode, continue-on-error state, pass/fail state, and a complete
per-ticket report including cleanup type, changed and deleted paths, failed
criteria, and whether a durable failure record was written.

Do not paste full ticket contents unless the user asks.
