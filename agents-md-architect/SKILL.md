---
name: agents-md-architect
description: Create, audit, and revise AGENTS.md instruction hierarchies using a self-checking workflow that separates repo facts, local constraints, reusable skills, deterministic scripts, and reviewer subagents.
---

# AGENTS.md Architect

## Purpose

Create lean, durable agent-instruction structures that help an AI agent orient quickly without turning root files into dumping grounds.

Use this skill to design, audit, create, or revise instruction hierarchies across Codex and Claude while preserving the split between global behavior, workspace orientation, and local operating rules.

## Trigger Boundary

Use this skill for agent-facing instruction work, repo or workspace orientation, setup and verification documentation, source-of-truth mapping, and instruction architecture.

Do not trigger this skill for ordinary bug fixes, feature implementation, or code review unless the task involves agent-facing instructions, repo orientation, setup/test documentation, source-of-truth mapping, or instruction hierarchy.

Do not trigger merely because a repo contains an `AGENTS.md`.

## Operating Model

`agents-md-architect` is a context-engineered, self-checking instruction workflow.

It externalizes agent learning into:

- repo docs for project facts
- `AGENTS.md` files for local constraints
- reusable skills for repeatable methods
- deterministic scripts for evidence
- reviewer subagents for semantic judgment

Do not rely on vague persistent memory for volatile project facts. Prefer versioned, inspectable artifacts that can be read, compared, reviewed, and revised.

## Run Modes

Before modifying files, classify the run mode:

- `audit-only` - inspect and report only.
- `propose-only` - draft recommended edits without writing files.
- `patch-approved` - edit existing files after the user has approved changes or directly requested implementation.
- `scaffold-new` - create a new skill, reviewer, script, template, or reference structure.
- `install-runtime-assets` - copy reviewer agents into tool-native runtime directories.

Default to `audit-only` or `propose-only` when the user asks for review, diagnosis, research, or advice. Use `patch-approved`, `scaffold-new`, or `install-runtime-assets` only when the user asks to apply, create, install, or implement.

## Learning Loop Layers

Separate three different learning loops:

- Persistent memory: stable user preferences, cross-project authoring doctrine, recurring architecture rules, and known pitfalls the user intentionally wants reused.
- Repository source of truth: current project status, shipped slices, ADR decisions, setup commands, test caveats, local implementation facts, and feature posture.
- Self-check workflow: the execution loop of reading context, drafting, comparing, reviewer judgment, revision, re-comparison, and final readback.

Do not treat the self-check workflow as persistent memory. It can produce better future guidance, but volatile project facts should stay in repo files.

Use this routing rule:

- If it is a stable preference across projects, it may belong in persistent memory or global guidance.
- If it is a current project fact, it belongs in repo docs, ADRs, runbooks, tests, scripts, or checked-in config.
- If it must always constrain behavior in a folder, it belongs in the closest relevant `AGENTS.md`.
- If it teaches a repeatable method, it belongs in a skill.
- If it needs deterministic evidence, it belongs in a script.
- If it requires semantic judgment on candidate findings, route it to a reviewer subagent.

Avoid storing volatile facts such as "feature X is shipped" as memory. Prefer a repo source-of-truth file plus an `AGENTS.md` pointer such as "read the latest runbook before assuming feature status."

## Context Placement Rule

Keep home and workspace roots lean floor plans. Give software-repository roots richer operational orientation without turning `AGENTS.md` into current project memory.

- Keep enough thin, stable context in root `AGENTS.md` for safe orientation; point to designated current-context sources for detailed or volatile memory.
- Treat `CONTEXT.md` as optional, not required. Use a clear current-state source already maintained by the project when one exists.
- Put instructions and thin stable orientation in `AGENTS.md`; optional current posture, assumptions, unknowns, and evidence pointers in `CONTEXT.md`; human-first overview and setup in README; durable architecture, ADRs, runbooks, and app documentation in `docs/`; and optional repo-specific agent operating rules in `docs/agents/`.

## Core Model

Use this hierarchy unless local evidence says otherwise:

```text
global behavior -> workspace orientation -> local operating rules
```

Typical placement:

- `~/.codex/AGENTS.md` - Codex global defaults and personal working style.
- Home or workspace root `AGENTS.md` - lean floor plan, recovery anchor, and high-level routing.
- Software-repository root `AGENTS.md` - richer operational orientation, thin stable context, and pointers to current sources; not a project-memory store.
- Optional `CONTEXT.md` - current posture, assumptions, unknowns, and evidence pointers when the repository adopts that convention.
- README - human-first project overview and setup that agents may also use as a source.
- `docs/` - durable architecture, ADRs, runbooks, and application documentation.
- Optional `docs/agents/` - repo-specific agent operating model, issue workflow, triage, and domain-document guidance.
- Domain or document root `AGENTS.md` - domain orientation and cross-folder rules.
- Nested `AGENTS.md` files - local operating rules for a matter, repo, package, folder, or subtree.
- `CLAUDE.md` - Claude entry point; import shared Markdown when Claude should see it.
- `.claude/agents/*.md` - Claude-native subagents with YAML frontmatter; see `references/claude-subagents.md` for required fields, tool syntax, and examples.
- Skills - reusable workflows with scripts, references, and templates.

