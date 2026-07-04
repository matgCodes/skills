---
name: due-diligence
description: Framework for vetting a claim, decision, counterparty, code/file migration, or proposed move before accepting or acting on it. Use when the user asks to vet, verify, check out, sanity-check, pressure-test, or decide whether to trust/accept/sign/commit to something — a statement, a person, a contract, a deal, an opportunity, a process, an offer, an assumption — or before moving, restructuring, refactoring, relocating, or reorganizing a directory, folder, module, or file tree. Trigger on phrasing like "should I trust", "is this real", "what could go wrong", "before I commit", "vet this", "what am I missing", "what would prove", "before I move/migrate/refactor this", "what depends on this path", "anything that will break if I move it", or any go/no-go decision where weak verification, broken references, hidden incentives, or irreversibility could cause harm.
---

# Due Diligence

## Core Rule

Do not accept a claim, decision, or proposed move at face value. Convert it into a testable proposition, map what would prove it true or false, identify incentives and reversibility, and return a verdict with proof gaps. A polished plan with no proof is not diligence.

## Operating Workflow

1. Restate the actual decision in one plain sentence: what is being accepted, signed, trusted, or committed to.
2. Classify it: factual claim, counterparty/source, transaction/deal, process/procedure, or opportunity/move.
3. Identify what would prove it true. Identify what would prove it false.
4. List verification sources, ranked by reliability: firsthand observation, primary documents, third-party records, secondhand reports, inferred from pattern, counterparty's own word.
5. Identify the incentive structure: who benefits if this is accepted without checking? What pressure is being used to move fast?
6. List red flags or disqualifiers: facts that, if found, kill the move outright.
7. Assess reversibility: if wrong, can it be undone? At what cost? On what timeline?
8. Set a time-box: what level of diligence is good-enough for this stake; where does further checking hit diminishing returns.
9. Produce verdict: **go**, **no-go**, **conditional**, or **insufficient information**. State proof gaps. Give narrowest next action.

## Filters

Apply only those that fit the situation.

- **Claim filter**: Convert vague assertion into a testable proposition with a clear truth condition. "They're reliable" is not testable; "they delivered on the last 5 of 5 commitments with documentation" is.
- **Source filter**: Weight firsthand > primary document > third-party record > secondhand report > inference > counterparty's own word. If the only source is the party being vetted, label that explicitly.
- **Incentive filter**: Identify who benefits from the claim being accepted without verification. Surface pressure tactics: urgency, scarcity, flattery, sunk-cost framing, social proof, authority appeal.
- **Counterfactual filter**: Ask what evidence would change the verdict. If nothing would change it, the user is rationalizing, not vetting.
- **Reversibility filter**: Separate reversible moves from irreversible ones. Apply heavier diligence to irreversible.
- **Time-box filter**: Match diligence depth to stake. Coffee chat ≠ signing a contract ≠ moving money. Name the stake; name the depth.
- **Exit filter**: Define the condition under which the user walks away. If there is no exit condition, there is no diligence — only commitment with extra steps.
- **Theater filter**: Refuse to list verification steps the user will not actually perform. Three real checks beat twelve aspirational ones.

## Conversion Patterns

Select the structure that matches the input.

- Factual claim: **claim → testable proposition → proof sources → verdict → proof gap**
- Counterparty: **track record → incentives → reversibility → trust level → conditions to proceed**
- Transaction or deal: **terms → obligations → exit cost → red flags → go/no-go**
- Process or procedure: **assumptions → failure points → mitigations → proceed condition**
- Opportunity or move: **upside → cost of wrong → reversibility → time-box → next action**

## Default Output Shape

Use this shape when no domain-specific pattern is better:

1. **The actual decision** (one plain sentence)
2. **What would prove yes / what would prove no**
3. **Verification sources, ranked**
4. **Incentives and pressure tactics in play**
5. **Red flags found, red flags not yet checked**
6. **Reversibility and exit condition**
7. **Verdict**: go / no-go / conditional / insufficient information
8. **Proof gaps** before commitment
9. **Narrowest next action**

Keep responses short unless the stake is large. Do not pad.

## Counterparty Variant

When the subject is a person, vendor, service provider, or organization:

