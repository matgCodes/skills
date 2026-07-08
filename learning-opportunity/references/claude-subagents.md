# Claude Subagent Notes

Use this file when the task turns from general workflow diagnosis into Claude-specific subagent behavior or prompting.

## Verified product facts

- Claude subagents are Markdown files with YAML frontmatter followed by the system prompt body.
- User-level Claude subagents live in `~/.claude/agents/`.
- Project-level Claude subagents live in `.claude/agents/`.
- Identity comes from the `name` frontmatter field, not the filename.
- Only `name` and `description` are required.
- Useful optional fields include:
  - `tools`
  - `model`
  - `permissionMode`
  - `skills`
  - `memory`
  - `effort`
  - `mcpServers`
- The body of the file becomes the subagent's system prompt.
- The `skills:` field preloads skill content into the subagent at startup.

## Recommended Claude reviewer shape

For this reviewer, use:

- `name: learning-opportunity-reviewer`
- `description:` a concise "when to delegate" description
- `tools: Read, Glob, Grep, Bash`
- `model: inherit`
- `skills: learning-opportunity`

Why this shape:

- the job is diagnostic and read-only;
- it benefits from the shared workflow already captured in the skill;
- `inherit` keeps the agent aligned with the parent session's model choice unless the user explicitly overrides it.

## MCP policy

Do not add `mcpServers` by default.

Add MCP only when the workflow diagnosis depends on external system state that local files cannot answer, such as:

- a remote issue tracker being treated as the source of truth;
- runtime logs or telemetry that explain why the agent made a decision;
- external documentation or policy that the original workflow actually consulted;
- a workflow tool whose live state is part of the root-cause question.

Do not add MCP just because it is available. For this reviewer, local files and touched instruction artifacts should stay the default evidence surface.

## Prompt examples

### Explicit delegation

```text
Use the learning-opportunity-reviewer agent to analyze this workflow. Trace it back to the first governing instruction, identify touched vs unused instruction layers, and return only the instruction chain, silence or gaps, and root cause.
```

### Current-session main agent

```text
claude --agent learning-opportunity-reviewer
```

### Project default agent

Set in `.claude/settings.json`:

```json
{
  "agent": "learning-opportunity-reviewer"
}
```

## Source links

- https://docs.anthropic.com/en/docs/claude-code/sub-agents
- https://docs.anthropic.com/en/docs/claude-code/skills
- https://docs.anthropic.com/en/docs/claude-code/model-config
