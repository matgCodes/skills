# Codex Subagent Notes

Use this file when the task turns from general workflow diagnosis into Codex-specific subagent behavior or prompting.

## Verified product facts

- Codex only spawns subagents when the user explicitly asks for them.
- Custom agent files live under `~/.codex/agents/` for personal agents or `.codex/agents/` for project-scoped agents.
- Each custom agent file must define:
  - `name`
  - `description`
  - `developer_instructions`
- Optional fields include:
  - `nickname_candidates`
  - `model`
  - `model_reasoning_effort`
  - `sandbox_mode`
  - `mcp_servers`
  - `skills.config`
- `agents/openai.yaml` is for skill appearance, invocation policy, and dependencies. It is not a custom-agent schema.

## Default model for this reviewer

Use:

- `model = "gpt-5.5"`
- `model_reasoning_effort = "medium"`

Why this default:

- OpenAI's Codex models page says to start with `gpt-5.5` for most tasks in Codex and describes it as strongest for complex coding, knowledge work, and research workflows.
- The GPT-5.5 model page says `medium` is the default reasoning effort.
- The Codex prompting guide recommends `medium` as the good all-around reasoning level that balances intelligence and speed.

Escalate to `high` when the diagnostic pass is unusually ambiguous, spans many conflicting instruction layers, or needs a slower forensic pass instead of a normal reviewer pass.

Use a smaller model only for lightweight diagnostic work where cost or speed matters more than careful instruction-chain judgment.

## Prompt examples

Use these when the user wants the diagnosis isolated from the current thread.

### Named reviewer agent

```text
Spawn the learning-opportunity-reviewer agent and have it use $learning-opportunity to analyze this workflow. Trace it back to the first governing instruction, identify touched vs unused instruction layers, and return only the instruction chain, silence or gaps, and root cause.
```

### Generic subagent

```text
Spawn a subagent and use $learning-opportunity to analyze this workflow back to its first governing instruction.
```

### Parallel diagnostic pass

```text
Spawn two learning-opportunity-reviewer agents. Have one trace the instruction chain and have the other identify where inference, tie-breakers, or silence entered. Wait for both, then summarize the combined root cause.
```

## Source links

- https://developers.openai.com/codex/subagents
- https://developers.openai.com/codex/concepts/subagents
- https://developers.openai.com/codex/skills
- https://developers.openai.com/codex/models
- https://developers.openai.com/api/docs/models/gpt-5.5
- https://developers.openai.com/cookbook/examples/gpt-5/codex_prompting_guide
