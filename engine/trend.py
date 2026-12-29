"""Headline figures over time, one point per build day, kept in output/<company>/trend.json.

A point is added only when a build writes new reports, so a quiet week adds nothing. The first time a
company has no trend file, earlier points are read back from the committed state.json files in git.
"""
import json
import subprocess
from datetime import date

from . import money

OPEN = ("Open", "In progress")
METRICS = [("open", "Open findings", "count"), ("serious", "High or Critical findings", "count"),
           ("met", "Requirements met", "share"), ("risks", "Risks rated High or Critical after controls", "count"),
           ("loss", "Estimated yearly loss after controls", "money")]


def point(a):
    confirmed = [o for o in a["obligations"] if o["confirmed"]]
    found = [f for f in a["findings"] if f["status"] in OPEN]
    active = [c["score"] for c in a["controls"] if c["applies"]]
    return {"date": a["today"].isoformat(), "open": len(found), "serious": sum(f["severity"] in ("Critical", "High") for f in found),
            "overdue": sum(f["overdue"] for f in found), "met": round(sum(o["gap"] == "Met" for o in confirmed) / len(confirmed), 4) if confirmed else None,
            "risks": sum(r["rating"] in ("Critical", "High") for r in a["risks"]), "score": round(sum(active) / len(active), 4) if active else None,
            "loss": round(money.of(a)["after"], -2), "requests": len(a.get("requests", [])), "currency": money.of(a)["currency"]}


def from_snapshot(snap):
    """The same figures, as far as an older state.json can give them."""
    rules = [v for v in snap.get("rules", {}).values() if v[1] == "Applies"]
    found = [v for v in snap.get("findings", {}).values() if v[2] in OPEN]
    return {"date": snap["built"], "open": len(found), "serious": sum(v[1] in ("Critical", "High") for v in found),
            "met": round(sum(v[3] == "Met" for v in rules) / len(rules), 4) if rules else None,
            "risks": sum(v[1] in ("Critical", "High") for v in snap.get("risks", {}).values())}


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def add(points, p):
    """One point per day: a later build on the same day replaces the earlier one."""
    return sorted([x for x in points if x["date"] != p["date"]] + [p], key=lambda x: x["date"])


def save(path, points):
    path.write_text(json.dumps(points, indent=1) + "\n", encoding="utf-8", newline="\n")


def from_git(root, state):
    """Points from every committed version of a state.json. Empty if git or the history is not there."""
    try:
        rel = state.resolve().relative_to(root.resolve()).as_posix()
        log = subprocess.run(["git", "log", "--format=%H", "--", rel], cwd=root, capture_output=True, text=True, timeout=60)
        points = []
        for commit in reversed(log.stdout.split()) if log.returncode == 0 else []:
            shown = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60)
            if shown.returncode == 0:
                points = add(points, from_snapshot(json.loads(shown.stdout)))
        return points
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def change(points, key, kind):
    """Plain words for the change from the first point to the last, or '' if there is nothing to compare."""
    have = [p for p in points if p.get(key) is not None]
    if len(have) < 2:
        return ""
    first, last = have[0][key], have[-1][key]
    since = date.fromisoformat(have[0]["date"]).strftime("%d %b %Y")
    if first == last:
        return f"no change since {since}"
    if kind == "share":
        return f"{'up' if last > first else 'down'} {abs(last - first) * 100:.0f} points since {since}"
    if kind == "money":
        return f"{'up' if last > first else 'down'} {money.money(abs(last - first), have[-1].get('currency', ''))} since {since}"
    return f"{'up' if last > first else 'down'} {abs(last - first)} since {since}"
