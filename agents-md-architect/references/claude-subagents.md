# Claude Instruction And Subagent Reference

Use this reference when a task depends on Claude Code instruction files, imports, rules, skills, or subagents.

## CLAUDE.md

Claude Code uses `CLAUDE.md` as its persistent instruction entry point.

If Claude should share an AGENTS.md file, use a thin import bridge rather than duplicating the same content:

```md
@AGENTS.md

## Claude Code

Put only Claude-specific instructions here.
```

Claude imports organize shared content, but imported content still consumes context. Avoid always-loading long skill files into Claude memory unless the user explicitly wants that behavior.

## Claude Skills

For a shared `SKILL.md` format and Claude-specific skill frontmatter, read
`../../references/skill-authoring.md` before drafting. A Claude skill is not a
Claude subagent: keep skill instructions in `SKILL.md`, and keep a subagent's
specialist prompt in an agent file.

## .claude/rules

Use `.claude/rules/*.md` for modular or path-scoped Claude guidance when a broad `CLAUDE.md` would be too heavy.

## .claude/agents

Use `~/.claude/agents/*.md` for user-level Claude-native subagents, or
`.claude/agents/*.md` for a project-scoped subagent. These are specialist role
prompts, not replacements for ordinary project guidance.

Claude subagent files are Markdown files with YAML frontmatter followed by the
system prompt. The required frontmatter fields are:

- `name`
- `description`

Common optional fields are:

- Capabilities: `tools`, `disallowedTools`, `permissionMode`, `maxTurns`
- Runtime: `model`, `effort`, `background`, `isolation`, `color`
- Context and integrations: `skills`, `mcpServers`, `hooks`, `memory`,
  `initialPrompt`

Tool access can be limited with `tools`, for example:

```yaml
---
name: focused-reviewer
description: Reviews a bounded change for correctness and test gaps.
tools: Read, Glob, Grep, Bash
model: sonnet
---
```

The Markdown after the closing `---` is the subagent's system prompt. Do not use
Claude skill keys such as `allowed-tools` here; those belong in `SKILL.md`.

This skill's Claude reviewer blueprint is:

```text
assets/agent-templates/claude/instruction-chain-reviewer.md
```

The runtime installed copy is tool-native and should be a normal file when explicitly installed for Claude.

## Sources

- Claude memory docs: https://code.claude.com/docs/en/memory
- Claude `.claude` directory docs: https://code.claude.com/docs/en/claude-directory
- Claude skills docs: https://code.claude.com/docs/en/skills
- Claude subagents docs: https://code.claude.com/docs/en/sub-agents
- Claude agent teams docs: https://code.claude.com/docs/en/agent-teams
- Claude agent view docs: https://code.claude.com/docs/en/agent-view
