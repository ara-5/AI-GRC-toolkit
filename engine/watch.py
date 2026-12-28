"""Check official pages for changes and queue them for human review.

The tool never rewrites a legal rule by itself. It detects a change, shows what changed, and marks
the linked rules "Source changed" in every report until a person reviews and accepts it.
"""
import difflib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .facts import KNOWLEDGE, ROOT

SNAPSHOTS = KNOWLEDGE / "snapshots"
UPDATES = ROOT / "updates"
QUEUE = UPDATES / "queue.json"
LAST_WATCH = UPDATES / "last_watch.json"
HAND_CHECKS = KNOWLEDGE / "hand_checks.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; grc-rule-watch/1.0)"}
MIN_TEXT = 200                 # shorter pages are treated as blocked or broken, not as a change


def extract(body, selector=None, exclude=()):
    """Reduce a page to comparable lines of text. exclude: CSS selectors of parts that change without
    the rule changing, such as a news feed next to the legal text."""
    if body.lstrip().startswith(("{", "[")):
        return json.dumps(json.loads(body), indent=1, ensure_ascii=False)
    soup = BeautifulSoup(body, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "form"]):
        tag.decompose()
    for part in exclude or ():
        for tag in soup.select(part):
            tag.decompose()
    node = soup.select_one(selector) if selector else (soup.find("main") or soup.body or soup)
    if node is None:
        raise ValueError(f"page layout changed: {selector} not found")
    lines = (re.sub(r"\s+", " ", line).strip() for line in node.get_text("\n").splitlines())
    return "\n".join(line for line in lines if line)


def fetch(source):
    for attempt in range(3):
        response = requests.get(source["url"], headers=HEADERS, timeout=40)
        if response.status_code == 429 or response.status_code >= 500:
            wait = response.headers.get("Retry-After", "")
            time.sleep(min(int(wait), 60) if wait.isdigit() else 5 * (attempt + 1))
            continue
        break
    if response.status_code != 200:
        raise ValueError(f"site answered {response.status_code}")
    if "charset" not in response.headers.get("Content-Type", "").lower():
        response.encoding = response.apparent_encoding
    text = extract(response.text, source.get("selector"), source.get("exclude"))
    if len(text) < MIN_TEXT:
        raise ValueError("page was nearly empty, probably blocked")
    return text


def load_queue():
    return json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []


def load_last_watch():
    return json.loads(LAST_WATCH.read_text(encoding="utf-8")) if LAST_WATCH.exists() else None


def load_hand_checks():
    return json.loads(HAND_CHECKS.read_text(encoding="utf-8")) if HAND_CHECKS.exists() else {}


def record_hand_check(source_id, note, knowledge, today=None):
    """Record that a person read a site that blocks scripts. Logged like any other review."""
    today = today or date.today()
    manual = {s["id"]: s for s in knowledge["sources"] if s["mode"] == "manual"}
    if source_id not in manual:
        raise ValueError(f"{source_id} is not a hand-checked source. Choose one of: {', '.join(manual)}")
    checks = load_hand_checks()
    checks[source_id] = {"date": today.isoformat(), "note": note}
    HAND_CHECKS.write_text(json.dumps(checks, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _log(f"`{source_id}` read by hand: {note}", today)


def _log(text, today):
    log = KNOWLEDGE / "CHANGELOG.md"
    old = log.read_text(encoding="utf-8") if log.exists() else "# Rule change log\n"
    log.write_text(old.rstrip() + f"\n\n- {today.isoformat()} {text}\n", encoding="utf-8", newline="\n")


def save_queue(items):
    UPDATES.mkdir(exist_ok=True)
    QUEUE.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")


def compare(old, new):
    diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), "before", "after", lineterm="", n=1))
    added = [d[1:] for d in diff if d.startswith("+") and not d.startswith("+++")]
    removed = [d[1:] for d in diff if d.startswith("-") and not d.startswith("---")]
    return diff, added, removed


