@AGENTS.md

## Claude Code

Claude Code reads `CLAUDE.md`. The import above shares this directory's `AGENTS.md`
guidance with Claude.

For instruction-chain audits, invoke the `instruction-chain-reviewer` subagent after
`scripts/compare_instruction_chain.py --json`. Blueprint:
`assets/agent-templates/claude/instruction-chain-reviewer.md`.

Install runtime copies only via `install-runtime-assets`. Do not duplicate reviewer
prompts here.
