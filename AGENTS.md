 @~/.codex/AGENTS.md

# `/Users/mag_station/.agents/skills` Floor Plan

## Purpose

This file orients an AI agent working in the local Agent Skills collection under
`~/.agents/skills`.

Use it to recover when lost in a nested skill folder, route to the right skill or
project docs, and decide what belongs in a root file versus a nested `AGENTS.md`.

This is a floor plan, not a skill manual. Workflow detail lives in each skill's
`SKILL.md`, references, scripts, and nested `AGENTS.md`.

## Recovery

If you landed here from a nested skill folder, read this file, then open the closest
nested `AGENTS.md` or that skill's `SKILL.md` before substantive work.

Do not guess project status from folder names alone.

## Workspace Map

High-signal skill roots:

- `document-md-ingestion/` - local-first document-to-Markdown ingestion with a
  privacy boundary; **actively under construction**. Read its `AGENTS.md` and
  `references/architecture.md` before assuming feature status.
- `agents-md-architect/` - design, audit, and revise `AGENTS.md` instruction
  hierarchies; sibling doctrine to `document-md-ingestion`. Read its local
  `AGENTS.md` for subtree constraints and subagent routing, and read its
  `SKILL.md` for the full drafting workflow.
- Other skills here (`calendar-task-scheduler`, `context-collector`, `document-intake`,
  `due-diligence`, `email-drafterv1`, `not-impressing-filter`, `plainspoken-copilot`,
  `ruthless-mentor`) are standalone workflows. Read each skill's `SKILL.md` when
  triggered; do not load all of them by default.

## Installing Skills

This collection is the source of truth for skills. Tools discover them through their
own skill directories (for Claude Code, `~/.claude/skills`) that point back here.

Register a skill with a Unix symlink, not a macOS Finder alias:

```sh
ln -s ~/.agents/skills/<skill> ~/.claude/skills/<skill>
```

Claude Code's skill loader follows real directories and Unix symlinks only. A Finder
alias (made with ⌘L / "Make Alias") is an opaque bookmark file the CLI cannot resolve,
so the skill silently fails to load. If a newly added skill does not appear, check that
its entry is a symlink (`ls -l` shows `->`), not a regular file.

## Nested AGENTS.md Rule

Nested `AGENTS.md` files add local operating rules for their subtree. Broader
guidance still applies.

When a closer `AGENTS.md` exists, read it before substantive work in that folder.

## What Belongs Here

- Skills-collection orientation and recovery
- High-signal routing to active or related skills
- Broad file-safety rules for this tree
- Notes about what belongs in skill-local files

## What Does Not Belong Here

- Full ingestion, calendar, email, or legal workflows
- Build commands, test matrices, or architecture for one skill
- Subagent prompts, reviewer blueprints, or long runbooks
- Volatile implementation status beyond a short "read local source first" pointer

Put those in the closest skill `SKILL.md`, nested `AGENTS.md`, `references/`, or
`tests/README.md`.

## File Safety

Do not delete, rename, move, merge, flatten, or reorganize skill folders or runtime
assets unless the user clearly asked for that action and the target path is verified.

Skills that write private artifacts must respect their local privacy and sync-guard
rules. Do not bypass a skill's private-zone enforcement to "make things easier."

## First Checks

Before substantive work, check:

1. What skill folder am I in?
2. Is there a closer `AGENTS.md`?
3. Should I read `SKILL.md`, a reference contract, or a local README first?
4. Is the user asking for skill authoring, runtime install, or ordinary task work?
5. What would be risky if I guessed about shipped vs in-progress behavior?
