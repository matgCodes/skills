#!/usr/bin/env python3
"""
build_ics.py — Generate RFC 5545-compliant .ics files from a JSON event spec.

Why this script exists: hand-writing raw ICS text is the #1 source of
formatting errors (wrong line endings, unfolded long lines, unescaped
commas). This script handles those mechanically so they can never be wrong.

Usage:
    python3 build_ics.py spec.json -o event.ics

JSON spec format (single event object, or {"events": [...], "calendar_name": "..."}):
{
  "summary": "Team Lunch",                  // REQUIRED
  "start": "2026-06-15T12:00:00",           // REQUIRED. ISO 8601. See timezone rules below.
  "end": "2026-06-15T13:00:00",             // or "duration_minutes": 60
  "timezone": "America/New_York",           // IANA tz. Omit or "UTC" => UTC mode.
  "floating": false,                        // true => local wall-clock time, no zone
  "all_day": false,                         // true => start/end are dates "2026-06-15"
  "description": "Bring slides, notes; etc.",  // escaping handled automatically
  "location": "Cafe Roma, 5th Ave",
  "url": "https://example.com/meeting",
  "organizer": {"name": "Ana", "email": "ana@example.com"},
  "attendees": [{"name": "Bo", "email": "bo@example.com"}],
  "alarm_minutes_before": 15,
  "rrule": "FREQ=WEEKLY;BYDAY=MO",          // pass-through, validated lightly
  "status": "CONFIRMED",                    // CONFIRMED | TENTATIVE | CANCELLED
  "uid": "custom-uid@yourdomain"            // auto-generated if omitted
}

Timezone behavior (in order of interoperability):
  1. Default / "timezone": "UTC"  -> datetimes emitted as UTC with Z suffix. Most portable.
  2. "timezone": "<IANA name>"    -> local time converted to UTC and emitted with Z,
                                     UNLESS "keep_tzid": true, in which case a TZID
                                     parameter + generated VTIMEZONE block are emitted
                                     (needed for recurring events that must follow DST).
  3. "floating": true             -> naive local time, no zone (rings at wall-clock time
                                     wherever the user is). Use sparingly.
  4. "all_day": true              -> VALUE=DATE. DTEND is EXCLUSIVE: a 1-day event on
                                     June 15 gets DTEND June 16. The script does this
                                     for you if you give an inclusive "end_inclusive".
"""
import argparse
import json
import sys
import uuid
from datetime import datetime, date, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

CRLF = "\r\n"


# ---------------------------------------------------------------- escaping
def escape_text(value: str) -> str:
    """RFC 5545 §3.3.11: escape backslash, semicolon, comma; newline -> \\n.
    Colons do NOT need escaping in TEXT values."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


# ---------------------------------------------------------------- folding
def fold(line: str) -> str:
    """RFC 5545 §3.1: lines SHOULD NOT exceed 75 octets (excluding CRLF).
    Fold with CRLF + single SPACE. Split on octets, never mid-UTF-8-char."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out = []
    chunk = b""
    limit = 75  # first line: 75 octets; continuations: 74 + leading space = 75
    for ch in line:
        b = ch.encode("utf-8")
        if len(chunk) + len(b) > limit:
            out.append(chunk.decode("utf-8"))
            chunk = b
            limit = 74  # continuation lines lose one octet to the leading space
        else:
            chunk += b
    if chunk:
        out.append(chunk.decode("utf-8"))
    return (CRLF + " ").join(out)


def prop(name: str, value: str, params: dict | None = None) -> str:
    p = ""
    if params:
        p = "".join(f";{k}={v}" for k, v in params.items())
    return fold(f"{name}{p}:{value}")


# ---------------------------------------------------------------- datetimes
def fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def fmt_local(dt: datetime) -> str:
    return dt.strftime("%Y%m%dT%H%M%S")


def fmt_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def parse_dt(s: str, tzname: str | None):
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None and tzname and tzname.upper() != "UTC":
        if ZoneInfo is None:
            sys.exit("ERROR: zoneinfo unavailable; cannot apply timezone " + tzname)
        dt = dt.replace(tzinfo=ZoneInfo(tzname))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------------------------------------------------------- VTIMEZONE
