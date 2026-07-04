# AGENTS.md Convention And Skills Reference

Use this reference when the task depends on the public AGENTS.md convention, nested instruction files, or Agent Skills packaging.

## AGENTS.md Convention

The public AGENTS.md convention treats AGENTS.md as a README for coding agents.

Common sections include:

- Project overview
- Build and test commands
- Code style guidelines
- Testing instructions
- Security considerations

For large workspaces, the convention supports nested AGENTS.md files. The closest applicable file should carry local detail, while broader files stay focused on orientation and shared rules.

## Agent Skills Packaging

An Agent Skill is a directory with:

```text
SKILL.md
```

and optional supporting folders such as:

```text
scripts/
references/
assets/
```

Keep reference files focused. Agents load references on demand, so smaller files reduce context use.

When referencing files inside a skill, use paths relative to the skill root:

```md
See `references/codex-agents-discovery.md`.
Run `scripts/read_codex_global_agents.py`.
Start from `assets/templates/root-floor-plan.md`.
```

Use `assets/` for templates, blueprints, and static resources. Runtime agent files belong in the tool-native runtime directories when installed.

## Codex Skill Metadata: agents/openai.yaml

`agents/openai.yaml` is optional Codex app metadata for a skill. It is not the schema for Codex custom agents.

Useful fields:

- `interface.display_name` - user-facing skill name.
- `interface.short_description` - short app-facing description.
- `interface.default_prompt` - suggested prompt text when invoking the skill.
- `interface.icon_small` and `interface.icon_large` - optional asset paths for icons.
- `interface.brand_color` - optional hex color for presentation.
- `policy.allow_implicit_invocation` - optional boolean; default is `true`.
- `dependencies.tools` - optional list of required tools or MCP servers.

Do not put these custom-agent TOML fields in `agents/openai.yaml`:

- `name`
- `description`
- `developer_instructions`
- `nickname_candidates`
- `model`
- `model_reasoning_effort`
- `sandbox_mode`

Those belong in runtime custom-agent TOML files such as `~/.codex/agents/instruction-chain-reviewer.toml`.

## Sources

- AGENTS.md convention: https://agents.md/
- Agent Skills specification: https://agentskills.io/specification
