---
name: legal-evidence-review
description: Review one bounded factual proposition against an identified set of legal-matter records while preserving source integrity and separating record content, metadata, user account, opposing assertions, and inference. Use for a legal Wayfinder evidence ticket or a request to test specified documents, recordings, transcripts, metadata, or a defined date range; return an Evidence Review Record rather than deciding admissibility, credibility, ultimate truth, or drafting a declaration.
---

# Legal Evidence Review

Test one precise factual proposition against one authorized source set. Report what the records support, contradict, do not address, or leave ambiguous. Preserve originals and stop before legal conclusions or drafting.

## Establish the frame

Before reviewing:

1. Confirm the matter from the user's express identification or an already explicit active-matter context. Never identify it from a folder, filename, party name, date, allegation, or source path. If the matter is not explicit, ask one narrow matter-identification question and do not open a matter directory.
2. Bind the work to that one matter and read its nearest instructions and source hierarchy. Never import a record or fact from another matter.
3. State the exact factual proposition, authorized source set, date range, and output destination. Require both the proposition and the source set to fit one session. If either is too large, partition the work into coherent bounded reviews through `$legal-wayfinder` or return proposed sub-review packets; do not begin a partial whole-set review.
4. Identify whether the assignment concerns content, chronology, completeness, provenance, metadata, or a combination.
5. Record known access limits, missing originals, unavailable transcripts, and whether derived files such as OCR or exports may be created.

If the proposition or source set is still vague, return the request to `$legal-grilling`. Ask at most one narrow clarification when that alone makes the review bounded. Do not scan the whole matter “in the meantime.”

Read [evidence-verification.md](references/evidence-verification.md) completely before substantive review and apply every material gate.

## Preserve the sources

- Keep court records, recordings, messages, photographs, native files, and raw evidence read-only.
- Do not rename, move, annotate, transcode, normalize, redact, OCR-overwrite, or otherwise alter a source unless the user separately authorizes a derivative and its destination.
- Identify each reviewed item by a stable matter-relative pointer or existing evidence identifier. Do not guess content from a filename or label.
- Distinguish embedded metadata, filesystem metadata, filename dates, exhibit labels, captions, and user descriptions. Record conflicts rather than silently choosing one.
- Mark OCR, transcripts, thumbnails, extracted frames, and generated summaries as derivatives. Verify a material proposition against the source itself whenever possible.
- Treat an excerpt as an excerpt. Identify missing lead-in, continuation, attachments, surrounding messages, or alleged complete recordings without assuming what the missing context contains.

## Review proposition by proposition

For each source:

1. Verify that the item is within the authorized set and identify the version reviewed.
2. Record only directly observable content, with a page, timestamp, frame, message, or other pinpoint when available.
3. Record provenance and metadata separately from content. State the inspection method and any tool or access limit that could affect the result.
4. Classify the source's relationship to the proposition as `supports`, `contradicts`, `does not address`, or `ambiguous`.
5. Explain the narrow basis for that classification and any missing context that could change it.

Do not use “proves” merely because a source supports a proposition. Do not decide credibility, authenticity, admissibility, legal effect, intent, or ultimate fact. Do not convert a user's account into a record-supported fact.

## Follow a legal Wayfinder ticket

When invoked from a legal Wayfinder ticket:

1. Read the parent [legal Wayfinder adapter](../legal-wayfinder/SKILL.md), then follow its generic claim, resolution, non-deletion, and claim-release lifecycle.
2. Treat the ticket question, source bounds, and map Notes as the complete scope.
3. Resolve only that factual proposition. Return newly exposed authority questions to `$legal-authority-research`, user-only questions to `$legal-grilling`, and missing-source work as proposed `wayfinder:task` tickets.
4. If delegated, return the Evidence Review Record, context pointer, and proposed map changes to the owning `$legal-wayfinder` session instead of mutating the tracker independently.

## Return an Evidence Review Record

Use the format in [evidence-verification.md](references/evidence-verification.md). Return it in the active response, authorized ticket, or repository location expressly approved by the user or tracker contract.

Do not create a sensitive review file merely because a reusable skill often writes artifacts. Confirm the destination first.

End with:

- the bounded finding for the framed proposition;
- source-by-source classifications and pinpoints;
- metadata, provenance, context, and access limits;
- material gaps or conflicts;
- the precise questions returned to legal grilling or authority research; and
- proposed source tasks when the review cannot complete without another record.

The review is complete only when every authorized source is accounted for, every classification has a source-specific basis, metadata and labels are not conflated, missing context is explicit, and no legal or drafting conclusion has been smuggled into the evidence finding.
