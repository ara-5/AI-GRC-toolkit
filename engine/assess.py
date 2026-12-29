"""Work out obligations, control scores, risks, gaps, vendor ratings and findings for one company."""
import math
from datetime import date, timedelta

from . import evidence as auto
from . import tracker
from .facts import LABELS, evaluate, question

MAX_REDUCTION = 0.7          # strong controls remove at most 70% of inherent risk
STALE_DAYS = 90              # rules older than this are flagged for re-checking
STATUS_LABEL = {"implemented": "Implemented", "partial": "Partial", "planned": "Planned",
                "not_implemented": "Not implemented", "unknown": "Unknown", "n/a": "Not applicable"}
SEVERITIES = ["Critical", "High", "Medium", "Low"]
DUE_DAYS = {"Critical": 30, "High": 60, "Medium": 90, "Low": 180}
EVIDENCE_LIFE_DAYS = 365     # evidence older than this no longer counts; auditors usually expect it from the last 12 months
EVIDENCE_WARN_DAYS = 60      # ask for fresh evidence this long before it runs out
REQUEST_DAYS = 30            # an owner has this long to answer an evidence request
MIN_SAMPLE = {"annual": 1, "quarterly": 2, "monthly": 2, "weekly": 5, "daily": 20, "many_times_a_day": 25, "automated": 1}
TEST_LIFE_DAYS = 365         # an operating test older than this no longer shows the control works now
REQUEST_ASK = {"missing": "Send evidence: {need}",
               "undated": "Say when the evidence on file ({ref}) was produced, so its age can be checked",
               "expired": "Send current evidence. The evidence on file ({ref}, dated {dated:%d %b %Y}) is over 12 months old and no longer counts",
               "expiring": "Send updated evidence by {expires:%d %b %Y}. The evidence on file ({ref}) is dated {dated:%d %b %Y}",
               "unknown": "Say whether this control is in place. If it is, send evidence: {need}"}


def rating(score):
    return "Critical" if score >= 16 else "High" if score >= 10 else "Medium" if score >= 5 else "Low"


def round_half_up(value):
    """One decimal, rounding halves up as Excel does, so both always show the same score."""
    return math.floor(value * 10 + 0.5 + 1e-9) / 10


def control_score(status, evidence):
    """Implemented with evidence = 1. Implemented without evidence counts only as half."""
    if status == "implemented":
        return 1.0 if evidence else 0.5
    return 0.5 if status == "partial" else 0.0


def operating(control, declared, entries, company, today):
    """Whether sample testing shows the control working: the latest test from the last 12 months decides."""
    if not entries:
        return None
    entries = sorted(entries, key=lambda e: e["tested_on"])
    recent = [e for e in entries if (today - e["tested_on"]).days <= TEST_LIFE_DAYS]
    latest = recent[-1] if recent else None
    owner = declared.get("owner") or company["roles"][control["owner_role"]]
    need = MIN_SAMPLE[latest["frequency"]] if latest else 0
    result = ("Last test over 12 months old" if not latest else "Exceptions found" if latest["exceptions"] else
              "Sample too small" if latest["sample"] < need else "Operating effectively")
    return {"result": result, "latest": latest, "minimum": need, "tests": entries,
            "periods": [str(e["period"]) for e in recent], "note": "", "independent": not latest or latest["tester"].strip().lower() != owner.strip().lower(),
            "rate": latest["exceptions"] / latest["sample"] if latest else None}


def coverage_label(score):
    return "Met" if score >= 0.999 else "Not met" if score <= 0.001 else "Partly met"


