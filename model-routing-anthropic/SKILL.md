---
name: model-routing-anthropic
description: Recommend which Claude model (and effort level) should implement each tracker issue, producing an orchestrator-ready routing document grounded in Anthropic's documented model-selection guidance. Use this whenever the user asks to route issues to models, assign models to issues, pick a model for an implementation task, plan model usage or cost across a PRD's issue set, decide between Fable/Opus/Sonnet/Haiku for a piece of work, or mentions "model routing" — even if they don't name a specific issue tracker. Also use when orchestrating /implement sessions or subagents and a model must be chosen per task.
---

# Model Routing (Anthropic)

Given a set of implementation issues, decide which Claude model and effort level should own each one, and emit a routing document the orchestrator can act on directly. The output mirrors a per-issue routing table with default/escalation/cost/delegation rules — grounded in Anthropic's documented guidance, never in vibes about model names.

## Process

### 1. Gather the issues

Find the issue set: the project's issue tracker (check `docs/agents/issue-tracker.md` for conventions — local markdown under `.scratch/<feature-slug>/issues/` or a remote tracker), a PRD the user points at, or tasks listed inline. Read each issue's body — the routing rationale must reference what the issue actually does (risk, blast radius, boundedness), not just its title. Note the dependency/blocker graph; it goes in the output.

### 2. Load the model catalog

Read [references/models.md](references/models.md) — the bundled snapshot of model IDs, pricing, effort levels, per-model strengths, and cautions. Trust it over training-data memory; model names newer than your cutoff are real.

Refresh only when: the user asks for "latest"/"current" data, the snapshot's cache date is more than ~2 months old, or a model the user names is missing from it. To refresh, WebFetch the URLs in the snapshot's Refresh section and reconcile; note the fetch date in your output.

### 3. Assess each issue

Rate each issue on the dimensions that actually move the model choice:

- **Correctness stakes** — does a subtle error corrupt data, money, legal output, or user trust silently? High stakes → stronger model, higher effort.
- **Horizon** — multi-file architecture and long agentic runs vs. a bounded, well-specified change.
- **Ambiguity** — is the spec complete (acceptance criteria, fixed contracts) or does the implementer have to make design calls?
- **Blast radius** — does this issue define contracts others build on (row identity, schemas, seams), or consume contracts already fixed and tested?
- **Verifiability** — strong tests catch errors cheaply, which safely permits a cheaper model on bounded work.

### 4. Route

Apply the routing principles — the reasoning behind them matters more than the table:

- **Default: Opus (`claude-opus-4-8`) at `high` effort** for implementation ownership. It is the recommended default for most tasks; `xhigh` is the documented sweet spot for the hardest coding/agentic work.
- **Escalate to Fable (`claude-fable-5`) sparingly** — only for the most demanding long-horizon or correctness-critical work where Opus-tier capability is genuinely in doubt. It costs 2× Opus, runs minutes-long turns, and its safety classifiers can refuse benign security-adjacent work. Never make it the blanket default.
- **Step down to Sonnet (`claude-sonnet-5`) at `medium`–`high`** for bounded artifact generation once upstream semantics are fixed and tested — dashboards, formatting, doc generation, well-specified parsers with strong test coverage. Near-Opus coding quality at 60% of the price.
- **Haiku (`claude-haiku-4-5`) only for sidecar work** — fixture inventory, mechanical cleanup, simple checks. Never the owner of classification, totals, persistence, or anything correctness-critical.
- **Effort is a first-class routing decision, not a footnote.** `high` is the default; `xhigh` for the hardest coding/agentic issues; `medium` for bounded work; `low` for mechanical sidecars. On current models effort matters more than on prior generations — cite it per issue.
- **Delegation is opt-in, not implied.** Recommend subagent delegation only where the delegated task has a clear output contract and disjoint file ownership. The implementation owner keeps integration, cross-cutting semantics, and final test review.
- **Prefactor/contract issues route up, consumers route down.** An issue that defines identity, schemas, or seams deserves a stronger model than its line count suggests, because every downstream issue inherits its mistakes.

### 5. Emit the routing document

Write `model-routing-anthropic.md` into the feature's tracker folder (beside the PRD/issues), unless the user asked for an inline answer only. Use this template:

```markdown
# Anthropic Model Routing: <feature name>

Status: ready-for-agent
Date: <today>

Advisory routing for implementation orchestration, based on the local issue set
plus the bundled Anthropic model snapshot (cached <snapshot date>) [and live docs
fetched <date>, if refreshed].

Source snapshot: <models/pricing/effort doc URLs from references/models.md>

| Issue | Task | Model | Effort | Delegation | Rationale | Blockers |
|---|---|---|---|---|---|---|
| 01 | <short task> | `claude-…` | `high` | No / Yes-if-<condition> | <why this model+effort, tied to the issue's stakes> | <issue refs or None> |

## Invocation

How the orchestrator runs each route:
- Claude Code session: `claude --model <alias>` (aliases: fable, opus, sonnet, haiku), effort via the harness default or /config.
- Subagent (Agent tool): pass `model: "<alias>"` on the spawn.
- API: exact IDs above; effort via `output_config: {effort: "<level>"}`; adaptive thinking.

## Default rule
<one paragraph: the default model+effort and why, for this workload>

## Escalation rule
<when to move an issue up a tier or raise effort — tie to stakes categories from this issue set>

## Cost/latency note
<where the cheaper tiers are acceptable, and what they must never own>

## Delegation rule
<when subagents are appropriate; what the owner keeps>
```

Keep rationales specific to each issue ("row-identity mistakes orphan user corrections silently") rather than generic ("this is important"). If the user asked a one-off question ("which model for issue 05?"), answer inline with the same reasoning and offer to write the full document.
