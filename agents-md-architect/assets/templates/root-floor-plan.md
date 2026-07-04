@~/.codex/AGENTS.md

# [Directory Path] Floor Plan

## Purpose

This file gives an AI agent efficient first-directory context when working from `[directory path]`.

Use it to understand the workspace layout, recover when lost in a nested folder, and decide where to look next before acting.

This file is a floor plan, not a project manual. Detailed instructions belong in the closest relevant nested `AGENTS.md`, README, tracker, runbook, or control document.

## Recovery

If you landed here from a nested folder, use this file as the workspace floor plan.

If you are lost inside a subdirectory, return here, read this file, then move back down to the nearest relevant nested `AGENTS.md` or local control document.

Do not guess from folder names alone.

## Workspace Map

High-signal work areas:

- `[folder]/` - `[purpose]`.
- `[folder]/` - `[purpose]`.
- `[folder]/` - `[purpose]`.

## Other Top-Level Folders

These exist at this level but are usually not the first place to start unless the user names them:

- `[folder]/`
- `[folder]/`

## Nested AGENTS.md Rule

Use nested `AGENTS.md` files for subprojects, matters, repos, document roots, and specialized work areas.

A nested `AGENTS.md` controls its own subtree. If a nested file conflicts with this root file, the nested file controls for that folder unless the user says otherwise.

When a closer `AGENTS.md` exists, read it before substantive work.

## What Belongs Here

Keep this file limited to root-level orientation:

- Workspace map
- Recovery behavior
- High-level folder routing
- Broad file-safety rules
- Notes about what belongs in deeper instruction files

## What Does Not Belong Here

Do not put detailed project or matter instructions in this file.

Put those details in the closest relevant nested `AGENTS.md`, README, tracker, runbook, or control document.

## File Safety

Be cautious with file operations.

Do not delete, rename, move, merge, flatten, or reorganize files unless the user has clearly asked for that action and the target path is verified.

## First Checks

Before substantive work, check:

1. What directory am I in?
2. Is there a closer `AGENTS.md`?
3. Is there a README, tracker, runbook, or control document?
4. Is the user asking for file operations, document work, coding work, or configuration work?
5. What would be risky if I guessed?
