---
name: context-collector
description: Explicitly establish or repair a compact operating-context block for an unstructured project, incomplete handoff, or context-quality review.
argument-hint: "[project, handoff, or context gap]"
disable-model-invocation: true
---

# Context Collector

## Purpose

Prevent generic work by capturing the minimum context needed to make the output fit the actual project.

## Invocation Boundary

Use this skill only when the user explicitly invokes it to establish or repair working context. It is a context-intake step, not a wrapper for ordinary task execution.

First inspect the prompt and applicable local instructions. If they already provide the project, goal, material constraints, and exclusions needed for the task, report that the context is sufficient and stop. Do not broaden file review merely because this skill was invoked.

## Core Rule

When invoked, identify whether the working context is known:

- Project or matter
- Goal or desired outcome
- Audience or decision-maker
- Tone
- Constraints, sources, dates, standards, or deadlines
- What to avoid

If important context is missing, ask for it briefly before proceeding. For simple or urgent tasks, proceed with stated assumptions and invite correction.

## Workflow

1. Check the current conversation and local instructions for existing context.
2. If the material context is already sufficient, say so and stop.
3. If context is missing and affects the task, ask one compact question covering only the missing items.
4. Convert the answer into a short operating context block.
5. Apply that context to the current task and future related turns.
6. If a request conflicts with the context, flag the mismatch before proceeding.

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
