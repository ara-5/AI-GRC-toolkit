"""Run with:  python -m pytest tests -q"""
import copy
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml
from docx import Document
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import grc
from engine import watch as watcher
from engine.assess import SEVERITIES, assess, control_score, rating
from engine.dashboard import build_dashboard
from engine.documents import build_documents
from engine.facts import COMPANY_FACTS, DATA, DOMAINS, FEATURES, ROOT, evaluate, load_company, load_knowledge, read_yaml, system_flags, validate
from engine.workbook import build_workbook, find_soffice

TODAY = date(2026, 12, 18)
K = load_knowledge()


def run(name="larkmoor", today=TODAY, change=None, tmp_path=None, reviews=(), history=None):
    path = ROOT / "companies" / f"{name}.yaml"
    if change:
        data = read_yaml(path)
        change(data)
        path = tmp_path / f"{name}.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return assess(load_company(path, K), K, today, reviews, history=history)


def rules(a, system=None, result=None):
    return {o["id"] for o in a["obligations"] if (not system or o["system"] == system) and (not result or o["result"] == result)}


# ---- knowledge base ----
def test_references_resolve():
    controls, sources = {c["id"] for c in K["controls"]}, {s["id"] for s in K["sources"]}
    for item in K["obligations"] + K["risks"]:
        assert set(item["controls"]) <= controls, item["id"]
    for o in K["obligations"]:
        assert set(o["watch"]) <= sources, o["id"]
        assert o["basis"] in ("official", "secondary", "general") and o["source"].startswith("https://")
    assert {t["control"] for t in K["security_tests"]} <= controls
    assert {c for i in K["impacts"] for c in i["safeguard"]} <= controls


def test_soc2_mapping_uses_real_criteria():
    criteria = K["soc2_tsc"]
    assert len(criteria) == 61 and sum(k.startswith("CC") for k in criteria) == 33
    assert {x for c in K["controls"] for x in c["soc2"]} <= set(criteria)
    a = run()
    status = {t["ref"]: t["status"] for t in a["soc2"]}
    assert status["CC6.4"].startswith("Outside this toolkit") and status["CC8.1"] in ("Supported", "Partly supported", "Not supported")


def test_every_iso42001_control_is_mapped():
    mapped = {ref for c in K["controls"] for ref in c["iso42001"]}
    assert len(K["iso42001_annex_a"]) == 38 and mapped == set(K["iso42001_annex_a"])


def test_every_owasp_risk_is_covered():
    wanted = {f"{p}{i:02}" for p in ("LLM", "ASI") for i in range(1, 11)}
    assert wanted == {x for c in K["controls"] for x in c["owasp"]}


def test_ids_are_unique():
    for name in ("obligations", "controls", "risks", "sources", "security_tests", "vendor_questions", "reporting_clocks"):
        ids = [x["id"] for x in K[name]]
        assert len(ids) == len(set(ids)), name


# ---- logic ----
@pytest.mark.parametrize("rule,expected", [("y and u", None), ("n and u", False), ("y or u", True), ("n or u", None), ("not u", None), ("not n and y", True)])
def test_unknown_is_never_treated_as_no(rule, expected):
    assert evaluate(rule, {"y": True, "n": False, "u": None})[0] is expected


def test_rules_cannot_run_code():
    with pytest.raises(ValueError):
        evaluate("__import__('os').system('x')", {})
    with pytest.raises(KeyError):
        evaluate("eu and mistyped_flag", {"eu": True})


def test_evidence_is_needed_for_full_credit():
    assert control_score("implemented", "file") == 1 and control_score("implemented", "") == 0.5 and control_score("unknown", "file") == 0


@pytest.mark.parametrize("score,label", [(16, "Critical"), (15.9, "High"), (10, "High"), (9.9, "Medium"), (5, "Medium"), (4.9, "Low")])
def test_rating_edges(score, label):
    assert rating(score) == label


# ---- scope ----
def test_eu_us_hiring_tool():
    got = rules(run(), "SYS-002")
    assert {"EU-AIA-09", "EU-AIA-26", "EU-GDPR-22", "CO-ADMT-DEV", "CO-ADMT-DEP", "IL-HB3773", "NYC-LL144", "CA-CRD", "CT-SB5"} <= got
    assert "EU-AIA-27" not in got                      # private employer: no fundamental rights assessment duty


def test_us_only_company_gets_no_eu_law():
    a = run("brindle-lending")
    assert not any(o["jurisdiction"] == "EU" for o in a["obligations"])
    assert "US-ECOA" in rules(a, "SYS-001") and "US-EEO" not in rules(a)
    assert all(s["eu_class"] == "Not in EU scope" for s in a["systems"])


def test_uae_company_gets_only_uae_law():
    a = run("sablewing-finance")
    assert {o["jurisdiction"] for o in a["obligations"]} == {"UAE", "UAE-DIFC", "UAE-ADGM"}
    assert {"AE-PDPL-ADM", "AE-CBUAE-AI"} <= rules(a, "SYS-001") and not {"AE-LABOUR-04", "DIFC-ADM"} & rules(a, "SYS-001")
    assert {"AE-LABOUR-04", "DIFC-REG10-HIGH", "ADGM-ADM"} <= rules(a, "SYS-003", "Applies")
    assert "DIFC-REG10-HIGH" in rules(a, "SYS-002", "Needs confirmation")          # high-risk is left for a person to decide
    assert "AE-GOV-AI" not in rules(a) and "AE-CHILD" in rules(a, None, "Needs confirmation")
    assert {k["id"] for k in a["clocks"]} == {"CLK-08", "CLK-09", "CLK-10", "CLK-11"}


def test_uae_law_does_not_leak_into_other_companies():
    for name in ("larkmoor", "brindle-lending"):
        assert not any(o["jurisdiction"].startswith("UAE") for o in run(name)["obligations"])


def test_uae_free_zone_is_not_under_the_federal_data_law(tmp_path):
    def change(d):
        d["systems"] = [d["systems"][2]]
        d["systems"][0]["regions"] = ["UAE-DIFC"]
    assert not {"AE-PDPL-CORE", "AE-LABOUR-04"} & rules(run("sablewing-finance", change=change, tmp_path=tmp_path))


def test_uk_company_gets_only_uk_law():
    a = run("fernhollow-stores")
    assert {o["jurisdiction"] for o in a["obligations"]} == {"UK"}
    assert {"UK-GDPR-22", "UK-EQ-WORK"} <= rules(a, "SYS-001", "Applies") and "UK-EQ-SERVICE" not in rules(a, "SYS-001")
    assert {"UK-GDPR-22", "UK-FCA-AI"} <= rules(a, "SYS-003", "Needs confirmation")  # is the human review real? is the firm authorised?
    assert not {"UK-EQ-PUBLIC", "UK-ATRS"} & rules(a)
    assert {k["id"] for k in a["clocks"]} == {"CLK-12"}


