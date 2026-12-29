"""Draft answers to a customer's AI questionnaire from the company's own control status.

    python grc.py answer larkmoor examples/customer_ai_questionnaire.csv

Reads the questions from a .csv or .xlsx file (the column whose heading contains "question"), matches each
to the question bank (knowledge/questionnaire.yaml) by shared words, and writes a copy with a draft answer,
a confidence level, whether it needs review, and what the answer is based on. Nothing is sent anywhere.
The matching is plain word overlap, so a person must read every answer before it goes to a customer.
"""
import csv
import re

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

STOP = set("a an and are as at be by can do does for from has have how in is it of on or our the their there this to "
           "we what when where which who will with you your yours any all if us".split())
STRONG, WEAK = 0.5, 0.34           # share of the question's words found in a bank entry
HEADERS = ["Draft answer", "Confidence", "Needs review", "Based on", "Matched bank question"]


def words(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower().replace("artificial intelligence", "ai")):
        if w in STOP or len(w) < 2:
            continue
        for end in ("ing", "ed", "es", "s"):
            if w.endswith(end) and len(w) - len(end) >= 4:
                w = w[: -len(end)]
                break
        out.add(w)
    return out


def match(question, bank):
    """The best bank entry and the share of the question's words it covers."""
    asked = words(question)
    if not asked:
        return None, 0.0
    best, score = None, 0.0
    for item in bank:
        terms = words(item["question"]) | words(" ".join(map(str, item.get("words", []))))
        s = len(asked & terms) / len(asked)
        if s > score:
            best, score = item, s
    return best, score


def answer(question, a):
    """Return the draft answer and the columns that go with it."""
    knowledge, company = a["knowledge"], a["company"]
    item, score = match(question, knowledge["questionnaire"])
    if not item or score < WEAK:
        return ["No close match in the question bank. Answer this one by hand.", "Low", "Yes", "", ""]
    controls = {c["id"]: c for c in a["controls"]}
    used = [controls[i] for i in item["controls"] if controls[i]["applies"]]
    fill = {"company": company["company"]["name"], "evidence": "evidence available on request", **company["roles"]}
    if not used:
        return [f"Not applicable: {fill['company']} does not use AI in a way this question covers.", "Low", "Yes",
                "No linked control applies to this company's systems", item["question"]]
    scores = [c["score"] for c in used]
    kind = "full" if all(s == 1 for s in scores) else "partial" if any(s > 0 for s in scores) else "none"
    text = item[kind].format(**fill)
    shaky = [c for c in used if c["evidence_state"]]                     # undated, old or soon-to-expire evidence
    if score >= STRONG and kind == "full" and not shaky:
        confidence = "High"
    elif score >= STRONG:
        confidence = "Medium"
    else:
        confidence = "Low"
    basis = "; ".join(f"{c['id']} {c['status_label']}" + (f": {c['evidence_ref']}" if c["evidence_ref"] else "") +
                      (" (evidence needs refreshing or dating)" if c in shaky else "") for c in used)
    return [text, confidence, "Quick check" if confidence == "High" else "Yes", basis, item["question"]]


def read(path):
    """(heading row, data rows, index of the question column) from a .csv or .xlsx file."""
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = [r for r in csv.reader(fh)]
    else:
        ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
        rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
    rows = [r for r in rows if any(str(v).strip() for v in r)]
    for n, r in enumerate(rows[:10]):
        for i, v in enumerate(r):
            if "question" in str(v).lower():
                return r, rows[n + 1:], i
    return [f"Column {i + 1}" for i in range(len(rows[0]))] if rows else ["Question"], rows, 0


def write(a, source, target):
    head, rows, col = read(source)
    wb = Workbook()
    ws = wb.active
    ws.title = "Answers"
    ws.append(list(head) + HEADERS)
    counts = {"High": 0, "Medium": 0, "Low": 0}
    fills = {"High": "CDEBD0", "Medium": "FCE9A9", "Low": "F4B6B6"}
    for r in rows:
        r = list(r) + [""] * (len(head) - len(r))
        question = str(r[col]).strip()
        extra = answer(question, a) if question else ["", "", "", "", ""]
        ws.append(r[:len(head)] + extra)
        if question:
            counts[extra[1]] += 1
            ws.cell(ws.max_row, len(head) + 2).fill = PatternFill("solid", fgColor=fills[extra[1]])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = {col + 1: 50, len(head) + 1: 70, len(head) + 2: 11, len(head) + 3: 12, len(head) + 4: 50, len(head) + 5: 40}
    for i, w in widths.items():
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    note = wb.create_sheet("Read me")
    note["A1"] = (f"Draft answers for {a['company']['company']['name']}, built {a['today']:%d %B %Y} from the company file. "
                  "Read every answer before sending. Confidence is High only when the question matched closely and every linked control "
                  "is in place with current, dated evidence. 'Based on' lists the controls behind each answer; it is for you, not the customer.")
    note["A1"].alignment = Alignment(wrap_text=True, vertical="top")
    note.column_dimensions["A"].width = 100
    wb.save(target)
    return counts
