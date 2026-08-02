# Agent Skills

A collection of skills for [Claude Code](https://claude.ai/code) and [Codex](https://openai.com/codex). Each skill is a focused workflow that runs when you invoke it by name.

## Installing a skill

Clone the repo and symlink skills into your tool's discovery directory:

```sh
git clone https://github.com/matgCodes/skills ~/.agents/skills

# Claude Code
ln -s ~/.agents/skills/<skill-name> ~/.claude/skills/<skill-name>

# Codex
ln -s ~/.agents/skills/<skill-name> ~/.codex/skills/<skill-name>
```

Invoke with `/skill-name` in Claude Code or Codex. Some skills are user-invoked (type the name); others fire automatically when the model recognizes the context from the skill's description.

---

## Skills

### Coding

| Skill | What it does |
|---|---|
| `tdd` | Red-green-refactor loop with mocking and refactoring guides |
| `diagnosing-bugs` | Structured bug diagnosis with a human-in-the-loop shell template |
| `prototype` | Throwaway-first prototyping — logic and UI variants |
| `implement` | Implement from a PRD or issue list, with TDD at seams |
| `codebase-design` | Deep-module design vocabulary and design-it-twice discipline |
| `improve-codebase-architecture` | Architecture review producing an HTML report |
| `resolving-merge-conflicts` | Merge and rebase conflict resolution checklist |
| `domain-modeling` | Domain model, glossary, and ADR workflow |

### Planning & design

| Skill | What it does |
|---|---|
| `grilling` | Relentless one-question-at-a-time interview to stress-test a plan |
| `grill-me` | User-invoked entry point for `/grilling` |
| `grill-with-docs` | Combines `/grilling` with `/domain-modeling` for doc-backed sessions |
| `due-diligence` | Structured framework for vetting decisions and claims |

### Writing & communication

| Skill | What it does |
|---|---|
| `plainspoken-copilot` | Plain-language writing and editing — cuts jargon and filler |
| `not-impressing-filter` | Catches impressing language before it reaches a reader |
| `email-drafterv1` | Email drafting workflow with Outlook Graph integration |
| `ruthless-mentor` | Direct, non-sycophantic critique |
| `dive-deeper` | Annotates a document with questions and gaps |

### Productivity

| Skill | What it does |
|---|---|
| `end-of-day` | Close-out note that captures working memory so you can resume tomorrow |
| `handoff` | Compacts the current conversation into a handoff doc for a fresh agent |
| `calendar-task-scheduler` | Turns a plain-language request into a calendar event payload |
| `create-event` | RFC 5545-compliant `.ics` file generator and validator |
| `document-intake` | Document intake and structured summarization |
| `document-md-ingestion` | Privacy-aware document-to-Markdown conversion with local-first processing |
| `context-collector` | Explicit context intake for unstructured projects or incomplete handoffs |

### Learning

| Skill | What it does |
|---|---|
| `teach` | Adaptive teaching framework — lesson, glossary, mission, resources |
| `ruthless-mentor` | *(also listed above)* |

### AI & agent tooling

| Skill | What it does |
|---|---|
| `agents-md-architect` | Design, audit, and revise `AGENTS.md` instruction hierarchies |
| `writing-great-skills` | Reference for writing skills well — vocabulary, failure modes, principles |
| `model-routing-anthropic` | Anthropic model selection guide with routing heuristics |

---

## How skills work

A skill is a directory with a `SKILL.md` file. The frontmatter controls invocation:

```yaml
---
name: skill-name
description: When to fire this skill automatically (omit for user-only invocation)
disable-model-invocation: true   # user-only; no description shown to the model
argument-hint: "Optional hint shown when typing the skill name"
---
```

Skills with a `description` are **model-invoked** — the agent can fire them autonomously when the context matches. Skills with `disable-model-invocation: true` are **user-invoked** — only you can trigger them by typing `/skill-name`.

Supporting files (`references/`, `GLOSSARY.md`, format files) are loaded on demand via context pointers in the skill body.

---

## Related

- [mattpocock/skills](https://github.com/mattpocock/skills) — the productivity skills in this collection (`grilling`, `grill-me`, `handoff`, `teach`, `writing-great-skills`) originate from Matt Pocock's open-source collection.
- [agents.md](https://agents.md) — the `AGENTS.md` convention this collection follows.
