---
name: task-relay
description: Close a completed GitHub issue and write a private completion-state relay through the handoff skill. Use when the user asks to finalize or relay the current issue, or an authorized orchestration workflow reaches its verified completion boundary.
---

# Task Relay

Operate only on the issue just completed. Do not inspect or select a successor.

1. Resolve exactly one current issue from explicit input or authoritative local context; stop if its identity is ambiguous. Read the nearest repository instructions and the live issue. Confirm every required acceptance criterion with implementation and verification evidence. Run any required final checks; do not rely on an unsupported claim that work is complete.
2. Capture the exact repository checkpoint: repository, branch or detached state, full commit SHA, worktree status, and whether the accepted implementation is represented by that checkpoint. Preserve and distinguish unrelated user changes. Record whether the checkpoint is local-only when remote reachability is not confirmed.
3. Stop if a required criterion is unsupported or the accepted implementation has no durable, identifiable checkpoint. Do not close the issue or produce a completion Task Relay. Report the concrete gaps; use an ordinary continuation handoff only if the user asks for one.
4. Reconcile the current issue on GitHub. Follow the [GitHub authentication rules](../references/github-authentication-macos.md). Mark only demonstrably satisfied criteria, preserve all other issue-body content, post concise completion evidence and the exact checkpoint, then close the issue. If it is already closed, verify its evidence and avoid duplicate updates. Do not replace useful history merely to avoid an additional comment. Read it back to confirm the final state.
5. Invoke the `handoff` skill as the artifact-writing step, focused on a completion-state relay for the current issue. Name the file `TASK_RELAY.md` inside a private operating-system temporary directory identified with that issue, and label the note `Task Relay — Issue #<number> Completion`.

Write the relay as compact, free-form prose. Do not impose headings, field order, a schema, or a fill-in template. Convey the completed issue, accepted verification, final GitHub state, and exact repository checkpoint. Add only state that could materially help a fresh task: established behaviors, interfaces, fixtures, identifiers, constraints, relevant paths, confirmed facts, clearly labeled inferences, risks, and facts that must be revalidated. Reference authoritative artifacts instead of reproducing them.

Transfer state, not conversation history. Omit chronology, routine logs, abandoned approaches, large diffs, credentials, and unrelated context. Override the ordinary handoff default by omitting a suggested-skills section unless a skill suggestion is materially necessary. Do not load a next-issue objective, perform model routing, build a successor prompt, or launch another task.

Finish only after the GitHub issue is confirmed closed and the private relay exists. Return only the relay path, final issue state, exact repository checkpoint, and material warnings. Do not reproduce the relay in the final response.
