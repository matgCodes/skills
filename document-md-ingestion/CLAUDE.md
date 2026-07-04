@AGENTS.md

## Claude Code

Claude Code reads `CLAUDE.md`. The import above shares this directory's `AGENTS.md`
guidance with Claude.

Put only Claude-specific instructions here.

When validation or privacy judgment is needed, prefer installed Claude subagents from
`install-runtime-assets` (`document-fidelity-reviewer`, `privacy-reviewer`). Blueprints
live under `assets/agent-templates/claude/` until installed.

Do not paste private script `--json` output or alias maps into Claude context.
