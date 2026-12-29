"""Keep each finding's history between builds.

Without it a due date would be "build date + N days" and move forward every week, so nothing would
ever become overdue. The tracker remembers when a finding was first raised and when, and why, it
closed. It lives next to the reports (output/<company>/tracker.json) and is committed with them.
"""
import json
from datetime import date

CLOSED_STATUSES = ("Closed", "Risk accepted")


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(path, history):
    path.write_text(json.dumps(history, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def opened(history, fid, today):
    """The date the current, still-open episode of a finding started. A new or reopened finding starts today."""
    h = history.get(fid)
    return date.fromisoformat(h["opened"]) if h and not h.get("closed") else today


def update(history, a):
    """Return (new history, events). Events are plain sentences for CHANGES.md."""
    today = a["today"].isoformat()
    out, events = {k: dict(v) for k, v in history.items()}, []
    controls = {c["id"]: c for c in a["controls"]}
    ev = a.get("evidence") or {}
    for f in a["findings"]:
        h = out.get(f["id"])
        done = f["status"] in CLOSED_STATUSES
        if h and h.get("closed") and done:              # still closed by management
            h["title"], h["severity"] = f["title"], f["severity"]
            continue
        if h is None or h.get("closed"):
            again = bool(h)
            out[f["id"]] = {"title": f["title"], "opened": today, "closed": None, "how": "", "severity": f["severity"],
                            "reopened": (h or {}).get("reopened", 0) + again}
            lapsed = f.get("acceptance") or {}
            why = f": the risk acceptance by {lapsed['by']} expired on {lapsed['expires']:%d %b %Y}" if lapsed.get("expired") and again else ""
            events.append(f"Finding {f['id']} ({f['title']}) {'reopened' if again else 'opened'}{why}, due {f['due']:%d %b %Y}")
            h = out[f["id"]]
        h["title"], h["severity"] = f["title"], f["severity"]
        if done:
            h["closed"], h["how"] = today, f"Marked {f['status'].lower()} in the company file" + (f": {f['note']}" if f["note"] else "") + (
                f" (approved by {f['acceptance']['by']} on {f['acceptance']['on']:%d %b %Y}, until {f['acceptance']['expires']:%d %b %Y})"
                if f.get("acceptance") else "")
            events.append(f"Finding {f['id']} ({f['title']}) closed: {h['how']}")
    raised = {f["id"] for f in a["findings"]}
    for fid, h in out.items():
        if fid in raised or h.get("closed") or fid.startswith("REQ-"):
            continue
        c = controls.get("CTL-" + fid[-2:], {})
        passed = [x["id"] for x in c.get("checks", []) if x["result"] == "pass"]
        how = "No longer raised: the control is now met"
        if passed and ev.get("file"):
            how += f". Automated checks {', '.join(passed)} passed in {ev['file']}"
        h["closed"], h["how"] = today, how
        events.append(f"Finding {fid} ({h['title']}) closed: {how}")
    return out, events + requests(out, a, today)


def requests(out, a, today):
    """Track evidence requests in the same file (ids REQ-xx). A request closes when the evidence it asked for is on file."""
    opened, closed = [], []
    asked = {r["id"]: r for r in a.get("requests", [])}
    for rid, r in asked.items():
        h = out.get(rid)
        if h is None or h.get("closed"):
            out[rid] = {"title": r["title"], "opened": today, "closed": None, "how": "", "severity": "Request",
                        "reopened": (h or {}).get("reopened", 0) + bool(h), "owner": r["owner"]}
            opened.append(f"{rid} ({r['owner']}, due {r['due']:%d %b %Y})")
        out[rid].update(title=r["title"], owner=r["owner"])
    for rid, h in out.items():
        if rid.startswith("REQ-") and rid not in asked and not h.get("closed"):
            h["closed"], h["how"] = today, "Evidence on file and current"
            closed.append(rid)
    events = []
    if opened:
        word = "request" if len(opened) == 1 else "requests"
        events.append(f"{len(opened)} evidence {word} raised: " + "; ".join(opened) if len(opened) <= 5 else
                      f"{len(opened)} evidence requests raised, listed in 13_Evidence_Requests.md")
    if closed:
        events.append(f"Evidence received, {'request' if len(closed) == 1 else 'requests'} closed: {', '.join(closed)}")
    return events
