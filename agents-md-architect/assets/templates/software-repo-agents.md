# [Repository Name] Agent Instructions

## Purpose

`[Describe the repository's product or service purpose in one or two stable sentences.]`

## Source Of Truth

- `README.md` - `[human-first overview and setup.]`
- `[source-of-truth path]` - `[durable architecture, runbook, or operational reference.]`
- `[current-state path, if applicable]` - `[active work, release posture, or status source.]`

Read the designated current-state source before assuming feature, release, or
operational status. Do not copy changing project memory into this file.

## Repository Map

- `[path]/` - `[purpose.]`
- `[path]/` - `[purpose.]`
- `[path]/` - `[purpose.]`

## Working Agreements

- `[Stable coding, safety, or review rule that applies across the repository.]`
- `[Stable source-of-truth or verification rule.]`
- `[Local instruction-chain rule, if this repository uses nested AGENTS.md files.]`

## Local Setup

- `[Stable setup command or README pointer.]`

Keep detailed troubleshooting and changing command matrices in README, runbooks, or
other designated documentation.

## Architecture Rules

- `[Stable architecture constraint that applies across repository changes.]`
- `[ADR or architecture-document pointer for rationale and deeper detail.]`

## Verification

- `[Stable test, lint, build, or verification command or documentation pointer.]`
- `[Evidence or artifact expected before handoff.]`

## Security And Data Handling

- `[Stable secret, production, data, or destructive-operation constraint.]`

## Specialized Skills

- `[Skill name]` - `[When work in this repository should invoke it.]`

Include only repo-relevant skill routing. Do not copy a global skill catalog here.

## Optional: Database And Migrations

Include only when this repository owns a database or migrations.

- `[Migration creation, ordering, review, rollback, or environment rule.]`
- `[Authoritative schema or migration runbook pointer.]`

## Optional: UI And Frontend Debugging

Include only when the repository has user-facing UI.

- `[Browser, accessibility, visual regression, or responsive-debugging rule.]`
- `[UI test or design-system reference.]`

## Optional: Agent Workspace

Include only when agents need a repo-specific operating model beyond always-on
instructions.

- `docs/agents/[file].md` - `[contribution flow, local evidence, or coordination guidance.]`

Keep reusable workflows in skills and always-on rules in `AGENTS.md`.

## Optional: Handoff

Include only when the project maintains a handoff or session-state convention.

- `[handoff path or tracker]` - `[what it records and when to consult it.]`

## Optional: Current Context

Include only when agents need an explicit pointer before substantive work.

- `[CONTEXT.md or existing current-state source]` - `[current posture, assumptions, unknowns, and evidence pointers.]`

`CONTEXT.md` is optional. Use another clear maintained source when that is the
project's established current-state record. Distinguish confirmed facts from
assumptions and link consequential claims to evidence.

## File Safety

- `[Repository-specific guard for deleting, moving, renaming, generating, or replacing files.]`

## What Belongs Here

- Thin, stable operational orientation
- Stable safety boundaries and broadly applicable working agreements
- Pointers to durable and current sources of truth

## What Belongs Deeper

- Changing project status, issue notes, session logs, and investigation history
- Durable architecture, ADRs, application docs, and detailed runbooks
- Long procedures, reusable methods, subagent prompts, and tool-native agent config
