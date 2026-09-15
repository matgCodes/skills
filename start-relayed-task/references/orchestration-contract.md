# Relay-to-Task Orchestration Contract

Use this reference when maintaining `start-relayed-task`, adapting it to another
task-creation host, or diagnosing a failed transition. `SKILL.md` remains the
executable workflow; this document preserves the boundaries and failure lessons
that explain it.

## Contents

1. [System boundary](#system-boundary)
2. [Ownership](#ownership)
3. [Completion and resume](#completion-and-resume)
4. [Relay semantics](#relay-semantics)
5. [Local-ticket mode](#local-ticket-mode)
6. [Successor evidence](#successor-evidence)
7. [Model routing](#model-routing)
8. [Top-level task adapters](#top-level-task-adapters)
9. [Fresh-task contract](#fresh-task-contract)
10. [Failure lessons](#failure-lessons)

## System boundary

The GitHub transition is a relay, not conversation continuation:

```text
completed implementation
→ task-relay
→ handoff
→ private TASK_RELAY.md
→ successor resolution
→ live routing resolution
→ separate top-level task (Codex App thread, Claude Code background session,
  or Antigravity CLI IPC session)
```

The new task receives a live objective and compact predecessor state. It does
not inherit the dispatcher's conversation.

Local-ticket mode uses the same fresh-task boundary, but the predecessor state
is a local checkpoint instead of a `TASK_RELAY.md` receipt.

## Ownership

- `handoff` owns the operating-system temporary location, private artifact
  creation, compaction, redaction, and reference-instead-of-duplication rules.
- `task-relay` owns completion verification, exact checkpoint capture, GitHub
  reconciliation and closure, and the semantic scope of the completion relay.
- `start-relayed-task` owns composition, successor resolution, routing, and
  creation of the fresh top-level task.

The launcher invokes `task-relay`; `task-relay` invokes `handoff`. The launcher
must not invoke `handoff` directly or duplicate its mechanics.

## Completion and resume

A completion relay assumes implementation, acceptance review, focused tests,
the applicable complete suite, and required auxiliary checks have succeeded.
The issue must be closed or legitimately ready to close. Incomplete, blocked,
or decision-pending work needs a continuation record, not a completion relay.

The normal path invokes `task-relay` once. Its compact receipt contains the
relay path, final issue state, exact checkpoint, and material warnings.

The resume path exists because a transition may pause for approval, capability
availability, or tracker ambiguity after relay creation. Reuse a receipt only
after confirming the same issue remains closed, the relay exists without being
read, and repository `HEAD` still matches the checkpoint. Never create a second
relay merely because the outer workflow resumed.

When amending completion evidence, preserve prior substantive history. Do not
replace useful evidence merely to avoid an additional comment. Neither the
inner nor outer final response reproduces the relay.

## Relay semantics

`TASK_RELAY.md` is compact, free-form state transfer. It has no required
headings, field order, schema, or fill-in skeleton. Its title identifies the
completed issue; its prose includes only successor-relevant verified state.

Useful content can include checkpoints, accepted verification, interfaces,
fixtures, behavior, identifiers, constraints, confirmed facts, labeled
inferences, risks, and facts to revalidate. It omits conversation chronology,
routine logs, abandoned approaches, large diffs, and credentials.

The launcher treats the relay path as opaque. The fresh task reads the relay.

## Local-ticket mode

Local-ticket mode applies when `.tickets` or `.tickert` is authoritative and no
GitHub issue or Git repository checkpoint governs the work. The launcher does
not invoke `task-relay` or require GitHub authentication.

The local checkpoint is the completed ticket path, selected successor path,
status values, modified tracker files, and timestamp. The completed ticket and
successor must be explicit or uniquely determined from local status and
blockers.

The fresh task receives ticket paths instead of issue URLs and uses title
format `Ticket <id> -- <title>`.

## Successor evidence

Prefer an explicitly supplied successor. In GitHub mode, also accept exactly
one open, unblocked issue identified by native GitHub relationships. In
local-ticket mode, accept exactly one open, unblocked ticket identified by
local status and blockers.

After approval, use only tracker evidence needed to resolve the next unit:
state, blockers, parent objective, declared prerequisites, and implementation
readiness. Issue-number adjacency is never sufficient evidence.

Keep these evidence classes distinct:

- Native dependency or parent/sub-issue relationship.
- Prerequisite declared in issue text.
- Inference from project objective and implementation state.

If issue text supplies the chain because native relationships are absent, carry
that distinction as a material warning. A failed, unauthorized, unavailable,
or unsupported tracker query is unknown—not an empty relationship set. Never
suppress query errors while deciding eligibility.

## Model routing

The live successor tracker item is authoritative for explicit model, reasoning,
and fallback fields. Resolve explicit routing against the target host's
available catalog without hard-coded model slugs. Use an available requested
route, then an available fallback declared by the tracker item; stop when
neither is usable.

When the tracker item contains no routing:

- Record `Routing: not specified`.
- Use the target project's configured default model.
- Use that model's default supported reasoning effort.
- Describe them as defaults, not recommendations.
- Do not invoke a router or invent a recommendation.
- With `codex_app__create_thread`, omit `model` and `thinking` so configured
  defaults apply.
- With `claude --bg`, omit `--model` and `--effort` so the user's configured
  defaults apply.

If an equivalent creator requires explicit values and project defaults cannot
be resolved, stop rather than guess.

## Top-level task adapters

Require the semantic capability “create a separate top-level task,” not a
literal function name. Never substitute continuation in the current thread, a
fork, or a subagent.

### Host Detection

Detect the host by the running harness, in this order. Installed binaries never
qualify: on this machine `agy` is installed while Claude Code is the harness.

1. Claude Code — `CLAUDECODE=1` in the environment.
2. Codex App — `codex_app__*` tools present.
3. Antigravity — `ANTIGRAVITY_CONVERSATION_ID` in the environment (verified
   from a live `agy` session, 2026-09-15; `ANTIGRAVITY_AGENT` and
   `ANTIGRAVITY_TRAJECTORY_ID` accompany it).
4. Otherwise stop and return resumable state.

### Host Mappings

| Required concept | Codex app mapping | Claude Code mapping |
| --- | --- | --- |
| Workspace directory | `codex_app__list_projects` → `projectId` | Launch folder (`cwd`) |
| Repository kind | `isGitRepository` | Git repository detected in `cwd` |
| Title | `codex_app__create_thread.title` | `--name` |
| Prompt | `codex_app__create_thread.prompt` | Positional prompt argument |
| Task identifier | Ready `threadId` | `claude agents --json` → `id` and `sessionId` |
| Project and environment | `codex_app__create_thread.target` | `cwd`, plus `--worktree` when isolation is wanted |
| Explicit model | `codex_app__create_thread.model` | `--model` |
| Explicit reasoning effort | `codex_app__create_thread.thinking` | `--effort` |
| Permission mode | Pre-authorized sandbox | `--permission-mode` (see Claude Code Details) |
| Monitoring | Codex app thread view | `claude logs`, `claude agents --json`, `claude attach` |

The Antigravity column lives in
[the Antigravity IPC Adapter specification](antigravity-ipc-adapter.md) §2.

### Codex App Details

Default to a worktree for a Git project and local execution otherwise, unless
the user explicitly requests the saved project. In GitHub mode, choose a
supported starting state that resolves to the exact predecessor checkpoint. Do
not include unrelated working-tree changes merely to reproduce that checkpoint.

Task creation is non-blocking. A ready task can return a thread identifier; a
queued setup can return a client identifier instead. Report queued state as a
warning and do not pass a client identifier to tools that require a ready
thread identifier.

An equivalent `start_codex_task` adapter can map title, prompt, repository
directory, model, and reasoning effort directly.

### Antigravity CLI Details

When running on an Antigravity CLI host or Gemini model harness, use the native
streaming IPC protocol (`agy --input-format stream-json --output-format stream-json`).
The launcher executes the adapter as an inline Python driver or managed background
task, parses the `init` event for the official `conversation_id`, streams progress
via `step_update`, and captures the turn `result`. Unlike single-shot print mode,
the streaming IPC mechanism remains open on `stdin`, supporting multi-turn steering
and review turns without re-initializing the process or losing context. See
[the Antigravity IPC Adapter specification](antigravity-ipc-adapter.md) for full
protocol and driver implementations.

### Claude Code Details

The launcher runs `claude --bg` from the launch folder after confirming that
folder's `HEAD` equals the predecessor checkpoint. The launch procedure lives in
[the Claude Code adapter](claude-code-adapter.md).

Verified on 2026-09-15 from inside a Claude Code session (ticket 05):

- `claude --bg` launches from a non-TTY Bash tool inside another session, exits
  0, and prints the short id.
- `--bg` alone does not create a worktree; the session edits the launch folder.
  `--bg --worktree` creates `.claude/worktrees/<random-name>` on branch
  `worktree-<random-name>` at the launch folder's `HEAD`.
- `--model` and `--effort` are applied (transcript `model` attachment and the
  session banner both confirm them).
- The permission mode is the user's configured `permissions.defaultMode`
  unless `--permission-mode` is passed.
- `claude rm <id>` removes job state and the worktree but keeps the transcript.

**Permission mode (ticket 04, MG 2026-09-15):** launch with
`--permission-mode auto --allow-dangerously-skip-permissions`. Reason: `auto`
approves most actions without anyone attached, and the allow flag makes bypass
reachable with Shift+Tab at attach time when a stall must be cleared. No
project allow rules are required. `acceptEdits` was rejected because tests,
`git`, and `gh` would block early. A classifier decline still parks the session
in `blocked`; the launcher reports state after launch rather than promising
unattended completion.

**Task reference link (ticket 05 item 6, MG 2026-09-15):** the
`local.antigravity-tab-launcher` extension handles
`vscode://local.antigravity-tab-launcher/resume?id=<id>&host=claude` by running
`claude attach "<id>"` in a new VS Code terminal tab; without `host=claude` it
keeps running `agy --conversation`. The launcher emits the link with the
session's short `id`. VS Code must reload the extension host once after the
extension file changes.

**TTS launch path (ticket 07, 2026-09-15):** on request, the launcher passes
`--settings '{"env":{"ANTHROPIC_BASE_URL":"http://localhost:<port>"}}'` on the
`claude --bg` command so the successor's thinking is spoken by MG's
`live_stream_proxy.py`; nothing else about the session changes. A shell
variable on the command does not reach the session, because `--bg` claims a
daemon-forked spare process. The launcher checks the proxy is listening first
and stops if it is not; it never starts the proxy. Known limitation: the proxy
speaks end-of-turn recaps by tailing the newest transcript, so a background
successor's recap is spoken only if its transcript is the newest at that moment.

## Fresh-task contract

The new task title is `Issue #<number> -- <title>` in GitHub mode or `Ticket
<id> -- <title>` in local-ticket mode. Its thin prompt carries only the live
tracker path or URL, relay path when one exists, predecessor checkpoint,
requested versus applied routing, and instructions to:

- Treat the live tracker item as objective and acceptance authority.
- Read the relay or local checkpoint for predecessor state.
- Revalidate mutable facts and, in GitHub mode, actual starting `HEAD` before editing.
- Resolve source-checkout paths inside the active worktree.
- Preserve unrelated user state.
- Implement and verify only the selected tracker item.
- Avoid selecting or launching a successor.

The launcher returns only the new task identifier, selected tracker item, starting
checkpoint, applied routing, and material warnings.

## Failure lessons

- A midway test that begins with an existing relay is a resume test, not the
  normal production entry point.
- Closing a completed issue should not depend on launcher availability. Finish
  the relay first, then preflight task creation before successor expansion.
- An empty native dependency graph does not prove there is no semantic
  successor; it triggers the controlled tracker-review boundary.
- Checking for one literal launcher name can create a false capability failure.
- A local-only checkpoint must be carried explicitly; remote default state may
  omit accepted predecessor commits.
- Untracked files in the source checkout may not transfer to a new worktree.
  Preserve and report them rather than assuming either presence or absence.
- A fresh worktree can start detached at the exact checkpoint. Checkpoint
  identity matters more than branch-name continuity.
- In Antigravity CLI, naive background execution with standard print mode (`agy -p ... &`)
  runs exactly one turn and exits, breaking conversational multi-turn relays. Use
  `--input-format stream-json --output-format stream-json` to keep stdin open.
- Antigravity subagents (`invoke_subagent`) violate isolation invariants and contaminate
  parent context; always dispatch a top-level `agy` process with its own `conversation_id`.
- In Antigravity `stream-json`, sending prompts as raw strings or omitting `event: "user"`
  causes Go JSON unmarshaling errors. Inbound messages must be strictly formatted as
  `{"event": "user", "message": {"content": "..."}}\n`.
- Fabricating a Task ID or copying an example UUID verbatim from documentation (such as
  an example in `antigravity-ipc-adapter.md`) without live execution violates receipt integrity.
  The launcher must obtain the live conversation ID directly from an active runtime process
  and verify its existence in `~/.gemini/antigravity-cli/brain/<conversation_id>/`.
- In headless streaming IPC mode, closing `stdin` or terminating the parent driver script
  immediately after dispatching the initial NDJSON message sends premature EOF to `agy`,
  causing the process to terminate before executing the turn. Headless drivers must keep
  `stdin` open and stream `proc.stdout` until the `result` event is confirmed.
- A background Claude Code session with nobody attached stops at its first
  permission prompt and reports state `blocked`; every unattended `--bg` session
  on this machine was `blocked` on 2026-09-14. Launch with a deliberate
  permission mode and check `claude agents --json` state after launch.
- Host detection by installed binaries misfires: inside Claude Code, `agy` is in
  `PATH` and no `codex_app__*` tools exist, which selected the Antigravity
  adapter. Detect by harness signals (`CLAUDECODE`, `codex_app__*`,
  `ANTIGRAVITY_CONVERSATION_ID`) in the Host Detection order.
- Assuming `claude --bg` isolates the launch folder is wrong: without
  `--worktree` it edits the launch folder in place. Pass `--worktree` when the
  successor must not touch the launch folder's working tree.
- The original `antigravity-tab-launcher` handler was hard-wired to
  `agy --conversation`, so a Claude Code identifier in the link opened the wrong
  tool. The `host=claude` query parameter routes to `claude attach`; omit it and
  the link still targets Antigravity.
- `claude stop` alone retains a session's worktree; test and scratch cleanup
  needs `claude rm <id>` too, and the transcript under `~/.claude/projects/`
  survives both.
- A relayed Claude Code session may create its own worktree with the
  EnterWorktree tool even when launched without `--worktree`; in the scratch
  relay it committed to `.claude/worktrees/t-002-ok-marker`, not the launch
  folder. Read the session's final report for where the commit landed before
  treating the launch folder as updated.
- `claude rm <id>` refuses to delete a worktree holding unpushed commits and
  prints a `--discard-unpushed <token>` form; scratch cleanup needs that form,
  a real relay needs the commits merged or pushed first.
- TTS launch without a running proxy stalls on connection refused.
- Environment variables set on a `claude --bg` command never reach the session:
  the launch claims a spare process pre-forked by the Claude Code daemon
  (`claude bg-spare` under `/tmp/cc-daemon-<uid>/`). Pass per-session
  environment through `--settings '{"env":{...}}'` instead.
