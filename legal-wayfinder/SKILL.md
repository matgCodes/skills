---
name: legal-wayfinder
description: Map a large, multi-session legal inquiry as a one-matter Wayfinder map of linked decision tickets. Use after legal grilling exposes several dependent factual, authority, evidence, or source-acquisition questions; when the user wants to preserve a factual story for possible later declaration work while also creating bounded legal-research tickets; or when working an existing legal Wayfinder map. Route work to legal-grilling, legal-authority-research, and legal-evidence-review, then close with a Legal Next-Phase Brief rather than drafting.
---

# Legal Wayfinder

Use the generic [Wayfinder contract](../wayfinder/SKILL.md) as the map engine. Read it completely before charting or working a map. Apply its tracker, ticket, fog, frontier, claim, dependency, and resolution rules except where this adapter expressly narrows them for legal work.

Own only the legal routing, source separation, safety boundaries, and closeout. Do not fork or restate the generic tracker mechanics.

Override generic deletion for every legal map: never delete a legal ticket or map to reconcile a changed route. Update an unclaimed ticket when the question remains live but changed. When a decision invalidates the question, close the ticket as out of scope and index it under the map's Out of scope section—with the reason and the decision or replacement that displaced it—rather than under Decisions so far. Preserve its source bounds and history.

## Decide whether to make a map

Use a legal map when the inquiry has several dependent unknowns, will span sessions, or must preserve linked factual and authority tracks.

- Return a still-vague inquiry to `$legal-grilling`.
- Send one bounded authority question directly to `$legal-authority-research`.
- Send one bounded record question directly to `$legal-evidence-review`.
- Skip the map when the route is already clear and small enough for one session.

Do not force a choice between a possible factual declaration and legal research. Track both when both remain live: preserve the factual story and its source status while creating each mature authority ticket. Treat declaration drafting as a downstream phase, not as the resolution of a Wayfinder ticket.

## Bind the legal scope

Before charting:

1. Confirm the matter from the user's express identification or an already explicit active-matter context. Never identify a matter by matching names, dates, allegations, hearing details, or folder contents. If the matter is not explicit, ask one narrow matter-identification question and do not open any matter directory or chart matter-specific tickets.
2. Bind the map to that one matter. Read only that matter's nearest instructions and current control sources. Never import a fact, order, deadline, exhibit, or strategy from another matter.
3. Name a decision-oriented destination, such as reaching source-separated and authority-verified understanding sufficient to choose the next legal phase. Do not define the destination as winning, proving the case, or automatically producing a declaration, pleading, or memorandum.
4. Identify the jurisdiction, legally relevant dates, procedural posture, source hierarchy, access limits, tracker, and tracker-write authority.
5. Record possible downstream artifacts, including a factual declaration, as candidates in Notes. A ticket may decide whether an artifact is needed or what factual scope it would have; drafting the artifact requires a separately authorized phase.

Use this Notes contract:

```markdown
## Notes

- Matter:
- Jurisdiction and forum:
- Legally relevant dates:
- Procedural posture:
- Source hierarchy and access limits:
- Input context: [link to or compact source-separated grilling closeout]
- Resolvers: `$legal-grilling`, `$legal-authority-research`, `$legal-evidence-review`
- Held tickets: [none | linked ticket plus reason and resume condition]
- Downstream candidates:
- Phase boundary: Map decisions and verification only; no declaration, pleading,
  broad legal memorandum, filing, service, or merits prediction without a new
  explicit instruction.
```

If no tracker exists or writes are not authorized, return a proposed map and ticket packets in the active response. Do not create files or issues merely to simulate a tracker.

## Chart the legal frontier

Read [ticket-routing.md](references/ticket-routing.md) completely before classifying or creating tickets.

