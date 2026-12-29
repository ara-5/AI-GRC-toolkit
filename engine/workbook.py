"""Build the linked Excel workbook. Scores are live formulas, so edits in Excel recalculate."""
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import money
from .evidence import MAX_AGE_DAYS
from .assess import DUE_DAYS, EVIDENCE_LIFE_DAYS, MIN_SAMPLE, MAX_REDUCTION, REQUEST_DAYS, SEVERITIES, STALE_DAYS, STATUS_LABEL
from .facts import FINDING_STATUS

FONT = "Arial"
NAVY, PALE, INPUT = "1F3A5F", "EEF2F7", "FFF9E5"
LINE = Border(*[Side(style="thin", color="D5DBE3")] * 4)
FILLS = {"Critical": "F4B6B6", "High": "F9CFAE", "Medium": "FCE9A9", "Low": "CDEBD0",
         "Not met": "F4B6B6", "Partly met": "FCE9A9", "Met": "CDEBD0", "Confirm scope first": "DCE3EC",
         "Needs confirmation": "DCE3EC", "Open": "F9CFAE", "In progress": "FCE9A9", "Closed": "CDEBD0",
         "Not implemented": "F4B6B6", "Planned": "F9CFAE", "Unknown": "DCE3EC", "Partial": "FCE9A9", "Implemented": "CDEBD0",
         "Partly implemented": "FCE9A9", "Source changed": "F4B6B6", "Re-check due": "FCE9A9", "Prohibited: stop use": "F4B6B6", "High-risk": "F9CFAE",
         "Pass": "CDEBD0", "Fail": "F4B6B6", "Not readable": "DCE3EC",
         "Supported": "CDEBD0", "Partly supported": "FCE9A9", "Not supported": "F4B6B6",
         "Ready": "CDEBD0", "Partly ready": "FCE9A9", "Not ready": "F4B6B6", "Not assessed": "DCE3EC"}
HEAD = 4                       # header row on every register


def _day(value):
    return date.fromisoformat(value) if isinstance(value, str) else value
FIRST = HEAD + 1