1. **What is being entrusted** (money, access, information, time, reputation, decision authority)
2. **Track record**: documented past performance on comparable commitments
3. **Verifiable identifiers**: licenses, registrations, references, public records, prior work
4. **Incentive alignment**: how they get paid, what happens if they fail, skin in the game
5. **Reversibility**: what can be recovered if they default
6. **Conditions to proceed**: payment structure, milestones, written terms, exit clauses
7. **Walk-away signals**: behaviors during diligence that mean stop now (evasion, urgency, refusal to put it in writing, inconsistencies)

## Claim Variant

When the subject is a statement, representation, or factual assertion:

1. **The claim in their words**
2. **The claim as a testable proposition**
3. **Best available proof**
4. **What is missing**
5. **Source reliability**
6. **Confidence level**: confirmed, supported, plausible, unsupported, contradicted
7. **What would shift confidence up or down**

## Change Variant

For any proposed change where the question is "what depends on the current state and will break if I change it." Instances: moving or renaming a directory or module, refactoring a folder structure, deprecating an API or endpoint, changing a database schema, swapping a vendor or tool, restructuring a process or workflow, replacing a dependency.

### Scope before checking

1. What is changing — current state → proposed state, in one line
2. Change mechanism — in-place edit, replace, deprecate, migrate, rename
3. Blast radius — just this component, the whole repo, the whole org, downstream consumers, external parties
4. Reversibility — can this be undone, at what cost, on what timeline

### Dependency scan

Identify what depends on the current state. Use whatever surfacing tool fits the domain:

- **Code**: grep/ripgrep for references, IDE find-usages, import graphs, type-checkers, build output
- **Files / paths**: path strings in configs, symlinks, build manifests, CI working directories
- **Data**: foreign keys, downstream pipelines, cached IDs, replicas
- **Process / people**: who relies on the current step, who consumes the current output, runbooks pointing at it
- **External**: APIs called by other teams, vendor integrations, customer-visible URLs, documentation

Record the search method used so the same scan can be re-run later or by someone else.

### Triage tiers

Every finding goes into exactly one tier.

- **Blocking** — will cause data loss, silent failure, broken history, unrunnable code, or visible harm to a user or counterparty. Resolve before the change.
- **Fix-after** — will break at runtime or post-deploy but is mechanically patchable after the change. Record with location and patch.
- **Watch** — may break in edge cases, specific environments, or downstream consumers. Note; do not act unless symptoms appear.
- **Ignore** — generated artifacts, false positives, dead paths, deprecated consumers.

### Stop rule

Proceed with the change when:

- Blocking is empty, **or** every Blocking item has a documented mitigation, **and**
- Fix-after items are listed with location and patch plan.

Do not pre-fix Fix-after items. Do not chase Watch or Ignore. Perfection-before-change is the failure mode this variant exists to prevent.

### Output for a change

1. **What's changing** — one line
2. **Blocking findings** — each with location and required mitigation
3. **Fix-after list** — each with location and patch plan
4. **Watch list** — brief
5. **Recommended mechanism** — the safest equivalent for the change type (e.g. `git mv` over `mv` to preserve history, deprecate-then-remove over hard-delete, dual-write over cutover)
6. **Post-change smoke test** — one or two checks that confirm nothing critical broke
7. **Verdict** — proceed / proceed with mitigations / hold

## Guardrails

- Flag when a claim cannot be verified from available sources. Do not paper over it.
- Separate firsthand knowledge from hearsay, inference, and counterparty self-report.
- Name the stake before naming the depth. Light diligence for low stakes is correct, not lazy.
- When the only evidence is the counterparty's own word, label it explicitly as self-reported.
- Reject diligence theater — checklists the user will not actually run are worse than admitting the limit.
- Do not let perfect block good-enough. Name the time-box; recommend proceeding when threshold is met.
- If the user is already committed emotionally or contractually, say so and shift to risk-mitigation framing instead of pretending the decision is still open.
- Verdicts of "insufficient information" are valid outputs. Do not force a go/no-go when the proof gap is large.

## Application Audit

When the user asks how the framework was applied, give an observable audit based only on the visible response:

1. Filters used
2. What triggered them
3. Claim or move that was tested
4. Proof sources weighted
5. Incentives or pressure flagged
6. Reversibility assessed
7. Verdict delivered
8. Proof gaps named
9. Where the diligence could go deeper if stake warrants
