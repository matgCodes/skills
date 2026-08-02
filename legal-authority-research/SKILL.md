---
name: legal-authority-research
description: Verify a bounded legal-authority question against current primary sources, including statutes, rules, case law, publication and citability, operative dates, and subsequent treatment. Use for statute verification, case-law study, California Family Code research, or a legal Wayfinder authority ticket; produce a verified authority record rather than a broad legal memorandum or case-outcome prediction.
---

# Legal Authority Research

Resolve one bounded legal-authority question with a traceable verification record. Research the governing authority; do not turn the assignment into a broad survey or a prediction about the matter's outcome.

## Establish the research frame

Before searching, identify from the request and authorized context:

- the exact legal proposition or interpretive question;
- the jurisdiction and relevant court level;
- the legally relevant date, not merely today's date;
- the procedural posture when it affects authority or applicability;
- the known statute, rule, case, or terminology; and
- the source or access limits.

Do not silently assume missing jurisdiction, date, or posture. If a missing fact prevents reliable research, return the narrow clarification needed rather than widening the assignment.

Keep matter intake out of this skill. If the request asks whether a rule “applies to my situation” but does not supply a bounded legal proposition and an established factual frame, stop and return the request to `$legal-grilling`. Ask at most one narrow clarification when that alone will make the authority question researchable. Do not research a general framework “in the meantime,” and do not state unverified statutory predicates from memory while asking for scope.

Before substantive research, read [authority-verification.md](references/authority-verification.md) completely and apply every completion gate. For California authority, also read [california-authority-sources.md](references/california-authority-sources.md) completely.

## Follow a legal Wayfinder ticket

When invoked from a Wayfinder ticket:

1. Read the parent [legal Wayfinder adapter](../legal-wayfinder/SKILL.md), then follow its generic claim, resolution, non-deletion, and claim-release lifecycle.
2. Treat the map's Destination and Notes together with the ticket question as the scope boundary.
3. Resolve only the ticket's question. Return newly exposed decisions or investigations as proposed tickets or fog rather than answering them opportunistically.
4. If delegated, return the resolution packet, context pointer, and proposed map changes to the owning session instead of mutating the tracker independently.

## Verify written law

1. Locate the text in an official government source.
2. Identify the exact section, subdivision, definition, exception, and cross-reference material to the question.
3. Determine which version was effective and operative on the legally relevant date. Do not substitute the current text for the historical text.
4. Trace material amendments to enacted law, chaptered bills, session laws, rule history, or another official history source.
5. Record uncertainty when a source establishes current text but not the historical version needed.

## Study interpreting decisions

1. Search for decisions construing the exact provision, phrase, element, or procedural question.
2. Read the full opinion from an official court source or an authenticated official-reports source. Do not rely on a search snippet, generated summary, headnote, or quotation in a secondary source. Use a secondary copy only as a lead; if the primary text cannot be obtained, label the proposition unverified.
3. Record the court, decision date, publication or citability status, review status, posture, material facts, holding, reasoning, and pinpoint support.
4. Distinguish the holding from dicta and distinguish binding from persuasive authority.
5. Trace cited authorities backward and later treatment forward until the proposition's current status is supportable or the verification limit is explicit.
6. Include contrary, limiting, or conflicting authority. Do not stop at the first favorable case.

## Check current status

Use a reliable citator when available. Also confirm official docket or review information and later statutory amendments when material.

If no comprehensive citator is available, state exactly which treatment checks were performed. Do not label an authority “good law” or imply a complete treatment check without support.

For unpublished, depublished, review-granted, superseded, vacated, or otherwise limited opinions, verify and state the jurisdiction's current rule before citing or relying on the decision.

## Synthesize narrowly

Tie every legal proposition to the authority that actually supports it. Explain:

- the verified rule or competing rules;
- the factual or procedural limits of each holding;
- any ambiguity, split, unresolved history, or source-access limitation; and
- which factual questions the verified authority makes material.

Keep the depth proportional to the framed question. A request for one statutory predicate does not authorize a survey of the entire doctrine.

Do not decide disputed facts, pronounce evidence admissible, calculate an unverified deadline, recommend testimony, or convert the research into a declaration or broad legal memorandum.

## Return a verified authority record

Use the record format in [authority-verification.md](references/authority-verification.md). Return it in the active response, ticket resolution, or repository location expressly authorized by the user or tracker contract.

Do not create a research file merely because the generic research skill would do so. Confirm the destination before writing sensitive legal research to disk.

End with:

- a direct, bounded answer to the research question;
- the authorities and pinpoint support;
- the verification performed and its date;
- unresolved limitations; and
- the precise questions to return to `$legal-grilling`, `$legal-evidence-review`, or the owning `$legal-wayfinder` map.

Research is complete only when each material proposition is sourced, the operative written-law version is checked, case citability and treatment are checked or expressly limited, and contrary authority found by the search is accounted for.
