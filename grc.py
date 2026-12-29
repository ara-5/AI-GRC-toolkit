"""AI GRC toolkit.

    python grc.py new "Company Name"     set up a company by answering questions (--blank for the empty template)
    python grc.py check  [company]       check company files for mistakes
    python grc.py build  [company]       create or refresh the reports (all companies if none named)
    python grc.py evidence [company]     read control evidence from the company's systems (read-only), then build
    python grc.py watch                  check official sources for rule changes
    python grc.py update                 watch, then rebuild companies whose results changed (use this weekly)
    python grc.py review                 show rule changes waiting for a decision
    python grc.py accept <source> --note "..."   record your review of a change (or --use-draft to agree with the AI first read)
    python grc.py triage                 draft an AI first read of each queued change (needs ANTHROPIC_API_KEY)
    python grc.py checked <source> --note "..."  record that you read a site that blocks scripts
    python grc.py status                 list everything that needs a person, across all companies
    python grc.py requests [company] [--owner "title"]   list the evidence each owner is asked to send
    python grc.py answer <company> <questions.csv|.xlsx>  draft answers to a customer AI questionnaire
    python grc.py clean-examples [--yes]  remove the fictional example companies, to start your own copy
    python grc.py serve [--port 8000]    open a simple page in your browser that does the common jobs (no command line needed)
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

from engine import evidence as collector
from engine import evidence_requests
from engine import interview
from engine import questionnaire
from engine import status as health
from engine import oscal, tracker
from engine import trend as trends
from engine import triage
from engine import watch as watcher
from engine import web
from engine.assess import assess, open_findings
from engine.dashboard import build_dashboard
from engine.deadlines import build_calendar
from engine.documents import build_documents
from engine.facts import ROOT, load_company, load_knowledge, read_yaml
from engine.workbook import build_workbook

COMPANIES, OUTPUT = ROOT / "companies", ROOT / "output"
WORKBOOK = "02_AI_GRC_Workbook.xlsx"


def company_files(name=None):
    if name:
        path = COMPANIES / f"{Path(name).stem}.yaml"
        if not path.exists():
            names = ", ".join(p.stem for p in COMPANIES.glob("*.yaml") if not p.stem.startswith("_"))
            sys.exit(f"No file companies/{path.name}. Available: {names}")
        return [path]
    return sorted(p for p in COMPANIES.glob("*.yaml") if not p.stem.startswith("_"))


def snapshot(a):
    """The facts compared between builds."""
    return {"built": a["today"].isoformat(),
            "rules": {f"{o['id']} / {o['system']}": [o["title"], o["result"], o["applies_from"].isoformat(), o["gap"], o["review"]] for o in a["obligations"]},
            "findings": {f["id"]: [f["title"], f["severity"], f["status"], f["due"].isoformat()] for f in a["findings"]},
            "risks": {r["id"]: [r["title"], r["rating"]] for r in a["risks"]}}


def changes(old, new):
    """Plain-language list of what changed since the previous build."""
    if not old:
        return ["First build. Later builds list what changed here."]
    out = []
    labels = {"rules": ["title", "result", "start date", "gap", "rule status"], "findings": ["title", "severity", "status", "due date"], "risks": ["title", "rating"]}
    for group, names in labels.items():
        before, after = old.get(group, {}), new[group]
        word = {"rules": "Requirement", "findings": "Finding", "risks": "Risk"}[group]
        out += [f"{word} added: {k} ({after[k][0]})" for k in after if k not in before]
        out += [f"{word} no longer listed: {k} ({before[k][0]})" for k in before if k not in after]
        for k in after:
            if k in before:
                out += [f"{word} {k} ({after[k][0]}): {n} changed from {x} to {y}" for n, x, y in zip(names, before[k], after[k]) if x != y]
    if any(len(v) < len(new["findings"][k]) for k, v in old.get("findings", {}).items() if k in new["findings"]):
        out.append("Due dates are now counted from the date each finding was first raised, so they no longer move with each build. "
                   "Some are earlier than in the last build. See the Finding History sheet.")
    return out or ["No changes in requirements, findings or risk ratings."]


def content_key(a):
    """Changes only when a report would say something new. The calendar moving on does not count."""
    engine = [p.read_text(encoding="utf-8") for p in [Path(__file__), *sorted((Path(__file__).parent / "engine").glob("*.py"))]]
    facts = {k: v for k, v in snapshot(a).items() if k != "built"}
    timing = [[o["id"], o["system"], o["timing"]] for o in a["obligations"]] + [[f["id"], f["overdue"]] for f in a["findings"]] + \
        [[r["id"], r["state"], r["overdue"]] for r in a["requests"]] + [[a["today"].year, (a["today"].month - 1) // 3]]   # audit plan quarters
    ev = a["evidence"]
    checks = [ev["fresh"], [[x["source"], x["id"], x["result"], x["observed"]] for x in ev["checks"]]] if ev else None
    text = json.dumps([engine, a["company"], a["knowledge"], a["reviews"], facts, timing, checks], sort_keys=True,
                      default=lambda v: sorted(v) if isinstance(v, (set, frozenset)) else str(v))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_old(folder, old):
    """Remove the last build's files, first keeping a copy of any that a person has edited."""
    files = list(folder.glob("[01][0-9]_*.*"))
    locked = []
    for f in files:                              # test every file before touching any of them
        try:
            with open(f, "r+b"):
                pass
        except PermissionError:
            locked.append(f.name)
    if locked:
        raise PermissionError(f"  - Close these files and build again: {', '.join(locked)}")
    known = (old or {}).get("files", {})
    edited = [f for f in files if fingerprint(f) != known.get(f.name)]
    if edited:
        keep = folder / "edited" / f"{datetime.now():%Y-%m-%d_%H%M%S}"
        keep.mkdir(parents=True)
        for f in edited:
            shutil.copy2(f, keep / f.name)
        print(f"  Kept {len(edited)} {'file' if len(edited) == 1 else 'files'} you edited in {keep.relative_to(folder.parent.parent).as_posix()}/")
    for f in files:
        f.unlink()


