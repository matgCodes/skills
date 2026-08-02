# agents-md-architect Instructions

## Local Instruction

This file adds local operating rules for the `agents-md-architect` skill and its
subtree. Broader guidance from parent `AGENTS.md` files and Codex global defaults
still applies.

If local context is unclear, read `SKILL.md` and `references/codex-agents-discovery.md`
before auditing or editing instruction files.

## Project Purpose

Design, audit, and revise lean `AGENTS.md` instruction hierarchies across Codex and
Claude while keeping root files as floor plans and nested files as local operating
rules.

Externalize learning into repo docs, `AGENTS.md`, skills, scripts, and reviewer
subagents — not vague memory.

## Source-of-Truth Files

- `SKILL.md` - run modes, drafting workflow, done criteria
- `references/codex-agents-discovery.md` - Codex discovery, limits, layering
- `references/claude-subagents.md` - `CLAUDE.md`, imports, `.claude/agents`
- `references/agents-md-convention.md` - public AGENTS.md convention
- `references/compare-instruction-chain-contract.md` - script JSON handoff to reviewer
- `references/research-report.md` - floor-plan rationale (read when asked)
- `references/context-placement.md` - on-demand current-context placement guidance
- `assets/templates/` - root floor plan, software-repo agents, nested agents, Claude import starters
- `fixtures/compare_instruction_chain/` - controlled contract checks

## Repo Map

- `scripts/` - read-only evidence tools (`read_codex_global_agents.py`,
  `scan_agents_chain.py`, `compare_instruction_chain.py`)
- `assets/agent-templates/codex/` - Codex custom-agent blueprints
- `assets/agent-templates/claude/` - Claude subagent blueprints
- `agents/openai.yaml` - Codex skill metadata

## Working Agreements

- Default to `audit-only` or `propose-only` for review requests; edit only after
  approval or a direct implementation ask.
- Run `scan_agents_chain.py` before nesting work; run `compare_instruction_chain.py`
  before treating a draft as ready.
- Treat script output as candidate evidence, not final judgment.
- When drafting or revising instruction files, keep root floor plans lean and
  place workflow detail in skills and local nested files.
- Do not duplicate Codex global guidance; import or resolve it dynamically.
- Keep thin, stable context in root `AGENTS.md` for safe orientation.
- Move detailed or volatile project memory to designated current-context sources and point to it.
- Do not require `CONTEXT.md` when another clear current-state source exists.

## Useful Checks

```bash
python3 scripts/read_codex_global_agents.py
python3 scripts/scan_agents_chain.py --help
python3 scripts/compare_instruction_chain.py --help
python3 scripts/scan_agents_chain.py "/path/to/target" --anchor "/path/to/workspace"
python3 scripts/compare_instruction_chain.py "/path/to/AGENTS.md" \
  --target-dir "/path/to/target" --anchor "/path/to/workspace"
```

Use `fixtures/compare_instruction_chain/` before relying on live-workspace heuristics.

## Subagent Routing

Route semantic judgment to reviewers instead of accepting script heuristics blindly.

| Role | Blueprint | Runtime install |
| --- | --- | --- |
| Instruction-chain reviewer | `assets/agent-templates/claude/instruction-chain-reviewer.md` | Claude: `.claude/agents/instruction-chain-reviewer.md` |
| Instruction-chain reviewer | `assets/agent-templates/codex/instruction-chain-reviewer.toml` | Codex: `~/.codex/agents/instruction-chain-reviewer.toml` or project-local `.codex/agents/instruction-chain-reviewer.toml` |
| Overlap reviewer (lightweight) | runtime file only, no skill-asset blueprint | Claude: `.claude/agents/agents-md-overlap-reviewer.md` |
| Overlap reviewer (lightweight) | runtime file only, no skill-asset blueprint | Codex: `~/.codex/agents/agents-md-overlap-reviewer.toml` |

When to invoke `instruction-chain-reviewer` (full audit, superset):

- after `compare_instruction_chain.py --json` on a proposed or edited `AGENTS.md`,
  `CLAUDE.md`, or local instruction file
- when duplication, scope creep, conflicts, or misplaced workflow content are suspected
- before marking an instruction hierarchy change complete

When to invoke `agents-md-overlap-reviewer` (lightweight alternative):

- for a quick overlap / duplication / conflict / misplaced-scope pass on a proposed
  `AGENTS.md` when you do not need the script JSON contract or software-project coverage
- prefer `instruction-chain-reviewer` for full audits and script-backed handoffs

Handoff pattern:

1. scan the chain
2. run compare script (prefer `--json`)
3. send candidate findings plus source files to the reviewer
4. apply accepted keep/narrow/move/delete recommendations
5. read the edited file back

Installing blueprints is a separate `install-runtime-assets` step. Do not paste full
reviewer prompts into `AGENTS.md`.

See `references/claude-subagents.md` for Claude frontmatter and tool limits.

## Skill Routing

- Use this skill's `SKILL.md` for the full drafting workflow and output shapes.
- Use `document-md-ingestion` when the task is file ingestion, not instruction design.
- Use `references/codex-agents-discovery.md` for Codex-specific placement questions.
- Use `references/claude-subagents.md` for Claude `CLAUDE.md` and subagent work.

## Handoff Notes

When pausing work, name:

- run mode used (`audit-only`, `propose-only`, `patch-approved`, etc.)
- target scope and instruction chain scanned
- scripts run and whether the reviewer was invoked
- accepted vs rejected candidate findings
- files changed or proposed

## What Belongs Here

- Local constraints for instruction-hierarchy work in this skill folder
- Subagent routing and script-evidence workflow
- Pointers to references and templates

## Keep In SKILL.md Or Assets

- Full compare workflow, drafting procedure, output shapes, and done criteria
  belong in `SKILL.md`.
- Complete reviewer system prompts and blueprint payloads belong in
  `assets/agent-templates/` or the installed runtime agent files.
- Cross-workspace safety rules belong in parent `AGENTS.md` files, not here.

## File Safety

Do not delete or reorganize `fixtures/compare_instruction_chain/` unless the user
clearly asked and the target is verified.

Do not install or overwrite runtime subagents without an explicit
`install-runtime-assets` request.
