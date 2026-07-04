# Event Contract

Use this reference when building or checking a calendar event payload.

## Required Fields

- title
- start datetime with timezone
- end datetime with timezone
- status, normally busy
- body/notes

## Recommended Notes

```text
Task:
File:
Outcome:
Context:
```

## Defaults

- Duration: 90 minutes for document work.
- Status: busy.
- Timezone: America/Los_Angeles unless the request or calendar says otherwise.
- Privacy: use Outlook published calendar links set to "Can view when I'm busy"; include the target file path in the generated task event notes, but do not include unrelated calendar details.
- Duplicate guard: use a local ledger keyed by task and file path because busy/free feeds cannot identify existing event titles.

## Completion Standard

The run is complete only when either:

- the event was actually created on the calendar, or
- the agent clearly reports that calendar access is unavailable and provides a ready event payload or fallback file.
