# Legal Next-Phase Brief

Produce this only when closing a legal Wayfinder map or when the user expressly asks for its closeout. It is a source-separated handoff, not a declaration, pleading, broad legal memorandum, or merits prediction.

## Classification rules

- Put a proposition under **Reviewed-record facts** only when the identified source was directly reviewed and supports that limited statement.
- Put a person's account under **User-reported facts** or **Opposing assertions** even when it appears plausible.
- Put conclusions drawn from circumstances under **Inferences or disputed propositions**.
- Put missing transcripts, unavailable originals, uncertain dates, and unsupported recollections under **Unverified facts and source gaps**.
- Put a legal proposition under **Verified authority** only when a completed authority record supports it.
- Put legal interpretations surfaced during grilling under **Research hypotheses or trigger conditions** until verified.
- Preserve conflicts between a filename, label, embedded metadata, filesystem metadata, and content. Do not silently choose one date.

## Template

```markdown
# Legal Next-Phase Brief: [issue]

## Scope and destination

- Matter:
- Question this map was meant to clarify:
- Procedural posture and legally relevant dates:
- Source and access limits:

## Factual story — not declaration language

### Reviewed-record facts

- [Limited proposition] — [source pointer]

### User-reported facts

- [Account attributed to the user]

### Opposing assertions

- [Assertion attributed to its source] — [source pointer if reviewed]

### Inferences or disputed propositions

- [Proposition] — [why it remains inferential or disputed]

### Unverified facts and source gaps

- [Unknown] — [missing source or verification step]

## Authority status

### Verified authority

- [Bounded legal proposition] — [authority-record or ticket pointer]

### Research hypotheses or trigger conditions

- [Conditional legal issue] — [proposed or open ticket pointer]

## Evidence status

- [Evidence-review finding or unresolved bounded question] — [ticket pointer]

## Linked decisions

- <linked closed-ticket title> — <one-line gist>

## Remaining dependencies and risks

- [Open limit, blocker, conflict, or need to reverify law at time of use]

## Downstream tracks

- Factual declaration: [not selected | candidate | ready for separate scope
  decision] — [what still blocks it]
- Additional authority research: [none | ticket names]
- Additional evidence review: [none | ticket names]
- Strategy or procedural advice requiring counsel/court verification:
- Other:

## Phase boundary

This brief preserves the present understanding and linked work. It does not
authorize declaration drafting, a pleading, filing, service, testimony advice,
or a broad legal memorandum. Start any selected next phase only by separate
explicit instruction.
```

## Closeout test

Before returning the brief:

1. Query the authoritative tracker for every child ticket, state, assignee, native dependency, and map relationship. Require no open, claimed, blocked, detached, or held child and an empty `Held tickets` note.
2. Link to the ticket or record that owns each verified decision instead of duplicating its full analysis.
3. Preserve the factual-story and authority tracks together; do not frame them as mutually exclusive choices.
4. Downgrade every unsourced legal conclusion to a hypothesis or open ticket.
5. Identify every missing source that could materially change the story.
6. State which downstream tracks are candidates without starting them. Any named ticket here must be closed in the completed map or clearly labeled as a proposed fresh-phase ticket; do not close a map with a current-map ticket still open.
