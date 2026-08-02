# Legal Ticket Routing

Use the generic Wayfinder labels and lifecycle. Add a resolver so the legal worker is deterministic.

## Direct route or map

- Still vague or dependent on the user's account: `$legal-grilling`.
- One bounded legal-authority question: `$legal-authority-research`.
- One bounded record question: `$legal-evidence-review`.
- Several linked questions or more than one session: `$legal-wayfinder`.

## Graduate fog only when ready

Create or propose a ticket only when all are true:

1. The question blocks shared understanding or a later decision.
2. The question can be stated precisely now.
3. Every bound applicable to its type is known:
   - authority: matter, jurisdiction, legally relevant date, exact proposition, and authority or access limit;
   - evidence: matter, exact factual proposition, identified source set, date range, and access limit;
   - grilling: matter, one user-only question, and the decision it unblocks; or
   - task: matter, exact prerequisite, authorized action boundary, and completion test; or
   - prototype: matter, one reaction question, rough representation type, authorized output location, and completion test.
4. The resolution and completion test fit one agent session.
5. Resolving it produces a finding, decision, or prerequisite—not an open-ended deliverable.

Keep everything else under `Not yet specified`.

## Ticket packet

Use the existing Wayfinder label and keep the question primary:

```markdown
## Resolver

`$legal-grilling` | `$legal-authority-research` | `$legal-evidence-review` | `$prototype` | task

## Question

<one precise question>

## Completion test

<what must be verified or decided before this ticket can close>

## Bounds

- Matter:
- Jurisdiction and legally relevant date:
- Authorized source set or access limit:

```

If no tracker write is authorized, return this as a **Proposed ticket** and list proposed blocking edges outside the ticket body. If an authorized legal Wayfinder map exists, create it as a child issue and use the tracker's native dependency relationship as the single source of truth. Add a body-based blocking convention only when the tracker lacks native blocking.

## Route the ticket types

### Human factual or objective question

- Label: `wayfinder:grilling`
- Resolver: `$legal-grilling`
- Completion: the user has answered the precise question through live exchange, with recollection, source content, inference, and unknown kept separate.

### Legal-authority question

- Label: `wayfinder:research`
- Resolver: `$legal-authority-research`

```markdown
## Question

As of [legally relevant date], under [jurisdiction], what does [statute,
rule, or doctrine] require concerning [precise issue]? Verify the operative
text, amendments material to that date, citable interpreting decisions,
contrary or limiting authority, and subsequent-treatment limits. Do not
predict the matter's outcome or produce a broad memorandum.
```

Do not use a topical bucket such as “research custody law.” A research portfolio may be large; each ticket must remain bounded.

Do not import statutory elements, remedies, burdens, exceptions, or neighboring doctrines from memory merely to make the ticket sound complete. Frame unverified components as questions and let `$legal-authority-research` determine the governing structure from primary authority.

### Evidence question

- Label: `wayfinder:research`
- Resolver: `$legal-evidence-review`

```markdown
## Question

Which items in [identified source set] between [dates] support, contradict,
fail to address, or leave ambiguous [precise factual proposition], and what
material source, context, chronology, or provenance gaps remain?
```

Do not ask the evidence worker to decide admissibility, credibility, ultimate truth, or legal effect.

### Source or prerequisite task

- Label: `wayfinder:task`
- Resolver: task
- Use for obtaining an order or certified transcript, identifying an operative version, locating a native file, or preparing a legible derivative in an authorized location.
- Completion: the source is obtained or the exact access blocker and next human action are recorded.

### Rough representation

- Label: `wayfinder:prototype`
- Resolver: `$prototype`
- Use only when the user needs to react to a provisional timeline, issue map, or source matrix.
- Never use it as a shortcut to declaration or pleading language.

## Preserve the factual-story lane

Treat a possible factual declaration as a downstream candidate, not as an alternative to research. Preserve:

- the potential purpose of the declaration;
- facts directly supported by reviewed records and their pointers;
- the user's personal account;
- opposing assertions;
- disputed or inferred propositions;
- missing sources and verification gaps; and
- facts whose materiality depends on pending authority research.

If the declaration's purpose or factual scope is not yet precise, keep that decision as fog or create a grilling ticket. Do not draft the declaration inside the map.

## Wire cross-lane dependencies

- Keep dependency edges in the tracker's native relationship; do not duplicate them in ticket bodies when native blocking exists.
- Let authority tickets block evidence tickets only when the rule must identify which factual proposition matters.
- Let evidence or source tasks block drafting-scope decisions when the factual foundation is not verified.
- Do not make an authority ticket wait for unrelated factual development.
- When a source task blocks several tickets, create it once and link every dependent ticket.
