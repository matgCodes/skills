# Verified ICS Formatting Rules — Diligence Record

Every rule below was converted into a testable proposition and checked
against ranked sources before being baked into the scripts. Source ranking
used: **RFC 5545 text (primary document) > parser round-trip test >
documented client behavior (third-party reports) > inference**.

Date of verification: 2026-06-09, against RFC 5545 (rfc-editor.org) and
Python `icalendar` 7.1.2.

## Key diligence finding

The `icalendar` parser **accepted** LF-only line endings, missing
UID/DTSTAMP, and raw newlines in values. RFC 5545 forbids all three.
Conclusion: *"it parses" is not "it imports."* This is exactly how files
that break Outlook get shipped. The validator therefore checks raw bytes,
not just parseability. Confidence: **confirmed** (firsthand test).

## Rule table

| # | Rule | Source | Confidence |
|---|------|--------|------------|
| 1 | Content lines delimited by CRLF (`\r\n`) | RFC 5545 §3.1 ("Content lines are delimited by a line break, which is a CRLF sequence") | Confirmed (primary doc) |
| 2 | Lines SHOULD NOT exceed 75 octets excluding CRLF; fold with CRLF + single SPACE/HTAB; split between any two characters but never inside a multi-byte UTF-8 char | RFC 5545 §3.1 | Confirmed (primary doc + round-trip test: folded 200-char DESCRIPTION unfolded correctly) |
| 3 | TEXT values: escape `\` → `\\`, `;` → `\;`, `,` → `\,`, newline → `\n`. Colon and double-quote do NOT need escaping in values | RFC 5545 §3.3.11 ESCAPED-CHAR grammar; TSAFE-CHAR includes `:` | Confirmed (primary doc + round-trip) |
| 4 | VCALENDAR requires PRODID and VERSION, each exactly once; VERSION value is `2.0` | RFC 5545 §3.6 calprops grammar ("REQUIRED, but MUST NOT occur more than once") | Confirmed (primary doc) |
| 5 | VEVENT requires UID and DTSTAMP, each exactly once | RFC 5545 §3.6.1 eventprop grammar | Confirmed (primary doc) |
| 6 | DTSTART is REQUIRED on VEVENT when the calendar has no METHOD property | RFC 5545 §3.6.1 ("REQUIRED if the component appears in an iCalendar object that doesn't specify the METHOD property") | Confirmed (primary doc) |
| 7 | DTSTAMP / UTC datetimes: `YYYYMMDDTHHMMSSZ`; local form `YYYYMMDDTHHMMSS`; dates `YYYYMMDD` with `VALUE=DATE` | RFC 5545 §3.3.5, §3.3.4 | Confirmed (primary doc) |
| 8 | DTEND is **non-inclusive (exclusive)** — an all-day event on June 15 has `DTEND;VALUE=DATE:20260616` | RFC 5545 §3.6.1 ("the non-inclusive end of the event") | Confirmed (primary doc) |
| 9 | DTEND and DURATION are mutually exclusive in a VEVENT | RFC 5545 §3.6.1 grammar comment | Confirmed (primary doc) |
| 10 | A `TZID=` parameter must reference a VTIMEZONE component in the same file | RFC 5545 §3.2.19 | Confirmed (primary doc). Practical note: Google/Apple usually accept bare IANA TZIDs (third-party reports — **supported**, not confirmed); Outlook is stricter. Validator emits a warning, generator emits VTIMEZONE when `keep_tzid` is used. |
| 11 | Param values containing `:` `;` `,` must be double-quoted (e.g. `CN="Doe, Jane"`) | RFC 5545 §3.2 param-value grammar | Confirmed (primary doc) |
| 12 | Encoding is UTF-8; write without BOM | RFC 5545 §3.1.4 default charset UTF-8; BOM handling varies by client (third-party reports) | UTF-8: confirmed. No-BOM preference: supported |
| 13 | `METHOD:REQUEST`/`CANCEL` files are treated as scheduling messages and need ORGANIZER + ATTENDEE; for plain importable files omit METHOD (or use PUBLISH) | RFC 5546 (iTIP) semantics + widely documented Outlook behavior | Supported (primary doc for iTIP requirement; client behavior is third-party report) |
| 14 | Recurring events anchored in UTC drift across DST; use TZID + VTIMEZONE for recurrence in DST zones | Logical consequence of §3.3.5 + DST arithmetic | Confirmed by reasoning; widely corroborated |
| 15 | UIDs must be unique per event; reusing a UID makes clients treat the import as an update/overwrite | RFC 5545 §3.8.4.7 | Confirmed (primary doc) |
| 16 | MIME type `text/calendar; charset=utf-8` | RFC 5545 §8.1 / §3.1 | Confirmed (primary doc) |

## Known limits of this diligence (proof gaps)

- **No live client testing.** Rules about Outlook/Google/Apple behavior
  (parts of #10, #12, #13) rest on RFC text plus consistent third-party
  reports, not firsthand import tests. If a generated file still fails in
  a specific client, capture the exact client + version + error and test
  the file in that client — that's the narrowest next action.
- **VTIMEZONE generation** in `build_ics.py` emits year-bounded observances
  derived from `zoneinfo`, not full RRULE-based rules. Valid per RFC and
  fine for events within ±1 year of the event date; for recurrences far
  into the future, verify the target client honors it.
- **RRULE content** is only lightly validated (FREQ presence). Complex
  recurrence rules deserve their own check against RFC 5545 §3.3.10 if
  errors appear.