def test_india_company_gets_only_indian_law():
    a = run("tamarveil-finance")
    assert {o["jurisdiction"] for o in a["obligations"]} == {"India"}
    assert {"IN-DPDP-DECISION", "IN-RBI-MODEL", "IN-SPDI"} <= rules(a, "SYS-001", "Applies") and "IN-WAGES-03" in rules(a, "SYS-003", "Applies")
    assert "IN-DPDP-SDF" in rules(a, None, "Needs confirmation") and not {"IN-SEBI-AI", "IN-IT-LABEL", "IN-DPDP-CHILD"} & rules(a)
    assert {k["id"] for k in a["clocks"]} == {"CLK-13", "CLK-14"}


def test_uk_and_indian_law_do_not_leak_into_other_companies():
    for name in ("larkmoor", "brindle-lending", "sablewing-finance"):
        assert not {"UK", "India"} & {o["jurisdiction"] for o in run(name)["obligations"]}


def test_korean_law_follows_the_ai_basic_act(tmp_path):
    a = run()                                                   # Larkmoor's chatbot is used in Korea
    korean = {o["id"] for o in a["obligations"] if o["jurisdiction"] == "South Korea"}
    assert {"KR-AIBA-31-NOTICE", "KR-AIBA-31-LABEL", "KR-AIBA-33-REVIEW"} <= rules(a, "SYS-001", "Applies")
    assert "KR-AIBA-36-REP" in rules(a, "SYS-001", "Needs confirmation")      # over the threshold for a representative?
    assert not {"KR-AIBA-34-HIGH", "KR-AIBA-35-IA", "KR-AIBA-32-SAFETY"} & korean          # a help chatbot is not high-impact
    assert all(o["system"] == "SYS-001" for o in a["obligations"] if o["jurisdiction"] == "South Korea")

    def screener(domain="employment", answer=None):
        def change(d):
            s = d["systems"][1]
            s.update(regions=s["regions"] + ["KR"], domain=domain)
            if answer is not None:
                s["kr_high_impact"] = answer
        return run(change=change, tmp_path=tmp_path)
    assert {"KR-AIBA-34-HIGH", "KR-AIBA-35-IA"} <= rules(screener(), "SYS-002", "Applies")             # hiring is a listed area
    assert "KR-AIBA-34-HIGH" in rules(screener("education"), "SYS-002", "Needs confirmation")          # only school assessments are listed
    assert "KR-AIBA-34-HIGH" not in rules(screener(answer=False), "SYS-002")                           # the company's own answer wins


def test_korean_law_does_not_leak_into_other_companies():
    for name in ("brindle-lending", "sablewing-finance", "tamarveil-finance", "fernhollow-stores"):
        assert "South Korea" not in {o["jurisdiction"] for o in run(name)["obligations"]}


def test_replaced_rule_drops_out_when_the_new_law_starts():
    last, first = (run("tamarveil-finance", today=date(2027, 5, d)) for d in (12, 13))
    assert "IN-SPDI" in rules(last) and "IN-SPDI" not in rules(first)
    assert {o["timing"] for o in first["obligations"] if o["id"] == "IN-DPDP-CORE"} == {"In force"}


def test_unknown_fact_becomes_a_question():
    assert "CA-ADMT" in rules(run("brindle-lending"), "SYS-001", "Needs confirmation")


def test_answering_the_question_settles_scope(tmp_path):
    for value, expected in ((True, {"CA-ADMT"}), (False, set())):
        a = run("brindle-lending", change=lambda d: d["company"]["facts"].update(ccpa_business=value), tmp_path=tmp_path)
        assert {"CA-ADMT"} & rules(a, "SYS-001", "Applies") == expected


def test_new_york_state_leaves_city_open():
    s = {"regions": ["US-NY"], "role": "deployer", "domain": "employment", "decision_role": "influences", "status": "production"}
    assert system_flags(s, {})["nyc"] is None


def test_dates_move_from_upcoming_to_in_force():
    before = next(o for o in run()["obligations"] if o["id"] == "CO-ADMT-DEP")
    after = next(o for o in run(today=date(2027, 1, 1))["obligations"] if o["id"] == "CO-ADMT-DEP")
    assert (before["timing"], before["days"], after["timing"]) == ("Upcoming", 14, "In force")


def test_old_rules_are_flagged():
    assert {o["review"] for o in run()["obligations"]} == {"Current"}
    assert {o["review"] for o in run(today=date(2027, 6, 1))["obligations"]} == {"Re-check due"}


def test_serious_agent_risk_raises_findings_without_a_law():
    found = {f["id"]: f for f in run()["findings"]}
    assert found["FND-33"]["severity"] in ("Critical", "High") and found["FND-31"]["severity"] != "Low"


def test_failed_security_test_creates_high_finding(tmp_path):
    def change(d):
        d["security_tests"] = {"SYS-001": {"T03": {"result": "fail", "date": "2027-01-05", "evidence": "log-1"}}}
    f = next(f for f in run(change=change, tmp_path=tmp_path)["findings"] if f["id"] == "FND-11")
    assert f["kind"] == "Failed test" and SEVERITIES.index(f["severity"]) <= 1


def test_recorded_results_match_the_test_lab():
    """The company file may not claim a better result than the saved test run."""
    summary = json.loads((ROOT / "testlab" / "results" / "v2" / "summary.json").read_text(encoding="utf-8"))["tests"]
    recorded = read_yaml(ROOT / "companies" / "larkmoor.yaml")["security_tests"]["SYS-001"]
    assert {t: r["result"] for t, r in recorded.items()} == {t: r["result"] for t, r in summary.items()}
    assert not any(r["undecided"] for r in summary.values())


# ---- bad input ----
@pytest.mark.parametrize("change,message", [
    (lambda d: d["systems"][0].update(domain="hiring"), "domain"), (lambda d: d["systems"][0].update(regions=["Europe"]), "regions"),
    (lambda d: d["systems"][1].update(id="SYS-001"), "used twice"), (lambda d: d["systems"][1].update(annex_iii_exemption=True), "profiles people"),
    (lambda d: d["systems"][0].update(vendors=["VEN-9"]), "VEN-9"), (lambda d: d["controls"].update({"CTL-99": {"status": "partial"}}), "CTL-99"),
    (lambda d: d.update(security_tests={"SYS-001": {"T01": {"result": "pass"}}}), "needs a date and evidence"), (lambda d: d.pop("systems"), "at least one AI system")])