def build_vtimezone(tzname: str, around: datetime) -> list[str]:
    """Generate a minimal valid VTIMEZONE for the event's year.
    Emits STANDARD/DAYLIGHT observances derived from real zoneinfo transitions
    in [year-1, year+1]. Valid per RFC 5545 (at least one observance required)."""
    tz = ZoneInfo(tzname)
    lines = ["BEGIN:VTIMEZONE", prop("TZID", tzname)]
    year = around.year
    # Find transitions by scanning UTC offsets day by day across 3 years.
    observances = []
    prev_off = None
    t = datetime(year - 1, 1, 1, tzinfo=timezone.utc)
    end = datetime(year + 2, 1, 1, tzinfo=timezone.utc)
    while t < end:
        off = t.astimezone(tz).utcoffset()
        if prev_off is not None and off != prev_off:
            # binary-search the exact hour of transition within the day
            lo, hi = t - timedelta(days=1), t
            while hi - lo > timedelta(minutes=1):
                mid = lo + (hi - lo) / 2
                if mid.astimezone(tz).utcoffset() == prev_off:
                    lo = mid
                else:
                    hi = mid
            local = hi.astimezone(tz)
            # Snap to the minute boundary (transitions occur on exact minutes)
            if local.second or local.microsecond:
                local = (local + timedelta(minutes=1)).replace(second=0, microsecond=0) \
                    if local.second >= 30 else local.replace(second=0, microsecond=0)
            observances.append((local, prev_off, off))
        prev_off = off
        t += timedelta(days=1)

    def offstr(td: timedelta) -> str:
        total = int(td.total_seconds())
        sign = "+" if total >= 0 else "-"
        total = abs(total)
        return f"{sign}{total // 3600:02d}{(total % 3600) // 60:02d}"

    if not observances:
        # Zone with no DST: single STANDARD observance.
        off = around.astimezone(tz).utcoffset()
        name = around.astimezone(tz).tzname() or tzname
        lines += [
            "BEGIN:STANDARD",
            prop("DTSTART", "19700101T000000"),
            prop("TZOFFSETFROM", offstr(off)),
            prop("TZOFFSETTO", offstr(off)),
            prop("TZNAME", escape_text(name)),
            "END:STANDARD",
        ]
    else:
        for local, off_from, off_to in observances:
            kind = "DAYLIGHT" if off_to > off_from else "STANDARD"
            name = local.tzname() or tzname
            lines += [
                f"BEGIN:{kind}",
                prop("DTSTART", fmt_local(local.replace(tzinfo=None))),
                prop("TZOFFSETFROM", offstr(off_from)),
                prop("TZOFFSETTO", offstr(off_to)),
                prop("TZNAME", escape_text(name)),
                f"END:{kind}",
            ]
    lines.append("END:VTIMEZONE")
    return lines


