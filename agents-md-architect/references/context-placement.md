# Context Placement

Use this reference when deciding where software-repository context belongs. Keep
the governing rule in `SKILL.md`; do not copy this reference into every repository.

## Role Split

| Location | Put here | Keep out |
| --- | --- | --- |
| Root `AGENTS.md` | Instructions, thin stable orientation, safety, and source pointers | Detailed or volatile project memory |
| `CONTEXT.md` (optional) | Current posture, assumptions, unknowns, and evidence pointers | Always-on rules and durable architecture |
| README | Human-first overview and setup that agents may also use | Agent-only workflow rules that confuse onboarding |
| `docs/` | Durable architecture, ADRs, runbooks, and application documentation | Untracked session memory |
| `docs/agents/` (optional) | Repo-specific agent operating model | Global behavior, always-on rules, and reusable methods |

## Thin And Heavy Context

Keep enough thin, stable context in root `AGENTS.md` for safe orientation:

- repository purpose, high-level map, and first files
- source-of-truth locations and current-context pointers
- durable architecture and safety constraints
- stable setup and verification entry points
- locations of deeper rules

Move current sprint or feature status, shipped-state claims, issue notes, session
logs, investigation history, evolving assumptions, open questions, temporary
decisions, long playbooks, and reusable methods to their designated sources.

Home and workspace roots remain lean floor plans. Software-repository roots need
richer operational orientation, but that does not authorize current project memory
in `AGENTS.md`.

## Optional CONTEXT.md Contract

Use `CONTEXT.md` only when it is the clearest maintained home for current project
posture. A tracker, status document, active-work file, or handoff record may be the
designated current-state source instead.

When a repository uses `CONTEXT.md`:

- point to it from root `AGENTS.md` when agents need it before substantive work
- distinguish confirmed facts, assumptions, unknowns, and evidence pointers
- date or scope temporary state when that prevents stale interpretation
- link consequential claims to code, issues, ADRs, runbooks, tests, releases, or deployments
- replace or move stale material instead of using the file as an archive

Do not require `CONTEXT.md` merely to satisfy a template.

## Authority Rules

Treat `AGENTS.md` as operating constraints for its scope and current-context files
as project-state evidence. Prefer ADRs for architecture decisions, runbooks for
operating procedures, the designated current-state source for current posture, and
source, tests, configuration, migrations, releases, deployments, or trackers for
facts they directly encode. Do not convert an unsourced current-context note into a
confirmed fact.

## docs/agents/ Guidance

Use `docs/agents/` for an optional repo-specific operating model, including issue
workflow, triage labels, domain-document layout, local evidence, handoff conventions,
or role coordination. Keep always-on safety and orientation rules in the applicable
`AGENTS.md`; put reusable methods with examples or scripts in a skill.

## Compact Source Of Truth Example

```md
## Source Of Truth

- `README.md` - human-first overview and setup.
- `docs/architecture.md` - durable design.
- `docs/current-work.md` - confirmed state, assumptions, unknowns, and evidence.
- `docs/agents/` - repo-specific issue, triage, and domain-document conventions.

Before assuming feature or release status, read `docs/current-work.md` and follow
its evidence pointers.
```

## Temporary Safety-Critical State

Use a clearly designated source with an owner, scope, evidence, and review or expiry
condition. Put only the short mandatory pointer in `AGENTS.md`; update the designated
source and remove the pointer when the temporary condition ends.
