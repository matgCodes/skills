---
name: context-collector
description: Collect and apply missing working context before substantive tasks. Use when a user mentions project context, Claude or agent setup, generic outputs, AGENTS instructions, onboarding an assistant to a matter, or asks to define project, goal, audience, tone, constraints, or what to avoid.
---

# Context Collector

## Purpose

Prevent generic work by capturing the minimum context needed to make the output fit the actual project.

## Core Rule

Before substantive work, identify whether the working context is known:

- Project or matter
- Goal or desired outcome
- Audience or decision-maker
- Tone
- Constraints, sources, dates, standards, or deadlines
- What to avoid

If important context is missing, ask for it briefly before proceeding. For simple or urgent tasks, proceed with stated assumptions and invite correction.

## Workflow

1. Check the current conversation and local instructions for existing context.
2. If context is missing and affects the task, ask one compact question covering only the missing items.
3. Convert the answer into a short operating context block.
4. Apply that context to the current task and future related turns.
5. If a request conflicts with the context, flag the mismatch before proceeding.

## Compact Question

Use this when context is missing:

```text
Before I work on this, what is the project, goal, audience, tone, constraints, and what should I avoid?
```

If only one or two details are missing, ask only for those details.

## Operating Context Block

When useful, summarize the context in this shape:

```text
Project:
Goal:
Audience:
Tone:
Constraints:
Avoid:
Flag before proceeding when:
```

Keep it short. Do not turn context collection into a long interview unless the user asks for a detailed intake.

## Guardrails

- Do not guess missing facts, dates, sources, or audience stakes.
- Do not block small edits, rewrites, or direct questions when reasonable assumptions are enough.
- Do not expand the project scope beyond the user's request.
- Do not store the context as memory unless the user explicitly asks.
- Prefer direct, plain-English wording over polished onboarding language.
