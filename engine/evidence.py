"""Collect control evidence from real systems, read-only, and apply it to control status.

Rules, so that automated evidence never claims more than it shows:
- A failing check overrides a statement that a control is implemented: the control counts as partial.
- A passing check is recorded as supporting evidence, but never raises a score. Each check covers only
  part of a control, so a person still has to provide evidence for the rest.
- A check that could not be read changes nothing.
- Evidence older than MAX_AGE_DAYS at build time is not used.

Every API call is saved with its HTTP status and a SHA-256 fingerprint of the response, so a reviewer
can see what was read and when. Secret values and file contents are never stored.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timezone

import requests
import yaml

from .facts import ROOT

EVIDENCE = ROOT / "evidence"
MAX_AGE_DAYS = 30
API = "https://api.github.com"
TEST_COMMAND = re.compile(r"\bpytest\b|\bunittest\b|\bnpm (run )?test\b|\byarn test\b|\bgo test\b|\bcargo test\b|\bmvn( -\S+)* (test|verify)\b")
CHANGE_TRIGGERS = {"push", "pull_request", "pull_request_target", "merge_group"}


def find_token():
    """A token from the environment, or from a signed-in GitHub CLI. Never written to disk."""
    for name in ("GRC_EVIDENCE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    if shutil.which("gh"):
        try:
            out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return None


class GitHub:
    """Read-only GitHub REST client that records every call."""

    def __init__(self, token=None, get=None):
        self.token, self.calls, self.expires = token, [], None
        self._get = get or self._http

    def _http(self, path):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ai-grc-toolkit-evidence"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            r = requests.get(API + path, headers=headers, timeout=30)
        except requests.RequestException as error:
            return 0, json.dumps({"message": f"Request failed: {type(error).__name__}"}).encode()
        self.expires = r.headers.get("github-authentication-token-expiration") or self.expires   # fine-grained tokens report their end date
        return r.status_code, r.content

    def get(self, path, keep=None):
        status, raw = self._get(path)
        raw = raw or b""
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = {"message": raw.decode("utf-8", "replace")[:300]}
        stored = keep(body) if keep and status == 200 else body
        self.calls.append({"call": f"GET {path.split('?')[0]}", "query": path.partition("?")[2], "status": status,
                           "sha256": hashlib.sha256(raw).hexdigest(), "stored": stored})
        return status, body


def _message(body):
    return (body or {}).get("message", "") if isinstance(body, dict) else ""


def _triggers(doc):
    on = doc.get("on", doc.get(True))                  # YAML reads a bare `on:` key as True
    if isinstance(on, str):
        return {on}
    return set(on or [])


def ai_packages(sbom, catalogue):
    """AI packages in an SPDX dependency graph: [(name, provider)], using knowledge/ai_packages.yaml."""
    found = set()
    for p in (sbom or {}).get("sbom", {}).get("packages", []):
        purl = next((r["referenceLocator"] for r in p.get("externalRefs", []) if r.get("referenceType") == "purl"), "")
        if not purl.startswith("pkg:"):
            continue
        ecosystem, _, name = purl[4:].partition("/")
        name = name.split("@")[0].replace("%40", "@").lower()
        for pattern, provider in (catalogue.get(ecosystem) or {}).items():
            pattern = pattern.lower()
            if name == pattern or (pattern.endswith("*") and name.startswith(pattern[:-1])):
                found.add((name, provider))
    return sorted(found)


def collect_github(source, gh, knowledge=None):
    """Return {check id: (result, observed)} for one repository."""
    repo = source["repo"]
    r = f"/repos/{repo}"
    status, info = gh.get(r, keep=lambda x: {k: x.get(k) for k in ("full_name", "default_branch", "visibility", "archived", "permissions", "security_and_analysis")})
    if status != 200:
        return {}, f"Repository {repo} could not be read (HTTP {status}: {_message(info) or 'no detail'})", None
    branch = source.get("branch") or info["default_branch"]
    admin = bool((info.get("permissions") or {}).get("admin"))
    security = info.get("security_and_analysis")
    out = {}

    # Branch protection is visible to admins only; rulesets are visible to anyone who can read the repository.
    ps, prot = gh.get(f"{r}/branches/{branch}/protection")
    known = ps == 200 or (admin and _message(prot) == "Branch not protected")     # only an admin's answer settles it
    prot = prot if ps == 200 else {}
    rs, rules = gh.get(f"{r}/rules/branches/{branch}")
    rules = {x["type"]: x.get("parameters") or {} for x in rules} if rs == 200 and isinstance(rules, list) else {}
    hidden = "Branch protection is visible only to repository admins, and no ruleset covers this"

    pr = "pull_request" in rules or "required_pull_request_reviews" in prot
    approvals = max(rules.get("pull_request", {}).get("required_approving_review_count", 0),
                    (prot.get("required_pull_request_reviews") or {}).get("required_approving_review_count", 0))
    out["G01"] = ("pass", f"A pull request is required on {branch}, with {approvals} approval(s)") if pr else \
        ("fail", f"Nothing requires a pull request on {branch}: changes can be pushed to it directly") if known else ("not_checked", hidden)

    force = "non_fast_forward" in rules or (ps == 200 and not (prot.get("allow_force_pushes") or {}).get("enabled", False))
    delete = "deletion" in rules or (ps == 200 and not (prot.get("allow_deletions") or {}).get("enabled", False))
    blocked = [w for w, ok in (("force pushes", force), ("deletion", delete)) if ok]
    if force and delete:
        out["G02"] = ("pass", f"Force pushes and deletion of {branch} are blocked")
    elif known or blocked:
        out["G02"] = ("fail", f"Not blocked on {branch}: " + " and ".join(w for w in ("force pushes", "deletion") if w not in blocked))
    else:
        out["G02"] = ("not_checked", hidden)

    required = (rules.get("required_status_checks", {}).get("required_status_checks") or
                (prot.get("required_status_checks") or {}).get("checks") or (prot.get("required_status_checks") or {}).get("contexts") or [])
    names = sorted({x.get("context", "") if isinstance(x, dict) else str(x) for x in required})
    out["G03"] = ("pass", "Required checks: " + ", ".join(names)) if names else \
        ("fail", f"No checks are required before merging to {branch}") if known else ("not_checked", hidden)

    # Workflows: read each file to see what triggers it and whether it runs tests. Contents are not stored.
    ws, listing = gh.get(f"{r}/contents/.github/workflows?ref={branch}", keep=lambda x: [{"path": f["path"], "sha": f["sha"]} for f in x])
    if ws == 404:
        out["G04"] = ("fail", "The repository has no workflows")
    elif ws != 200:
        out["G04"] = ("not_checked", f"Workflows could not be listed (HTTP {ws})")
    else:
        on_change, elsewhere = [], []
        for f in listing:
            if not f["name"].endswith((".yml", ".yaml")):
                continue
            fs, file = gh.get(f"{r}/contents/{f['path']}?ref={branch}", keep=lambda x: {"path": x["path"], "sha": x["sha"]})
            if fs != 200:
                continue
            try:
                doc = yaml.safe_load(base64.b64decode(file["content"]).decode("utf-8")) or {}
            except (ValueError, yaml.YAMLError):
                continue
            runs = " ".join(str(step.get("run", "")) for job in (doc.get("jobs") or {}).values() for step in (job.get("steps") or []))
            if TEST_COMMAND.search(runs):
                when = _triggers(doc)
                (on_change if when & CHANGE_TRIGGERS else elsewhere).append(f"{doc.get('name', f['name'])} ({', '.join(sorted(when))})")
        if on_change:
            out["G04"] = ("pass", "Tests run on change in: " + "; ".join(on_change))
        elif elsewhere:
            out["G04"] = ("fail", "Tests run only in: " + "; ".join(elsewhere) + ". No workflow runs them on push or pull request")
        else:
            out["G04"] = ("fail", "No workflow runs a test suite")

    # Security settings are returned to admins only.
    if security is None:
        for cid in ("G05", "G06"):
            out[cid] = ("not_checked", "Security settings are visible only to repository admins")
    else:
        for cid, key, label in (("G05", "secret_scanning", "Secret scanning"), ("G06", "secret_scanning_push_protection", "Push protection")):
            state = (security.get(key) or {}).get("status", "not reported")
            out[cid] = ("pass" if state == "enabled" else "fail", f"{label}: {state}")

    ss, alerts = gh.get(f"{r}/secret-scanning/alerts?state=open&per_page=100", keep=lambda x: {"open_alerts": len(x)})   # secret values are never kept
    if ss == 200:
        out["G07"] = ("pass", "No open secret scanning alerts") if not alerts else ("fail", f"{len(alerts)} open secret scanning alert(s)")
    else:
        out["G07"] = ("not_checked", f"Alerts could not be read (HTTP {ss}): {_message(alerts) or 'admin access needed'}")

    vs, _ = gh.get(f"{r}/vulnerability-alerts")
    out["G08"] = ("pass", "Dependabot alerts: enabled") if vs == 204 else ("fail", "Dependabot alerts: disabled") if vs == 404 and admin else \
        ("not_checked", f"Only admins can see this setting (HTTP {vs})")

    ds, dep = gh.get(f"{r}/dependabot/alerts?state=open&severity=critical,high&per_page=100",
                     keep=lambda x: [{"number": a["number"], "severity": a["security_advisory"]["severity"], "package": a["dependency"]["package"]["name"]} for a in x])
    if ds == 200:
        out["G09"] = ("pass", "No open critical or high dependency alerts") if not dep else \
            ("fail", f"{len(dep)} open: " + ", ".join(f"{a['dependency']['package']['name']} ({a['security_advisory']['severity']})" for a in dep[:5]))
    else:
        out["G09"] = ("not_checked", "Dependabot alerts are off, so there is nothing to read (see G08)" if "disabled" in _message(dep).lower() else
                      f"Alerts could not be read (HTTP {ds})")

    cs, scans = gh.get(f"{r}/code-scanning/analyses?per_page=1", keep=lambda x: [{"tool": a["tool"]["name"], "created_at": a["created_at"]} for a in x])
    text = _message(scans).lower()
    if cs == 200 and scans:
        out["G10"] = ("pass", f"Latest analysis by {scans[0]['tool']['name']} on {scans[0]['created_at'][:10]}")
    elif (cs == 200) or "no analysis" in text or "not enabled" in text:
        out["G10"] = ("fail", "No code scanning analysis found")
    else:
        out["G10"] = ("not_checked", f"Code scanning could not be read (HTTP {cs})")

    ts, perms = gh.get(f"{r}/actions/permissions/workflow")
    out["G11"] = (("pass" if perms["default_workflow_permissions"] == "read" else "fail"), f"Default workflow token: {perms['default_workflow_permissions']}") \
        if ts == 200 else ("not_checked", f"Only admins can see this setting (HTTP {ts})")

    vr, pvr = gh.get(f"{r}/private-vulnerability-reporting")
    policy = [p for p in ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md")
              if gh.get(f"{r}/contents/{p}?ref={branch}", keep=lambda x: {"path": x["path"], "sha": x["sha"]})[0] == 200]
    private = vr == 200 and pvr.get("enabled")
    if private or policy:
        out["G12"] = ("pass", "; ".join((["Private vulnerability reporting: on"] if private else []) + [f"Security policy: {p}" for p in policy]))
    elif vr == 200:
        out["G12"] = ("fail", "Private vulnerability reporting is off and there is no SECURITY.md")
    else:
        out["G12"] = ("not_checked", f"Reporting setting could not be read (HTTP {vr}) and there is no SECURITY.md")
    # AI discovery: the dependency graph lists every package; compare the AI ones with what the company declared.
    catalogue = (knowledge or {}).get("ai_packages") or {}
    gs, sbom = gh.get(f"{r}/dependency-graph/sbom", keep=lambda x: {"packages": len(x.get("sbom", {}).get("packages", [])),
                                                                     "ai": [n for n, _ in ai_packages(x, catalogue)]})
    if gs == 200:
        found = ai_packages(sbom, catalogue)
        declared = {k.lower() for k in (source.get("declared_ai") or {})}
        missing = [f"{n} ({p})" for n, p in found if n not in declared]
        known = [n for n, _ in found if n in declared]
        if missing:
            out["G13"] = ("fail", "AI packages not recorded in the inventory: " + ", ".join(missing))
        else:
            out["G13"] = ("pass", ("AI packages found, all recorded: " + ", ".join(known)) if known else
                          f"No AI packages among {len(sbom.get('sbom', {}).get('packages', []))} dependencies")
    else:
        out["G13"] = ("not_checked", f"The dependency graph could not be read (HTTP {gs}): {_message(sbom) or 'it may be switched off'}")
    access = "admin" if admin else "read" if gh.token else "anonymous"
    return out, f"{repo} ({branch})", access


COLLECTORS = {"github": collect_github}


def collect(company, knowledge, now=None, token=None, get=None):
    """Run every check for every evidence source of one company."""
    now = now or datetime.now(timezone.utc)
    sources, checks = [], []
    for s in company.get("evidence_sources") or []:
        gh = GitHub(token=token, get=get)
        found, target, access = COLLECTORS[s["type"]](s, gh, knowledge)
        for c in knowledge["evidence_checks"]:
            if c["source"] != s["type"]:
                continue
            result, observed = found.get(c["id"], ("not_checked", target if not found else "Not collected"))
            checks.append({"source": s["id"], "id": c["id"], "control": c["control"], "title": c["title"], "expected": c["expected"],
                           "result": result, "observed": observed, "does_not_prove": c["does_not_prove"]})
        sources.append({"id": s["id"], "type": s["type"], "target": target, "access": access, "covers": s.get("covers", ""),
                        "token_expires": gh.expires, "calls": gh.calls})
    return {"company": company["slug"], "collected": now.isoformat(timespec="seconds"), "collector": "python grc.py evidence",
            "rules": f"Read-only. Evidence older than {MAX_AGE_DAYS} days is not used.", "sources": sources, "checks": checks}


def save(record, folder=EVIDENCE):
    stamp = record["collected"][:16].replace(":", "")                 # 2026-12-22T0418: one file per collection
    path = folder / record["company"] / f"{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def latest(slug, today, folder=EVIDENCE):
    """The newest evidence collected on or before `today`, marked fresh or stale. None if there is none."""
    files = sorted(p for p in (folder / slug).glob("????-??-??*.json") if date.fromisoformat(p.stem[:10]) <= today)
    if not files:
        return None
    record = json.loads(files[-1].read_text(encoding="utf-8"))
    age = (today - date.fromisoformat(record["collected"][:10])).days
    return {**record, "file": files[-1].relative_to(folder.parent).as_posix(), "age": age, "fresh": age <= MAX_AGE_DAYS}


def apply(status, checks, collected):
    """Return (status, automated reference, note) for one control. Checks can lower a status, never raise it."""
    failed = [c for c in checks if c["result"] == "fail"]
    ref = f"{collected[:10]}: " + ", ".join(f"{c['id']} {c['result'].replace('_', ' ')}" for c in checks)
    if failed and status == "implemented":
        return "partial", ref, "Stated as implemented, but an automated check failed"
    return status, ref, ""