def watch(knowledge, today=None, get=fetch):
    """Returns a summary dict. First sight of a source becomes its baseline."""
    today = today or date.today()
    SNAPSHOTS.mkdir(exist_ok=True)
    UPDATES.mkdir(exist_ok=True)
    auto = [s for s in knowledge["sources"] if s["mode"] == "auto"]
    by_host = {}
    for s in auto:
        by_host.setdefault(urlparse(s["url"]).netloc, []).append(s)

    def run_host(sources):                       # one site at a time, politely
        out = []
        for i, s in enumerate(sources):
            if i:
                time.sleep(2)
            try:
                out.append((s, get(s), None))
            except Exception as error:           # one broken site must not stop the others
                out.append((s, None, f"{type(error).__name__}: {error}"[:160]))
        return out

    with ThreadPoolExecutor(8) as pool:
        results = [r for group in pool.map(run_host, by_host.values()) for r in group]

    queue = {item["source"]: item for item in load_queue()}
    summary = {"new": [], "same": [], "changed": [], "failed": [], "manual": [s["id"] for s in knowledge["sources"] if s["mode"] == "manual"]}
    for s, text, error in results:
        baseline = SNAPSHOTS / f"{s['id']}.txt"
        if error:
            summary["failed"].append((s["id"], error))
            continue
        if not baseline.exists():
            baseline.write_text(text, encoding="utf-8", newline="\n")
            summary["new"].append(s["id"])
            continue
        old = baseline.read_text(encoding="utf-8")
        if old == text:
            queue.pop(s["id"], None)             # page went back to the reviewed version
            summary["same"].append(s["id"])
            continue
        diff, added, removed = compare(old, text)
        (UPDATES / f"{s['id']}.diff").write_text("\n".join(diff), encoding="utf-8", newline="\n")
        (UPDATES / f"{s['id']}.pending.txt").write_text(text, encoding="utf-8", newline="\n")
        before = queue.get(s["id"], {})
        queue[s["id"]] = {"source": s["id"], "name": s["name"], "url": s["url"], "detected": before.get("detected", today.isoformat()),
                          "added": added[:12], "removed": removed[:12],
                          "obligations": [o["id"] for o in knowledge["obligations"] if s["id"] in o["watch"]]}
        if before.get("triage") and (before["added"], before["removed"]) == (added[:12], removed[:12]):
            queue[s["id"]]["triage"] = before["triage"]          # same change, so the first read still applies
        summary["changed"].append(s["id"])
    save_queue(list(queue.values()))
    _write_review(list(queue.values()), summary, knowledge, today)
    LAST_WATCH.write_text(json.dumps({"date": today.isoformat(), "checked": len(results), "changed": summary["changed"],
                                      "failed": [i for i, _ in summary["failed"]]}, indent=1) + "\n", encoding="utf-8", newline="\n")
    return summary


def _write_review(queue, summary, knowledge, today):
    lines = ["# Rule changes to review", "", f"Last check: {today.isoformat()}", ""]
    if not queue:
        lines += ["No changes are waiting for review.", ""]
    for item in queue:
        lines += [f"## {item['name']} (`{item['source']}`)", "", f"- Page: {item['url']}", f"- First seen: {item['detected']}",
                  f"- Rules affected: {', '.join(item['obligations']) or 'none directly; check standards.yaml'}", f"- Full comparison: updates/{item['source']}.diff", ""]
        t = item.get("triage")
        if t:
            lines += [f"**AI first read ({t['model']}, {t['date']}): {t['verdict'].replace('_', ' ')}.** A draft for you to check, not a decision.", "",
                      f"> {t['summary']}", "", f"Suggested note: {t['suggested_note']}", ""]
        for label, key in (("Added", "added"), ("Removed", "removed")):
            if item[key]:
                lines += [f"**{label}**", ""] + [f"> {t[:300]}" for t in item[key]] + [""]
        lines += ["After reviewing, edit the rule if needed, then run:", "", f"    python grc.py accept {item['source']} --note \"what you decided\"", ""]
        if t:
            lines += ["or, if you agree with the first read:", "", f"    python grc.py accept {item['source']} --use-draft", ""]
    if summary["failed"]:
        lines += ["## Could not be checked", ""] + [f"- {i}: {e}" for i, e in summary["failed"]] + [""]
    lines += ["## Check by hand", "", "These sites block scripts or have no stable page.", ""]
    lines += [f"- [{s['name']}]({s['url']})" for s in knowledge["sources"] if s["mode"] == "manual"]
    (UPDATES / "REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def rewrite_review(knowledge, today=None):
    last = load_last_watch() or {}
    _write_review(load_queue(), {"failed": [(i, "could not be read") for i in last.get("failed", [])]}, knowledge, today or date.today())


def accept(source_id, note, knowledge, today=None):
    """Record that a person reviewed a change: new baseline, new verified dates, changelog entry."""
    today = today or date.today()
    queue = load_queue()
    item = next((i for i in queue if i["source"] == source_id), None)
    if item is None:
        raise ValueError(f"{source_id} has no change waiting for review")
    pending = UPDATES / f"{source_id}.pending.txt"
    (SNAPSHOTS / f"{source_id}.txt").write_text(pending.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    pending.unlink()
    (UPDATES / f"{source_id}.diff").unlink(missing_ok=True)

    rest = [i for i in queue if i["source"] != source_id]
    still_open = {o for i in rest for o in i["obligations"]}
    cleared = [o for o in item["obligations"] if o not in still_open]
    path = KNOWLEDGE / "obligations.yaml"
    blocks = re.split(r"(?m)^(?=- id: )", path.read_text(encoding="utf-8"))
    for n, block in enumerate(blocks):
        match = re.match(r"- id: (\S+)", block)
        if match and match.group(1) in cleared:
            blocks[n] = re.sub(r"last_verified: \S+", f"last_verified: {today.isoformat()}", block)
    path.write_text("".join(blocks), encoding="utf-8", newline="\n")

    _log(f"`{source_id}`: {note} (rules re-verified: {', '.join(cleared) or 'none'})", today)
    save_queue(rest)
    _write_review(rest, {"failed": []}, knowledge, today)
    return cleared