1. Use `$legal-grilling` breadth-first to identify the factual story, the user's objective, competing accounts, source status, authority questions, evidence questions, and acquisition blockers.
2. Preserve any grilling that occurred before ticket creation as map input in Notes or as an authorized linked context artifact. Do not fabricate or close a post-hoc ticket, and do not add chart-time grilling to Decisions so far. Use a ticket resolution only when the ticket existed and was claimed before the live exchange. Do not rewrite either form as declaration prose.
3. Create every mature ticket that passes the graduation gate. Leave a question as fog when any bound required for its ticket type is not yet precise.
4. Create mature authority tickets independently from the grilling or evidence tickets needed to develop the factual-story lane. A live declaration candidate never delays a mature authority ticket, and an authority ticket never erases the factual account.
5. Wire dependencies after ticket creation. A missing source task may block both an evidence ticket and a later decision about drafting.

Override generic Wayfinder's automatic research launch for legal maps: chart or propose the research tickets first. Start legal research only when the user has authorized that phase and the matter, sources, access limits, and output destination are clear. When authorized, run independent, unblocked research tickets in parallel; never mix matters.

## Work one ticket

Follow the generic claim and resolution lifecycle, then use the ticket's resolver:

- `wayfinder:grilling` → `$legal-grilling`, with the user live.
- `wayfinder:research` + authority resolver → `$legal-authority-research`.
- `wayfinder:research` + evidence resolver → `$legal-evidence-review`.
- `wayfinder:task` → obtain or prepare a missing source without altering the legal record; return a precise human checklist when the agent cannot do it.
- `wayfinder:prototype` → `$prototype`, limited to a rough timeline, issue map, or other representation for reaction. Never use it to draft a filing.

Resolve only the ticket question. Keep legal authority, record content, user account, opposing assertions, and inference separate. Return newly exposed work as tickets or fog instead of answering it opportunistically.

After the resolver returns, the owning session applies the generic Wayfinder resolution and map-update lifecycle plus this adapter's non-deletion rule. A delegated resolver returns its resolution packet and proposed map changes to the owner rather than mutating the tracker twice.

Confirm the research, evidence, task, or prototype phase is authorized before claiming its ticket. If a claimed ticket cannot finish, apply the generic Wayfinder hold, release, reassign, or out-of-scope lifecycle. Treat phase refusal as a user pause, and record every held legal ticket in the map's `Held tickets` note.

## Keep the two lanes connected

- When verified authority makes a fact material, create or propose the narrow grilling or evidence ticket that can resolve it.
- When evidence exposes a statutory, procedural, or case-law uncertainty, create or propose a bounded authority ticket.
- When a source is missing, create a task and wire it as a blocker rather than treating the fact as established.
- When a possible declaration remains live, preserve its factual spine and source gaps without converting facts into advocacy or testimony recommendations.

The lanes are cumulative, not mutually exclusive. The map should show what is known, how it is known, what law is verified, and what still blocks an informed choice of next phase.

## Close with a next-phase brief

When the route appears clear, query the authoritative tracker for every child ticket and its state, assignee, native dependencies, and map relationship. Confirm that no child is open, claimed, blocked, detached, or held and that the map's `Held tickets` note is empty. Then read [legal-next-phase-brief.md](references/legal-next-phase-brief.md) completely and run its closeout test before closing the map. If the query or test exposes an unsourced legal conclusion, missing material source, live ticket, open dependency, or required fog, keep the map open and chart the correction. Only after both pass, produce the Legal Next-Phase Brief and close the map. Place the brief in the active response or authorized tracker location; do not create a sensitive file without an approved destination.

Stop after the brief. Let the user separately authorize authority research extensions, evidence review, strategy discussion, factual-declaration drafting, or another artifact.

The map is complete only when every material statement is classified by source status, every mature unknown required by the destination is resolved, no required in-scope fog remains, dependencies use the tracker's authoritative relationship, and no downstream phase has started silently. Any research, evidence, or drafting candidate listed after closeout is a proposed fresh phase outside the completed map, not an open current-map ticket.