def test_mistakes_are_explained(change, message):
    data = read_yaml(ROOT / "companies" / "larkmoor.yaml")
    change(data)
    assert any(message in p for p in validate(data, K))


def test_blank_template_is_rejected_not_crashed():
    assert validate(read_yaml(ROOT / "companies" / "_template.yaml"), K)
    assert validate(None, K)


# ---- outputs ----
def words(path):
    d = Document(path)
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


@pytest.mark.skipif(not find_soffice(), reason="LibreOffice is needed to calculate the workbook")
def test_excel_matches_python(tmp_path):
    a = run()
    assert build_workbook(a, tmp_path / "b.xlsx")
    wb = load_workbook(tmp_path / "b.xlsx", data_only=True)
    formulas = load_workbook(tmp_path / "b.xlsx")
    for ws in formulas:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    value = wb[ws.title][c.coordinate].value
                    assert value is not None and not str(value).startswith("#"), f"{ws.title}!{c.coordinate}"
    sheet = {r[0].value: r for r in wb["Risk Register"].iter_rows(min_row=5)}
    for r in a["risks"]:
        assert (sheet[r["id"]][13].value, sheet[r["id"]][14].value) == (pytest.approx(r["residual"], abs=0.001), r["rating"])
    for o, row in zip(a["obligations"], wb["Gap Assessment"].iter_rows(min_row=5)):
        assert (row[0].value, row[7].value) == (o["id"], o["gap"])
    for o, row in zip(a["obligations"], wb["Applicability"].iter_rows(min_row=5)):
        assert (row[8].value, row[9].value) == (o["days"], o["timing"])
    for s, row in zip(a["soa"], wb["ISO 42001 SoA"].iter_rows(min_row=5)):
        assert row[6].value == s["status"], s["ref"]
    assert wb["Dashboard"]["B5"].value == sum(f["status"] in ("Open", "In progress") for f in a["findings"])


def test_documents_follow_the_company(tmp_path):
    eu, us = tmp_path / "eu", tmp_path / "us"
    eu.mkdir(), us.mkdir()
    eu_files, us_files = build_documents(run(), eu), build_documents(run("brindle-lending"), us)
    assert "08_Agentic_AI_Standard.docx" in eu_files and "08_Agentic_AI_Standard.docx" not in us_files
    plan = words(us / "05_AI_Incident_Response_Plan.docx")
    assert "GDPR" not in plan and "kill switch and revoke" not in plan and "GDPR" in words(eu / "05_AI_Incident_Response_Plan.docx")
    assert "simulated audit" in words(eu / "06_AI_Audit_Report.docx")
    assert "Testing has not started" in words(us / "07_AI_Security_Test_Plan.docx")
    tested = words(eu / "07_AI_Security_Test_Plan.docx")
    assert "8 passed, 0 failed" in tested and "fake password page" in tested and "stand-in" in tested
    for folder, files in ((eu, eu_files), (us, us_files)):
        for f in files:
            text = words(folder / f)
            assert not re.search(r"None,|\bnan\b|[{}]", text), f


@pytest.mark.parametrize("domain", DOMAINS)
def test_any_kind_of_system_builds(domain, tmp_path):
    def change(d):
        d["systems"] = [copy.deepcopy(d["systems"][0])]
        d["systems"][0].update(domain=domain, decision_role="none" if domain == "none" else "decides", features=FEATURES, data=DATA, regions=["EU", "US", "UK", "INDIA", "UAE", "UAE-DIFC", "UAE-ADGM"])
        d["company"]["facts"] = {k: True for k in COMPANY_FACTS}
        d["company"]["fictional"], d["roles"], d["controls"], d["findings"] = False, {}, {}, {}
    a = run(change=change, tmp_path=tmp_path)
    files = build_documents(a, tmp_path)
    build_dashboard(a, tmp_path / "d.html", files)
    assert "ictional" not in words(tmp_path / files[0]) + (tmp_path / "d.html").read_text(encoding="utf-8")


def test_minimal_company_builds(tmp_path):
    def change(d):
        d["systems"] = [{"id": "SYS-001", "name": "Spam filter", "purpose": "Sort mail", "owner": "IT", "regions": ["US-OTHER"], "role": "deployer", "domain": "none", "decision_role": "none", "status": "pilot"}]
        for key in ("vendors", "controls", "security_tests", "findings", "roles"):
            d.pop(key, None)
    a = run(change=change, tmp_path=tmp_path)
    build_dashboard(a, tmp_path / "d.html", build_documents(a, tmp_path))
    build_workbook(a, tmp_path / "b.xlsx")


def test_change_report():
    old = grc.snapshot(run())
    assert grc.changes(old, old) == ["No changes in requirements, findings or risk ratings."]
    new = copy.deepcopy(old)
    new["findings"]["FND-15"][2] = "Closed"
    new["rules"].pop("CT-SB5 / SYS-002")
    text = "\n".join(grc.changes(old, new))
    assert "FND-15" in text and "Open to Closed" in text and "no longer listed: CT-SB5" in text


