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

## .claude/rules

Use `.claude/rules/*.md` for modular or path-scoped Claude guidance when a broad `CLAUDE.md` would be too heavy.

## .claude/agents

Use `.claude/agents/*.md` for Claude-native subagents. These are specialist role prompts, not replacements for ordinary project guidance.

Claude subagent files are Markdown files with YAML frontmatter. The required frontmatter fields are:

- `name`
- `description`

Tool access can be limited with a `tools` field, for example:

```yaml
tools: Read, Glob, Grep, Bash
```

This skill's Claude reviewer blueprint is:

```text
assets/agent-templates/claude/instruction-chain-reviewer.md
```

The runtime installed copy is tool-native and should be a normal file when explicitly installed for Claude.

## Sources

- Claude memory docs: https://code.claude.com/docs/en/memory
- Claude `.claude` directory docs: https://code.claude.com/docs/en/claude-directory
- Claude subagents docs: https://code.claude.com/docs/en/sub-agents
- Claude agent teams docs: https://code.claude.com/docs/en/agent-teams
- Claude agent view docs: https://code.claude.com/docs/en/agent-view
