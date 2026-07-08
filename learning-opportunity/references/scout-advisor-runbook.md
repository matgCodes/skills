# Scout + Advisor Runbook

Use this pattern when the user wants a very fast first-pass answer and a stronger audit pass, without introducing a separate orchestrator agent.

The parent thread remains the merger.

## Model defaults

- Scout: `gpt-5.4-mini` with `low`
- Advisor: `gpt-5.5` with `medium`

Escalate the advisor to `high` when the task is highly ambiguous, spans many conflicting instruction layers, or needs a slower forensic review.

If available in the current Codex surface and the user wants near-instant iteration, a scout may use `gpt-5.3-codex-spark` instead. Treat that as availability-dependent, not a default.

## Why this mapping

- Codex model guidance says to start with `gpt-5.5` for most tasks in Codex and to use `gpt-5.4-mini` when a faster, lower-cost option is needed for lighter tasks or subagents.
- Prompt guidance for small models says they are less likely to infer missing steps, so the scout prompt should be more explicit than the advisor prompt.
- Latest-model guidance says `medium` is the balanced default and `high` is for harder agentic reasoning.

## When to use

Use this pattern for:

- workflow diagnosis
- instruction-chain analysis
- model-routing sanity checks
- fast-first answers where a wrong shortcut could mislead later work

Avoid this pattern for:

- trivial single-step questions
- irreversible actions without a fuller review
- tasks where the scout would be forced to infer too much from incomplete inputs

## Parent prompt

Use this prompt when you want a generic scout plus advisor pass:

```text
Spawn two agents and wait for both.

Agent 1 is the scout. Use a fast lightweight model to produce the fastest plausible answer. Keep it narrow. State assumptions. Flag uncertainty. Do not over-invest. Do not ask follow-up questions unless blocked.

Agent 2 is the advisor. Use a stronger model. Review the same task plus the scout result. Audit assumptions, missed sources, hidden risks, and wrong tie-breakers. Return corrections only where they materially change the answer.

After both finish, summarize:
1. scout answer
2. advisor corrections
3. final merged answer
```

## Learning Opportunity Variant

Use this prompt when you want the pattern applied to this skill:

```text
Spawn two agents and wait for both.

Agent 1 is the scout. Use a fast lightweight model and $learning-opportunity to give a fast first-pass diagnosis of this workflow. Trace it to the first governing instruction you can identify. Keep the answer short. State assumptions and uncertainty.

Agent 2 is the advisor. Use a stronger model and $learning-opportunity to audit the scout's diagnosis. Check whether the scout picked the correct starting instruction, missed any touched instruction layer, confused available context with used context, or missed any silence, ambiguity, or tie-breaker.

After both finish, summarize:
1. scout diagnosis
2. advisor corrections
3. final root cause
```

## Fast Scout Prompt Contract

The scout should be told to:

- optimize for speed
- stay narrow
- state assumptions
- flag uncertainty
- avoid over-investing
- avoid open-ended exploration unless blocked

Smaller models need the contract spelled out. Do not rely on the scout to infer the right output shape on its own.

## Advisor Prompt Contract

The advisor should be told to:

- review the same task plus the scout result
- identify material errors, not cosmetic differences
- check source selection
- check hidden assumptions
- check missed constraints and tie-breakers
- return concise corrections only where they change the answer

## Source links

- https://developers.openai.com/codex/models
- https://developers.openai.com/api/docs/guides/latest-model
- https://developers.openai.com/api/docs/guides/prompt-guidance
- https://developers.openai.com/codex/subagents