def _sheet(wb, title, subtitle, headers, widths, rows, inputs=(), colour=()):
    """Write one register. inputs = columns people may edit; colour = columns with rating colours."""
    ws = wb.create_sheet(title)
    ws["A1"], ws["A2"] = title, subtitle
    ws["A1"].font = Font(name=FONT, size=15, bold=True, color=NAVY)
    ws["A2"].font = Font(name=FONT, size=9, color="5B6775")
    for col, (text, width) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(HEAD, col, text)
        cell.font = Font(name=FONT, size=9, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = LINE
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[HEAD].height = 30
    for r, row in enumerate(rows, FIRST):
        lines = 1
        for col, value in enumerate(row, 1):
            cell = ws.cell(r, col, value)
            cell.font = Font(name=FONT, size=9, color="0000FF" if headers[col - 1] in inputs else "1B232D")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = LINE
            if hasattr(value, "year"):
                cell.number_format = "dd mmm yyyy"
            if headers[col - 1] in inputs:
                cell.fill = PatternFill("solid", fgColor=INPUT)
            if isinstance(value, str) and not value.startswith("="):
                lines = max(lines, sum(-(-max(len(p), 1) // max(int(widths[col - 1] * 1.05), 1)) for p in value.split("\n")))
        ws.row_dimensions[r].height = min(max(15, 12.5 * lines + 3), 200)
    last = HEAD + len(rows)
    ws.freeze_panes = ws.cell(FIRST, 3)
    ws.auto_filter.ref = f"A{HEAD}:{get_column_letter(len(headers))}{max(last, HEAD)}"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{HEAD}:{HEAD}"
    for name in colour:
        _colour(ws, f"{get_column_letter(headers.index(name) + 1)}{FIRST}:{get_column_letter(headers.index(name) + 1)}{max(last, FIRST)}")
    return ws, last


def _colour(ws, area):
    for word, fill in FILLS.items():
        ws.conditional_formatting.add(area, CellIsRule(operator="equal", formula=[f'"{word}"'], fill=PatternFill("solid", bgColor=fill)))


def _dropdown(ws, options, area):
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(area)


def build_workbook(a, path):
    company = a["company"]["company"]
    wb = Workbook()
    wb.remove(wb.active)
    front = wb.create_sheet("Dashboard")
    tag = "Fictional company, illustrative data. " if company["fictional"] else ""

    n_ctl = len(a["controls"])
    ctl_ids, ctl_score = f"Controls!$A${FIRST}:$A${HEAD + n_ctl}", f"Controls!$I${FIRST}:$I${HEAD + n_ctl}"

    def mean(cell):
        hit = f"ISNUMBER(SEARCH({ctl_ids},{cell}))"
        return f"SUMPRODUCT({hit}*{ctl_score})/SUMPRODUCT(--{hit})"

    def rate(cell):
        return f'IF({cell}>=Settings!$B$7,"Critical",IF({cell}>=Settings!$B$8,"High",IF({cell}>=Settings!$B$9,"Medium","Low")))'

    # AI inventory
    vendors = {v["id"]: v["name"] for v in a["vendors"]}
    _sheet(wb, "AI Inventory", tag + "Every AI system in scope, who owns it and how it is classified.",
           ["System ID", "Name", "Purpose", "Owner", "Company role", "Model", "Vendor", "Data sources", "Data types", "Affected people",
            "Regions", "Environment", "Status", "Decision area", "Role in decision", "EU AI Act class", "Features"],
           [10, 24, 36, 20, 12, 26, 24, 28, 18, 26, 20, 20, 11, 14, 13, 17, 30],
           [[s["id"], s["name"], s["purpose"], s["owner"], s["role"].replace("both", "provider and deployer"), s.get("model", ""),
             ", ".join(f"{v} {vendors[v]}" for v in s.get("vendors") or []) or "None", s.get("data_sources", ""),
             ", ".join(d.replace("_", " ") for d in s.get("data") or []) or "None", s.get("affected_people", ""), ", ".join(s["regions"]),
             s.get("environment", ""), s["status"], s["domain"].replace("_", " "), s["decision_role"], s["eu_class"],
             ", ".join(f.replace("_", " ") for f in s.get("features") or [])] for s in a["systems"]], colour=["EU AI Act class"])

    # Applicability
    days = "=H{r}-Settings!$B$5"
    rows = [[o["id"], o["instrument"], o["citation"], o["title"], o["system"], o["result"],
             "Because: " + "; ".join(o["reasons"]) + (". Confirm: " + "; ".join(o["unknowns"]) if o["unknowns"] else ""), o["applies_from"],
             days.format(r=r), f'=IF(I{r}<=0,"In force","Upcoming")', o["summary"], o.get("note", ""), o["basis"], o["last_verified"],
             o["review"], o["source"]] for r, o in enumerate(a["obligations"], FIRST)]
    ws, last_app = _sheet(wb, "Applicability", tag + "Which laws apply to which system, why, and from when. Screening only: counsel confirms scope.",
                          ["Rule ID", "Law", "Reference", "Requirement", "System ID", "Result", "Why", "Applies from", "Days from build", "Timing",
                           "Summary", "Note", "Source basis", "Last verified", "Rule status", "Source"],
                          [14, 22, 20, 30, 10, 14, 36, 12, 9, 10, 50, 38, 11, 12, 13, 40], rows, colour=["Result", "Rule status"])
    for r in range(FIRST, last_app + 1):
        ws.cell(r, 9).number_format = "#,##0"

    # Risk register
    rows = [[k["id"], k["system"], k["system_name"], k["title"], k["category"], k["cause"], k["consequence"], k["likelihood"], k["impact"],
             f"=H{r}*I{r}", "=" + rate(f"J{r}"), ", ".join(k["needed"]), "=" + mean(f"L{r}"), f"=ROUND(J{r}*(1-Settings!$B$6*M{r}),1)",
             "=" + rate(f"N{r}"), k["treatment"], k["owner"], "Open"] for r, k in enumerate(a["risks"], FIRST)]
    ws, last_risk = _sheet(wb, "Risk Register", tag + "Yellow cells can be edited. Residual risk updates when a score or a control changes.",
                           ["Risk ID", "System ID", "System", "Risk", "Category", "Cause", "Consequence", "Likelihood (1-5)", "Impact (1-5)",
                            "Inherent score", "Inherent rating", "Controls", "Control strength", "Residual score", "Residual rating", "Treatment", "Owner", "Status"],
                           [13, 10, 22, 30, 12, 30, 30, 10, 9, 9, 10, 24, 10, 9, 10, 20, 20, 10], rows,
                           inputs=["Likelihood (1-5)", "Impact (1-5)", "Status"], colour=["Inherent rating", "Residual rating"])
    for r in range(FIRST, last_risk + 1):
        ws.cell(r, 13).number_format, ws.cell(r, 14).number_format = "0%", "0.0"
    _dropdown(ws, ["1", "2", "3", "4", "5"], f"H{FIRST}:I{last_risk}")
    _dropdown(ws, ["Open", "Accepted", "Closed"], f"R{FIRST}:R{last_risk}")

    # Controls
    laws = {}
    for o in a["obligations"]:
        for c in o["needed"]:
            laws.setdefault(c, set()).add(o["id"])
    rows = [[c["id"], c["title"], c["domain"], c["owner"], "Yes" if c["applies"] else "No", c["status_label"], c["evidence_ref"], c["tested"],
             f'=IF(E{r}="No",0,IF(F{r}="Implemented",IF(TRIM(G{r})<>"",IF(OR(S{r}="",S{r}+{EVIDENCE_LIFE_DAYS}>Settings!$B$5),1,0.5),0.5),IF(F{r}="Partial",0.5,0)))',
             c["objective"], c["test"],
             ", ".join(c["nist"]), ", ".join(c["iso42001"]), ", ".join(c["iso27001"]), ", ".join(c["soc2"]), ", ".join(c["owasp"]), ", ".join(sorted(laws.get(c["id"], []))),
             (c["check_note"] + ". " if c["check_note"] else "") + c["auto_ref"], c["evidence_date"], f'=IF(S{r}="","No date",S{r}+{EVIDENCE_LIFE_DAYS})',
             c["operation"]["result"] if c.get("operation") else "Not tested"]
            for r, c in enumerate(a["controls"], FIRST)]
    ws, last_ctl = _sheet(wb, "Controls", tag + "One control, many frameworks. Implemented counts in full only when evidence is recorded.",
                          ["Control ID", "Control", "Domain", "Owner", "Applies", "Status", "Evidence", "Last tested", "Score", "Objective", "How to test",
                           "NIST AI RMF 1.0", "ISO 42001 Annex A", "ISO 27001 Annex A", "SOC 2 TSC", "OWASP LLM / Agentic", "Applicable laws", "Automated checks (not counted in the score)",
                           "Evidence date", "Evidence counts until", "Operating test"],
                          [10, 28, 14, 22, 8, 15, 32, 12, 8, 36, 36, 24, 20, 18, 18, 22, 32, 34, 12, 12, 18], rows,
                          inputs=["Status", "Evidence", "Last tested", "Evidence date"], colour=["Status"])
    for r in range(FIRST, last_ctl + 1):
        ws.cell(r, 9).number_format = "0%"
        ws.cell(r, 20).number_format = "dd mmm yyyy"
    _dropdown(ws, list(STATUS_LABEL.values()), f"F{FIRST}:F{last_ctl}")

    # Automated evidence
    ev = a["evidence"]
    if ev:
        word = {"pass": "Pass", "fail": "Fail", "not_checked": "Not readable"}
        use = "Used in control status." if ev["fresh"] else f"Not used: older than {MAX_AGE_DAYS} days at build time."
        sources = {x["id"]: x for x in ev["sources"]}
        _sheet(wb, "Automated Evidence", tag + f"Read-only checks of real system settings, collected {ev['collected'][:16].replace('T', ' ')} UTC ({ev['file']}). {use} "
               "A failed check lowers a control stated as implemented to partial. A passing check never raises a score.",
               ["Source", "Target", "Check", "Control", "What is checked", "Expected", "Result", "Observed", "Does not prove"],
               [9, 26, 8, 10, 34, 34, 12, 44, 50],
               [[x["source"], sources[x["source"]]["target"], x["id"], x["control"], x["title"], x["expected"], word[x["result"]], x["observed"], x["does_not_prove"]]
                for x in ev["checks"]], colour=["Result"])

    # Statement of applicability
    rows = [[s["ref"], s["title"], "Yes" if s["applicable"] else "No", s["why"], ", ".join(s["controls"]),
             ("=" + mean(f"E{r}")) if s["applicable"] else "", (f'=IF(F{r}>=0.999,"Implemented",IF(F{r}<=0.001,"Not implemented","Partly implemented"))' if s["applicable"] else "Not applicable")]
            for r, s in enumerate(a["soa"], FIRST)]
    ws, last_soa = _sheet(wb, "ISO 42001 SoA", tag + "Draft Statement of Applicability. Titles are our own short descriptions; use the standard for exact wording.",
                          ["Annex A ref", "Topic", "Applicable", "Justification", "Our controls", "Coverage", "Status"], [12, 40, 11, 60, 34, 10, 20], rows, colour=["Status"])
    for r in range(FIRST, last_soa + 1):
        ws.cell(r, 6).number_format = "0%"

    # ISO 42001 clauses 4 to 10
    rows = [[k["ref"], k["topic"], k["ask"], k["evidence"], k["owner"], k["status_label"], k["evidence_ref"], k["evidence_date"],
             f'=IF(F{r}="Implemented",IF(AND(TRIM(G{r})<>"",OR(H{r}="",H{r}+{EVIDENCE_LIFE_DAYS}>Settings!$B$5)),"Ready","Partly ready"),'
             f'IF(F{r}="Partial","Partly ready",IF(OR(F{r}="Planned",F{r}="Not implemented"),"Not ready","Not assessed")))',
             ", ".join(k["linked"]) or "None", ("=" + mean(f"J{r}")) if k["linked"] else "No related control"]
            for r, k in enumerate(a["clauses"], FIRST)]
    ws, last_cl = _sheet(wb, "ISO 42001 Clauses", tag + "The management system (clauses 4 to 10) that certification audits check first. Topics and checks are our own summaries, "
                         "not the standard's text. Only the stated status decides readiness; related controls are support, not proof.",
                         ["Clause", "Topic", "What an auditor looks for", "Evidence to show", "Owner", "Status", "Evidence", "Evidence date", "Readiness",
                          "Related controls", "Control support"],
                         [8, 30, 58, 40, 22, 15, 32, 12, 13, 18, 12], rows, inputs=["Owner", "Status", "Evidence", "Evidence date"], colour=["Status", "Readiness"])
    for r in range(FIRST, last_cl + 1):
        ws.cell(r, 11).number_format = "0%"
    _dropdown(ws, [v for k, v in STATUS_LABEL.items() if k != "n/a"], f"F{FIRST}:F{last_cl}")

    # SOC 2 Trust Services Criteria
    rows = [[t["ref"], t["category"], t["topic"], ", ".join(t["controls"]) or "None",
             ("=" + mean(f"D{r}")) if t["score"] is not None else "",
             (f'=IF(E{r}>=0.999,"Supported",IF(E{r}<=0.001,"Not supported","Partly supported"))' if t["score"] is not None else t["status"])]
            for r, t in enumerate(a["soc2"], FIRST)]
    ws, last_soc = _sheet(wb, "SOC 2 Mapping", tag + "Which Trust Services Criteria the AI controls support. Our own mapping and short topics, not AICPA wording. "
                          "A SOC 2 also needs general IT controls that this toolkit does not cover.",
                          ["Criterion", "Category", "Topic", "Our controls", "Coverage", "Status"], [11, 18, 52, 30, 10, 34], rows, colour=["Status"])
    for r in range(FIRST, last_soc + 1):
        ws.cell(r, 5).number_format = "0%"

    # Gap assessment
    finding_of = {f["control"]: f["id"] for f in a["findings"]}
    rows = [[o["id"], o["instrument"], o["title"], o["system"], o["applies_from"], ", ".join(o["needed"]), "=" + mean(f"F{r}"),
             (f'=IF(G{r}>=0.999,"Met",IF(G{r}<=0.001,"Not met","Partly met"))' if o["confirmed"] else "Confirm scope first"),
             ", ".join(finding_of[c] for c in o["needed"] if c in finding_of) or "None"] for r, o in enumerate(a["obligations"], FIRST)]
    ws, last_gap = _sheet(wb, "Gap Assessment", tag + "Compares each requirement with the controls in place. Met means the mapped controls are in place, not a legal opinion.",
                          ["Rule ID", "Law", "Requirement", "System ID", "Applies from", "Required controls", "Coverage", "Gap", "Findings to close"],
                          [14, 26, 40, 10, 13, 36, 10, 18, 34], rows, colour=["Gap"])
    for r in range(FIRST, last_gap + 1):
        ws.cell(r, 7).number_format = "0%"

    # Vendor risk
    q = a["knowledge"]["vendor_questions"]
    ws, last_v = _sheet(wb, "Vendor Risk", tag + "Answers come from the company file. Ratings are set at build time by the rules in Settings.",
                        ["Vendor ID", "Vendor", "Service", "Systems", "Tier", "Score", "Rating", "Decision", "Critical gaps"] + [f'{x["id"]} {x["question"]}' for x in q],
                        [10, 26, 24, 12, 8, 8, 10, 24, 36] + [17] * len(q),
                        [[v["id"], v["name"], v.get("service", ""), ", ".join(v["systems"]), v["tier"], v["score"], v["rating"], v["decision"],
                          "; ".join(b["question"] for b in v["blockers"]) or "None"] + [v["answers"][x["id"]].capitalize() for x in q] for v in a["vendors"]], colour=["Rating"])
    ws.row_dimensions[HEAD].height = 78
    for r in range(FIRST, last_v + 1):
        ws.cell(r, 6).number_format = "0%"

    m = money.of(a)
    cur = m["currency"]
    gain = {w["finding"]: round(w["gain"], -2) for w in m["worth"]}

    # Findings
    ws, last_f = _sheet(wb, "Findings", tag + "Action tracker. Finding numbers follow the control number, so they stay the same between builds.",
                        ["Finding ID", "Finding", "Type", "Severity", "Detail", "Action", "Owner", "Due", "Status", "Control", "Systems", "Laws", "Risks", "Note",
                         "First found", "Days open", "Overdue", f"Yearly loss avoided if fixed ({cur}, estimate)"],
                        [10, 30, 16, 10, 38, 42, 22, 12, 13, 10, 20, 34, 34, 28, 12, 9, 10, 16],
                        [[f["id"], f["title"], f["kind"], f["severity"], f["detail"], f["action"], f["owner"], f["due"], f["status"], f["control"],
                          ", ".join(f["systems"]), ", ".join(f["obligations"]), ", ".join(f["risks"]), f["note"], f["opened"],
                          f"=Settings!$B$5-O{r}", f'=IF(AND(OR(I{r}="Open",I{r}="In progress"),H{r}<Settings!$B$5),"Yes","No")', gain.get(f["id"], 0)]
                         for r, f in enumerate(a["findings"], FIRST)],
                        inputs=["Owner", "Due", "Status", "Note"], colour=["Severity", "Status"])
    for r in range(FIRST, last_f + 1):
        ws.cell(r, 18).number_format = "#,##0"
    if a["findings"]:
        _dropdown(ws, FINDING_STATUS, f"I{FIRST}:I{last_f}")
        ws.conditional_formatting.add(f"Q{FIRST}:Q{last_f}", CellIsRule(operator="equal", formula=['"Yes"'], fill=PatternFill("solid", fgColor=FILLS["Critical"])))

    # Risk in money
    ws, last_m = _sheet(wb, "Risk in Money", tag + f"Estimate in {cur}, not loss data. Average yearly loss after controls {money.money(m['after'], cur)} "
                        f"(before controls {money.money(m['before'], cur)}). In 1 year in 10 losses could pass {money.money(m['p90'], cur)}; "
                        f"in 1 in 20, {money.money(m['p95'], cur)}. Assumptions are in Settings and knowledge/fair.yaml.",
                        ["Risk ID", "Risk", "System", "Rating after controls", "Events per year (low, likely, high)", f"Cost per event ({cur}: low, likely, high)",
                         "Controls cut frequency by", "Average yearly loss before controls", "Average yearly loss after controls"],
                        [13, 34, 10, 11, 18, 26, 11, 16, 16],
                        [[x["id"], x["title"], x["system"], x["rating"], ", ".join(f"{v:g}" for v in x["freq"]), ", ".join(f"{v:,.0f}" for v in x["loss"]),
                          1 - x["cut"], round(x["before"], -2), round(x["after"], -2)] for x in m["risks"]], colour=["Rating after controls"])
    for r in range(FIRST, last_m + 1):
        ws.cell(r, 7).number_format = "0%"
        ws.cell(r, 8).number_format = ws.cell(r, 9).number_format = "#,##0"

    # Control testing: samples of each control's operation over time
    tested = [(c, e) for c in a["controls"] if c.get("operation") for e in c["operation"]["tests"]]
    ws, last_t = _sheet(wb, "Control Testing", tag + "Tests of whether controls work in practice, from samples. The latest test from the last 12 months "
                        "decides each control's result; exceptions lower a control stated as implemented to partial.",
                        ["Control ID", "Control", "Period", "Tested on", "Frequency", "Sample", "Minimum sample", "Exceptions", "Exception rate",
                         "Tester", "Independent of the owner", "Evidence", "Note", "Control result"],
                        [10, 28, 10, 12, 12, 8, 9, 10, 10, 22, 11, 34, 34, 20],
                        [[c["id"], c["title"], str(e["period"]), e["tested_on"], e["frequency"].replace("_", " "), e["sample"], MIN_SAMPLE[e["frequency"]],
                          e["exceptions"], f"=H{r}/F{r}", e["tester"], "No" if e["tester"].strip().lower() == c["owner"].strip().lower() else "Yes",
                          e["evidence"], e.get("note", ""), c["operation"]["result"]] for r, (c, e) in enumerate(tested, FIRST)])
    for r in range(FIRST, last_t + 1):
        ws.cell(r, 9).number_format = "0%"

    # Risk acceptances: decisions to live with a finding, each with an approver and an end date
    ws, last_ra = _sheet(wb, "Risk Acceptances", tag + "Findings management chose to accept. Each needs an approver, a reason and an end date at most 12 months on; "
                         "when it passes, the finding opens again.",
                         ["Finding ID", "Finding", "Severity", "Approved by", "Approved on", "Expires", "Days left", "State", "Reason", "Check"],
                         [10, 30, 10, 24, 12, 12, 9, 10, 50, 40],
                         [[x["finding"], x["title"], x["severity"], x["by"], x["on"], x["expires"], f"=F{r}-Settings!$B$5",
                           f'=IF(F{r}<Settings!$B$5,"Expired","Active")', x["reason"], x["check"] or "None"]
                          for r, x in enumerate(a["acceptances"], FIRST)], colour=["Severity"])

    # Evidence requests: what each owner is asked to send
    ws, last_q = _sheet(wb, "Evidence Requests", tag + f"What each owner is asked to send. Evidence counts for {EVIDENCE_LIFE_DAYS} days from its date; "
                        f"a new request is due {REQUEST_DAYS} days after it is raised. The list is also in 13_Evidence_Requests.md.",
                        ["Request", "Control", "Control title", "Owner", "What to send", "Raised", "Due", "Days left", "Overdue"],
                        [9, 9, 30, 24, 70, 12, 12, 9, 9],
                        [[q["id"], q["control"], q["title"], q["owner"], q["ask"], q["raised"], q["due"], f"=G{r}-Settings!$B$5",
                          f'=IF(G{r}<Settings!$B$5,"Yes","No")'] for r, q in enumerate(a["requests"], FIRST)])
    if a["requests"]:
        ws.conditional_formatting.add(f"I{FIRST}:I{last_q}", CellIsRule(operator="equal", formula=['"Yes"'], fill=PatternFill("solid", fgColor=FILLS["Critical"])))

    # Finding history: every finding the tracker has seen, including closed ones
    hist = sorted(((k, h) for k, h in (a.get("history") or {}).items() if not k.startswith("REQ-")),
                  key=lambda kv: (kv[1]["closed"] is not None, kv[1]["opened"], kv[0]))
    _sheet(wb, "Finding History", tag + "Kept between builds in tracker.json: when each finding was first raised and when and why it closed.",
           ["Finding ID", "Finding", "Severity", "First found", "Closed", "Days open", "How it closed", "Times reopened"],
           [10, 34, 10, 12, 12, 9, 60, 9],
           [[k, h["title"], h["severity"], _day(h["opened"]), _day(h["closed"]),
             ((_day(h["closed"]) or a["today"]) - _day(h["opened"])).days, h["how"] or "Still open", h.get("reopened", 0)] for k, h in hist],
           colour=["Severity"])

    _settings(wb, a)
    _front(front, a, tag, last_risk, last_ctl, last_gap, last_f, last_v, last_q)
    wb.calculation.fullCalcOnLoad = True
    wb.save(path)
    return store_values(path)


def _settings(wb, a):
    m = money.of(a)
    ws = wb.create_sheet("Settings")
    ws.sheet_view.showGridLines = False
    for col, width in zip("ABCD", (34, 46, 60, 46)):
        ws.column_dimensions[col].width = width
    rows = [("Settings and guide", None), ("Yellow cells with blue text can be edited. Everything else is calculated or generated.", None), (None, None),
            ("Scoring", None), ("Build date", a["today"], "Days to deadline are counted from this date"),
            ("Most risk that controls can remove", MAX_REDUCTION, "Our assumption. Even strong controls leave some risk"),
            ("Critical from", 16, "Likelihood x impact, 1 to 25"), ("High from", 10, "As above"), ("Medium from", 5, "As above; anything lower is Low"), (None, None),
            ("Control score", None), ("Implemented, with evidence", "100%"), ("Implemented, no evidence", "50%", "A claim without proof gets half credit"),
            ("Partial", "50%"), ("Planned, not implemented or unknown", "0%"), (None, None),
            ("Finding severity", None), ("High", "Control missing, and a law applies now or within 90 days"), ("Medium", "Control partly in place for such a law, or missing for a later law"),
            ("Low", "Partly in place for a later law, or no direct law"), ("Raised when risk is serious", "High residual risk sets at least Medium (High if the control is missing). Critical residual risk sets at least High."),
            ("Due dates", "From the date a finding is first raised: " + ", ".join(f"{s} {DUE_DAYS[s]} days" for s in SEVERITIES) + ", or the next legal start date if sooner. Dates do not move between builds"),
            ("Evidence age", f"Evidence counts for {EVIDENCE_LIFE_DAYS} days from its date (Evidence date, or Last tested if none). After that an implemented control scores 0.5"), (None, None),
            ("Risk in money", None), ("Method", "FAIR-style: likelihood sets events per year, impact sets cost per event, each a low / likely / high range (PERT). "
                                                 f"Controls cut frequency like the risk score. {m['years']:,} simulated years, seeded, risks independent"),
            ("Currency and size", f"{m['currency']}; losses x {m['size_factor']:.2f} for company size ({m['basis']})"),
            *[(f"Likelihood {k}: events per year", ", ".join(f"{v:g}" for v in m["freq"][k])) for k in range(1, 6)],
            *[(f"Impact {k}: cost per event", ", ".join(f"{v:,.0f}" for v in m["loss"][k])) for k in range(1, 6)], (None, None),
            ("Vendor rating", None), ("Low / Medium / High", "Score 85% or more / 65% or more / below 65%"), ("Critical gaps", "A no or unknown on V01, V03 or V11 means High at best. Two or more on a Tier 1 vendor means Critical."),
            ("Tier 1", "Supports important decisions, agents or sensitive data"), (None, None),
            ("Source basis", None), ("official", "Read on a government or EU institution page"), ("secondary", "Law-firm or similar summary. Confirm against the legal text"),
            ("general", "Settled law written from general knowledge, not re-read"), ("Rule status", f"Re-check due after {STALE_DAYS} days. Source changed means the official page has changed since the last review."), (None, None),
            ("Standards and guidance", None)]
    rows += [(s["name"], s["status"], f'{s["role"]}. {s["use"]}.', s["source"]) for s in a["knowledge"]["standards"]["standards"]]
    rows += [(None, None), ("Developments to watch", None)] + [(w["topic"], ", ".join(w["affects"]), w["position"]) for w in a["knowledge"]["standards"]["watchlist"]]
    rows += [(None, None), ("Not covered by this tool", None)] + [(None, x) for x in a["knowledge"]["standards"]["not_covered"]]
    for r, row in enumerate(rows, 1):
        for c, value in enumerate(row, 1):
            cell = ws.cell(r, c, value)
            cell.font = Font(name=FONT, size=9, bold=len(row) == 2 and row[1] is None and c == 1)
            cell.alignment = Alignment(wrap_text=r != 2, vertical="top", horizontal="left")
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws["A1"].font = Font(name=FONT, size=15, bold=True, color=NAVY)
    ws["B5"].number_format, ws["B6"].number_format = "dd mmm yyyy", "0%"
    for ref in ("B5", "B6", "B7", "B8", "B9"):
        ws[ref].fill, ws[ref].font = PatternFill("solid", fgColor=INPUT), Font(name=FONT, size=9, color="0000FF")


def _front(ws, a, tag, last_risk, last_ctl, last_gap, last_f, last_v, last_q):
    company = a["company"]["company"]
    ws.sheet_view.showGridLines = False
    for col, width in zip("ABCDEFGHIJ", (30, 12, 12, 12, 12, 12, 4, 34, 12, 12)):
        ws.column_dimensions[col].width = width

    def put(ref, value, bold=False, size=10, colour="1B232D", fmt=None, fill=None):
        c = ws[ref]
        c.value, c.font = value, Font(name=FONT, size=size, bold=bold, color=colour)
        if fmt:
            c.number_format = fmt
        if fill:
            c.fill = PatternFill("solid", fgColor=fill)
        return c

    def header(row, start, names):
        for i, name in enumerate(names):
            c = put(f"{get_column_letter(start + i)}{row}", name, True, 9, "FFFFFF", fill=NAVY)
            c.alignment = Alignment(horizontal="left" if i == 0 else "center", wrap_text=True)

    put("A1", f'{company["name"]}: AI Risk Dashboard', True, 16, NAVY)
    put("A2", f'{tag}Built {a["today"]:%d %B %Y}. Figures update when the other sheets change.', size=9, colour="5B6775")
    sev, stat = f"Findings!$D${FIRST}:$D${max(last_f, FIRST)}", f"Findings!$I${FIRST}:$I${max(last_f, FIRST)}"
    risk = f"'Risk Register'!$O${FIRST}:$O${last_risk}"
    open_count = f'(COUNTIFS({stat},"Open")+COUNTIFS({stat},"In progress"))'
    cards = [("AI systems", f"=COUNTA('AI Inventory'!$A${FIRST}:$A${HEAD + len(a['systems'])})", "0"), ("Open findings", "=" + open_count, "0"),
             ("High or critical risks", f'=COUNTIF({risk},"Critical")+COUNTIF({risk},"High")', "0"),
             ("Average control score", f'=AVERAGEIFS(Controls!$I${FIRST}:$I${last_ctl},Controls!$E${FIRST}:$E${last_ctl},"Yes")', "0%"),
             ("Requirements met", f"=COUNTIF('Gap Assessment'!$H${FIRST}:$H${last_gap},\"Met\")/COUNTA('Gap Assessment'!$H${FIRST}:$H${last_gap})", "0%"),
             ("Overdue findings", f'=COUNTIF(Findings!$Q${FIRST}:$Q${max(last_f, FIRST)},"Yes")', "0"),
             ("Evidence requests overdue", f"=COUNTIF('Evidence Requests'!$I${FIRST}:$I${max(last_q, FIRST)},\"Yes\")", "0")]
    for i, (label, formula, fmt) in enumerate(cards):
        put(f"A{4 + i}", label, fill=PALE)
        c = put(f"B{4 + i}", formula, True, 12, NAVY, fmt, PALE)
        c.alignment = Alignment(horizontal="center")

    header(11, 1, ["Open findings by severity", "Count"])
    for i, s in enumerate(SEVERITIES, 12):
        put(f"A{i}", s)
        put(f"B{i}", f'=COUNTIFS({sev},A{i},{stat},"Open")+COUNTIFS({sev},A{i},{stat},"In progress")').alignment = Alignment(horizontal="center")
    header(18, 1, ["Residual risk by system"] + SEVERITIES + ["Total"])
    system = f"'Risk Register'!$B${FIRST}:$B${last_risk}"
    for i, s in enumerate(a["systems"], 19):
        put(f"A{i}", f'{s["id"]} {s["name"]}').alignment = Alignment(wrap_text=True)
        for j, level in enumerate(SEVERITIES):
            col = get_column_letter(2 + j)
            put(f"{col}{i}", f'=COUNTIFS({system},"{s["id"]}",{risk},"{level}")').alignment = Alignment(horizontal="center")
        put(f"F{i}", f"=SUM(B{i}:E{i})", True).alignment = Alignment(horizontal="center")
    row = 19 + len(a["systems"]) + 2
    header(row, 1, ["Vendor", "Score", "Rating"])
    for i, v in enumerate(a["vendors"]):
        put(f"A{row + 1 + i}", f"='Vendor Risk'!B{FIRST + i}").alignment = Alignment(wrap_text=True)
        put(f"B{row + 1 + i}", f"='Vendor Risk'!F{FIRST + i}", fmt="0%").alignment = Alignment(horizontal="center")
        put(f"C{row + 1 + i}", f"='Vendor Risk'!G{FIRST + i}").alignment = Alignment(horizontal="center")

    header(11, 8, ["Open findings by owner", "Open", "High+"])
    owner = f"Findings!$G${FIRST}:$G${max(last_f, FIRST)}"
    order = [o for o, _ in Counter(f["owner"] for f in a["findings"]).most_common()]
    for i, name in enumerate(order, 12):
        put(f"H{i}", name)
        parts = [f'COUNTIFS({owner},H{i},{stat},"{s}")' for s in ("Open", "In progress")]
        put(f"I{i}", "=" + "+".join(parts)).alignment = Alignment(horizontal="center")
        put(f"J{i}", "=" + "+".join(f'COUNTIFS({owner},H{i},{stat},"{s}",{sev},"{lv}")' for s in ("Open", "In progress") for lv in ("Critical", "High"))).alignment = Alignment(horizontal="center")
    _colour(ws, f"A12:A15")
    _colour(ws, f"C{row + 1}:C{row + len(a['vendors']) + 1}")

    chart = BarChart()
    chart.type, chart.grouping, chart.overlap, chart.gapWidth = "bar", "stacked", 100, 60
    chart.title, chart.height, chart.width = "Residual risks by system", 7.5, 18
    chart.add_data(Reference(ws, min_col=2, max_col=5, min_row=18, max_row=18 + len(a["systems"])), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=19, max_row=18 + len(a["systems"])))
    for series, colour in zip(chart.series, ("DC3C3D", "F18A59", "FBB315", "0AAC23")):
        series.graphicalProperties.solidFill = colour
    chart.roundedCorners = False
    chart.legend.position, chart.legend.overlay, chart.title.overlay = "b", False, False
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.x_axis.scaling.orientation = "maxMin"
    chart.y_axis.majorGridlines = None
    ws.add_chart(chart, f"A{row + len(a['vendors']) + 4}")
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "portrait", 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


# ---------------------------------------------------------------- stored results
def find_soffice():
    for candidate in [shutil.which("soffice"), shutil.which("libreoffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
                      "/Applications/LibreOffice.app/Contents/MacOS/soffice"]:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def store_values(path):
    """Save formula results inside the file so previews and Protected View show numbers.

    LibreOffice calculates a copy and only the results are copied back. Without LibreOffice the
    workbook is still correct: Excel calculates it on opening. Returns True if results were stored.
    """
    soffice = find_soffice()
    if not soffice:
        return False
    path = Path(path)
    with tempfile.TemporaryDirectory(prefix="grc-") as tmp:
        tmp = Path(tmp)
        (tmp / "in").mkdir()
        shutil.copy(path, tmp / "in" / "book.xlsx")
        subprocess.run([soffice, f"-env:UserInstallation={(tmp / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx",
                        "--outdir", str(tmp / "out"), str(tmp / "in" / "book.xlsx")], capture_output=True, timeout=180, check=False)
        result = tmp / "out" / "book.xlsx"
        if not result.exists():
            return False
        values = load_workbook(result, data_only=True)
        names = load_workbook(path, read_only=True).sheetnames
        done = tmp / "done.xlsx"
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(done, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in src.infolist():
                data = src.read(item)
                match = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", item.filename)
                if match:
                    sheet = values[names[int(match.group(1)) - 1]]
                    data = re.sub(r'<c r="([A-Z]+\d+)"([^>]*)><f>(.*?)</f><v\s*/?>(?:</v>)?</c>', lambda m: _with_value(m, sheet), data.decode("utf-8"), flags=re.S).encode("utf-8")
                dst.writestr(item, data)
        shutil.copy(done, path)
    return True


def _with_value(match, sheet):
    ref, attrs, formula = match.groups()
    value = sheet[ref].value
    attrs = re.sub(r'\s+t="[^"]*"', "", attrs)
    if value is None:
        return match.group(0)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"{attrs}><f>{formula}</f><v>{value}</v></c>'
    return f'<c r="{ref}"{attrs} t="str"><f>{formula}</f><v>{escape(str(value))}</v></c>'