## Required First Pass

Before writing or editing instruction files:

1. Identify the target scope: global user defaults, home/workspace root, document root, repo root, matter/project root, or subdirectory.
2. Read the nearest existing `AGENTS.md`, `CLAUDE.md`, README, runbook, tracker, local control document, and `CONTEXT.md` when present.
3. Resolve current global Codex guidance with `scripts/read_codex_global_agents.py` when checking duplication or source-of-truth order.
4. Scan the applicable AGENTS.md chain with `scripts/scan_agents_chain.py` when working below a root or when nesting rules matter.
5. Run `scripts/compare_instruction_chain.py` when auditing or revising an existing or draft `AGENTS.md`, `CLAUDE.md`, or local instruction file against broader guidance. Treat its output as candidate findings, not final judgment.
6. Use `references/codex-agents-discovery.md` for Codex AGENTS.md discovery, limits, skills, and custom agents.
7. Use `references/claude-subagents.md` for Claude CLAUDE.md, imports, rules, skills, and subagents.
8. Use `references/agents-md-convention.md` for the public AGENTS.md convention and Agent Skills file-reference practices.
9. Use `references/compare-instruction-chain-contract.md` when handing `scripts/compare_instruction_chain.py --json` output to `instruction-chain-reviewer`.
10. Use `references/research-report.md` when the user asks for the reasoning trail behind the `/Users/mag_station` floor-plan approach.

For broad hierarchy work, give a short report-style assessment before editing unless the user has already approved direct edits.

## Design Rules

Keep root files lean:

- Use root `AGENTS.md` files for orientation, recovery behavior, high-signal maps, and broad safety rules.
- Keep thin, stable context that lets an agent orient safely; point to designated sources for detailed or volatile current state.
- Do not repeat global behavior already present in current Codex global guidance; resolve it dynamically instead.
- Do not put project histories, legal timelines, exhibit maps, one-off notes, build commands for a single repo, or subagent prompts in a home root file.
- Put folder-specific details in the closest relevant nested file or control document.
- Prefer "what belongs here" and "what does not belong here" sections when a file could become a dumping ground.

Use nested files for local rules:

- Treat nested `AGENTS.md` files as add-ons for their subtree, not replacements for all broader guidance.
- Say that broader guidance still applies instead of manually re-listing parent rules.
- Avoid brittle parent-path wording such as `../../AGENTS.md` unless a specific tool requires the literal path.
- If local context is missing, stale, or unclear, return to the nearest floor plan, then verify the closest relevant local instruction file.

Use Claude-specific files for Claude behavior:

- Do not assume Claude reads `AGENTS.md` directly.
- Use `CLAUDE.md` with an `@path` import when Claude should share AGENTS.md guidance.
- Use `.claude/agents/*.md` for Claude subagents, not ordinary project guidance.
- Keep Claude bridges thin; do not load a whole skill into every Claude session unless the user explicitly wants that.

## Software Project Coverage Rule

When the target directory appears to be a software project, repository root, or codebase root, check the generated or audited `AGENTS.md` for software-project coverage.

A directory counts as a likely software project when it contains signals such as:

- `.git/`
- `pyproject.toml`
- `package.json`
- `manage.py`
- `Makefile`
- `Dockerfile`
- `docker-compose.yml`
- `requirements.txt`
- `uv.lock`
- `poetry.lock`
- `pnpm-lock.yaml`
- `src/`, `apps/`, `tests/`, `templates/`, `static/`, or `docs/`

For software project roots, check whether the repo-root `AGENTS.md` includes or intentionally omits:

1. Project purpose
2. Source-of-truth files
3. Repo map
4. Working agreements
5. Setup commands
6. Test and verification commands
7. Database and migration rules, when applicable
8. Frontend/UI debugging rules, when applicable
9. Security rules
10. PR/handoff format
11. Specialized skill routing
12. What does not belong here

Do not force every heading when it would be artificial. Prefer repo-specific sections over generic checklist headings. If a category is relevant but missing, recommend a small targeted addition.

For software project roots, also check whether the agent instructions point to where domain context, active work, durable docs, issue tracking, handoff/session state, and current project context live. This is a pointer check, not a file-existence check: do not require `CONTEXT.md` when another clear current-state source exists, and do not require any named file upfront. Route missing domain context or ADR conventions to `domain-modeling`; flag missing issue-tracking or handoff conventions as gaps without expanding `AGENTS.md` or inventing a work-state scaffold.

