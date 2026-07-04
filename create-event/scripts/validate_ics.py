#!/usr/bin/env python3
"""
validate_ics.py — Strict byte-level validator for .ics files.

Why byte-level: lenient parsers (including Python's icalendar) happily accept
files that Outlook, Google Calendar, or Apple Calendar will reject — LF-only
line endings, missing UID/DTSTAMP, unfolded long lines. Parse success is NOT
proof of importability. This validator checks the raw bytes against RFC 5545
and known client quirks.

Usage:
    python3 validate_ics.py event.ics
Exit code 0 = no errors (warnings allowed). Nonzero = errors found.
"""
import re
import sys

errors: list[str] = []
warnings: list[str] = []
E = errors.append
W = warnings.append

TEXT_PROPS = {"SUMMARY", "DESCRIPTION", "LOCATION", "COMMENT", "CONTACT",
              "CATEGORIES", "RESOURCES", "TZNAME", "X-WR-CALNAME"}
UTC_DT = re.compile(r"^\d{8}T\d{6}Z$")
LOCAL_DT = re.compile(r"^\d{8}T\d{6}$")
DATE_ONLY = re.compile(r"^\d{8}$")


def main(path: str) -> int:
    raw = open(path, "rb").read()

    # ---- 1. Encoding ----
    if raw.startswith(b"\xef\xbb\xbf"):
        W("UTF-8 BOM present. Most clients tolerate it, but it is nonstandard; "
          "write UTF-8 without BOM.")
        raw = raw[3:]
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as ex:
        E(f"File is not valid UTF-8: {ex}")
        return report()

    # ---- 2. Line endings: every break must be CRLF (RFC 5545 §3.1) ----
    bare_lf = raw.replace(b"\r\n", b"").count(b"\n")
    bare_cr = raw.replace(b"\r\n", b"").count(b"\r")
    if bare_lf:
        E(f"{bare_lf} bare LF line ending(s). RFC 5545 requires CRLF (\\r\\n). "
          "This is the single most common cause of Outlook import failures.")
    if bare_cr:
        E(f"{bare_cr} bare CR character(s). Use CRLF.")
    if not raw.endswith(b"\r\n"):
        W("File does not end with CRLF.")

    physical = raw.split(b"\r\n")
    if bare_lf or bare_cr:
        # Line-ending error already recorded above; re-split leniently so the
        # remaining checks can still diagnose content-level problems.
        physical = re.split(rb"\r\n|\n|\r", raw)
    if physical and physical[-1] == b"":
        physical.pop()

    # ---- 3. Line length: <=75 octets excluding CRLF (RFC 5545 §3.1) ----
    for i, line in enumerate(physical, 1):
        if len(line) > 75:
            E(f"Line {i} is {len(line)} octets (max 75). Fold it: insert CRLF + "
              f"single space. Starts: {line[:40].decode('utf-8', 'replace')!r}")

    # ---- 4. Unfold into logical lines ----
    logical: list[str] = []
    for line in physical:
        text = line.decode("utf-8")
        if text[:1] in (" ", "\t"):
            if not logical:
                E("File begins with a continuation line (space/tab).")
            else:
                logical[-1] += text[1:]
        else:
            logical.append(text)

    # ---- 5. Structure ----
    if not logical or logical[0] != "BEGIN:VCALENDAR":
        E("First line must be exactly 'BEGIN:VCALENDAR'.")
    if not logical or logical[-1] != "END:VCALENDAR":
        E("Last line must be exactly 'END:VCALENDAR'.")
    stack: list[str] = []
    for ln in logical:
        if ln.startswith("BEGIN:"):
            stack.append(ln[6:])
        elif ln.startswith("END:"):
            comp = ln[4:]
            if not stack:
                E(f"END:{comp} without matching BEGIN.")
            elif stack[-1] != comp:
                E(f"Mismatched END:{comp}; expected END:{stack[-1]}.")
            else:
                stack.pop()
    for comp in stack:
        E(f"BEGIN:{comp} never closed.")

    # ---- 6. Parse properties per component ----
    def parse(ln: str):
        m = re.match(r"^([A-Za-z0-9-]+)((?:;[^:]*)?):(.*)$", ln)
        if not m:
            return None
        name, params_raw, value = m.group(1).upper(), m.group(2), m.group(3)
        params = {}
        if params_raw:
            for piece in re.findall(r';([A-Za-z0-9-]+)=("[^"]*"|[^;:]*)', params_raw):
                params[piece[0].upper()] = piece[1].strip('"')
        return name, params, value

    cal_props: list = []
    events: list[list] = []
    timezones: list[str] = []
    cur: list | None = None
    depth_in_event = 0
    for ln in logical:
        if ln == "BEGIN:VEVENT":
            cur = []
            depth_in_event = 1
            continue
        if cur is not None:
            if ln.startswith("BEGIN:"):
                depth_in_event += 1
            elif ln.startswith("END:"):
                depth_in_event -= 1
                if depth_in_event == 0:
                    if ln != "END:VEVENT":
                        E(f"VEVENT closed by {ln!r} instead of END:VEVENT.")
                    events.append(cur)
                    cur = None
                    continue
            cur.append(ln)
            continue
        if ln.startswith("BEGIN:VTIMEZONE"):
            timezones.append("")
            continue
        if timezones and not timezones[-1] and ln.startswith("TZID"):
            p = parse(ln)
            if p:
                timezones[-1] = p[2]
            continue
        p = parse(ln)
        if p:
            cal_props.append(p)
        elif not ln.startswith(("BEGIN:", "END:")) and ln.strip():
            E(f"Malformed content line (no NAME:value shape): {ln[:60]!r}")

    # ---- 7. Calendar-level required props (RFC 5545 §3.6) ----
    names = [p[0] for p in cal_props]
    for required in ("VERSION", "PRODID"):
        n = names.count(required)
        if n == 0:
            E(f"{required} missing at VCALENDAR level (REQUIRED).")
        elif n > 1:
            E(f"{required} appears {n} times (MUST NOT occur more than once).")
    for p in cal_props:
        if p[0] == "VERSION" and p[2] != "2.0":
            E(f"VERSION must be 2.0, got {p[2]!r}.")
    method = next((p[2].upper() for p in cal_props if p[0] == "METHOD"), None)

    if not events:
        W("No VEVENT components found.")

    # ---- 8. Per-event checks ----
    seen_uids: set[str] = set()
    for idx, ev_lines in enumerate(events, 1):
        props = [p for p in (parse(l) for l in ev_lines) if p]
        pnames = [p[0] for p in props]
        tag = f"VEVENT #{idx}"

        for required in ("UID", "DTSTAMP"):
            n = pnames.count(required)
            if n == 0:
                E(f"{tag}: {required} missing (REQUIRED by RFC 5545 §3.6.1; "
                  "Outlook and Google can silently drop events without it).")
            elif n > 1:
                E(f"{tag}: {required} appears {n} times (max once).")
        if "DTSTART" not in pnames and method is None:
            E(f"{tag}: DTSTART missing (REQUIRED when calendar has no METHOD).")

        uid = next((p[2] for p in props if p[0] == "UID"), None)
        if uid:
            if uid in seen_uids:
                E(f"{tag}: duplicate UID {uid!r} — each event needs a unique UID.")
            seen_uids.add(uid)

        for p in props:
            name, params, value = p
            if name in ("DTSTART", "DTEND", "DTSTAMP", "RECURRENCE-ID",
                        "EXDATE", "RDATE"):
                vals = value.split(",") if name in ("EXDATE", "RDATE") else [value]
                for v in vals:
                    is_date = params.get("VALUE") == "DATE"
                    if is_date:
                        if not DATE_ONLY.match(v):
                            E(f"{tag}: {name};VALUE=DATE value {v!r} must be "
                              "YYYYMMDD with no time part.")
                    elif "TZID" in params:
                        if not LOCAL_DT.match(v):
                            E(f"{tag}: {name} with TZID must be local form "
                              f"YYYYMMDDTHHMMSS (no Z), got {v!r}.")
                    elif not (UTC_DT.match(v) or LOCAL_DT.match(v)):
                        E(f"{tag}: {name} value {v!r} is not a valid iCalendar "
                          "date-time (YYYYMMDDTHHMMSSZ or YYYYMMDDTHHMMSS).")
                if name == "DTSTAMP" and not UTC_DT.match(value):
                    E(f"{tag}: DTSTAMP must be UTC with Z suffix, got {value!r}.")
                tzid = params.get("TZID")
                if tzid and tzid not in timezones:
                    W(f"{tag}: {name} references TZID={tzid} but no matching "
                      "VTIMEZONE block exists. RFC 5545 requires one; Google/"
                      "Apple usually accept bare IANA names, Outlook may not.")
            if name in TEXT_PROPS:
                unescaped = re.search(r"(?<!\\)(?:\\\\)*([;])", value)
                # CATEGORIES legitimately uses unescaped commas as separators
                if name != "CATEGORIES":
                    bad_comma = re.search(r"(?<!\\)(?:\\\\)*(,)", value)
                    if bad_comma:
                        E(f"{tag}: unescaped comma in {name}. Escape as '\\,' "
                          f"— many parsers truncate the value at the comma. "
                          f"Value: {value[:60]!r}")
                if unescaped:
                    E(f"{tag}: unescaped semicolon in {name}. Escape as '\\;'. "
                      f"Value: {value[:60]!r}")

        # All-day sanity: DTEND is exclusive
        ds = next((p for p in props if p[0] == "DTSTART"), None)
        de = next((p for p in props if p[0] == "DTEND"), None)
        if ds and ds[1].get("VALUE") == "DATE":
            if de is None:
                W(f"{tag}: all-day event without DTEND — defaults to one day; "
                  "fine per RFC, but be explicit if multi-day was intended.")
            elif de[1].get("VALUE") != "DATE":
                E(f"{tag}: DTSTART is VALUE=DATE but DTEND is not — both must "
                  "match.")
            elif de[2] <= ds[2]:
                E(f"{tag}: all-day DTEND ({de[2]}) must be the day AFTER the "
                  f"last day (DTEND is exclusive). Same-day DTEND makes a "
                  "zero-length event some clients refuse.")
        if ds and de and ds[1].get("VALUE") != "DATE" \
                and UTC_DT.match(ds[2]) and UTC_DT.match(de[2]) and de[2] <= ds[2]:
            E(f"{tag}: DTEND ({de[2]}) is not after DTSTART ({ds[2]}).")
        if "DTEND" in pnames and "DURATION" in pnames:
            E(f"{tag}: DTEND and DURATION are mutually exclusive — use one.")

        if "RRULE" in pnames:
            rr = next(p[2] for p in props if p[0] == "RRULE")
            if "FREQ=" not in rr.upper():
                E(f"{tag}: RRULE missing FREQ part: {rr!r}")
            if ds and UTC_DT.match(ds[2]):
                W(f"{tag}: recurring event anchored in UTC will drift one hour "
                  "across DST changes for local attendees. Prefer TZID + "
                  "VTIMEZONE for recurring events.")

    # ---- 9. METHOD semantics (Outlook behavior) ----
    if method in ("REQUEST", "CANCEL"):
        for idx, ev_lines in enumerate(events, 1):
            pnames = [p[0] for p in (parse(l) for l in ev_lines) if p]
            if "ORGANIZER" not in pnames or "ATTENDEE" not in pnames:
                E(f"METHOD:{method} requires ORGANIZER and ATTENDEE in every "
                  f"event; VEVENT #{idx} lacks them. Outlook shows 'meeting "
                  "is not valid' otherwise. For plain importable files, omit "
                  "METHOD entirely or use METHOD:PUBLISH.")

    # ---- 10. Round-trip parse if icalendar is installed (extra signal) ----
    try:
        from icalendar import Calendar
        Calendar.from_ical(raw)
    except ImportError:
        pass
    except Exception as ex:
        E(f"icalendar library failed to parse the file: {ex}")

    return report()


def report() -> int:
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR:   {e}")
    if errors:
        print(f"\nFAILED: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1
    print(f"\nOK: 0 errors, {len(warnings)} warning(s). "
          "File meets RFC 5545 byte-level requirements.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 validate_ics.py <file.ics>")
    sys.exit(main(sys.argv[1]))
