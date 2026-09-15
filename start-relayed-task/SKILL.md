---
name: start-relayed-task
description: Finalize a GitHub-issue or local-ticket relay and start a fresh top-level task on Codex, Claude Code, or Antigravity CLI. Use local-ticket mode for .tickets/.tickert trackers without Git/GitHub.
---

# Start Relayed Task

Begin at the completion boundary of the current tracker item. Resolve tracker mode first: GitHub issue mode or local-ticket mode.

If both GitHub and local-ticket authority are plausible, or if the completed item is not unique, stop and ask for the exact tracker item.

## GitHub Issue Mode

Use GitHub issue mode when a Git repository and GitHub issue are authoritative.

Invoke the `task-relay` skill first. Require it to verify and close the current issue and return only its private relay path, final issue state, exact repository checkpoint, and material warnings. `task-relay` must use the `handoff` skill; do not invoke `handoff` directly.

If the current context already contains a successful `task-relay` receipt for this exact completed issue, use the resume path. Confirm that the issue remains closed, the relay exists without reading it, and repository `HEAD` matches the returned checkpoint. Reuse that receipt without creating another relay.

Read the GitHub authentication rules only before live GitHub operations. Treat failed or unavailable GitHub queries as unknown, not empty.

Resolve the successor from explicit input or GitHub native relationships when they identify exactly one open, unblocked issue. If native relationships do not resolve one successor, issue a Scope Boundary Checkpoint before reviewing broader tracker state.

Distinguish native GitHub relationships from prerequisites declared in issue text. If selection relies on issue text because native relationships are absent, carry that distinction as a material warning.

Confirm that the selected issue belongs to the repository, is open, and has no incomplete native or explicitly declared prerequisites. Treat the live issue as authority for the objective, scope, acceptance criteria, dependencies, and model routing.

## Local-Ticket Mode

Use local-ticket mode when no Git repository or GitHub issue is authoritative and `.tickets` or `.tickert` exists. Do not invoke the `task-relay` skill.

Treat local ticket files as tracker authority. Verify the completed ticket, mark it closed, and record a local checkpoint: completed ticket path, selected successor path, status values, modified tracker files, and timestamp.

Resolve the successor from explicit input or the next uniquely open, unblocked local ticket. If the completed ticket or successor is not unique, return the candidates and ask.

Treat the selected ticket as authority for objective, acceptance criteria, blockers, dependencies, and routing.

## Task Creation & Launch

Title the new task `Issue #<number> -- <live issue title>` in GitHub mode or `Ticket <id> -- <live ticket title>` in local-ticket mode.

Before task creation, detect the active host by the running harness, not by installed binaries, in this order. Then resolve an available capability that creates a separate top-level task for that host. Do not require a particular tool name:
- **Claude Code:** `CLAUDECODE=1` is set in the environment. Read and follow [the Claude Code adapter](references/claude-code-adapter.md) to launch a separate background session with `claude --bg` from the launch folder and verify its identifier in `claude agents --json` and the local transcript store. On request, launch through the thinking-to-speech proxy using the adapter's TTS variant.
- **Codex App:** `codex_app__*` tools are present. Use `codex_app__list_projects` to match the workspace directory to its `projectId`, then use `codex_app__create_thread`. For a Git project, default to a worktree; use the saved project locally otherwise or when the user explicitly requests it.
- **Antigravity CLI / Gemini Harness:** `ANTIGRAVITY_CONVERSATION_ID` is set in the environment (the running Antigravity harness sets it; an installed `agy` binary alone does not qualify). Read and follow [the Antigravity IPC Adapter specification](references/antigravity-ipc-adapter.md) to launch and interact with a top-level agent session via `agy --input-format stream-json --output-format stream-json --dangerously-skip-permissions`. macOS Terminal.app pop-outs or external window launches are strictly prohibited; task execution must run headlessly via IPC or within VS Code. All task reference links must use `vscode://local.antigravity-tab-launcher/resume?id=<uuid>` so command-clicking opens an internal VS Code terminal tab.
- If no top-level creation capability is available on the active host, stop and return the relay receipt or local checkpoint as resumable state; do not continue in the current thread or substitute a fork or subagent.

Read only explicit model, reasoning-effort, and fallback guidance from the selected tracker item. Resolve specified routing against the models and effort levels available on the target host's catalog, without hard-coding model slugs. Use available requested routing, then an available fallback stated in the tracker item. Stop for a routing decision when requested routing is unavailable and no safe fallback exists.

If the tracker item specifies no routing, use the target project's configured default model and its default supported reasoning effort. Record `Routing: not specified`; do not invent or imply a recommendation. With `codex_app__create_thread`, omit both `model` and `thinking` so configured defaults apply. With the Antigravity IPC adapter or the Claude Code adapter, omit the `--model` and `--effort` CLI flags so configured defaults apply. With an equivalent creator that requires explicit values, resolve the configured defaults or stop. Record requested and applied routing separately whenever they differ.

Create a fresh task with the selected tracker title. Give it a thin prompt containing the selected tracker path or URL, relay path when one exists, predecessor checkpoint, and requested versus selected routing. Direct the task to read the live tracker item as its objective and acceptance authority, read the relay when one exists, revalidate mutable facts before editing, confirm its starting checkpoint, preserve unrelated changes, and implement and verify only the selected tracker item. It must not select or launch a successor.

Call the resolved top-level task creator:
- With `codex_app__create_thread`, pass the title and thin prompt, the matched project target, any explicit selected model through `model`, and any explicit selected reasoning effort through `thinking`. Use the project's `isGitRepository` value to choose a worktree or local environment. In GitHub mode, choose a supported starting state that resolves to the exact predecessor checkpoint; do not include unrelated working-tree changes merely to reproduce it. Stop if the checkpoint cannot be represented safely.
- With the Antigravity IPC adapter, execute the driver via `run_command` or a managed task, pass the thin prompt as the initial `user` NDJSON message, capture the live `conversation_id` from the `init` event, verify its existence in the local store (`~/.gemini/antigravity-cli/brain/<conversation_id>/`), and hold the connection open to confirm turn completion via `result`. NEVER fabricate a Task ID or copy example UUIDs from documentation; doing so is a critical protocol violation. Prematurely closing `stdin` before `result` aborts `agy` execution.
- With the Claude Code adapter, confirm the launch folder's `HEAD` equals the predecessor checkpoint, then run `claude --bg --name "<title>" [--model <model>] [--effort <level>] "<thin prompt>"` from that folder per the adapter reference. Read the short `id` and full `sessionId` from `claude agents --json`, confirm the transcript exists at `~/.claude/projects/<cwd-slug>/<sessionId>.jsonl`, and report both identifiers. NEVER report an identifier that is absent from the local store.
- An equivalent `start_codex_task` capability may instead receive `title`, `prompt`, `cwd`, `model`, and `reasoning_effort` directly.

Do not implement the successor in the launcher context or reproduce the tracker item body or relay contents. After receiving a successful relay receipt, do not invoke `task-relay` or `handoff` again during this launch.

Return only the new task identifier, selected tracker item, starting checkpoint, applied routing, and all material warnings carried from relay creation, successor resolution, routing, and task creation. When routing was absent, report `Routing: not specified` and describe the model and reasoning as configured defaults without inventing their values.

When maintaining this skill, adapting it to another task-creation host, or diagnosing a failed transition, read [the orchestration contract](references/orchestration-contract.md).
