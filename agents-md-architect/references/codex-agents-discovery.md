# Codex AGENTS.md Discovery Reference

Use this reference when a task depends on OpenAI Codex behavior, AGENTS.md loading, custom agents, skills, or instruction-file size.

## Instruction Discovery

Codex uses AGENTS.md files as project instructions. Keep AGENTS.md content durable and scoped to the directory where it lives.

For this skill, the practical order is:

1. Global Codex guidance from `~/.codex/AGENTS.override.md` if present, otherwise `~/.codex/AGENTS.md`.
2. Workspace or project `AGENTS.override.md` / `AGENTS.md` files.
3. Nested `AGENTS.override.md` / `AGENTS.md` files closer to the target directory.

Closer files should refine local work. They should not re-list every broader rule.

Do not add `@~/.codex/AGENTS.md` to a Codex `AGENTS.md` file. Codex loads global
guidance from its home directory automatically and does not document Claude-style
`@path` imports for `AGENTS.md`. Use `@path` only in a Claude `CLAUDE.md` bridge.

Use `scripts/read_codex_global_agents.py` to read the current global file dynamically. Do not hard-code the user's global instructions into this skill.

Use `scripts/scan_agents_chain.py` to inspect the ordered source chain for a target directory and optional workspace anchor.

Use `scripts/compare_instruction_chain.py` after scanning when auditing a proposed or existing `AGENTS.md`, `CLAUDE.md`, or local instruction file. The script performs deterministic and heuristic comparison between the local file and the broader chain. It flags candidate duplicated upstream behavior, possible local refinements, possible conflicts, misplaced workflow or tool-native content, unsafe file-operation guidance, missing local file-safety guards, and excessive instruction weight. It is evidence collection, not final semantic judgment.

## Codex Skills

For a reusable personal Codex skill, author the source at
`~/.agents/skills/<skill-name>/SKILL.md`; for a repository-specific skill, use
`.agents/skills/<skill-name>/SKILL.md`. Keep `SKILL.md` as the shared workflow
source, with optional `scripts/`, `references/`, and `assets/` folders.

Do not use `~/.codex/skills` as the source-of-truth location for a reusable local
skill merely because it is a Codex runtime surface. Read its local `AGENTS.md` if a
task explicitly targets that directory.

## Size And Placement

Keep always-loaded instruction files short. If content is procedural, example-heavy, or reusable across tasks, move it into a skill, README, runbook, tracker, or reference file.

Codex documents `project_doc_max_bytes` as the project-instruction byte budget setting. If instruction content grows large, prefer splitting into nested AGENTS.md files or moving workflows into skills before raising the limit.

## Codex Custom Agents

Codex custom agents are standalone TOML files under a tool-native agent directory such as `~/.codex/agents/` or a project-local `.codex/agents/`.

Every custom-agent TOML file must define:

- `name`
- `description`
- `developer_instructions`

Useful optional custom-agent fields include:

- `model`
- `model_reasoning_effort`
- `sandbox_mode`
- `mcp_servers`
- `skills.config`

This local runtime also uses `nickname_candidates` in some installed agent files.
Treat it as a local/runtime extension and verify that the target Codex build supports
it before relying on it.

This skill's Codex reviewer blueprint is:

```text
assets/agent-templates/codex/instruction-chain-reviewer.toml
```

The runtime installed copy is tool-native and should be a normal file when explicitly installed for Codex.

Do not confuse this with `agents/openai.yaml`. `agents/openai.yaml` is skill metadata for Codex app presentation, invocation policy, and dependencies.

For a custom agent's model and reasoning settings, follow the current global Codex
guidance and the target runtime's available model catalog. Do not pin a generic
instruction reference to an older model version.

Use `instruction-chain-reviewer` after `scripts/compare_instruction_chain.py` to judge the candidate findings and actual files. The clean division is:

```text
script = evidence
subagent = judgment
skill = orchestration
```

When passing script output to the reviewer, use the JSON handoff contract in `references/compare-instruction-chain-contract.md`.

## Sources

- OpenAI Codex AGENTS.md guide: https://developers.openai.com/codex/guides/agents-md
- OpenAI Codex customization docs: https://developers.openai.com/codex/concepts/customization
- OpenAI Codex subagents docs: https://learn.chatgpt.com/docs/agent-configuration/subagents
- OpenAI Codex advanced config docs: https://developers.openai.com/codex/config-advanced#project-instructions-discovery