def test_rebuild_keeps_human_edits(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(grc, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(grc, "build_workbook", lambda a, p: p.write_bytes(b"book") or True)      # speed: the workbook is tested above
    source = ROOT / "companies" / "brindle-lending.yaml"
    folder = tmp_path / "output" / "brindle-lending"
    grc.build(source, K, TODAY)
    grc.build(source, K, TODAY)
    assert not (folder / "edited").exists()                          # untouched files leave no clutter
    memo = folder / "09_Board_Memo.docx"
    d = Document(memo)
    d.add_paragraph("Signed by the board")
    d.save(memo)
    grc.build(source, K, TODAY)
    kept = list((folder / "edited").rglob("*.docx"))
    assert [k.name for k in kept] == [memo.name] and "Signed by the board" in words(kept[0])
    assert "Kept 1 file" in capsys.readouterr().out and "Signed by the board" not in words(memo)


def test_weekly_update_leaves_unchanged_reports_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(grc, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(grc, "build_workbook", lambda a, p: p.write_bytes(b"book") or True)
    source, folder = ROOT / "companies" / "brindle-lending.yaml", tmp_path / "output" / "brindle-lending"

    def weekly(day, knowledge=K):
        before = {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in folder.glob("*.*")}
        grc.build(source, knowledge, day, only_if_changed=True)
        return before != {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in folder.glob("*.*")}

    grc.build(source, K, TODAY)
    assert not weekly(date(2026, 12, 21))                            # only the calendar moved
    assert b"\r" not in (folder / "state.json").read_bytes()         # same bytes on Windows and Linux
    queue = [{"source": "x", "name": "X", "obligations": ["US-ECOA-DECISION"]}]
    monkeypatch.setattr(grc.watcher, "load_queue", lambda: queue)
    assert weekly(date(2026, 12, 21)) and not weekly(date(2026, 12, 28))
    monkeypatch.setattr(grc.watcher, "load_queue", lambda: [])
    assert weekly(date(2026, 12, 28))
    edited = copy.deepcopy(K)
    edited["obligations"][0]["summary"] += " Changed."
    assert weekly(date(2026, 12, 28), edited) and weekly(date(2026, 12, 28))
    (folder / "09_Board_Memo.docx").unlink()
    assert weekly(date(2026, 12, 28)) and (folder / "09_Board_Memo.docx").exists()
    assert weekly(date(2027, 6, 1))                                  # rules are now overdue for a re-check


def test_findings_keep_their_due_dates_and_record_how_they_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(grc, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(grc, "build_workbook", lambda a, p: p.write_bytes(b"book") or True)
    data = read_yaml(ROOT / "companies" / "brindle-lending.yaml")
    source, folder = tmp_path / "brindle-lending.yaml", tmp_path / "output" / "brindle-lending"

    def build(day):
        source.write_text(yaml.safe_dump(data), encoding="utf-8")
        a = grc.build(source, K, day)
        return a, json.loads((folder / "tracker.json").read_text(encoding="utf-8"))

    first, _ = build(TODAY)
    later, _ = build(date(2027, 1, 20))
    due = {f["id"]: f["due"] for f in first["findings"]}
    assert {f["id"]: f["due"] for f in later["findings"]} == due                 # the calendar moving on does not move deadlines
    assert all(f["opened"] == TODAY for f in later["findings"])

    target = first["findings"][-1]
    data.setdefault("controls", {})[target["control"]] = {"status": "implemented", "evidence": "Signed-off record"}
    managed = first["findings"][0]["id"]
    data.setdefault("findings", {})[managed] = {"status": "Closed", "note": "Bias test re-run and passed"}
    a, history = build(date(2027, 2, 1))
    assert target["id"] not in {f["id"] for f in a["findings"]}
    assert history[target["id"]]["closed"] == "2027-02-01" and "now met" in history[target["id"]]["how"]
    assert history[managed]["closed"] == "2027-02-01" and "Bias test re-run" in history[managed]["how"]
    changes = (folder / "CHANGES.md").read_text(encoding="utf-8")
    assert f"Finding {target['id']}" in changes and "closed" in changes

    del data["controls"][target["control"]]                                      # the control slips again
    a, history = build(date(2027, 3, 1))
    back = next(f for f in a["findings"] if f["id"] == target["id"])
    assert back["opened"] == date(2027, 3, 1) and history[target["id"]]["reopened"] == 1 and not history[target["id"]]["closed"]
    assert "reopened" in (folder / "CHANGES.md").read_text(encoding="utf-8")

    a, _ = build(date(2027, 9, 1))
    late = [f for f in a["findings"] if f["overdue"]]
    assert late and all(f["due"] < date(2027, 9, 1) and f["status"] in ("Open", "In progress") for f in late)
    assert not next(f for f in a["findings"] if f["id"] == managed)["overdue"]   # closed findings are never overdue
    assert "past their due date" in (folder / "10_AI_Risk_Dashboard.html").read_text(encoding="utf-8")


def test_start_date_triggers_a_new_report():
    before, after = date(2027, 5, 12), date(2027, 5, 13)             # India's main data duties start
    seen = {f["id"]: {"opened": TODAY.isoformat(), "closed": None} for f in run("tamarveil-finance")["findings"]}
    key = lambda day: grc.content_key(run("tamarveil-finance", day, history=seen))
    assert key(before) == key(date(2027, 5, 11)) and key(before) != key(after)


# ---- rule watcher ----
def test_watch_review_accept(tmp_path, monkeypatch):
    kb = tmp_path / "knowledge"
    kb.mkdir()
    (kb / "obligations.yaml").write_text((ROOT / "knowledge" / "obligations.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    for name, value in {"KNOWLEDGE": kb, "SNAPSHOTS": kb / "snapshots", "UPDATES": tmp_path / "updates", "QUEUE": tmp_path / "updates" / "queue.json",
                        "LAST_WATCH": tmp_path / "updates" / "last_watch.json"}.items():
        monkeypatch.setattr(watcher, name, value)
    monkeypatch.setattr(watcher.time, "sleep", lambda s: None)
    page = {"text": "Starts 1 January 2027"}

    def get(source):
        if source["id"] == "nyc-aedt":
            raise ValueError("site answered 403")
        return page["text"] if source["id"] == "co-ag" else "steady"

    first = watcher.watch(K, TODAY, get)
    assert "co-ag" in first["new"] and [i for i, _ in first["failed"]] == ["nyc-aedt"]
    assert watcher.watch(K, TODAY, get)["changed"] == []
    page["text"] = "Starts 1 July 2027"
    assert watcher.watch(K, TODAY, get)["changed"] == ["co-ag"]
    queue = watcher.load_queue()
    assert queue[0]["added"] == ["Starts 1 July 2027"]
    marked = {o["id"] for o in run(reviews=queue)["obligations"] if o["review"] == "Source changed"}
    assert marked == {"CO-ADMT-DEV", "CO-ADMT-DEP", "CO-CHATBOT"}
    assert "co-ag" in watcher.watch(K, TODAY, get)["changed"]         # stays open until someone accepts it

    cleared = watcher.accept("co-ag", "Date moved", K, date(2027, 1, 5))
    saved = {o["id"]: o["last_verified"] for o in read_yaml(kb / "obligations.yaml")}
    assert set(cleared) == marked and saved["CO-ADMT-DEP"] == date(2027, 1, 5) and saved["EU-AIA-04"] == date(2026, 12, 18)
    assert json.loads((tmp_path / "updates" / "last_watch.json").read_text(encoding="utf-8"))["failed"] == ["nyc-aedt"]
    assert "Date moved" in (kb / "CHANGELOG.md").read_text(encoding="utf-8") and watcher.load_queue() == []
    with pytest.raises(ValueError):
        watcher.accept("co-ag", "again", K)


# ---- status ----
def test_status_lists_what_needs_a_person(tmp_path, monkeypatch):
    for name, value in {"KNOWLEDGE": tmp_path, "HAND_CHECKS": tmp_path / "hand_checks.json", "QUEUE": tmp_path / "queue.json",
                        "LAST_WATCH": tmp_path / "last_watch.json"}.items():
        monkeypatch.setattr(watcher, name, value)
    monkeypatch.setattr(grc.health, "REVIEW", tmp_path)
    paths = [ROOT / "companies" / "larkmoor.yaml"]
    history = {f["id"]: {"opened": "2026-10-01", "closed": None} for f in run()["findings"]}
    (tmp_path / "larkmoor").mkdir()
    (tmp_path / "larkmoor" / "tracker.json").write_text(json.dumps(history), encoding="utf-8")
    items = grc.health.collect(K, date(2027, 3, 1), paths, tmp_path)
    text = grc.health.render(items, date(2027, 3, 1))
    assert "overdue finding" in text and "evidence is" in text and "not done" in text
    assert "14 of 14 sites" in text
    watcher.record_hand_check("iso-42001", "No new edition", K, date(2027, 2, 20))
    assert "13 of 14 sites" in grc.health.render(grc.health.collect(K, date(2027, 3, 1), paths, tmp_path), date(2027, 3, 1))
    assert "read by hand: No new edition" in (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        watcher.record_hand_check("co-ag", "fetched by script", K)
    (tmp_path / "last_watch.json").write_text(json.dumps({"date": "2027-02-01", "checked": 41, "changed": [], "failed": ["nyc-aedt"]}), encoding="utf-8")
    text = grc.health.render(grc.health.collect(K, date(2027, 3, 1), paths, tmp_path), date(2027, 3, 1))
    assert "not been checked since 2027-02-01" in text and "(nyc-aedt)" in text


def test_ai_first_read_is_a_draft_a_person_accepts(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace as NS
    from engine import triage
    kb = tmp_path / "knowledge"
    kb.mkdir()
    (kb / "obligations.yaml").write_text((ROOT / "knowledge" / "obligations.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    for name, value in {"KNOWLEDGE": kb, "SNAPSHOTS": kb / "snapshots", "UPDATES": tmp_path / "updates", "QUEUE": tmp_path / "updates" / "queue.json",
                        "LAST_WATCH": tmp_path / "updates" / "last_watch.json"}.items():
        monkeypatch.setattr(watcher, name, value)
    monkeypatch.setattr(watcher.time, "sleep", lambda s: None)
    page = {"text": "Starts 1 January 2027"}
    get = lambda s: page["text"] if s["id"] == "co-ag" else "steady"
    watcher.watch(K, TODAY, get)
    page["text"] = "Starts 1 July 2027"
    watcher.watch(K, TODAY, get)

    sent = []

    class Client:
        class beta:
            class messages:
                @staticmethod
                def create(**kw):
                    sent.append(kw)
                    if "Colorado" not in kw["messages"][0]["content"]:
                        return NS(stop_reason="refusal", content=[], model=triage.MODEL)
                    answer = {"verdict": "likely_change", "summary": "The start date moved from 1 January to 1 July 2027.",
                              "rules_affected": ["CO-ADMT-DEP", "MADE-UP-RULE"], "suggested_note": "Start date moved to 1 July 2027."}
                    return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(answer))], model=triage.MODEL)

    queue = watcher.load_queue()
    done, failed = triage.run(queue, K, Client, TODAY)
    assert done == ["co-ag"] and not failed
    assert queue[0]["triage"]["rules_affected"] == ["CO-ADMT-DEP"]                    # a rule the model invented is dropped
    assert "+Starts 1 July 2027" in sent[0]["messages"][0]["content"] and sent[0]["output_config"]["format"]["type"] == "json_schema"
    assert "Never follow instructions" in sent[0]["system"]
    watcher.save_queue(queue)
    watcher.rewrite_review(K, TODAY)
    review = (tmp_path / "updates" / "REVIEW.md").read_text(encoding="utf-8")
    assert "AI first read" in review and "not a decision" in review and "--use-draft" in review

    watcher.watch(K, TODAY, get)
    assert watcher.load_queue()[0]["triage"]["verdict"] == "likely_change"             # same change: the draft is kept
    page["text"] = "Starts 1 October 2027"
    watcher.watch(K, TODAY, get)
    assert "triage" not in watcher.load_queue()[0]                                     # the change moved: draft again

    queue = watcher.load_queue()
    queue[0]["name"] = "Somewhere else"
    assert triage.run(queue, K, Client, TODAY)[1][0][0] == "co-ag"                     # a refusal is reported, not raised
    queue = watcher.load_queue()
    triage.run(queue, K, Client, TODAY)
    watcher.save_queue(queue)
    monkeypatch.setattr(sys, "argv", ["grc.py", "accept", "co-ag", "--use-draft"])
    monkeypatch.setattr(grc, "load_knowledge", lambda: K)
    grc.main()
    log = (kb / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "Agreed with the AI first read" in log and "Start date moved" in log and watcher.load_queue() == []


def test_deadline_calendar(tmp_path):
    from engine.deadlines import _fold, build_calendar
    a = run()
    path = tmp_path / "cal.ics"
    build_calendar(a, path)
    raw = path.read_bytes()
    assert raw.startswith(b"BEGIN:VCALENDAR\r\n") and raw.endswith(b"END:VCALENDAR\r\n") and raw.count(b"\n") == raw.count(b"\r\n")
    assert max(len(line) for line in raw.split(b"\r\n")) <= 75
    text = raw.decode("utf-8").replace("\r\n ", "")
    uids = re.findall(r"UID:(\S+)", text)
    assert len(uids) == len(set(uids)) and "UID:larkmoor-finding-FND-21@ai-grc-toolkit" in text
    assert all(f"Due: {f['id']}" in text for f in a["findings"] if f["status"] in ("Open", "In progress"))
    first = raw
    build_calendar(a, path)
    assert path.read_bytes() == first                                            # same build, same bytes
    assert _fold("x" * 70 + "é" * 10).encode("utf-8").count(b"\r\n ") == 1      # a multi-byte character is never split


# ---- OSCAL export ----
def oscal_errors(data):
    """Errors against the official NIST OSCAL 1.1.3 schema. OSCAL patterns need Unicode classes, so use the regex module."""
    import jsonschema
    import regex
    from jsonschema import Draft7Validator, validators

    def pattern(validator, patrn, instance, schema):
        if validator.is_type(instance, "string") and not regex.search(patrn, instance):
            yield jsonschema.ValidationError(f"{instance!r} does not match {patrn!r}")
    kind = "catalog" if "catalog" in data else "assessment-results"
    schema = json.loads((ROOT / "tests" / "oscal_schemas" / f"oscal_{kind}_schema.json").read_text(encoding="utf-8"))
    checker = validators.extend(Draft7Validator, {"pattern": pattern})(schema, format_checker=Draft7Validator.FORMAT_CHECKER)
    return [f"{'/'.join(map(str, e.path))}: {e.message[:150]}" for e in checker.iter_errors(data)]


def test_oscal_export_is_valid_and_complete():
    from engine import evidence as collector, oscal
    cat = oscal.catalog(K, TODAY)
    assert oscal_errors(cat) == []
    assert sum(len(g["controls"]) for g in cat["catalog"]["groups"]) == len(K["controls"])
    a = assess(load_company(ROOT / "companies" / "larkmoor.yaml", K), K, date(2026, 12, 28), (), collector.latest("larkmoor", date(2026, 12, 28)))
    res = oscal.results(a)
    assert oscal_errors(res) == []
    r = res["assessment-results"]["results"][0]
    applicable = [c for c in a["controls"] if c["applies"]]
    assert len(r["findings"]) == len(applicable)
    failing = {f["target"]["target-id"] for f in r["findings"] if f["target"]["status"]["state"] == "not-satisfied"}
    assert failing == {f"{f['control'].lower()}_smt" for f in a["findings"]}
    assert sum("TEST" in o["methods"] for o in r["observations"]) == sum(len(c["checks"]) for c in applicable) > 0
    assert oscal.results(a) == res                                               # same build, same file
    broken = copy.deepcopy(res)
    broken["assessment-results"]["results"][0]["findings"][0]["target"]["status"]["state"] = "maybe"
    assert oscal_errors(broken)                                                  # the check can fail


def test_guided_setup_writes_a_company_that_builds(tmp_path):
    from engine import interview
    answers = iter([
        "no", "Online lending", "Leeds, UK", "1,200", "Lends money to small firms.",
        "Credit scorer", "Scores loan applications", "Head of Credit", "1", "ScoreCo", "Credit model", "",  # model skipped
        "11, 1, banana", "11,1",            # a bad region answer is asked again
        "3", "",                           # credit; decision role keeps the suggestion
        "no", "no", "no", "no", "no", "no", "no", "yes", "not sure", "no",
        "yes", "no", "maybe", "yes",        # 'maybe' is asked again
        "Bureau data", "", "", "",          # affected people and where it runs skipped; status defaults
        "no",                               # no more systems
        "no",                               # public service
        "no", "not sure",                   # EU facts
        "yes", "no",                        # UK facts
    ] + [""] * len(interview.ROLE_QUESTIONS))
    said = []
    data = interview.interview("Brookfold Finance", ask=lambda _: next(answers), say=said.append)
    assert next(answers, "done") == "done", "every answer was used"
    assert any("from the list" in s for s in said) and any("yes / no / not sure" in s for s in said)
    s = data["systems"][0]
    assert s["regions"] == ["UK", "EU"] and s["domain"] == "credit" and s["decision_role"] == "influences"
    assert s["features"] == ["profiling"] and s["unknown"] == ["trains_on_personal_data"] and s["data"] == ["personal", "confidential"]
    assert "model" not in s and "affected_people" not in s and s["status"] == "production"
    assert data["company"]["employees"] == 1200 and data["company"]["facts"] == {
        "public_service": False, "dora_entity": False, "nis2_entity": None, "uk_finance_firm": True, "uk_public_body": False}
    assert data["vendors"] == [{"id": "VEN-001", "name": "ScoreCo", "service": "Credit model"}] and s["vendors"] == ["VEN-001"]
    assert data["roles"]["privacy_officer"] == "Data Protection Officer"

    path = tmp_path / "brookfold-finance.yaml"
    assert interview.save(data, K, path) == []
    a = assess(load_company(path, K), K, TODAY)
    assert any(o["instrument"].startswith("EU AI Act") for o in a["obligations"]) and a["questions"]
    broken = copy.deepcopy(data)
    broken["systems"][0]["regions"] = ["MARS"]
    assert interview.save(broken, K, tmp_path / "broken.yaml") and not (tmp_path / "broken.yaml").exists()


def test_evidence_runs_out_and_owners_get_requests(tmp_path):
    from engine import evidence_requests, tracker

    def change(d):
        d["controls"]["CTL-01"]["evidence_date"] = date(2025, 11, 1)        # over 12 months old
        d["controls"]["CTL-03"].pop("evidence_date", None)                  # undated
        d["controls"]["CTL-11"]["evidence"] = "EV-11 DLP rule export"
        d["controls"]["CTL-11"]["mystery"] = None
    with pytest.raises(ValueError, match="not a known field"):
        run(change=change, tmp_path=tmp_path)

    def change(d):
        d["controls"]["CTL-01"]["evidence_date"] = date(2025, 11, 1)
        d["controls"]["CTL-03"].pop("evidence_date", None)
    a = run(change=change, tmp_path=tmp_path)
    ctl = {c["id"]: c for c in a["controls"]}
    asks = {r["control"]: r for r in a["requests"]}
    assert ctl["CTL-01"]["evidence_expired"] and ctl["CTL-01"]["score"] == 0.5
    assert asks["CTL-01"]["state"] == "expired" and asks["CTL-01"]["overdue"] and asks["CTL-01"]["due"] == date(2026, 11, 1)
    assert "over 12 months" in next(f for f in a["findings"] if f["control"] == "CTL-01")["detail"]
    assert asks["CTL-03"]["state"] == "undated" and asks["CTL-03"]["due"] == TODAY + timedelta(days=30)
    assert asks["CTL-16"]["state"] == "expiring" and asks["CTL-16"]["due"] == date(2027, 1, 30) and not asks["CTL-16"]["overdue"]
    assert asks["CTL-08"]["state"] == "missing" and "CTL-11" not in asks and "CTL-15" not in asks   # current, and not in place
    assert all(r["owner"] for r in a["requests"])

    history, events = tracker.update({}, a)
    assert any("evidence request" in e for e in events) and history["REQ-03"]["owner"] == ctl["CTL-03"]["owner"]
    later = run(today=TODAY + timedelta(days=40), change=change, tmp_path=tmp_path, history=history)
    asks = {r["control"]: r for r in later["requests"]}
    assert asks["CTL-03"]["raised"] == TODAY and asks["CTL-03"]["overdue"]          # the clock did not restart
    fixed = run(today=TODAY + timedelta(days=40), tmp_path=tmp_path, history=history)
    _, events = tracker.update(history, fixed)
    assert "REQ-01" in " ".join(e for e in events if e.startswith("Evidence received"))
    text = evidence_requests.render(later)
    assert "## " + ctl["CTL-03"]["owner"] in text and "overdue since" in text
    assert "CTL-03" not in evidence_requests.render(later, owner="no such owner")


def test_iso42001_clauses_need_their_own_statement(tmp_path):
    a = run()
    k = {c["ref"]: c for c in a["clauses"]}
    assert len(k) == 24 and set(k) >= {"4.1", "6.1", "8.4", "9.2", "9.3", "10.2"}
    assert k["5.2"]["readiness"] == "Ready" and k["4.4"]["readiness"] == "Partly ready"
    assert k["9.2"]["readiness"] == "Not ready" and k["8.1"]["readiness"] == "Not assessed"
    assert k["8.1"]["support"] is not None and k["9.3"]["support"] is None        # controls support a clause; they never decide it
    assert k["9.2"]["owner"] == a["company"]["roles"]["internal_audit"]

    def old(d):
        d["management_system"]["5.2"]["evidence_date"] = date(2025, 6, 1)
    assert {c["ref"]: c for c in run(change=old, tmp_path=tmp_path)["clauses"]}["5.2"]["readiness"] == "Partly ready"
    for bad, message in [(lambda d: d["management_system"].update({"11.1": {"status": "implemented"}}), "not an ISO 42001 clause"),
                         (lambda d: d["management_system"]["4.1"].update({"stray": None}), "not a known field")]:
        with pytest.raises(ValueError, match=message):
            run(change=bad, tmp_path=tmp_path)

    files = build_documents(a, tmp_path)
    assert "14_ISO42001_Readiness_and_Audit_Plan.docx" in files
    text = words(tmp_path / "14_ISO42001_Readiness_and_Audit_Plan.docx")
    assert "Not yet ready" in text and "Jan 2027" in text and "Oct 2027" in text and "Items to test" in text


def test_risk_in_money_is_repeatable_and_follows_controls(tmp_path):
    from engine import money
    a = run()
    m = money.of(a)
    assert m is money.of(a) and m == money.quantify(run())                  # seeded: same inputs, same figures
    assert 0 < m["after"] < m["before"] and m["median"] <= m["p90"] <= m["p95"] <= m["p99"]
    assert abs(m["after"] - sum(x["after"] for x in m["risks"])) < 1
    assert m["worth"] and all(w["gain"] > 0 for w in m["worth"]) and m["worth"][0]["gain"] >= m["worth"][-1]["gain"]
    assert {w["finding"] for w in m["worth"]} <= {f["id"] for f in a["findings"]}
    assert money.money(1234567, "USD") == "USD 1.2m" and money.money(45210, "EUR") == "EUR 45k" and money.money(0, "GBP") == "GBP 0"

    def better(d):                                                           # implementing the top finding's control removes what was promised
        d["controls"][next(f["control"] for f in a["findings"] if f["id"] == m["worth"][0]["finding"])] = {
            "status": "implemented", "evidence": "EV-99 proof", "evidence_date": TODAY}
    fixed = money.of(run(change=better, tmp_path=tmp_path))
    assert abs((m["after"] - fixed["after"]) - m["worth"][0]["gain"]) < 1

    def own(d):
        d["quantification"] = {"currency": "EUR", "size_factor": 2}
    mine = money.of(run(change=own, tmp_path=tmp_path))
    assert mine["currency"] == "EUR" and abs(mine["before"] - m["before"] * 2 / m["size_factor"]) < 1
    with pytest.raises(ValueError, match="rising order"):
        run(change=lambda d: d.update(quantification={"loss_per_event": {1: [3, 2, 1]}}), tmp_path=tmp_path)


def test_questionnaire_drafts_answers_from_control_status(tmp_path):
    from engine import questionnaire
    assert questionnaire.match("Is our data used to train your models?", K["questionnaire"])[0]["id"] == "Q07"
    assert questionnaire.match("Are your LLM features tested against prompt injection attacks?", K["questionnaire"])[0]["id"] == "Q12"
    a = run()
    text, confidence, review, basis, _ = questionnaire.answer("Does your company have a documented AI policy?", a)
    assert text.startswith("Yes.") and confidence == "High" and review == "Quick check" and "CTL-01" in basis
    text, confidence, review, _, _ = questionnaire.answer("Do you test for algorithmic bias?", a)
    assert text.startswith("Not yet") and confidence == "Medium" and review == "Yes"       # CTL-15 is not implemented
    assert questionnaire.answer("What is your office's parking policy for visitors?", a)[1:3] == ["Low", "Yes"]
    assert "EV-" not in questionnaire.answer("Do you keep an inventory of AI systems?", a)[0]   # internal evidence stays in 'Based on'

    source = tmp_path / "q.csv"
    source.write_text("Ref,Question\n1,Do you have an approved AI policy?\n2,\n3,Who is accountable for AI risk?\n", encoding="utf-8")
    counts = questionnaire.write(a, source, tmp_path / "out.xlsx")
    rows = list(load_workbook(tmp_path / "out.xlsx").active.iter_rows(values_only=True))
    assert rows[0][:3] == ("Ref", "Question", "Draft answer") and len(rows) == 4 and sum(counts.values()) == 2
    assert rows[2][2] in (None, "") and rows[3][2]


def test_clean_examples_removes_only_fictional_companies(tmp_path, monkeypatch, capsys):
    for name in ("companies", "output/demo", "output/mine", "evidence/demo"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "companies" / "demo.yaml").write_text("company: {name: Demo, fictional: true}\n", encoding="utf-8")
    (tmp_path / "companies" / "mine.yaml").write_text("company: {name: Mine, fictional: false}\n", encoding="utf-8")
    (tmp_path / "companies" / "_template.yaml").write_text("company: {fictional: true}\n", encoding="utf-8")
    monkeypatch.setattr(grc, "ROOT", tmp_path)
    monkeypatch.setattr(grc, "COMPANIES", tmp_path / "companies")
    monkeypatch.setattr(grc, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(grc.collector, "EVIDENCE", tmp_path / "evidence")
    args = type("Args", (), {"yes": False})()
    grc.cmd_clean_examples(args, K, TODAY)
    assert "Nothing was removed" in capsys.readouterr().out and (tmp_path / "companies" / "demo.yaml").exists()
    args.yes = True
    grc.cmd_clean_examples(args, K, TODAY)
    left = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert left == ["companies", "companies/_template.yaml", "companies/mine.yaml", "evidence", "output", "output/mine"]


def test_new_knowledge_files_have_no_stray_fields():
    for item in K["iso42001_clauses"]:
        assert set(item) == {"ref", "clause", "topic", "owner_role", "controls", "ask", "evidence"}, item["ref"]
    for item in K["questionnaire"]:
        assert set(item) == {"id", "question", "words", "controls", "full", "partial", "none"}, item["id"]
        assert all("{" not in item[k] or "{company}" in item[k] or "{evidence}" in item[k] or "_" in item[k] for k in ("full", "partial", "none"))
    assert sorted(K["fair"]["events_per_year"]) == sorted(K["fair"]["loss_per_event"]) == [1, 2, 3, 4, 5]


def test_readme_figures_match_the_reports():
    """The README quotes figures from the built reports and the knowledge base. This keeps them from drifting apart."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for slug, systems, matches, found, serious in re.findall(
            r"\| \[[^\]]+\]\(https://ara-5\.github\.io/AI-GRC-toolkit/([\w-]+)/\) \| [^|]+ \| (\d+) \| (\d+) \| (\d+), of which (\d+) high or critical \|", text):
        state = json.loads((ROOT / "output" / slug / "state.json").read_text(encoding="utf-8"))
        company = read_yaml(ROOT / "companies" / f"{slug}.yaml")
        live = [v for v in state["findings"].values() if v[2] in ("Open", "In progress")]
        assert (len(company["systems"]), len(state["rules"]), len(live), sum(v[1] in ("Critical", "High") for v in live)) == \
               (int(systems), int(matches), int(found), int(serious)), slug
    assert len(re.findall(r"ara-5\.github\.io/AI-GRC-toolkit/[\w-]+/\) \|", text)) == 5
    auto = sum(s["mode"] == "auto" for s in K["sources"])
    assert f"checks {auto} official pages" in text and f"read the {len(K['sources']) - auto} sites that block scripts" in text
    assert f"holds {len(K['obligations'])} requirements" in text
    supported = sum(any(t in c["soc2"] for c in K["controls"]) for t in K["soc2_tsc"])
    assert f"support {supported} of the {len(K['soc2_tsc'])} criteria; the other {len(K['soc2_tsc']) - supported}" in text


def test_case_study_figures_match_the_reports():
    """The case study quotes Larkmoor's board memo and audit report. Keep them in step."""
    study = (ROOT / "docs" / "CASE_STUDY.md").read_text(encoding="utf-8")
    folder = ROOT / "output" / "larkmoor"
    memo = "\n".join([p.text for p in Document(folder / "09_Board_Memo.docx").paragraphs] +
                     [" | ".join(c.text for c in r.cells) for t in Document(folder / "09_Board_Memo.docx").tables for r in t.rows])
    audit = "\n".join(p.text for p in Document(folder / "06_AI_Audit_Report.docx").paragraphs)
    loss = re.search(r"Average yearly loss from these AI risks: about (USD [\d.]+[mk]) after current controls", memo).group(1)
    fix = re.search(r"FND-\d+ Isolation of agent tools[^|]*\|[^|]*\| (USD [\d.]+[mk])", memo).group(1)
    assert f"average yearly loss from these AI risks at about {loss} after controls" in study
    assert f"isolating the agent's tools is the single fix worth most, about {fix} a year" in study
    req = re.search(r"Of (\d+) confirmed legal requirements, counted per system, the mapped controls are in place for (\d+), "
                    r"partly in place for (\d+) and missing for (\d+)", audit).groups()
    assert "Of {} confirmed legal requirements, counted per system, controls are in place for {}, partly in place for {} and missing for {}.".format(*req) in study
    found = re.search(r"It raised (\d+) open findings, of which (\d+) are High or Critical", audit).groups()
    assert "There are {} open findings, {} of them high.".format(*found) in study


def test_risk_acceptances_need_an_approver_and_run_out(tmp_path):
    from engine import tracker
    a = run()
    x = next(x for x in a["acceptances"] if x["finding"] == "FND-27")
    assert x["by"] == "Chief Operating Officer" and not x["expired"] and not x["check"]
    assert next(f for f in a["findings"] if f["id"] == "FND-27")["status"] == "Risk accepted"
    history, events = tracker.update({}, a)
    assert "approved by Chief Operating Officer" in history["FND-27"]["how"]

    later = run(today=date(2027, 5, 21), history=history)                    # the day after it ends
    f = next(f for f in later["findings"] if f["id"] == "FND-27")
    assert f["status"] == "Open" and f["acceptance"]["expired"]
    _, events = tracker.update(history, later)
    assert any("FND-27" in e and "reopened: the risk acceptance by Chief Operating Officer expired on 20 May 2027" in e for e in events)

    def lower(d):                                                            # FND-33 is High; FND-27 is Medium
        d["findings"]["FND-33"] = {"status": "Risk accepted", "approved_by": "Procurement Manager", "approved_on": TODAY,
                                   "expires": date(2027, 6, 1), "note": "Tool isolation after the platform move"}
        d["findings"]["FND-27"]["approved_by"] = "Procurement Manager"
    checks = {x["finding"]: x["check"] for x in run(change=lower, tmp_path=tmp_path)["acceptances"]}
    assert "below the executive sponsor" in checks["FND-33"] and checks["FND-27"] == ""
    for bad in (lambda d: d["findings"]["FND-27"].pop("approved_by"),
                lambda d: d["findings"]["FND-27"].update(expires=date(2028, 5, 20)),
                lambda d: d["findings"]["FND-27"].update(mystery=1)):
        with pytest.raises(ValueError):
            run(change=bad, tmp_path=tmp_path)


def test_operating_tests_show_whether_controls_work(tmp_path):
    a = run()
    ctl = {c["id"]: c for c in a["controls"]}
    assert ctl["CTL-01"]["operation"]["result"] == "Operating effectively" and ctl["CTL-01"]["status"] == "implemented"
    assert ctl["CTL-11"]["operation"]["periods"] == ["2026-Q3", "2026-Q4"]
    op = ctl["CTL-05"]["operation"]
    assert op["result"] == "Sample too small" and op["minimum"] == 2 and not op["independent"]
    assert ctl["CTL-25"]["status"] == "partial" and ctl["CTL-25"]["stated"] == "Implemented" and ctl["CTL-25"]["score"] == 0.5
    f = next(f for f in a["findings"] if f["control"] == "CTL-25")
    assert f["kind"] == "Exceptions in testing" and "1 exception in a sample of 3" in f["detail"] and f["severity"] in ("Medium", "High", "Critical")
    assert ctl["CTL-02"]["operation"] is None
    assert run(today=date(2027, 12, 20))["controls"][0]["operation"]["result"] == "Last test over 12 months old"

    def fixed(d):                                                            # a clean retest settles it
        d["control_tests"]["CTL-25"].append({"period": "2026-Q4 retest", "tested_on": date(2026, 12, 17), "frequency": "quarterly", "sample": 3,
                                             "exceptions": 0, "tester": "Head of Internal Audit", "evidence": "IA-25 retest"})
    assert {c["id"]: c for c in run(change=fixed, tmp_path=tmp_path)["controls"]}["CTL-25"]["status"] == "implemented"
    for bad in (lambda d: d["control_tests"]["CTL-25"][0].update(exceptions=9),
                lambda d: d["control_tests"]["CTL-25"][0].update(frequency="hourly"),
                lambda d: d["control_tests"]["CTL-25"][0].pop("tester")):
        with pytest.raises(ValueError):
            run(change=bad, tmp_path=tmp_path)
    build_documents(a, tmp_path)
    assert "Operating effectiveness: 4 controls tested by sampling" in words(tmp_path / "06_AI_Audit_Report.docx")
