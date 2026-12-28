"""Write the dates that matter as a calendar file (iCalendar, RFC 5545) that Outlook, Google and Apple Calendar can subscribe to.

One file per company: when each applicable requirement starts, when each open finding is due, and when the
automated evidence goes stale. Event ids stay the same between builds, so a subscribed calendar updates in place.
"""
from datetime import date, timedelta

from .assess import open_findings
from .evidence import MAX_AGE_DAYS

NAME = "11_AI_Deadlines.ics"


def _text(value):
    return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """Lines longer than 75 octets continue on the next line after a space (RFC 5545 section 3.1)."""
    raw, out = line.encode("utf-8"), []
    while len(raw) > 75:
        cut = 75 if not out else 74
        while (raw[cut] & 0xC0) == 0x80:          # never split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode("utf-8"))
        raw = raw[cut:]
    out.append(raw.decode("utf-8"))
    return "\r\n ".join(out)


def events(a):
    """(uid, day, summary, description) for every dated item."""
    slug, out = a["company"]["slug"], []
    starts = {}
    for o in a["obligations"]:
        if o["confirmed"] and o["applies_from"] >= a["today"] - timedelta(days=365):
            starts.setdefault((o["id"], o["applies_from"]), []).append(o)
    for (oid, day), rows in sorted(starts.items(), key=lambda kv: kv[0][1]):
        o = rows[0]
        out.append((f"{slug}-rule-{oid}", day, f"Starts: {o['title']} ({oid})",
                    f"{o['instrument']} {o['citation']}. Systems: {', '.join(r['system'] for r in rows)}. Gap today: {o['gap']}. Source: {o['source']}"))
    for f in open_findings(a):
        out.append((f"{slug}-finding-{f['id']}", f["due"], f"Due: {f['id']} {f['title']} ({f['severity']})",
                    f"Owner: {f['owner']}. Action: {f['action']} First found {f['opened']:%d %B %Y}."))
    ev = a.get("evidence")
    if ev:
        stale = date.fromisoformat(ev["collected"][:10]) + timedelta(days=MAX_AGE_DAYS)
        out.append((f"{slug}-evidence-stale", stale, "Automated evidence goes stale",
                    f"Collect again before this date: python grc.py evidence {slug}. Last collection: {ev['file']}"))
    return out


def build_calendar(a, path):
    stamp = f"{a['today']:%Y%m%d}T000000Z"            # the build date, so an unchanged build writes the same bytes
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AI GRC toolkit//Deadlines//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{_text(a['company']['company']['name'])} AI governance deadlines"]
    for uid, day, summary, description in events(a):
        lines += ["BEGIN:VEVENT", f"UID:{uid}@ai-grc-toolkit", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}", f"SUMMARY:{_text(summary)}", f"DESCRIPTION:{_text(description)}",
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    path.write_bytes(("\r\n".join(_fold(x) for x in lines) + "\r\n").encode("utf-8"))
    return path.name