# ---------------------------------------------------------------- events
def build_event(ev: dict, now_utc: datetime) -> tuple[list[str], str | None]:
    """Returns (lines, tzid_used)."""
    if "summary" not in ev or "start" not in ev:
        sys.exit("ERROR: each event requires 'summary' and 'start'")
    lines = ["BEGIN:VEVENT"]
    uid = ev.get("uid") or f"{uuid.uuid4()}@ics-creator"
    lines.append(prop("UID", uid))
    lines.append(prop("DTSTAMP", fmt_utc(now_utc)))

    tzname = ev.get("timezone")
    keep_tzid = bool(ev.get("keep_tzid"))
    tzid_used = None

    if ev.get("all_day"):
        d0 = date.fromisoformat(ev["start"][:10])
        lines.append(prop("DTSTART", fmt_date(d0), {"VALUE": "DATE"}))
        if "end_inclusive" in ev:
            d1 = date.fromisoformat(ev["end_inclusive"][:10]) + timedelta(days=1)
        elif "end" in ev:
            d1 = date.fromisoformat(ev["end"][:10])  # caller supplies exclusive end
        else:
            d1 = d0 + timedelta(days=1)  # single-day event
        if d1 <= d0:
            sys.exit("ERROR: all-day DTEND must be after DTSTART (DTEND is exclusive)")
        lines.append(prop("DTEND", fmt_date(d1), {"VALUE": "DATE"}))
    elif ev.get("floating"):
        s = datetime.fromisoformat(ev["start"])
        lines.append(prop("DTSTART", fmt_local(s)))
        e = (datetime.fromisoformat(ev["end"]) if "end" in ev
             else s + timedelta(minutes=ev.get("duration_minutes", 60)))
        lines.append(prop("DTEND", fmt_local(e)))
    else:
        s = parse_dt(ev["start"], tzname)
        e = (parse_dt(ev["end"], tzname) if "end" in ev
             else s + timedelta(minutes=ev.get("duration_minutes", 60)))
        if e <= s:
            sys.exit("ERROR: end must be after start")
        if keep_tzid and tzname and tzname.upper() != "UTC":
            tzid_used = tzname
            lines.append(prop("DTSTART", fmt_local(s.replace(tzinfo=None)), {"TZID": tzname}))
            lines.append(prop("DTEND", fmt_local(e.replace(tzinfo=None)), {"TZID": tzname}))
        else:
            lines.append(prop("DTSTART", fmt_utc(s)))
            lines.append(prop("DTEND", fmt_utc(e)))

    lines.append(prop("SUMMARY", escape_text(ev["summary"])))
    for key, name in (("description", "DESCRIPTION"), ("location", "LOCATION")):
        if ev.get(key):
            lines.append(prop(name, escape_text(ev[key])))
    if ev.get("url"):
        lines.append(prop("URL", ev["url"]))  # URI value type: no text escaping
    if ev.get("status"):
        st = ev["status"].upper()
        if st not in ("CONFIRMED", "TENTATIVE", "CANCELLED"):
            sys.exit(f"ERROR: invalid status {st}")
        lines.append(prop("STATUS", st))
    if ev.get("rrule"):
        r = ev["rrule"].upper()
        if not r.startswith("FREQ="):
            sys.exit("ERROR: RRULE must start with FREQ=")
        if ev.get("keep_tzid") is False and tzname and tzname.upper() != "UTC":
            print("WARNING: recurring event stored in UTC will drift across DST "
                  "changes. Set keep_tzid:true to anchor it to local time.",
                  file=sys.stderr)
        lines.append(prop("RRULE", r))
    org = ev.get("organizer")
    if org:
        lines.append(prop("ORGANIZER", f"mailto:{org['email']}",
                          {"CN": quote_param(org.get("name", org["email"]))}))
    for att in ev.get("attendees", []):
        lines.append(prop("ATTENDEE", f"mailto:{att['email']}",
                          {"CN": quote_param(att.get("name", att["email"])),
                           "RSVP": "TRUE"}))
    if ev.get("alarm_minutes_before") is not None:
        m = int(ev["alarm_minutes_before"])
        lines += [
            "BEGIN:VALARM",
            prop("ACTION", "DISPLAY"),
            prop("DESCRIPTION", escape_text(ev["summary"])),
            prop("TRIGGER", f"-PT{m}M"),
            "END:VALARM",
        ]
    lines.append("END:VEVENT")
    return lines, tzid_used


def quote_param(v: str) -> str:
    """Param values containing : ; , must be double-quoted (RFC 5545 §3.2)."""
    if any(c in v for c in ':;,'):
        return '"' + v.replace('"', "") + '"'
    return v


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", help="JSON spec file (or '-' for stdin)")
    ap.add_argument("-o", "--output", required=True, help="output .ics path")
    args = ap.parse_args()

    raw = sys.stdin.read() if args.spec == "-" else open(args.spec).read()
    data = json.loads(raw)
    events = data["events"] if "events" in data else [data]
    now_utc = datetime.now(timezone.utc)

    body: list[str] = []
    tzids: dict[str, datetime] = {}
    for ev in events:
        ev_lines, tzid = build_event(ev, now_utc)
        body += ev_lines
        if tzid:
            tzids[tzid] = parse_dt(ev["start"], tzid)

    lines = ["BEGIN:VCALENDAR",
             prop("VERSION", "2.0"),
             prop("PRODID", "-//ics-creator//Claude Skill//EN"),
             prop("CALSCALE", "GREGORIAN")]
    if data.get("calendar_name"):
        lines.append(prop("X-WR-CALNAME", escape_text(data["calendar_name"])))
    if data.get("method"):
        m = data["method"].upper()
        if m in ("REQUEST", "CANCEL"):
            has_org = any(e.get("organizer") for e in events)
            has_att = any(e.get("attendees") for e in events)
            if not (has_org and has_att):
                sys.exit(f"ERROR: METHOD:{m} requires organizer AND attendees on events")
        lines.append(prop("METHOD", m))
    # VTIMEZONE blocks must precede the events that reference them.
    for tzid, around in tzids.items():
        lines += build_vtimezone(tzid, around)
    lines += body
    lines.append("END:VCALENDAR")

    content = CRLF.join(lines) + CRLF
    with open(args.output, "wb") as f:
        f.write(content.encode("utf-8"))  # UTF-8, no BOM
    print(f"Wrote {args.output} ({len(events)} event(s)). "
          f"Now run validate_ics.py on it.")


if __name__ == "__main__":
    main()
