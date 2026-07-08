---
name: calendar-task-scheduler
description: Use when the user wants to schedule a focused work block, task, document-review session, drafting session, exhibit-prep block, or follow-up on Outlook Calendar from a task description and optional file path. This skill verifies the target file when possible, builds a calendar event, and uses an available calendar connector to place the event only after the task, time block, and notes are clear.
---

# Calendar Task Scheduler

## Purpose

Turn a task like "set time next week to work on this document" into a concrete calendar work block.

The successful run is:

1. Confirm the task and target file/path.
2. Find or choose an open calendar block.
3. Create a calendar event with useful title and notes.
4. Report the exact event details back to the user.

## Default Behavior

- Prefer Outlook Calendar when the user says Outlook, calendar, appointment, event, schedule, or time block.
- Verify local file paths before using them in event notes.
- If the user gives "next week" without a day/time, find an open block next week when calendar availability is available.
- Prefer a published Outlook `.ics` link set to **Can view when I'm busy** when connector access is unavailable.
- If live calendar access is unavailable, stop before claiming success. Provide a connector-ready event payload or `.ics` fallback instead.
- Do not use or display private calendar event titles for availability. Busy/free is enough.
- Use a local ledger to detect tasks this skill already scheduled, because busy/free feeds cannot identify event titles.
- Do not create events silently. State the event title, time, and linked file path in the final status.

## Workflow

1. Parse the task request:
   - work to be done
   - target file path, if any
   - desired week/day/time/duration
   - calendar target, usually Outlook

2. Verify file context:
   - If a file path is provided, run a non-destructive existence check.
   - If the file is missing, say it is missing and ask whether to use the intended path anyway.
   - If the task references a known local project but no path is provided, search narrowly for likely files.

3. Resolve the time block:
   - If exact start/end are provided, use them.
   - If only a vague window is provided, use calendar free/busy data to select a reasonable block.
   - Default duration is 90 minutes for document work unless the user gives another duration.
   - Default work window is weekdays, 8:00 AM-5:00 PM, local timezone.
   - With a published `.ics` feed, rely only on busy/free blocks and ignore titles/details.

4. Build the event:
   - Title format: `Work block: <short task>`
   - Notes include:
     - task
     - target file path
     - expected outcome
     - any source folder/context
   - Set the event as busy.

5. Create the event:
   - Use an available Outlook Calendar connector/tool when present.
   - If no connector/tool is available, do not pretend the event was placed.
   - If using the local Outlook Appointment Maker scaffold, use its `run_schedule_task` workflow with a busy/free `.ics` source.
   - Use `scripts/build_event_payload.py` if a deterministic event payload or `.ics` fallback is useful.

6. Final status:
   - If created: state "Calendar event created" with title, date/time, duration, and file path.
   - If not created: state the blocker and provide the payload/fallback path.

## Example

User:

```text
Set time next week on calendar to work on putting exhibits in City Hall garden breakdown areas word doc.
File:
/Users/mag_station/Library/CloudStorage/OneDrive-email.ucr.edu/City of Palm Springs/Michael Madson Projects/City Hall Landscape/outputs/City_Hall_Landscape_Garden_Areas_Breakdown_Exhibit_Draft_2026-05-14.docx
```

Expected event:

```text
Title: Work block: City Hall garden exhibit breakdown
Duration: 90 minutes
Calendar status: Busy
Notes:
Task: Put exhibits into the City Hall garden areas breakdown Word document.
File: /Users/.../City_Hall_Landscape_Garden_Areas_Breakdown_Exhibit_Draft_2026-05-14.docx
Outcome: Draft/update the exhibit material in the document.
```

## Connector Requirement

This skill can prepare the event without a connector, but actual calendar placement requires a working calendar connector or calendar API. If the connector is unavailable, clearly say that the event was not placed.
