---
name: learning-opportunity
description: Reconstruct an agent workflow as a concise root-cause analysis, tracing what happened back to the first governing instruction and the later instruction chain.
---

# Learning Opportunity

Use this skill when the user wants to learn from an agent workflow rather than immediately continue executing the task.

The job is diagnostic:

- reconstruct what happened;
- trace why it happened back to the first governing instruction actually touched;
- show the instruction chain that followed;
- identify where inference, ambiguity, or silence entered;
- isolate the root cause.

This skill is not a rewrite skill by default. Do not patch instructions, rewrite skills, or propose replacement language unless the user explicitly asks for that next step.

## Core Rule

Start from the first governing instruction or artifact the agent actually retrieved in the workflow being analyzed. Do not start from a high-level summary if a more concrete starting point exists.

The user is usually not asking "what happened?" in the abstract. They are asking "why did the agent do that?" The answer lives in the instruction chain, not in a generic recap.

## Workflow

1. Define the behavior being diagnosed in one plain sentence.
2. Reconstruct the actual path the agent took using visible artifacts: user messages, invoked skills, local instruction files, source artifacts, and any touched global context.
3. Identify the first governing instruction or artifact actually touched. Treat that as the starting point of the explanation.
4. Walk forward through the instruction chain in order. For each step, state:
   - what source was used;
   - why that source had priority at that moment;
   - what action or decision it produced;
   - whether the behavior was explicit or inferred.
5. Surface tie-breakers. If multiple valid sources existed, explain what broke the tie or state that the agent inferred the order.
6. Surface silence. If no instruction required a later action, say so directly.
7. End with a concise root-cause summary.

## Source Audit

When diagnosing the workflow, classify each relevant source as one of:

- `touched` - actually read or relied on in the original workflow
- `available but unused` - in scope, but not consulted
- `not relevant` - present, but not applicable to the question
- `unknown` - cannot be confirmed from visible evidence

This matters most for instruction layers. The user may want to know not only what existed, but whether the agent ever went there.

## Global Context

This skill may inspect any instruction layer, including global curated context, when that helps determine whether the original workflow touched it.

But do not let a later diagnostic read contaminate the reconstruction. Always distinguish:

- what the original workflow actually touched
- what was merely available in the environment
- what you are reading now to audit the workflow

If global curated context was not touched in the original workflow, say that plainly.

## Output Shape

Default to live discussion, not a long artifact.

Use this shape unless the user asks for a different one:

1. `Starting point` - the first governing instruction or artifact actually touched
2. `Instruction chain` - the sequence that followed and why
3. `Tie-breakers and inference` - where the agent had to choose or infer
4. `Silence or gaps` - what was not instructed
5. `Root cause` - the simplest explanation of why the behavior happened

Keep it concise. The point is to get to the root of the behavior, not to narrate every minor step.

## Codex Subagent Use

In Codex, subagents are explicit. This skill does not itself cause Codex to spawn a subagent.

For the verified Codex-specific rules and prompt examples, see `references/codex-subagents.md`.
For fast-first scout plus advisor patterns, see `references/scout-advisor-runbook.md`.

If the user wants isolation, wants to preserve the current context window, or wants the diagnosis run as a separate reviewer, recommend an explicit spawn request.

Good prompt shape:

```text
Spawn the learning-opportunity-reviewer agent and have it use $learning-opportunity to analyze this workflow. Trace it back to the first governing instruction, identify touched vs unused instruction layers, and return only the instruction chain, silence or gaps, and root cause.
```

If no custom agent exists, a generic explicit request is still better than implication:

```text
Spawn a subagent and use $learning-opportunity to analyze this workflow back to its first governing instruction.
```

## Claude Subagent Use

Claude uses a different native surface for subagents. For the verified Claude-specific file location, frontmatter fields, and prompt examples, see `references/claude-subagents.md`.

In Claude, the native reviewer should live in `~/.claude/agents/` or `.claude/agents/`, and it can preload this skill with the `skills:` frontmatter field.

## Optional Artifact

Only create a handoff, memo, or follow-up document when the user explicitly wants to separate diagnosis from later implementation.

When you do create one:

- keep the main teaching in the conversation;
- reference existing artifacts instead of duplicating them;
- preserve the key instruction-chain findings and root-cause note.

## Guardrails

- Do not drift from diagnosis into implementation unless the user explicitly switches phases.
- Do not propose instruction rewrites by default.
- Do not silently upgrade inference into fact.
- When a claimed source of authority is not actually what drove the behavior, say so.
- When a later maintenance action was not required by any active instruction, state that the workflow was silent on it.
