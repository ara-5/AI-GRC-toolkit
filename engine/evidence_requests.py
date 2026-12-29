"""Evidence requests, grouped by owner, ready to paste into an email or a ticket.

The requests come from assess(): a control in place but without evidence, with undated evidence,
or with evidence that is over 12 months old or will be within 60 days.
"""
NAME = "13_Evidence_Requests.md"
WHY = {"missing": "No evidence on file", "undated": "Evidence has no date", "expired": "Evidence over 12 months old",
       "expiring": "Evidence runs out soon", "unknown": "Control status not known"}


def render(a, owner=None):
    name, today = a["company"]["company"]["name"], a["today"]
    asks = [r for r in a["requests"] if not owner or owner.lower() in r["owner"].lower()]
    lines = [f"# Evidence requests: {name}", "",
             f"Built {today:%d %B %Y}. {len(asks)} open, {sum(r['overdue'] for r in asks)} overdue. "
             "A request closes by itself when the company file records current, dated evidence for the control.", ""]
    if not asks:
        lines.append("Nothing to ask for: every control in place has current, dated evidence.")
    by_owner = {}
    for r in asks:
        by_owner.setdefault(r["owner"], []).append(r)
    for who, items in by_owner.items():
        lines += [f"## {who}", "", "Please send the following by the dates shown. Reply with a link or file name for each.", ""]
        for r in items:
            when = (f"**overdue since {r['due']:%d %b %Y}**" if r["overdue"] else f"due {r['due']:%d %b %Y} ({r['days_left']} days)")
            lines.append(f"- **{r['id']} {r['control']} {r['title']}**, {when}. {WHY[r['state']]}. {r['ask'].rstrip('.')}.")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write(a, path):
    path.write_text(render(a), encoding="utf-8", newline="\n")
    return path.name
