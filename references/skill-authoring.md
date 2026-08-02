# Skill Authoring — Formats & Best Practices

> Reference for building skills in this directory. Load when creating, auditing, or improving a skill.
> Universal guidance unless a line is marked **[Codex]** or **[Claude]**. The two tools differ in invocation syntax and metadata files; the authoring *substance* below is the same for both.

## Contents
1. Anatomy of a skill
2. Frontmatter & writing the `description`
3. Progressive disclosure & size limits
4. Best practices
5. What NOT to include
6. Claude vs Codex (the thin version)

---

## 1. Anatomy of a skill

One folder per skill, named exactly after the skill. Only `SKILL.md` is required.

```
skill-name/
├── SKILL.md              # required: YAML frontmatter + Markdown instructions
├── scripts/              # optional: executable code (deterministic / repeated work)
├── references/           # optional: docs loaded into context only as needed
├── assets/               # optional: templates, icons, boilerplate used IN output (not read into context)
└── agents/openai.yaml    # optional [Codex]: UI metadata + invocation policy
```

What each part is for:
- **SKILL.md** — the skill. Frontmatter decides *when* it triggers; the body is instructions, loaded only *after* it triggers.
- **scripts/** — use when you need deterministic reliability or external tooling. Token-efficient: runs without loading into context.
- **references/** — detailed material (schemas, formats, examples) pulled in on demand. Keeps SKILL.md lean. **This file is one.**
- **assets/** — files the skill *outputs from* (templates, fonts), never read into context.

---

## 2. Frontmatter & writing the `description`

Use this shared base for a skill that must work in both Codex and Claude Code:

```yaml
---
name: kebab-case-name        # matches the folder name
description: <trigger>       # the single most important line — see below
---
```

Keep both fields in shared skills. Codex uses them for skill discovery. Claude Code
can infer `name` from the folder and treats `description` as recommended rather than
required, but a clear description makes automatic use reliable in both runtimes.

Claude Code accepts additional frontmatter when a skill needs a specific behavior:

- Invocation: `when_to_use`, `argument-hint`, `arguments`,
  `disable-model-invocation`, `user-invocable`
- Tool and model limits: `allowed-tools`, `disallowed-tools`, `model`, `effort`
- Execution and scope: `context`, `agent`, `hooks`, `paths`, `shell`

Use only the fields the skill needs. For the current definitions and complete field
list, see [Claude Code's skills reference](https://code.claude.com/docs/en/skills).

Codex-specific app metadata belongs in `agents/openai.yaml`, not in this YAML block.
See `agents-md-architect/references/agents-md-convention.md` for that schema. Codex
custom-agent fields such as `developer_instructions` belong in a TOML file under a
Codex agent directory, never in `SKILL.md` or `agents/openai.yaml`.

**The `description` is the primary triggering mechanism.** It is the highest-leverage thing in the whole skill. Rules:
- State **what the skill does AND the specific triggers/contexts for when to use it.** Phrase as "Use when…".
- Put **all** "when to use" information here — *not* in the body. The body loads only after triggering, so a "When to use" section in the body is invisible to the matcher.
- Front-load the key use case and trigger words, so matching survives if the description is later shortened.
- Keep scope and boundaries clear; one job per skill.

Naming: short, verb-led, hyphen-case. Namespace by tool when it sharpens triggering (e.g. `gh-address-comments`, `linear-address-issue`).

Writing voice throughout the skill: **imperative / infinitive** ("Read the file", "Draft the note").

---

## 3. Progressive disclosure & size limits

Skills load in three levels to protect the context window:
1. **Metadata** (name + description) — always in context (~100 words).
2. **SKILL.md body** — loaded when the skill triggers (target **< 5k words**).
3. **Bundled resources** (scripts/references/assets) — loaded only as needed; effectively unlimited (scripts run without being read in).

Size ceilings:
- **SKILL.md hard ceiling: 32 KB.** *(Confirmed limit — keep every SKILL.md under it.)*
- Keep the body **under 500 lines**; split into `references/` files as you approach it.
- Reference files: keep **one level deep** from SKILL.md (link each directly, no deep nesting). For any reference file **> 100 lines, add a table of contents**; for very large ones (>10k words), put grep search patterns in SKILL.md so the agent can find the right section.

**Avoid duplication.** A fact lives in *either* SKILL.md *or* a reference file, never both. Keep procedural steps in SKILL.md; move schemas, formats, and examples into `references/`.

---

## 4. Best practices

- **One job per skill.** If it's doing two, split it.
- **Prefer instructions over scripts** unless you need deterministic behavior or external tooling.
- **Write imperative steps with explicit inputs and outputs.**
- **Test the trigger:** run prompts against the `description` and confirm the skill fires when it should and stays quiet when it shouldn't.
- **Match degrees of freedom to fragility:** high freedom = prose instructions; medium = pseudocode / parameterized scripts; low = specific scripts with few parameters. Use the lowest freedom the task's risk demands.
- **Context is a public good.** Assume the agent is already capable; add only what it doesn't already know.

---

## 5. What NOT to include

A skill holds only what an agent needs to do the job. Do **not** add auxiliary/process files:
- `README.md`, `INSTALLATION_GUIDE.md`, `QUICK_REFERENCE.md`, `CHANGELOG.md`, and the like.
- Setup/testing narratives, user-facing docs, or the story of how the skill was built.

---

## 6. Claude vs Codex (the thin version)

The two ecosystems have **different invocation syntax and metadata files** — by design. You don't need the full matrix; just know the split exists and don't mix the keys:

- **[Claude]** invoked by `/skill-name` (or model-matched on `description`); slash-command frontmatter keys like `disable-model-invocation` / `argument-hint` are Claude-side.
- **[Codex]** invoked by `$skill-name` (or `/skills`); UI metadata, invocation policy (`allow_implicit_invocation`), and tool dependencies live in `agents/openai.yaml`.

The authoring substance in sections 1–5 is identical across both. Keep the
instructions authored once: Codex reads the shared source in `~/.agents/skills`,
while Claude Code discovers that same source through its `~/.claude/skills` entry.
Add `agents/openai.yaml` only when Codex-specific app metadata is needed; Claude
does not need an analogous metadata file.
