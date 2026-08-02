# Evidence Verification Protocol

Apply every gate material to the proposition. Mark a gate `not applicable` instead of omitting it silently.

## Scope gate

Record:

- matter;
- exact factual proposition;
- authorized source set and date range;
- source hierarchy or controlling log;
- review date;
- output destination; and
- access, format, tool, or derivative limits.

Stop if the source set crosses matters, the proposition is too broad, or the authorized source set cannot be fully reviewed in one session. Partition an oversized set into coherent non-overlapping review tickets with explicit bounds before inspecting it.

## Identity and integrity gate

For every item, record:

- existing evidence identifier or stable matter-relative pointer;
- file or record type;
- version, copy, or export status;
- whether the item is native, an original supplied for review, or a derivative;
- observable signs of truncation, missing pages, missing attachments, or incomplete conversation; and
- any identity or integrity fact that cannot be verified from the authorized record.

Do not declare a file authentic or complete merely because it opens, has metadata, or appears in an evidence folder.

## Content gate

- Observe the source directly; treat filenames, OCR, indexes, summaries, and user descriptions as leads.
- Capture the smallest accurate excerpt or description needed for the proposition.
- Use page, timestamp, frame, message, or row pinpoints when available.
- Separate what the source depicts or says from what a person claims it means.
- Record inaudible, illegible, cropped, obscured, or missing content.

## Chronology and metadata gate

Keep these fields distinct:

- date asserted by a filename or label;
- embedded creation, capture, or media timestamp;
- filesystem creation and modification times;
- message or platform timestamp;
- date inferred from visible content; and
- date reported by a person.

Record the timezone and extraction method when material. A timestamp conflict is a finding to preserve, not permission to choose the preferred date. Absence of embedded metadata does not establish that an event was undated.

## Context and completeness gate

- Identify whether the item is a clip, excerpt, screenshot, partial thread, selected page, or complete source as provided.
- Record what preceding, following, or incorporated context is unavailable.
- Do not infer what an alleged complete recording, missing transcript, or omitted conversation would show.
- Create a source task when the missing context is obtainable and material.

## Proposition gate

Classify each source only as:

- `supports`: directly tends to support the limited proposition;
- `contradicts`: directly tends to conflict with the limited proposition;
- `does not address`: contains no material information about the proposition; or
- `ambiguous`: bears on the proposition but permits materially different readings or lacks necessary context.

Explain the narrow basis. Do not collapse several propositions into one classification.

## Evidence Review Record

```markdown
# Evidence Review Record: [short proposition]

## Review frame

- Matter:
- Factual proposition:
- Authorized source set and date range:
- Reviewed on:
- Source hierarchy:
- Output destination:
- Access, format, and tool limits:

## Bounded finding

[State only what the reviewed set supports, contradicts, does not address,
or leaves ambiguous. Do not state an ultimate legal or credibility conclusion.]

## Source findings

### [Evidence identifier or stable source pointer]

- Source and version:
- Directly observed content and pinpoint:
- Provenance or metadata observations:
- Relationship to proposition: supports | contradicts | does not address | ambiguous
- Basis for classification:
- Context, completeness, or access limits:

## Cross-source synthesis

- Consistencies:
- Conflicts:
- Chronology or metadata issues:
- What the reviewed set does not establish:

## Missing sources and verification gaps

- [Missing source or unresolved provenance/context issue]

## Questions returned to the matter

- User-only factual question for `$legal-grilling`:
- Legal-authority question for `$legal-authority-research`:
- Proposed source-acquisition task:

## Verification log

- [Source] — [inspection performed] — [tool or method] — [date]
```

## Completion gate

- Account for every item in the authorized source set.
- Attach every material statement to a source and pinpoint or label the limit.
- Keep user account, opposing assertions, record content, metadata, and inference separate.
- Preserve conflicts and missing context.
- Return legal questions to authority research and drafting decisions to a separate phase.