def build(path, knowledge, today, only_if_changed=False):
    company = load_company(path, knowledge)
    folder = OUTPUT / path.stem
    folder.mkdir(parents=True, exist_ok=True)
    history = tracker.load(folder / "tracker.json")
    a = assess(company, knowledge, today, watcher.load_queue(), collector.latest(path.stem, today) if company.get("evidence_sources") else None, history)
    state = folder / "state.json"
    old = json.loads(state.read_text(encoding="utf-8")) if state.exists() else None
    key = content_key(a)
    if only_if_changed and old and old.get("key") == key and all((folder / f).exists() for f in old["files"]):
        print(f"{company['company']['name']}: nothing new, kept the reports built {old['built']}")
        return a
    clear_old(folder, old)
    a["history"], events = tracker.update(history, a)           # this build's openings and closures appear in its reports
    files = build_documents(a, folder)
    stored = build_workbook(a, folder / WORKBOOK)
    oscal.write_catalog(knowledge, today, OUTPUT.parent / "oscal" / oscal.CATALOG.name)
    files = sorted(files + [WORKBOOK, build_calendar(a, folder / "11_AI_Deadlines.ics"),
                            oscal.write(oscal.results(a), folder / oscal.RESULTS), evidence_requests.write(a, folder / evidence_requests.NAME)])
    saved = folder / "trend.json"
    a["trend"] = trends.add(trends.load(saved) if saved.exists() else trends.from_git(ROOT, state), trends.point(a))
    build_dashboard(a, folder / "10_AI_Risk_Dashboard.html", files)
    trends.save(saved, a["trend"])

    new = {**snapshot(a), "key": key}
    tracker.save(folder / "tracker.json", a["history"])
    diff = changes(old, new)
    # The tracker's sentences say when and why a finding opened or closed, so they replace the bare added / removed lines.
    diff = [x for x in diff if not x.startswith(("Finding added", "Finding no longer listed", "No changes"))] + events or diff
    new["files"] = {f.name: fingerprint(f) for f in sorted(folder.glob("[01][0-9]_*.*"))}
    state.write_text(json.dumps(new, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    (folder / "CHANGES.md").write_text(f"# Changes in the build of {a['today'].isoformat()}\n\n" + "\n".join(f"- {x}" for x in diff) + "\n", encoding="utf-8", newline="\n")
    found = open_findings(a)
    print(f"{company['company']['name']}: {len(files) + 1} files in output/{path.stem}/ | {len(a['obligations'])} requirement matches | "
          f"{len(found)} open findings ({sum(f['severity'] in ('Critical', 'High') for f in found)} high or critical)")
    if not stored:
        print("  Note: LibreOffice not found, so Excel will calculate the workbook when you open it.")
    return a


def cmd_new(args, knowledge, today):
    slug = re.sub(r"[^a-z0-9]+", "-", args.name.lower()).strip("-")
    if not slug:
        sys.exit("Please give the company a name with letters or numbers.")
    path = COMPANIES / f"{slug}.yaml"
    if path.exists():
        sys.exit(f"companies/{path.name} already exists. Edit that file instead.")
    if args.blank:
        text = (COMPANIES / "_template.yaml").read_text(encoding="utf-8").replace('"COMPANY NAME"', json.dumps(args.name, ensure_ascii=False))
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"Created companies/{path.name} from the blank template. Fill it in, then run: python grc.py build {slug}")
        return 0
    try:
        data = interview.interview(args.name)
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nStopped. Nothing was saved.")
    problems = interview.save(data, knowledge, path)
    if problems:
        sys.exit("Not saved, because of these problems:\n  " + "\n  ".join(problems))
    print(f"\nSaved companies/{path.name}. Next:\n  python grc.py build {slug}     makes the reports"
          f"\n  then record control status and evidence in the file (see the notes at its end) and build again.")
    return 0


def cmd_check(args, knowledge, today):
    bad = False
    for path in company_files(args.company):
        try:
            load_company(path, knowledge)
            print(f"{path.name}: OK")
        except ValueError as error:
            bad = True
            print(f"{path.name}: please fix\n{error}")
    return 1 if bad else 0


def cmd_build(args, knowledge, today, only_if_changed=False):
    bad = False
    for path in company_files(args.company):
        try:
            build(path, knowledge, today, only_if_changed)
        except (ValueError, PermissionError) as error:
            bad = True
            print(f"{path.name}: not built\n{error}")
    return 1 if bad else 0


def cmd_evidence(args, knowledge, today):
    paths = [p for p in company_files(args.company) if (load_company(p, knowledge).get("evidence_sources"))]
    if not paths:
        sys.exit("No company file lists evidence_sources. See companies/_template.yaml.")
    token = collector.find_token()
    if not token:
        print("No GitHub token found, so only public settings can be read. Sign in with 'gh auth login' or set GRC_EVIDENCE_TOKEN.")
    for path in paths:
        record = collector.collect(load_company(path, knowledge), knowledge, token=token)
        saved = collector.save(record)
        counts = {k: sum(c["result"] == k for c in record["checks"]) for k in ("pass", "fail", "not_checked")}
        print(f"{path.stem}: {len(record['checks'])} checks, {counts['pass']} passed, {counts['fail']} failed, {counts['not_checked']} not readable. Saved {saved.relative_to(ROOT).as_posix()}")
        for s in record["sources"]:
            print(f"  Source {s['id']}: {s['target']}, read with {s['access'] or 'no'} access")
        for c in record["checks"]:
            print(f"  {c['id']} {c['result'].replace('_', ' '):<11} {c['control']}  {c['title']}: {c['observed']}")
    for path in paths:
        build(path, knowledge, today)
    return 0


def cmd_watch(args, knowledge, today):
    s = watcher.watch(knowledge, today)
    print(f"Checked {len(s['new']) + len(s['same']) + len(s['changed']) + len(s['failed'])} sources: {len(s['same'])} unchanged, {len(s['changed'])} changed, {len(s['new'])} new baselines, {len(s['failed'])} failed.")
    for i in s["changed"]:
        print(f"  Changed: {i}")
    for i, why in s["failed"]:
        print(f"  Failed: {i} ({why})")
    print(f"  Check by hand: {', '.join(s['manual'])}")
    print("Details: updates/REVIEW.md")


def cmd_triage(args, knowledge, today):
    """Draft a first read of each queued change. Needs an Anthropic credential; skipped quietly in update without one."""
    if not triage.available():
        print("No Anthropic credential, so no first reads were drafted. Set ANTHROPIC_API_KEY (or run 'ant auth login') to turn them on.")
        return 0
    queue = watcher.load_queue()
    done, failed = triage.run(queue, knowledge, today=today)
    watcher.save_queue(queue)
    watcher.rewrite_review(knowledge, today)
    print(f"First reads drafted: {', '.join(done) or 'none needed'}")
    for source, why in failed:
        print(f"  Could not draft {source}: {why}")
    return 0


def cmd_update(args, knowledge, today):
    cmd_watch(args, knowledge, today)
    if triage.available():
        cmd_triage(args, knowledge, today)
    args.company = None
    return cmd_build(args, knowledge, today, only_if_changed=True)


def cmd_review(args, knowledge, today):
    queue = watcher.load_queue()
    for item in queue:
        print(f"{item['source']}: {item['name']} (first seen {item['detected']})\n  Rules: {', '.join(item['obligations']) or 'standards only'}\n  See updates/{item['source']}.diff")
        if item.get("triage"):
            print(f"  AI first read: {item['triage']['verdict'].replace('_', ' ')}. {item['triage']['summary']}")
    if not queue:
        print("No rule changes are waiting for review.")


def cmd_accept(args, knowledge, today):
    note = args.note
    if args.use_draft:
        item = next((i for i in watcher.load_queue() if i["source"] == args.source), None)
        if not item or not item.get("triage"):
            sys.exit(f"{args.source} has no AI first read to accept. Use --note instead.")
        t = item["triage"]
        note = f"{note + ' ' if note else ''}Agreed with the AI first read ({t['model']}, {t['date']}, {t['verdict'].replace('_', ' ')}): {t['suggested_note']}"
    if not note:
        sys.exit("Give --note \"what you decided\", or --use-draft to record the AI first read you agree with.")
    try:
        cleared = watcher.accept(args.source, note, knowledge, today)
    except ValueError as error:
        sys.exit(str(error))
    print(f"Recorded. Rules re-verified: {', '.join(cleared) or 'none'}. Run: python grc.py build")


def cmd_checked(args, knowledge, today):
    try:
        watcher.record_hand_check(args.source, args.note, knowledge, today)
    except ValueError as error:
        sys.exit(str(error))
    print(f"Recorded that {args.source} was read by hand on {today.isoformat()}.")


def cmd_requests(args, knowledge, today):
    for path in company_files(args.company):
        print(evidence_requests.render(assessed(path, knowledge, today), args.owner))
    return 0


def cmd_answer(args, knowledge, today):
    path = company_files(args.company)[0]
    source = Path(args.file)
    if not source.exists() or source.suffix.lower() not in (".csv", ".xlsx"):
        sys.exit(f"{args.file}: give an existing .csv or .xlsx file with a column headed 'Question'.")
    target = Path(args.out) if args.out else source.with_name(f"{source.stem}_answered_{path.stem}.xlsx")
    if target.resolve() == source.resolve():
        sys.exit("The answers must go to a new file, so the original stays as it was.")
    counts = questionnaire.write(assessed(path, knowledge, today), source, target)
    print(f"Wrote {target}: {sum(counts.values())} draft answers ({counts['High']} high, {counts['Medium']} medium and {counts['Low']} low confidence). "
          "Read every answer before sending it.")
    return 0


def cmd_clean_examples(args, knowledge, today):
    """For a copy made from the template: remove the fictional example companies, their reports and their evidence."""
    doomed = []
    for path in company_files():
        if read_yaml(path).get("company", {}).get("fictional") is True:
            doomed += [p for p in (path, OUTPUT / path.stem, collector.EVIDENCE / path.stem) if p.exists()]
    if not doomed:
        print("No fictional example companies left. Nothing to remove.")
        return 0
    print("These belong to fictional example companies:\n  " + "\n  ".join(p.relative_to(ROOT).as_posix() for p in doomed))
    if not args.yes:
        print("Nothing was removed. Run again with --yes to remove them. Your own companies (fictional: false) are never touched.")
        return 0
    for p in doomed:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    print(f"Removed {len(doomed)} {'item' if len(doomed) == 1 else 'items'}. Next: python grc.py new \"Your Company\"")
    return 0


def assessed(path, knowledge, today):
    """The current assessment of one company, without writing any files."""
    company = load_company(path, knowledge)
    return assess(company, knowledge, today, (), collector.latest(path.stem, today) if company.get("evidence_sources") else None,
                  tracker.load(OUTPUT / path.stem / "tracker.json"))


def cmd_serve(args, knowledge, today):
    fixed = args.as_of != date.today()
    day = (lambda: args.as_of) if fixed else date.today      # a page left open overnight moves to the new day
    tk = web.Toolkit(knowledge, COMPANIES, OUTPUT, build=lambda p: build(p, load_knowledge(), day()),
                     assess=lambda p: assessed(p, load_knowledge(), day()),
                     status=lambda: health.render(health.collect(knowledge, day(), company_files(), OUTPUT), day()), today=day)
    web.serve(tk, args.host, args.port)
    return 0


def cmd_status(args, knowledge, today):
    text = health.render(health.collect(knowledge, today, company_files(), OUTPUT), today)
    if args.write:
        (ROOT / "updates" / "STATUS.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today(), help="pretend today is YYYY-MM-DD")
    sub = parser.add_subparsers(dest="command")
    new = sub.add_parser("new", help="set up a company by answering questions")
    new.add_argument("name")
    new.add_argument("--blank", action="store_true", help="copy the empty template instead of asking questions")
    for name in ("check", "build", "evidence"):
        sub.add_parser(name).add_argument("company", nargs="?")
    sub.add_parser("watch")
    sub.add_parser("update")
    sub.add_parser("review")
    accept = sub.add_parser("accept")
    accept.add_argument("source")
    accept.add_argument("--note", default="")
    accept.add_argument("--use-draft", action="store_true", help="record the AI first read as your note (you still decide)")
    sub.add_parser("triage")
    checked = sub.add_parser("checked")
    checked.add_argument("source")
    checked.add_argument("--note", required=True)
    sub.add_parser("status").add_argument("--write", action="store_true", help="also save it to updates/STATUS.md")
    sub.add_parser("clean-examples", help="remove the fictional example companies (for a copy made from the template)").add_argument(
        "--yes", action="store_true", help="really remove them")
    ans = sub.add_parser("answer", help="draft answers to a customer AI questionnaire (.csv or .xlsx)")
    ans.add_argument("company")
    ans.add_argument("file")
    ans.add_argument("--out", help="where to write the answers (default: next to the questionnaire)")
    srv = sub.add_parser("serve", help="open a simple page in your browser for the common jobs")
    srv.add_argument("--port", type=int, default=8000)
    srv.add_argument("--host", default="127.0.0.1", help="leave as 127.0.0.1 unless you know you need another computer to reach it")
    asks = sub.add_parser("requests", help="list the evidence each owner is asked to send")
    asks.add_argument("company", nargs="?")
    asks.add_argument("--owner", help="only this owner (part of the job title is enough)")
    args = parser.parse_args()
    if not args.command:                         # a bare `python grc.py` shows what it can do and where to start
        print(__doc__.strip() + "\n\nNot sure where to start? Run:  python grc.py status")
        return 0
    return globals()[f"cmd_{args.command.replace('-', '_')}"](args, load_knowledge(), args.as_of)


if __name__ == "__main__":
    sys.exit(main())
