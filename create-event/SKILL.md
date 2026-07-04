---
name: create-event
description: Create properly formatted .ics calendar files (iCalendar / RFC 5545) that import cleanly into Outlook, Google Calendar, and Apple Calendar. Use this skill whenever the user wants to make a calendar event, invite, appointment, reminder, or schedule file, mentions ".ics", "iCal", "calendar file", "add to calendar", or reports that a calendar file failed to import or showed formatting errors. Also use when debugging or fixing an existing broken .ics file.
---

# ICS Creator

Generate and validate RFC 5545-compliant `.ics` files. Every rule in this
skill was verified against the RFC 5545 text and tested against a real
parser before being recorded here (see `references/verified-rules.md`).

## The one rule that prevents most errors

**Never hand-write raw ICS text.** Line endings, line folding, and text
escaping are byte-level mechanics that look right and import wrong. Always
generate through `scripts/build_ics.py` and always confirm with
`scripts/validate_ics.py`. A file is not done until the validator exits 0.

## Workflow

1. **Gather event details** — summary, start, end (or duration), timezone,
   and any extras (location, description, attendees, alarm, recurrence).
   If the user gave a local time ("3pm Tuesday"), confirm or infer the
   timezone — a wrong zone produces a *valid* file with the *wrong* event,
   which no validator catches.
2. **Write a JSON spec** (format documented at the top of
   `scripts/build_ics.py`). Plain text goes in as-is — the script handles
   all escaping.
3. **Generate**: `python3 scripts/build_ics.py spec.json -o event.ics`
4. **Validate**: `python3 scripts/validate_ics.py event.ics` — must print
   `OK: 0 errors`. Fix and regenerate if not. Treat warnings as advisory
   but read them; they flag client-specific risks.
5. **Spot-check semantics** the validator can't know: right date? right
   timezone interpretation? all-day vs timed? Then deliver the file to
   the user (in Claude.ai, copy to `/mnt/user-data/outputs/` and present).

If `icalendar` is installed (`pip install icalendar --break-system-packages`),
the validator also round-trip parses the file as an extra signal — but note:
**parse success alone is weak evidence.** Lenient parsers accept files that
Outlook rejects. The byte-level checks are the real gate.

## Timezone decision (most consequential choice)

| Situation | Setting | Result |
|---|---|---|
| One-off event, known absolute time | `"timezone": "<IANA name>"` (default behavior) | Converted to UTC with `Z` — most interoperable |
| Recurring event in a DST zone | add `"keep_tzid": true` | `TZID=` parameter + generated `VTIMEZONE` block, so 9am stays 9am across DST |
| "Rings at 9am wherever I am" | `"floating": true` | Naive local time, no zone |
| All-day | `"all_day": true` | `VALUE=DATE`; remember DTEND is **exclusive** — use `"end_inclusive"` and the script adds the +1 day |

## Quick reference: what the generator guarantees

- CRLF (`\r\n`) line endings — bare LF is the #1 Outlook import killer
- Lines folded at 75 octets (continuation = CRLF + one space), never
  splitting a multi-byte UTF-8 character
- `,` `;` `\` escaped in text values; newlines become `\n` (colons need no
  escaping)
- `VERSION:2.0` + `PRODID` on the calendar; unique `UID` + UTC `DTSTAMP`
  on every event
- All-day events use `VALUE=DATE` with exclusive DTEND
- `METHOD:REQUEST`/`CANCEL` refused unless ORGANIZER + ATTENDEE present
  (for plain double-click import, omit METHOD)
- UTF-8 without BOM

## Debugging a broken .ics someone else made

Run `validate_ics.py` on it first — it names the exact line and fix for
each violation. The most frequent findings, in order: bare LF line endings,
unescaped commas in SUMMARY/LOCATION, missing UID/DTSTAMP, lines over 75
octets, same-day DTEND on all-day events, and METHOD:REQUEST without
attendees. After fixing, re-run until exit 0. For the full rule list with
RFC citations and client-quirk notes, read `references/verified-rules.md`.

## Serving .ics over the web (if relevant)

MIME type `text/calendar; charset=utf-8`, extension `.ics`. For email
attachments, attach the file rather than inlining it in the body.
