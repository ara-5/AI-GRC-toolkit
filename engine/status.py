"""One list of everything that needs a person, across all companies.

`python grc.py status` prints it; the weekly workflow writes it to updates/STATUS.md and uses it as the
pull request description, so the weekly review starts from a to-do list instead of a pile of diffs.
"""
import json
from datetime import date, timedelta

from . import evidence as collector
from . import tracker
from . import watch as watcher
from .assess import assess, open_findings
from .facts import ROOT, load_company

SOON = 30                    # days ahead that count as "coming up"
HAND_CHECK_DAYS = 30         # sites that block scripts should be read by hand at least this often
TOKEN_WARN_DAYS = 21         # warn this long before the evidence token expires
REVIEW = ROOT / "testlab" / "human_review"


def _day(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def collect(knowledge, today, paths, output):
    """Return {"now": [...], "soon": [...], "routine": [...], "health": [...]} of plain sentences."""
    now, soon, routine, health = [], [], [], []

    queue = watcher.load_queue()
    if queue:
        drafts = sum(bool(i.get("triage")) for i in queue)
        now.append(f"{plural(len(queue), 'rule change')} to review: " + ", ".join(f"{i['name']} (since {i['detected']})" for i in queue)
                   + (f". {drafts} have a drafted first read." if drafts else ".") + " Run `python grc.py review`.")

    for path in paths:
        company = load_company(path, knowledge)
        name = company["company"]["name"]
        ev = collector.latest(path.stem, today) if company.get("evidence_sources") else None
        a = assess(company, knowledge, today, queue, ev, tracker.load(output / path.stem / "tracker.json"))
        found = open_findings(a)
        for x in a["acceptances"]:
            if x["expired"]:
                now.append(f"{name}: the risk acceptance for {x['finding']} {x['title']} ended on {x['expires']:%d %b %Y}, so the finding is open again. "
                           f"Renew it with a new approval and end date, or fix it.")
            elif x["expires"] <= today + timedelta(days=SOON):
                soon.append(f"{name}: the risk acceptance for {x['finding']} {x['title']} ends on {x['expires']:%d %b %Y} (approved by {x['by']})")
            if x["check"] and not x["expired"]:
                routine.append(f"{name}: {x['finding']}: {x['check']}")
        ops = [c for c in a["controls"] if c["applies"] and c.get("operation")]
        weak = [c for c in ops if c["operation"]["result"] in ("Sample too small", "Last test over 12 months old") or not c["operation"]["independent"]]
        if weak:
            routine.append(f"{name}: operating tests to redo: " + "; ".join(
                f"{c['id']} ({c['operation']['result'].lower() if c['operation']['result'] != 'Exceptions found' else 'exceptions found'}"
                + ("" if c["operation"]["independent"] else ", tested by its owner") + ")" for c in weak))
        late = [f for f in found if f["overdue"]]
        if late:
            now.append(f"{name}: {plural(len(late), 'overdue finding')}: " + "; ".join(f"{f['id']} {f['title']} (due {f['due']:%d %b}, {f['owner']})" for f in late))
        due = [f for f in found if not f["overdue"] and f["due"] <= today + timedelta(days=SOON)]
        if due:
            soon.append(f"{name}: due within {SOON} days: " + "; ".join(f"{f['id']} {f['title']} ({f['due']:%d %b}, {f['owner']})" for f in due))
        starts = sorted({(o["applies_from"], o["id"], o["title"]) for o in a["obligations"] if o["confirmed"] and 0 < o["days"] <= SOON * 2})
        if starts:
            soon.append(f"{name}: requirements starting within {SOON * 2} days: " + "; ".join(f"{t} {i} ({d:%d %b %Y})" for d, i, t in starts))
        if a["questions"]:
            n = len(a["questions"])
            routine.append(f"{name}: {plural(n, 'question')} would settle which laws apply. See the dashboard.")
        asks = a["requests"]
        late = [r for r in asks if r["overdue"]]
        if late:
            now.append(f"{name}: {plural(len(late), 'evidence request')} overdue, from {', '.join(sorted({r['owner'] for r in late}))}. "
                       f"Run: python grc.py requests {path.stem}")
        if len(asks) > len(late):
            routine.append(f"{name}: {plural(len(asks) - len(late), 'evidence request')} open, the next due "
                           f"{min(r['due'] for r in asks if not r['overdue']):%d %b %Y}. See output/{path.stem}/13_Evidence_Requests.md")
        stale = sorted({o["id"] for o in a["obligations"] if o["review"] == "Re-check due"})
        if stale:
            routine.append(f"{name}: {plural(len(stale), 'rule')} not re-checked for over 90 days: {', '.join(stale)}")

        if company.get("evidence_sources"):
            if not ev:
                now.append(f"{name}: no automated evidence yet. Run `python grc.py evidence {path.stem}`.")
            else:
                expires = _day(ev["collected"]) + timedelta(days=collector.MAX_AGE_DAYS)
                unread = [c["id"] for c in ev["checks"] if c["result"] == "not_checked"]
                if not ev["fresh"]:
                    now.append(f"{name}: automated evidence is {ev['age']} days old and no longer used. Collect it again.")
                elif expires <= today + timedelta(days=7):
                    soon.append(f"{name}: automated evidence goes stale on {expires:%d %b %Y}.")
                if unread:
                    now.append(f"{name}: the last evidence collection could not read {', '.join(unread)}. Check the token's permissions.")
                health.append(f"{name}: evidence collected {ev['collected'][:10]} ({plural(ev['age'], 'day')} ago), "
                              f"{sum(c['result'] == 'pass' for c in ev['checks'])} of {len(ev['checks'])} checks passed. File: {ev['file']}")
                for s in ev["sources"]:
                    end = _day(s.get("token_expires") or "")
                    if end and end <= today + timedelta(days=TOKEN_WARN_DAYS):
                        now.append(f"The evidence token for {s['target']} expires on {end:%d %b %Y}. Create a new one and update the GRC_EVIDENCE_TOKEN secret.")
                    elif end:
                        health.append(f"Evidence token for {s['target']} expires {end:%d %b %Y}.")

    checked = watcher.load_hand_checks()
    manual = [s for s in knowledge["sources"] if s["mode"] == "manual"]
    due_hand = [s for s in manual if (today - _day(checked.get(s["id"], {}).get("date", "1900-01-01"))).days > HAND_CHECK_DAYS]
    if due_hand:
        routine.append(f"{len(due_hand)} of {len(manual)} sites that block scripts have not been read by hand in {HAND_CHECK_DAYS} days: "
                       + ", ".join(s["id"] for s in due_hand) + ". After reading one, run `python grc.py checked <id> --note \"...\"`.")

    if not (REVIEW / "agreement.json").exists():
        routine.append("The blind human review of the test lab is not done: fill in testlab/human_review/review_sheet.xlsx, "
                       "then run `python -m testlab.human_review score`.")

    last = watcher.load_last_watch()
    if last:
        health.append(f"Official sources last checked {last['date']}: {last['checked']} checked, {len(last['failed'])} could not be read"
                      + (" (" + ", ".join(last["failed"]) + ")" if last["failed"] else "") + ".")
        if (today - _day(last["date"])).days > 8:
            now.append(f"Official sources have not been checked since {last['date']}. Run `python grc.py update`.")
    return {"now": now, "soon": soon, "routine": routine, "health": health}


def render(items, today):
    lines = [f"# What needs attention ({today:%d %B %Y})", ""]
    if not items["now"]:
        lines += ["Nothing needs action today.", ""]
    for title, key in (("Do now", "now"), ("Coming up", "soon"), ("Routine", "routine"), ("Health", "health")):
        if items[key]:
            lines += [f"## {title}", ""] + [f"- {x}" for x in items[key]] + [""]
    return "\n".join(lines)