## Templates

Use static templates as starting points, then adapt them to local evidence:

- `assets/templates/root-floor-plan.md`
- `assets/templates/software-repo-agents.md`
- `assets/templates/nested-agents.md`
- `assets/templates/claude-import.md`

Use `references/context-placement.md` when deciding whether information belongs in `AGENTS.md`, optional `CONTEXT.md`, README, `docs/`, or `docs/agents/`.

Do not paste templates blindly. Remove sections that do not fit the directory and add local source pointers only after checking the folder.

## Skill Metadata

Use `agents/openai.yaml` only for Codex app skill metadata, invocation policy, and tool dependencies. Do not put Codex custom-agent TOML fields there.

Use `references/agents-md-convention.md` for `agents/openai.yaml` field meanings and optional-field placement.

## Scripts

Prefer the included read-only scripts over retyping large comparisons:

- `scripts/read_codex_global_agents.py` - prints the active global Codex AGENTS source, byte count, character count, and literal content.
- `scripts/scan_agents_chain.py` - reports ordered `AGENTS.override.md` / `AGENTS.md` instruction sources for a target directory and optional workspace anchor.
- `scripts/compare_instruction_chain.py` - performs deterministic and heuristic comparison between a proposed/local `AGENTS.md`, `CLAUDE.md`, or instruction file and upstream layers. It reports upstream-source availability separately from anchored directory-traversal coverage, then flags candidate duplicated upstream behavior, possible local refinements, possible conflicts, misplaced workflow or tool-native content, missing software-project coverage, unsafe file-operation guidance, missing local file-safety guards, and excessive instruction weight. It does not make final semantic judgments.

Use `references/compare-instruction-chain-contract.md` as the interface contract between `scripts/compare_instruction_chain.py` and `instruction-chain-reviewer`.

Use `fixtures/compare_instruction_chain/` for controlled contract checks before relying on live workspace output.

## Runtime Reviewers

This skill ships reviewer-agent blueprints:

- `assets/agent-templates/codex/instruction-chain-reviewer.toml`
- `assets/agent-templates/claude/instruction-chain-reviewer.md`

The active runtime copies should be installed separately under the tool-native agent directories. Keep runtime copies as normal files, not symlinks, when the user wants explicit installed agents.

## Drafting Workflow

1. Classify the run mode.
2. Map the scope.
3. For broad root or hierarchy work, separate the architecture assessment from the file patch unless the user already approved direct edits.
4. If the target appears to be a software project root, activate the software-project coverage rule.
5. Read the active local context.
6. Run `scripts/compare_instruction_chain.py` to produce candidate findings.
7. Use `instruction-chain-reviewer` to judge the candidate findings against the actual files.
8. Make an explicit context-placement pass: keep thin stable orientation in `AGENTS.md`; place detailed or volatile state in a designated current source; use optional `CONTEXT.md` only when it is the clearest fit.
9. Separate durable guidance from project history, runbooks, trackers, subagent prompts, and reusable workflows.
10. Draft in layers: purpose, recovery or orientation, source pointers, local rules, safety, and what belongs deeper.
11. Patch only missing relevant coverage in edit modes.
12. Read the edited file back after changes.
13. Validate frontmatter, imports, file size, and ASCII cleanliness when relevant.

## Done Criteria

A run is complete when:

- the applicable instruction chain was scanned or missing layers were stated
- existing local source-of-truth files were inspected
- script findings were treated as candidate evidence only
- reviewer judgment was applied when needed
- edited files were read back after changes
- final response names changed files, verification performed, and unresolved risks

## Output Shape

For research or planning requests:

```text
Recommendation:
Why:
What belongs here:
What belongs deeper:
Codex notes:
Claude notes:
Proposed next edit:
```

For direct edits:

```text
Updated:
Verified:
Notes:
Next:
```

For audit or file-changing runs, include a compact run report when it adds useful traceability:

```text
Mode:
Target:
Scope:
Files inspected:
Scripts run:
Reviewer used:
Files changed:
Findings accepted:
Findings rejected:
Open risks:
Next action:
```

## References

- `references/research-report.md` - report-style summary of case study of the `/Users/mag_station` AGENTS.md design discussion and research trail.
- `references/context-placement.md` - on-demand role split and authority guidance for stable orientation and current project context.
- `references/codex-agents-discovery.md` - Codex AGENTS.md discovery, custom agents, size limits, and placement guidance.
- `references/claude-subagents.md` - Claude CLAUDE.md, imports, rules, skills, and subagents.
- `references/agents-md-convention.md` - public AGENTS.md convention and Agent Skills file-reference practices.
- `references/compare-instruction-chain-contract.md` - JSON handoff contract between `scripts/compare_instruction_chain.py` and `instruction-chain-reviewer`.