def assess(company, knowledge, today=None, open_reviews=(), evidence=None, history=None):
    """history: the finding tracker (engine/tracker.py), so due dates stay fixed between builds."""
    today = today or date.today()
    history = history or {}
    collected = evidence                                        # the loop below reuses the name for each control's evidence text
    usable = collected if collected and collected.get("fresh") else None
    systems = company["systems"]
    under_review = {oid for item in open_reviews for oid in item["obligations"]}

    # Controls -------------------------------------------------------
    controls, by_id = [], {}
    for c in knowledge["controls"]:
        rule = c.get("applies_when", "any_system")
        scope = {s["id"]: evaluate(rule, s["flags"])[0] for s in systems}
        applies = any(v is not False for v in scope.values())
        declared = (company.get("controls") or {}).get(c["id"]) or {}
        status = declared.get("status", "unknown") if applies else "n/a"
        evidence = declared.get("evidence") or ""
        dated = declared.get("evidence_date") or (declared.get("tested") if evidence else None)
        expires = dated + timedelta(days=EVIDENCE_LIFE_DAYS) if dated and evidence else None
        expired = bool(expires and expires <= today)
        checks = [x for x in usable["checks"] if x["control"] == c["id"]] if usable and applies else []
        stated, auto_ref, note = STATUS_LABEL[status], "", ""
        operation = operating(c, declared, (company.get("control_tests") or {}).get(c["id"]) or [], company, today) if applies else None
        if operation and operation["result"] == "Exceptions found" and status == "implemented":
            status = "partial"
            operation["note"] = f"Operating test on {operation['latest']['tested_on']:%d %b %Y} found exceptions, so counted as partial although stated as implemented"
        if checks:
            status, auto_ref, note = auto.apply(status, checks, usable["collected"])
        state = None                                            # what evidence is still needed, if any
        if applies and status == "unknown":
            state = "unknown"
        elif applies and status in ("implemented", "partial"):
            state = ("missing" if not evidence else "undated" if not dated else "expired" if expired else
                     "expiring" if (expires - today).days <= EVIDENCE_WARN_DAYS else None)
        row = {**c, "applies": applies, "scope": [k for k, v in scope.items() if v is not False], "status": status,
               "status_label": STATUS_LABEL[status], "evidence_ref": evidence,
               "tested": operation["latest"]["tested_on"] if operation and operation["latest"] else declared.get("tested"), "operation": operation,
               "evidence_date": dated, "evidence_expires": expires, "evidence_expired": expired, "evidence_state": state,
               "owner": declared.get("owner") or company["roles"][c["owner_role"]],
               "checks": checks, "stated": stated, "check_note": note, "auto_ref": auto_ref,
               "score": control_score(status, "" if expired else evidence) if applies else None}
        controls.append(row)
        by_id[c["id"]] = row

    # Evidence requests: what each owner is asked to send. The clock starts when a request is first raised.
    requests = []
    for c in controls:
        if not c["evidence_state"]:
            continue
        rid = f"REQ-{c['id'][-2:]}"
        raised = tracker.opened(history, rid, today)
        due = c["evidence_expires"] if c["evidence_state"] in ("expired", "expiring") else raised + timedelta(days=REQUEST_DAYS)
        need = c["evidence"][0].lower() + c["evidence"][1:]
        requests.append({"id": rid, "control": c["id"], "title": c["title"], "owner": c["owner"], "state": c["evidence_state"],
                         "ask": REQUEST_ASK[c["evidence_state"]].format(need=need, ref=c["evidence_ref"], dated=c["evidence_date"],
                                                                         expires=c["evidence_expires"]),
                         "raised": raised, "due": due, "overdue": due < today, "days_left": (due - today).days})
    requests.sort(key=lambda r: (r["owner"], r["due"], r["id"]))

    def mean_score(ids):
        scores = [by_id[i]["score"] for i in ids]
        return sum(scores) / len(scores) if scores else 0.0

    # Obligations ----------------------------------------------------
    obligations = []
    for o in knowledge["obligations"]:
        if o.get("applies_until") and today > o["applies_until"]:
            continue                                                # replaced by a later rule
        for s in systems:
            result, used = evaluate(o["when"], s["flags"])
            if result is False:
                continue
            needed = [i for i in o["controls"] if by_id[i]["applies"]]
            score = mean_score(needed)
            days = (o["applies_from"] - today).days
            age = (today - o["last_verified"]).days
            obligations.append({
                **o, "system": s["id"], "system_name": s["name"], "confirmed": result is True,
                "result": "Applies" if result else "Needs confirmation",
                "reasons": sorted({LABELS.get(f, f) for f in used if s["flags"][f] is True}),
                "unknowns": sorted({LABELS.get(f, f) for f in used if s["flags"][f] is None}) if result is None else [],
                "questions": sorted({question(f, s) for f in used if s["flags"][f] is None}) if result is None else [],
                "days": days, "timing": "In force" if days <= 0 else "Upcoming",
                "needed": needed, "score": score,
                "gap": coverage_label(score) if result else "Confirm scope first",
                "review": "Source changed" if o["id"] in under_review else "Re-check due" if age > STALE_DAYS else "Current",
            })

    # Risks ----------------------------------------------------------
    risks = []
    for s in systems:
        for r in knowledge["risks"]:
            result, _ = evaluate(r["when"], s["flags"])
            if result is False:
                continue
            boost = 1 if r.get("raise_impact") and s["flags"][r["raise_impact"]] else 0
            impact = min(5, r["impact"] + boost)
            needed = [i for i in r["controls"] if s["id"] in by_id[i]["scope"]]
            effect = mean_score(needed)
            inherent = r["likelihood"] * impact
            residual = round_half_up(inherent * (1 - MAX_REDUCTION * effect))
            risks.append({**r, "id": f"RSK-{s['id'][-3:]}-{r['id'][1:]}", "library_id": r["id"], "system": s["id"],
                          "system_name": s["name"], "owner": s["owner"], "impact": impact, "inherent": inherent,
                          "needed": needed, "effect": effect, "residual": residual,
                          "inherent_rating": rating(inherent), "rating": rating(residual),
                          "treatment": "Accept and monitor" if residual < 5 else "Reduce" if residual < 16 else "Reduce now or stop use"})
    risks.sort(key=lambda r: (-r["residual"], r["id"]))

    # Vendors --------------------------------------------------------
    value = {"yes": 1.0, "partial": 0.5, "no": 0.0, "unknown": 0.0}
    vendors = []
    for v in company["vendors"]:
        users = [s for s in systems if v["id"] in (s.get("vendors") or [])]
        answers = {q["id"]: (v.get("answers") or {}).get(q["id"], "unknown") for q in knowledge["vendor_questions"]}
        scored = [(q, answers[q["id"]]) for q in knowledge["vendor_questions"] if answers[q["id"]] != "n/a"]
        total = sum(q["weight"] for q, _ in scored)
        score = sum(q["weight"] * value[a] for q, a in scored) / total if total else 0.0
        blockers = [q for q, a in scored if q.get("critical") and a in ("no", "unknown")]
        sensitive = any(s["flags"]["consequential"] or s["flags"]["agentic"] or s["flags"]["special_category"] for s in users)
        level = "Low" if score >= 0.85 else "Medium" if score >= 0.65 else "High"
        if blockers:
            level = "Critical" if sensitive and len(blockers) > 1 else "High"
        vendors.append({**v, "answers": answers, "score": score, "rating": level, "blockers": blockers,
                        "systems": [s["id"] for s in users], "tier": "Tier 1" if sensitive else "Tier 2",
                        "open": [q for q, a in scored if a in ("no", "unknown", "partial")],
                        "decision": {"Low": "Approve", "Medium": "Approve with conditions",
                                     "High": "Conditional: close critical gaps first", "Critical": "Do not extend use until gaps close"}[level]})

    # Security tests -------------------------------------------------
    tests = []
    for s in systems:
        for t in knowledge["security_tests"]:
            if evaluate(t["when"], s["flags"])[0] is False:
                continue
            got = ((company.get("security_tests") or {}).get(s["id"]) or {}).get(t["id"]) or {}
            tests.append({**t, "system": s["id"], "system_name": s["name"], "result": got.get("result", "not_run"),
                          "date": got.get("date"), "evidence": got.get("evidence", ""), "notes": got.get("notes", "")})

    # Findings -------------------------------------------------------
    findings = []
    for c in controls:
        failed = [t for t in tests if t["control"] == c["id"] and t["result"] == "fail"]
        broken = [x for x in c["checks"] if x["result"] == "fail"]
        exceptions = c["applies"] and c["operation"] and c["operation"]["result"] == "Exceptions found"
        if not c["applies"] or (c["score"] == 1.0 and not failed and not broken):
            continue
        duties = [o for o in obligations if c["id"] in o["needed"]]
        linked = [r for r in risks if c["id"] in r["needed"]]
        sure = [o for o in duties if o["confirmed"]]
        in_force = [o for o in sure if o["days"] <= 0]
        soon = [o for o in sure if 0 < o["days"] <= 90]
        level = 3                                                   # Low
        if in_force or soon:
            level = 1 if c["score"] == 0 else 2                     # High / Medium
        elif sure:
            level = 2 if c["score"] == 0 else 3
        elif c["score"] == 0:
            level = 2
        if failed:
            level = min(level, 1)
        if broken or exceptions:                                    # the system, or a sample of its operation, contradicts what management stated
            level = min(level, 2)
        # Serious risk counts even where no law names the control, for example agent permissions.
        worst = max((r["residual"] for r in linked), default=0)
        if worst >= 16:
            level = min(level, 0 if c["score"] == 0 else 1)
        elif worst >= 10:
            level = min(level, 1 if c["score"] == 0 else 2)
        severity = SEVERITIES[level]
        fid = f"FND-{c['id'][-2:]}"
        start = tracker.opened(history, fid, today)                 # the clock starts when the finding is first raised
        due = start + timedelta(days=DUE_DAYS[severity])
        upcoming = [o["applies_from"] for o in sure if o["applies_from"] > start]
        if upcoming:
            due = min(due, min(upcoming))
        kind = ("Failed test" if failed else "Failed check" if broken else "Exceptions in testing" if exceptions else
                "Evidence gap" if c["status"] == "implemented" else
                "Unassessed control" if c["status"] == "unknown" else "Control gap")
        tracked = (company.get("findings") or {}).get(fid) or {}
        due = tracked.get("due") or due
        status = tracked.get("status", "Open")
        acceptance = None
        if status == "Risk accepted":                               # valid to the end of its expiry date, then the finding is open again
            acceptance = {"by": tracked["approved_by"], "on": tracked["approved_on"], "expires": tracked["expires"],
                          "reason": tracked.get("note", ""), "expired": tracked["expires"] < today,
                          "check": "" if severity not in ("Critical", "High") or tracked["approved_by"] == company["roles"]["executive_sponsor"] else
                                   f"A {severity} risk accepted below the executive sponsor ({company['roles']['executive_sponsor']})"}
            if acceptance["expired"]:
                status = "Open"
        findings.append({
            "id": fid, "control": c["id"], "title": c["title"], "kind": kind, "severity": severity, "owner": c["owner"],
            "detail": {"Failed test": "Security testing failed: " + ", ".join(sorted({t["id"] for t in failed})) + ".",
                       "Failed check": f"Management reports this control as {c['stated'].lower()}, but automated checks failed: "
                                       + "; ".join(f"{x['id']} {x['observed']}" for x in broken) + ".",
                       "Evidence gap": (f"Management reports this control as implemented, but the evidence on file is dated "
                                        f"{c['evidence_date']:%d %b %Y}, over 12 months ago." if c["evidence_expired"] else
                                        "Management reports this control as implemented, but no evidence was provided."),
                       "Exceptions in testing": (f"An operating test on {c['operation']['latest']['tested_on']:%d %b %Y} found "
                                                 f"{c['operation']['latest']['exceptions']} {'exception' if c['operation']['latest']['exceptions'] == 1 else 'exceptions'} "
                                                 f"in a sample of {c['operation']['latest']['sample']}."
                                                 if exceptions else ""),
                       "Unassessed control": "No status was provided for this control.",
                       "Control gap": f"Management reports this control as {c['status_label'].lower()}."}[kind],
            "action": (f"Provide evidence: {c['evidence'][0].lower() + c['evidence'][1:]}" if kind == "Evidence gap" else
                       "Fix the failed checks (" + "; ".join(x["expected"] for x in broken) + "), then: " + c["remediation"][0].lower() + c["remediation"][1:]
                       if kind == "Failed check" else
                       "Find why the sampled items failed, correct them, and test a new sample. Then: " + c["remediation"][0].lower() + c["remediation"][1:]
                       if kind == "Exceptions in testing" else c["remediation"]),
            "checks": [x["id"] for x in broken],
            "obligations": sorted({o["id"] for o in duties}), "risks": [r["id"] for r in linked],
            "systems": sorted({o["system"] for o in duties} | {r["system"] for r in linked}) or c["scope"],
            "opened": start, "due": due, "days_open": (today - start).days,
            "overdue": status in ("Open", "In progress") and due < today,
            "status": status, "note": tracked.get("note", ""), "acceptance": acceptance})
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["due"], f["id"]))
    acceptances = sorted(({**f["acceptance"], "finding": f["id"], "title": f["title"], "severity": f["severity"]}
                          for f in findings if f["acceptance"]), key=lambda x: (x["expires"], x["finding"]))

    # ISO 42001 statement of applicability ---------------------------
    soa = []
    for ref, title in knowledge["iso42001_annex_a"].items():
        linked = [c for c in controls if ref in c["iso42001"]]
        active = [c for c in linked if c["applies"]]
        score = sum(c["score"] for c in active) / len(active) if active else 0.0
        soa.append({"ref": ref, "title": title, "applicable": bool(active), "controls": [c["id"] for c in active or linked],
                    "why": ("Needed to treat identified AI risks and meet applicable obligations" if active
                            else "Excluded: no system in scope uses this (" + ", ".join(sorted({c["applies_when"] for c in linked if c.get("applies_when")})) + ")"),
                    "score": score, "status": coverage_label(score).replace("Met", "Implemented").replace("Partly met", "Partly implemented").replace("Not met", "Not implemented") if active else "Not applicable"})

    # ISO 42001 clauses 4 to 10: the management system itself. Only management's statement decides readiness;
    # related controls are shown as support, because a working control does not prove the clause.
    clauses = []
    stated_ms = {str(k): v or {} for k, v in (company.get("management_system") or {}).items()}
    for k in knowledge["iso42001_clauses"]:
        declared = stated_ms.get(k["ref"], {})
        status = declared.get("status", "unknown")
        evidence = declared.get("evidence") or ""
        dated = declared.get("evidence_date")
        expired = bool(dated and evidence and dated + timedelta(days=EVIDENCE_LIFE_DAYS) <= today)
        linked = [by_id[i] for i in k["controls"] if by_id[i]["applies"]]
        support = sum(c["score"] for c in linked) / len(linked) if linked else None
        readiness = ("Ready" if status == "implemented" and evidence and not expired else
                     "Partly ready" if status in ("implemented", "partial") else
                     "Not ready" if status in ("planned", "not_implemented") else "Not assessed")
        clauses.append({**k, "status": status, "status_label": STATUS_LABEL[status], "evidence_ref": evidence, "evidence_date": dated,
                        "evidence_expired": expired, "owner": declared.get("owner") or company["roles"][k["owner_role"]],
                        "linked": [c["id"] for c in linked], "support": support, "readiness": readiness})

    # SOC 2 Trust Services Criteria: which criteria the AI controls support. Ours, not an AICPA mapping.
    soc2 = []
    for ref, item in knowledge["soc2_tsc"].items():
        linked = [c for c in controls if ref in c["soc2"]]
        active = [c for c in linked if c["applies"]]
        score = sum(c["score"] for c in active) / len(active) if active else 0.0
        soc2.append({"ref": ref, **item, "controls": [c["id"] for c in active or linked], "score": score if active else None,
                     "status": ("Outside this toolkit: needs general IT or privacy controls" if not linked else
                                "No AI control in scope" if not active else
                                coverage_label(score).replace("Partly met", "Partly supported").replace("Not met", "Not supported").replace("Met", "Supported"))})

    clocks = [{**k, "systems": hit} for k in knowledge["reporting_clocks"]
              if (hit := [s["id"] for s in systems if evaluate(k["when"], s["flags"])[0] is not False])]
    return {"today": today, "company": company, "systems": systems, "controls": controls, "obligations": obligations,
            "risks": risks, "vendors": vendors, "tests": tests, "findings": findings, "requests": requests, "acceptances": acceptances, "clauses": clauses, "soa": soa, "soc2": soc2, "clocks": clocks,
            "questions": sorted({q for o in obligations for q in o["questions"]}),
            "knowledge": knowledge, "reviews": list(open_reviews), "evidence": collected, "history": history,
            "verified": min(o["last_verified"] for o in knowledge["obligations"])}


def needs_impact_assessment(system):
    f = system["flags"]
    return bool(f["consequential"] or f["annex_iii"] or f["agentic"] or f["special_category"])


def open_findings(a):
    return [f for f in a["findings"] if f["status"] in ("Open", "In progress")]
