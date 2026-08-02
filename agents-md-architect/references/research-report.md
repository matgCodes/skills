# AGENTS.md Architecture Research And Discussion Report

## Purpose Of The Research

The user wanted a cautious, reusable pattern for AGENTS.md files across `/Users/mag_station`: a root file that orients agents without becoming a dumping ground, plus nested files that carry specific instructions for subprojects, matters, repos, and document roots.

The resulting principle is:

```text
global behavior -> workspace orientation -> local operating rules
```

Home and workspace roots stay lean floor plans. Software-repository roots need richer operational orientation, but that richer orientation does not authorize current project memory in `AGENTS.md`.

## Discussion Conclusions

The root `/Users/mag_station/AGENTS.md` should be a top-level floor plan and recovery anchor. It should explain the home workspace layout, high-signal folders, recovery behavior, and what belongs deeper.

The root file should avoid repeating `/Users/mag_station/.codex/AGENTS.md`, because the Codex global file already handles personal/default behavior. Repeating those rules wastes instruction budget and makes future drift harder to detect.

Nested `AGENTS.md` files should be used for local rules. Examples include `Documents/AGENTS.md`, legal matter roots, AI workspace roots, and tool/repo roots.

The user preferred:

- a lean root file
- high-signal folders first
- other visible top-level folders lower in the file
- a clear "what does not belong here" section
- simple recovery language
- no brittle parent path such as `../../AGENTS.md` unless a tool specifically requires it

## Final Root Pattern

The approved root shape:

```text
# /Users/mag_station Floor Plan

Purpose
Recovery
Workspace Map
Other Top-Level Folders
Nested AGENTS.md Rule
What Belongs Here
What Does Not Belong Here
File Safety
First Checks
```

The key recovery idea:

```text
If lost inside a subdirectory, return to /Users/mag_station, read the floor plan, then move back down to the nearest relevant local instruction file.
```

## Codex Research Findings

OpenAI Codex reads `AGENTS.md` files before work starts. It layers global guidance from the Codex home directory with project and nested guidance from the working directory path.

Codex concatenates instruction files from broader to closer scopes. The closer file appears later in the combined prompt, so closer instructions take precedence for local work.

Codex has a documented default `project_doc_max_bytes` limit of 32768 bytes for project-document content. If the combined chain is too large, split instructions across nested directories or raise the limit deliberately.

Codex skills are a better home for reusable workflows with references and scripts. AGENTS.md is for durable guidance that should always apply in that scope.

Sources:

- OpenAI Codex AGENTS.md guide: https://developers.openai.com/codex/guides/agents-md
- OpenAI Codex customization docs: https://developers.openai.com/codex/concepts/customization
- OpenAI Codex config advanced docs: https://developers.openai.com/codex/config-advanced#project-instructions-discovery

## Claude Research Findings

Claude Code reads `CLAUDE.md`, not `AGENTS.md`, unless `CLAUDE.md` imports `AGENTS.md`. A `CLAUDE.md` file can import another Markdown file with `@path` syntax.

Claude Code loads `CLAUDE.md` files from the directory hierarchy and concatenates them into context. It also supports `.claude/rules/*.md` for modular or path-scoped rules.

Claude subagents are not the same as AGENTS.md instruction files. Subagents live under `.claude/agents/*.md`, use YAML frontmatter, and define specialized roles. Only `name` and `description` are required frontmatter fields.

Sources:

- Claude memory docs: https://code.claude.com/docs/en/memory
- Claude `.claude` directory docs: https://code.claude.com/docs/en/claude-directory
- Claude subagents docs: https://code.claude.com/docs/en/sub-agents

## AGENTS.md Convention Findings

The public AGENTS.md convention treats `AGENTS.md` as a README for agents. It recommends covering what matters, such as project overview, build/test commands, code style, testing, and security considerations.

For large workspaces or monorepos, the convention supports nested `AGENTS.md` files, where the nearest file takes precedence.

Source:

- AGENTS.md convention: https://agents.md/

## Operational Guardrails

Do not use root AGENTS.md files as archives, changelogs, or legal/project repositories. Keep them short and useful.

Do not place Claude subagent prompts inside root `AGENTS.md`. Put them under `.claude/agents/*.md`.

Do not place reusable procedural workflows in AGENTS.md if they need examples, scripts, or long references. Create a skill instead.

When creating nested files, use additive local language:

```text
This file adds local instructions for this directory and its subtree.
Broader guidance from parent AGENTS.md files still applies.
```

Avoid brittle wording like:

```text
Besides that, apply the rules of ../../AGENTS.md.
```

Use conceptual hierarchy rather than hard-coded parent paths unless a specific tool requires the literal path.
