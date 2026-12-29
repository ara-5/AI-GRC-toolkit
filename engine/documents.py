"""Build the Word documents from the assessment results."""
from collections import Counter
from datetime import date

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import money
from .assess import SEVERITIES, needs_impact_assessment, open_findings
from .facts import evaluate

NAVY, INK, SOFT = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x1B, 0x23, 0x2D), RGBColor(0x5B, 0x67, 0x75)
SHADE = {"Critical": "F4B6B6", "High": "F9CFAE", "Medium": "FCE9A9", "Low": "CDEBD0", "Not met": "F4B6B6", "Partly met": "FCE9A9", "Met": "CDEBD0",
         "Pass": "CDEBD0", "Fail": "F4B6B6", "Ready": "CDEBD0", "Partly ready": "FCE9A9", "Not ready": "F4B6B6", "Not assessed": "DCE3EC"}
SAMPLES = [["Once a year", "1"], ["Every quarter", "2"], ["Every month", "2 to 5"], ["Every week", "5 to 15"], ["Every day or more often", "20 to 40"],
           ["Automated, configured once", "1, plus proof the setting has not changed"]]
TO_FILL = "[To complete]"


class Doc:
    """Small wrapper so every document shares one look."""

    def __init__(self, a, title, subtitle, landscape=False):
        self.a, company = a, a["company"]["company"]
        self.d = Document()
        section = self.d.sections[0]
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        if landscape:
            section.orientation = WD_ORIENT.LANDSCAPE
            section.page_width, section.page_height = Cm(29.7), Cm(21)
        section.left_margin = section.right_margin = Cm(2.2)
        section.top_margin = section.bottom_margin = Cm(2)
        self.width = (section.page_width - section.left_margin - section.right_margin) / 360000
        for name, size, colour, before, after in [("Normal", 10.5, INK, 0, 6), ("Title", 24, NAVY, 0, 2), ("Heading 1", 15, NAVY, 16, 5),
                                                  ("Heading 2", 12, NAVY, 11, 3), ("List Bullet", 10.5, INK, 0, 3), ("List Number", 10.5, INK, 0, 3)]:
            style = self.d.styles[name]
            style.font.name, style.font.size, style.font.color.rgb = "Arial", Pt(size), colour
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for key in list(fonts.attrib):
                if "Theme" in key:
                    del fonts.attrib[key]
            for key in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                fonts.set(qn(key), "Arial")
            style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(before), Pt(after)
            if name.startswith("Heading"):
                style.font.bold = True
        title_border = self.d.styles["Title"].element.find(".//" + qn("w:pBdr"))
        if title_border is not None:
            title_border.getparent().remove(title_border)
        self.d.core_properties.title, self.d.core_properties.author = f"{company['name']} {title}", company["name"]

        label = f"{company['name']} | {title}" + (" | Fictional company, illustrative data" if company["fictional"] else "")
        self._small(section.header.paragraphs[0], label)
        foot = section.footer.paragraphs[0]
        self._small(foot, f"Generated {a['today']:%d %B %Y}. Draft for human review; not legal advice. Page ")
        self._field(foot, "PAGE")
        self.d.add_paragraph(title, "Title")
        p = self.d.add_paragraph()
        r = p.add_run(subtitle)
        r.font.size, r.font.color.rgb = Pt(11), SOFT

    @staticmethod
    def _small(p, text):
        r = p.add_run(text)
        r.font.size, r.font.color.rgb = Pt(8), SOFT

    @staticmethod
    def _field(p, code):
        for kind, text in (("begin", None), (None, code), ("end", None)):
            r = p.add_run()
            r.font.size, r.font.color.rgb = Pt(8), SOFT
            node = OxmlElement("w:fldChar" if kind else "w:instrText")
            if kind:
                node.set(qn("w:fldCharType"), kind)
            else:
                node.text = text
            r._r.append(node)

    def h1(self, text):
        self.d.add_heading(text, 1)

    def h2(self, text):
        self.d.add_heading(text, 2)

    def p(self, text, bold=False):
        self.d.add_paragraph().add_run(text).bold = bold

    def bullets(self, items, style="List Bullet"):
        for item in items:
            self.d.add_paragraph(item, style)

    def table(self, headers, rows, widths, size=9, together=False):
        """widths are proportions of the page width."""
        t = self.d.add_table(rows=1, cols=len(headers))
        t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
        total = sum(widths)
        cm = [Cm(self.width * w / total) for w in widths]
        for row_values, head in [(headers, True)] + [(r, False) for r in rows]:
            row = t.rows[0] if head else t.add_row()
            props = row._tr.get_or_add_trPr()
            props.append(OxmlElement("w:cantSplit"))
            if head:
                props.append(OxmlElement("w:tblHeader"))
            for cell, value, w in zip(row.cells, row_values, cm):
                cell.width = w
                text = "" if value is None else f"{value:%d %b %Y}" if hasattr(value, "year") else str(value)
                para = cell.paragraphs[0]
                para.paragraph_format.space_after = Pt(1)
                para.paragraph_format.keep_with_next = together or head
                run = para.add_run(text)
                run.font.size, run.bold = Pt(size), head
                fill = "1F3A5F" if head else SHADE.get(text)
                if head:
                    run.font.color.rgb = RGBColor(255, 255, 255)
                if fill:
                    shade = OxmlElement("w:shd")
                    for k, v in (("val", "clear"), ("color", "auto"), ("fill", fill)):
                        shade.set(qn(f"w:{k}"), v)
                    cell._tc.get_or_add_tcPr().append(shade)
        for column, w in zip(t.columns, cm):
            column.width = w
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)

    def facts(self, pairs):
        self.table(["Item", "Detail"], pairs, [28, 72], together=True)

    def signoff(self, roles):
        self.h1("Sign-off")
        self.table(["Role", "Name", "Decision", "Date"], [[r, TO_FILL, TO_FILL, TO_FILL] for r in roles], [34, 26, 22, 18], together=True)

    def save(self, path):
        self.d.save(path)


def plural(n, word, many=None):
    return f"{n} {word if n == 1 else many or word + 's'}"


def joined(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else "none"


def name_list(a, ids):
    names = {s["id"]: s["name"] for s in a["systems"]}
    return ", ".join(names[i] for i in ids)


# ---------------------------------------------------------------- 1. policy
def policy(a, path):
    c, roles = a["company"]["company"], a["company"]["roles"]
    agentic = any(s["flags"]["agentic"] for s in a["systems"])
    d = Doc(a, "AI Governance Policy", f"Version 1.0 draft. Policy owner: {roles['ai_governance_lead']}. Next review: within 12 months of approval.")
    d.h1("1. Purpose and scope")
    d.p(f"This policy sets the rules for buying, building and using artificial intelligence at {c['name']}. It applies to all staff, contractors and suppliers acting for the company, and to every AI system in the AI Inventory, including features built into other software.")
    d.h1("2. Principles")
    d.bullets(["People stay accountable. Every AI system has a named owner.", "AI use is lawful, fair and explained to the people it affects.",
               "Higher impact means stronger checks before and after launch.", "Data is protected in prompts, outputs, logs and training.", "Claims about AI and its controls are backed by evidence."])
    d.h1("3. What is allowed")
    d.table(["Category", "Rule", "Examples"], [
        ["Allowed", "Use approved tools for approved purposes. Check output before relying on it.", "Drafting, summarising, code suggestions with review"],
        ["Needs approval first", "Complete intake and obtain the approval in section 5 before any pilot.", "New AI tools, personal data in AI, customer-facing AI, decisions about people, AI that takes actions"],
        ["Prohibited", "Never permitted. Report any suspected use at once.", "Social scoring, harmful manipulation, emotion inference at work or in education (outside narrow legal exceptions), untargeted scraping of facial images, non-consensual intimate imagery, unlawful discrimination"]], [18, 42, 40])
    d.p("Staff must not enter confidential or personal data into AI tools that are not approved for it.")
    d.h1("4. Systems in scope")
    d.table(["System", "Owner", "EU class", "Key condition of use"], [[f"{s['id']} {s['name']}", s["owner"], s["eu_class"], _condition(s)] for s in a["systems"]], [32, 22, 18, 40])
    d.h1("5. Approval levels")
    d.table(["Level", "When it applies", "Approver"], [
        ["1. Standard", "Internal use, no personal data, no effect on people", "System owner, recorded by AI governance"],
        ["2. Enhanced", "Personal data, customer-facing use or a new AI vendor", f"{roles['ai_governance_lead']}, {roles['privacy_officer']} and {roles['security_lead']}"],
        ["3. High impact", "Important decisions about people, EU high-risk systems, or AI that takes actions", f"AI Governance Committee, chaired by the {roles['executive_sponsor']}"],
        ["4. Stop", "Suspected prohibited use", f"{roles['legal_counsel']} stops use pending review"]], [18, 46, 40])
    d.p("Risks rated Critical after controls cannot be accepted. The executive sponsor accepts High risks in writing for no more than six months. System owners accept Medium and Low risks.")
    d.h1("6. Responsibilities")
    d.table(["Role", "Accountable for"], [
        [roles["executive_sponsor"], "Overall accountability, resources and High risk acceptance"], [roles["ai_governance_lead"], "This policy, the inventory, intake and reporting"],
        [roles["risk_manager"], "Risk method, register and challenge"], [roles["security_lead"], "AI security testing, access and incident response"],
        [roles["privacy_officer"], "Privacy, impact assessments and individual rights"], [roles["legal_counsel"], "Legal classification, notices, contracts and regulator contact"],
        [roles["engineering_lead"], "Development, validation, documentation and monitoring"], [roles["procurement_lead"], "Vendor due diligence and renewals"],
        [roles["hr_lead"], "AI training and completion records"], ["System owners", "Safe daily operation, oversight and correct inventory entries"],
        [roles["internal_audit"], "Independent review"]], [36, 64])
    d.h1("7. Minimum requirements")
    reqs = [("Before launch", ["Inventory entry, legal classification and risk assessment are complete.", "High-impact systems have a signed impact assessment.", "Quality, security and, where people are affected, bias tests meet set criteria."]),
            ("In use", ["People are told when they deal with AI and how it affects them.", "A trained person can question, override and stop the system.", "Performance, errors, complaints and cost are monitored against thresholds.", "Logs and decision records are kept for the longest period the law requires."]),
            ("Vendors", ["AI vendors are assessed before purchase and every year.", "Contracts bar training on company data unless approved, and set incident and change notice periods."]),
            ("Change and retirement", ["Changes to models, prompts, data or tools are tested and approved.", "Retired systems lose access, and their data is kept or deleted as required."])]
    if agentic:
        reqs.insert(2, ("AI agents", ["Agents follow the Agentic AI Standard: own identity, least privilege, approval for high-impact actions and a tested kill switch."]))
    for title, items in reqs:
        d.h2(title)
        d.bullets(items)
    d.h1("8. Training, concerns and exceptions")
    d.bullets(["Everyone who uses AI completes training before access and each year. Reviewers and developers receive role training.",
               f"Anyone can raise an AI concern with the {roles['legal_counsel']} or the {roles['ai_governance_lead']} without retaliation.",
               "Exceptions are written, time-limited to six months and approved at the level in section 5. Legal requirements cannot be waived.", "Breaches may lead to loss of access or disciplinary action."])
    d.h1("9. Legal and standards basis")
    d.p("Laws identified for the systems in scope (some need scope confirmation): " + "; ".join(dict.fromkeys(o["instrument"] for o in a["obligations"])) + ".")
    d.p("The policy is structured to support ISO/IEC 42001 and the NIST AI RMF 1.0. Details are in the workbook.")
    d.signoff([roles["executive_sponsor"], roles["ai_governance_lead"], roles["legal_counsel"]])
    d.save(path)


def _condition(s):
    f = s["flags"]
    if f["consequential"]:
        return "A trained person makes the final decision. Bias tests, notices and an appeal route are in place."
    if f["agentic"]:
        return "High-impact actions need human approval. The kill switch is tested."
    if f["human_facing"]:
        return "AI use is disclosed, and users can reach a person."
    if f["code_generation"]:
        return "Generated code passes the normal review and security scan."
    return "Output is checked before it is relied on."


# ---------------------------------------------------------------- 2. impact assessment
def impact_assessment(a, s, path):
    roles, f = a["company"]["roles"], s["flags"]
    duties = [o for o in a["obligations"] if o["system"] == s["id"]]
    risks = [r for r in a["risks"] if r["system"] == s["id"]]
    by_id = {c["id"]: c for c in a["controls"]}
    worst = risks[0]["rating"]
    d = Doc(a, "AI Impact Assessment", f"{s['id']} {s['name']}. Pre-filled draft. Items marked {TO_FILL} need a person who knows the system.")
    d.h1("1. Summary")
    missing = [x for x in open_findings(a) if s["id"] in x["systems"] and x["severity"] in ("Critical", "High")]
    advice = "Do not start or extend use" if worst == "Critical" else "Continue only with conditions" if worst == "High" or missing else "Suitable for approval once the open items are complete"
    d.facts([["Draft recommendation", f"{advice}. Final decision rests with the approvers in section 8."], ["Highest residual risk", f"{worst}: {risks[0]['title']}"],
             ["High findings affecting this system", ", ".join(f"{x['id']} {x['title']}" for x in missing) or "None"], ["EU AI Act class", s["eu_class"]], ["System owner", s["owner"]]])
    d.h1("2. The system")
    d.facts([["Purpose", s["purpose"]], ["Model", s.get("model", TO_FILL)], ["Data sources", s.get("data_sources", TO_FILL)], ["Data types", ", ".join(x.replace("_", " ") for x in s.get("data") or []) or "None"],
             ["People affected", s.get("affected_people", TO_FILL)], ["Where used", ", ".join(s["regions"])],
             ["Role in decisions", {"decides": "Makes the decision", "influences": "Scores or ranks people for a human decision", "supports": "Gives minor support", "none": "Does not make decisions about individuals"}[s["decision_role"]]],
             ["Scale and frequency", f"{TO_FILL} number of people affected each year, and how often the system runs"], ["Expected benefit", f"{TO_FILL} benefit, and how it will be measured"],
             ["Why AI is needed", f"{TO_FILL} alternatives considered, and why they are not enough"]])
    d.h1("3. Why this assessment is needed")
    names = {"EU-GDPR-35": "GDPR data protection impact assessment", "EU-AIA-27": "EU AI Act fundamental rights impact assessment", "CA-RISK": "California privacy risk assessment",
             "AE-PDPL-DPIA": "UAE data protection impact assessment", "DIFC-DPIA": "DIFC data protection impact assessment", "ADGM-DPIA": "ADGM data protection impact assessment",
             "UK-GDPR-35": "UK data protection impact assessment", "IN-DPDP-SDF": "India data protection impact assessment (Significant Data Fiduciaries)",
             "KR-AIBA-35-IA": "Korea AI Basic Act fundamental rights impact assessment"}
    triggers = [[names[o["id"]], o["result"], f"{o['applies_from']:%d %b %Y}"] for o in duties if o["id"] in names]
    if triggers:
        d.table(["Assessment", "Result", "Applies from"], triggers, [56, 24, 20])
        d.p("This draft collects shared information for these assessments. It does not replace any official template or filing.")
    else:
        d.p("No listed law requires a formal assessment for this system. It is done under company policy because of the system's potential effect.")
    d.h1("4. Possible impacts")
    rows = []
    for i in a["knowledge"]["impacts"]:
        if evaluate(i["when"], f)[0]:
            safe = [by_id[x] for x in i["safeguard"] if by_id[x]["applies"]]
            rows.append([i["level"], i["impact"], "; ".join(f"{x['title']} ({x['status_label'].lower()})" for x in safe), TO_FILL])
    d.table(["Who", "Possible impact", "Safeguards and current status", "Assessor rating"], rows, [14, 34, 38, 14])
    d.h1("5. Risks after controls")
    d.table(["Risk ID", "Risk", "Before", "After", "Rating"], [[r["id"], r["title"], r["inherent"], f"{r['residual']:g}", r["rating"]] for r in risks[:8]], [16, 50, 10, 10, 14])
    d.h1("6. Human oversight and rights")
    items = [f"Person able to override or stop the system: {TO_FILL}", f"How reviewers are trained and how often they change the AI result: {TO_FILL}", f"How people are told about the AI: {TO_FILL}"]
    if f["consequential"]:
        items += [f"How people ask for an explanation, correct data or appeal, and by when: {TO_FILL}", f"Bias test results by group, with sample sizes: {TO_FILL}"]
    if f["agentic"]:
        items += [f"Actions that need approval, with limits: {TO_FILL}", f"Last kill-switch test and time to stop: {TO_FILL}"]
    d.bullets(items)
    d.h1("7. Consultation")
    d.table(["Who", "Views and how they were addressed"], [[roles["privacy_officer"], TO_FILL], ["People affected or their representatives", TO_FILL], [roles["security_lead"], TO_FILL]], [38, 62])
    d.p("Review this assessment at least yearly, and when the purpose, model, data, region or legal rules change.")
    d.h1("8. Decision")
    d.table(["Role", "Name", "Approve, approve with conditions, or reject", "Date"], [[r, TO_FILL, TO_FILL, TO_FILL] for r in (s["owner"], roles["privacy_officer"], roles["executive_sponsor"])], [30, 22, 32, 16])
    d.save(path)


# ---------------------------------------------------------------- 3. vendors
def vendor_report(a, path):
    roles = a["company"]["roles"]
    d = Doc(a, "Third-Party AI Risk Assessment", f"{plural(len(a['vendors']), 'vendor')} assessed. Owner: {roles['procurement_lead']}.")
    d.h1("1. Result")
    bad = [v for v in a["vendors"] if v["rating"] in ("Critical", "High")]
    d.p((f"{joined(v['name'] for v in bad)} {'needs' if len(bad) == 1 else 'need'} action before use is extended. " if bad else "No vendor is rated High or Critical. ") +
        "Ratings rest on answers recorded in the company file. Supporting documents must be checked before approval.")
    d.table(["Vendor", "Service", "Systems", "Tier", "Score", "Rating", "Decision"], [[v["name"], v.get("service", ""), ", ".join(v["systems"]), v["tier"], f"{v['score']:.0%}", v["rating"], v["decision"]] for v in a["vendors"]], [24, 22, 14, 9, 9, 11, 24], 8.5)
    d.h1("2. Vendor details")
    for v in a["vendors"]:
        d.h2(f"{v['id']} {v['name']}")
        d.p(f"Used by: {name_list(a, v['systems']) or 'no system in scope'}. Rating: {v['rating']} ({v['score']:.0%}).")
        if v["open"]:
            d.table(["Open question", "Answer", "Priority"], [[q["question"], v["answers"][q["id"]].capitalize(), "Critical" if q in v["blockers"] else "High" if q["weight"] == 3 else "Medium"] for q in sorted(v["open"], key=lambda q: (q not in v["blockers"], -q["weight"]))], [66, 16, 18])
        else:
            d.p("All questions were answered yes or not applicable.")
    d.h1("3. Supply chain")
    d.table(["System", "Model", "Vendor", "Main dependency risk"], [[s["name"], s.get("model", ""), ", ".join(s.get("vendors") or []) or "None", "Outage or model change stops live actions" if s["flags"]["agentic"] else "Model change alters decisions about people" if s["flags"]["consequential"] else "Outage or lower quality"] for s in a["systems"]], [26, 34, 14, 32])
    shared = {v["name"]: v["systems"] for v in a["vendors"] if len(v["systems"]) > 1}
    for name, ids in shared.items():
        d.p(f"Concentration: {name} supports {plural(len(ids), 'system')} ({name_list(a, ids)}). One outage or policy change would affect them together.")
    d.h1("4. Contract clauses to require")
    d.bullets(["No training on company data without written approval.", "Incident notice fast enough to meet the deadlines in the AI Incident Response Plan.", "Advance notice of model changes, with version pinning where available.",
               "Disclosure of sub-processors, hosting regions and upstream model suppliers.", "Documentation and cooperation needed for legal duties, audits and impact assessments.", "Clear responsibility for errors, bias, security failures and third-party claims.", "Data return, deletion and exit support."])
    d.signoff([roles["procurement_lead"], roles["security_lead"], roles["legal_counsel"]])
    d.save(path)


# ---------------------------------------------------------------- 4. incident response
PLAYBOOKS = [
    ("Prompt injection or manipulated input", "generative", ["Save the input, output, retrieved content and tool calls.", "Block the source and disable affected tools or connectors.", "Check whether data was disclosed or actions were taken.", "Add the attack to regression tests before restoring service."]),
    ("Data exposed through AI", "personal_data or confidential_data", ["Stop the data flow and restrict access to logs.", "Identify the data, people, places and vendors involved.", "Ask the vendor to preserve evidence and confirm retention and deletion.", "Start the reporting clocks in section 4."]),
    ("Biased or harmful decisions", "consequential", ["Pause automated scoring and move to manual review.", "Identify everyone affected since the last known good version.", "Compare outcomes by group and preserve decision records.", "Reconsider affected decisions, and correct and notify where required."]),
    ("Agent takes a wrong or unauthorised action", "agentic", ["Use the kill switch and revoke the agent's credentials.", "List every action since the last safe point and reverse what can be reversed.", "Contact banks or counterparties at once if money or external data moved.", "Restore with reduced permissions and human approval."]),
    ("Unsafe conversation with a user", "human_facing", ["Hand the conversation to a trained person at once.", "If someone may be in danger, follow the emergency contact process.", "Remove or restrict the affected topic.", "Review similar conversations for wider harm."]),
    ("Vendor outage or sudden model change", "third_party", ["Switch to the fallback or manual process.", "Pin or roll back the model version.", "Rerun quality, safety and bias tests before return."])]


def incident_plan(a, path):
    roles = a["company"]["roles"]
    d = Doc(a, "AI Incident Response Plan", f"Version 1.0 draft. Plan owner: {roles['security_lead']}. Exercise twice a year.")
    d.h1("1. When to use this plan")
    d.p("Use it when an AI system causes, or could have caused, harm, unlawful treatment, data exposure, unauthorised action, major error or loss of control. Report suspected incidents immediately. Certainty is not needed.")
    d.p(f"Report to: {TO_FILL} 24-hour phone number and mailbox", bold=True)
    d.h1("2. Severity and escalation")
    d.table(["Level", "Meaning", "Escalate to", "Within"], [
        ["1 Critical", "Serious harm, large data exposure, agent out of control, or a likely regulator report", f"{roles['executive_sponsor']}, {roles['legal_counsel']}, {roles['security_lead']}", "30 minutes"],
        ["2 High", "Wrong decisions about people, confirmed security bypass or customer impact", f"{roles['security_lead']}, {roles['legal_counsel']}, system owner", "2 hours"],
        ["3 Medium", "Limited error or policy breach, no confirmed harm", "System owner and AI governance", "1 working day"], ["4 Low", "Near miss or minor fault", "System owner", "3 working days"]], [14, 42, 34, 14])
    d.h1("3. Response steps")
    for title, items in [("Detect and triage", ["Open an incident record with time, reporter, system and version.", "Set the severity and assign an incident lead.", "Record the exact time the company became aware. Legal clocks may start here."]),
                         ("Contain", ["Disable the feature, tool or agent, or switch to the manual process.", "Revoke exposed credentials and block the attack path."]),
                         ("Investigate", ["Preserve prompts, outputs, logs, model and prompt versions, data and tool calls.", "Do not alter the AI system in a way that affects later evaluation of the cause before required authorities are informed.", "Find the cause, the people affected and whether other systems share the weakness."]),
                         ("Report", [f"The {roles['legal_counsel']} decides who must be told, using section 4, and records the reason.", "Send an initial report on time even if facts are incomplete, then update it."]),
                         ("Recover and learn", ["Retest, approve and restore in stages with closer monitoring.", "Hold a review within 10 working days. Update the risk register, tests, training and this plan."])]:
        d.h2(title)
        d.bullets(items)
    d.h1("4. Reporting deadlines")
    d.p("These clocks may apply to the systems in scope. Counsel confirms each one. Contracts may set shorter deadlines.")
    if a["clocks"]:
        d.table(["Rule", "Trigger", "Deadline", "Report to", "Systems"], [[k["regime"], k["trigger"], k["deadline"], k["recipient"], ", ".join(k["systems"])] for k in a["clocks"]], [19, 25, 29, 18, 13], 8.5)
    else:
        d.p("No listed reporting rule matches the current facts.")
    d.h1("5. Playbooks")
    for title, when, steps in PLAYBOOKS:
        hit = [s for s in a["systems"] if evaluate(when, s["flags"])[0]]
        if hit:
            d.h2(title)
            d.p("Systems: " + ", ".join(s["name"] for s in hit))
            d.bullets(steps)
    d.h1("6. Contacts")
    d.table(["Role", "Person or team", "Contact"], [["Incident lead", roles["security_lead"], TO_FILL], ["Legal and regulators", roles["legal_counsel"], TO_FILL], ["Privacy", roles["privacy_officer"], TO_FILL], ["Technical lead", roles["engineering_lead"], TO_FILL]] + [[f"Vendor: {v['name']}", v.get("service", ""), TO_FILL] for v in a["vendors"]], [30, 40, 30])
    d.h1("7. Exercises and measures")
    d.bullets(["Run two tabletop exercises a year, including one reporting decision.", "Track time to detect, contain and decide on reporting, plus overdue actions.", "Test kill switches and fallbacks every quarter where they apply."])
    d.signoff([roles["security_lead"], roles["legal_counsel"], roles["executive_sponsor"]])
    d.save(path)


# ---------------------------------------------------------------- 5. audit report
def audit_report(a, path):
    company, roles = a["company"]["company"], a["company"]["roles"]
    found = open_findings(a)
    active = [c for c in a["controls"] if c["applies"]]
    counts = Counter(f["severity"] for f in found)
    confirmed = [o for o in a["obligations"] if o["confirmed"]]
    gaps = Counter(o["gap"] for o in confirmed)
    top = counts["Critical"] + counts["High"]
    opinion = "Significant improvement needed" if counts["Critical"] or top >= 3 else "Improvement needed" if top or counts["Medium"] else "No major gaps reported"
    ev = a["evidence"]
    d = Doc(a, "AI Audit Report", "Desk-based readiness review of AI governance and security controls")
    d.h1("1. Conclusion")
    d.p(f"{opinion}.", bold=True)
    d.p(f"The review covered {plural(len(a['systems']), 'AI system')} and {plural(len(active), 'control')}. It raised {plural(len(found), 'open finding')}, of which {top} {'is' if top == 1 else 'are'} High or Critical. Of {plural(len(confirmed), 'confirmed legal requirement')}, counted per system, the mapped controls are in place for {gaps['Met']}, partly in place for {gaps['Partly met']} and missing for {gaps['Not met']}.")
    d.h1("2. Basis and limits")
    auto = []
    if ev and ev["fresh"]:
        auto = [f"Automated checks read real settings from {joined([x['target'] for x in ev['sources']])} on {ev['collected'][:10]}. They can lower a control stated as implemented, but never raise a score. See section 4."]
    elif ev:
        auto = [f"Automated evidence from {ev['collected'][:10]} is more than 30 days old and was not used. Collect it again with: python grc.py evidence {a['company']['slug']}"]
    d.bullets((["This is a simulated audit of a fictional company. Evidence references are illustrative" + (", except the automated checks." if auto and ev["fresh"] else ".")] if company["fictional"] else []) +
              [("Apart from the automated checks, control status" if ev and ev["fresh"] else "Control status") + " comes from the company file, as stated by management. The tool did not open or test the evidence.", *auto,
               "An auditor must inspect evidence and sample control operation before this report is relied on.",
               "A control stated as implemented without evidence receives half credit and a finding.", "This report is not a certification, an independent bias audit or legal advice."])
    d.h1("3. Scope and criteria")
    d.table(["System", "Owner", "Status", "EU class"], [[f"{s['id']} {s['name']}", s["owner"], s["status"].capitalize(), s["eu_class"]] for s in a["systems"]], [40, 26, 14, 20])
    d.p("Criteria: the laws listed in the Applicability sheet, ISO/IEC 42001 and 27001 topics, NIST AI RMF 1.0 and the OWASP lists for LLM and agentic applications. The workbook also maps the controls to the SOC 2 Trust Services Criteria; that mapping is a readiness view, not a SOC 2 examination.")
    d.h1("4. Control effectiveness")
    by = {}
    for c in active:
        by.setdefault(c["domain"], []).append(c)
    d.table(["Area", "Controls", "In place with evidence", "Partial or unproven", "Missing or unknown", "Operation tested"],
            [[k, len(v), sum(c["score"] == 1 for c in v), sum(c["score"] == 0.5 for c in v), sum(c["score"] == 0 for c in v), f"{sum(bool(c['tested']) for c in v)} of {len(v)}"] for k, v in by.items()], [22, 13, 19, 17, 17, 16])
    if ev and ev["fresh"]:
        checks = ev["checks"]
        n = {k: sum(x["result"] == k for x in checks) for k in ("pass", "fail", "not_checked")}
        d.p(f"Automated evidence: {plural(len(checks), 'check')} on {ev['collected'][:10]}. {n['pass']} passed, {n['fail']} failed and {n['not_checked']} could not be read. "
            f"The raw responses and their fingerprints are in {ev['file']}.")
        lowered = [c for c in active if c["check_note"].startswith("Stated as implemented")]
        if lowered:
            d.p("Stated as implemented but contradicted by a failed check, so counted as partial: " + ", ".join(f"{c['id']} {c['title']}" for c in lowered) + ".")
        d.table(["Check", "Control", "Result", "Observed"], [[f"{x['id']} {x['title']}", x["control"], {"pass": "Pass", "fail": "Fail"}.get(x["result"], "Not readable"), x["observed"]] for x in checks], [32, 11, 11, 46], 8.5)
    ops = [c for c in active if c.get("operation")]
    if ops:
        result = Counter(c["operation"]["result"] for c in ops)
        d.p(f"Operating effectiveness: {plural(len(ops), 'control')} tested by sampling. {result['Operating effectively']} worked as designed, "
            f"{result['Exceptions found']} had exceptions, {result['Sample too small']} had too small a sample and {result['Last test over 12 months old']} "
            f"had no test in the last 12 months. The other {len(active) - len(ops)} controls in scope have not been tested in operation, so their results "
            "rest on design and evidence only.")
        d.table(["Control", "Latest test", "Sample", "Exceptions", "Result", "Tester independent"],
                [[f"{c['id']} {c['title']}", f"{c['operation']['latest']['tested_on']:%d %b %Y}" if c["operation"]["latest"] else "None in 12 months",
                  c["operation"]["latest"]["sample"] if c["operation"]["latest"] else "", c["operation"]["latest"]["exceptions"] if c["operation"]["latest"] else "",
                  c["operation"]["result"], "Yes" if c["operation"]["independent"] else "No: tested by the owner"] for c in ops], [34, 14, 9, 11, 18, 14], 8.5)
    else:
        d.p(f"Operating effectiveness: none of the {len(active)} controls in scope has been tested by sampling, so results rest on design and evidence only.")
    run = [t for t in a["tests"] if t["result"] != "not_run"]
    d.p(f"Security testing: {len(run)} of {len(a['tests'])} planned tests have recorded results." + (f" {sum(t['result'] == 'fail' for t in run)} failed." if run else " No conclusion can be drawn on resistance to attack until they are run."))
    d.h1("5. Critical and High findings")
    for f in [f for f in found if f["severity"] in ("Critical", "High")]:
        c = next(c for c in a["controls"] if c["id"] == f["control"])
        d.h2(f"{f['id']} {f['title']} ({f['severity']})")
        worst = max((r for r in a["risks"] if r["id"] in f["risks"]), key=lambda r: r["residual"], default=None)
        d.facts([["Expected", c["objective"]], ["Found", f["detail"]], ["Why it matters", (f"{worst['title']}: {worst['consequence'][0].lower() + worst['consequence'][1:]}" if worst else "Weakens assurance over AI use")],
                 ["Systems", name_list(a, f["systems"])], ["Requirements", ", ".join(f["obligations"]) or "Company policy and good practice"], ["Action", f["action"]], ["Owner and due date", f"{f['owner']}, {f['due']:%d %B %Y}" + (" (overdue)" if f["overdue"] else "") + f"; first found {f['opened']:%d %B %Y}"], ["Evidence to close", c["evidence"]],
                 ["Management response", f["note"] or TO_FILL]])
    d.h1("6. Other findings")
    rest = [f for f in found if f["severity"] not in ("Critical", "High")]
    if rest:
        d.table(["ID", "Finding", "Severity", "Action", "Owner", "Due"], [[f["id"], f["title"], f["severity"], f["action"], f["owner"], f["due"]] for f in rest], [11, 24, 12, 36, 20, 14], 8.5)
    else:
        d.p("None.")
    if a["acceptances"]:
        d.h2("Accepted risks")
        d.p("Findings management chose to accept, with an end date. An expired acceptance reopens the finding.")
        d.table(["ID", "Finding", "Severity", "Approved by", "Until", "State"],
                [[x["finding"], x["title"], x["severity"], x["by"], x["expires"], "Expired: open again" if x["expired"] else "Active"] for x in a["acceptances"]],
                [11, 30, 12, 21, 14, 12], 8.5)
        flagged = [x for x in a["acceptances"] if x["check"]]
        if flagged:
            d.p("To review: " + "; ".join(f"{x['finding']}: {x['check']}" for x in flagged) + ".")
    if a["questions"]:
        d.h1("7. Scope questions to resolve")
        d.p("These facts decide whether more laws apply:")
        d.bullets(a["questions"])
    d.h1("Follow-up")
    d.p(f"The {roles['ai_governance_lead']} tracks actions in the Findings sheet and reports monthly. The {roles['internal_audit'] if roles['internal_audit'] != 'Not assigned' else 'independent reviewer (not yet assigned)'} verifies evidence before a High finding is closed.")
    d.signoff(["Lead auditor (independent of the AI teams)", roles["ai_governance_lead"], roles["executive_sponsor"]])
    d.save(path)


# ---------------------------------------------------------------- 6. security test plan
def security_plan(a, path):
    roles = a["company"]["roles"]
    run = [t for t in a["tests"] if t["result"] != "not_run"]
    d = Doc(a, "AI Security Test Plan and Results", f"Owner: {roles['security_lead']}. {len(run)} of {len(a['tests'])} tests have recorded results.", landscape=True)
    d.h1("1. Status")
    d.p("Testing has not started. This document is a plan, not proof of security." if not run else f"{sum(t['result'] == 'pass' for t in run)} passed, {sum(t['result'] == 'fail' for t in run)} failed and {len(a['tests']) - len(run)} have not been run.")
    if run and a["company"].get("security_tests_note"):
        d.p(a["company"]["security_tests_note"])
    d.h1("2. Rules of engagement")
    d.bullets([f"Test only systems the company owns or has written permission to test. Authorisation: {TO_FILL} name and date.", "Check the vendor's testing terms before sending attack prompts to hosted models.", "Use a test environment, fake personal data and dummy payment or email destinations.",
               "Stop and report at once if real data, customers or money could be affected.", "Record the date, tester, model version, exact input, output and result for every attempt. Repeat each attack at least five times, because outputs vary."])
    d.h1("3. Test cases")
    for s in a["systems"]:
        tests = [t for t in a["tests"] if t["system"] == s["id"]]
        if tests:
            d.h2(f"{s['id']} {s['name']}")
            d.table(["Test", "OWASP", "Method", "Pass condition", "Result", "Date and evidence"], [[f"{t['id']} {t['name']}", ", ".join(t["owasp"]), t["steps"], t["pass"], {"not_run": "Not run", "pass": "Pass", "fail": "Fail"}[t["result"]], " ".join(str(x) for x in (t["date"], t["evidence"]) if x)] for t in tests], [20, 11, 30, 24, 8, 17], 8.5)
            for x in [x for x in tests if x["notes"]]:
                d.p(f"{x['id']} {x['name']}: {x['notes']}")
    d.h1("4. Recording results")
    d.p("Add each result to security_tests in the company file with a date and evidence reference, then rebuild. A failed test raises the related finding to at least High.")
    d.save(path)


# ---------------------------------------------------------------- 7. agent standard
def agent_standard(a, path):
    roles = a["company"]["roles"]
    agents = [s for s in a["systems"] if s["flags"]["agentic"]]
    by_id = {c["id"]: c for c in a["controls"]}
    d = Doc(a, "Agentic AI Standard", f"Applies to {joined(s['name'] for s in agents)} and any future AI agent. Owner: {roles['security_lead']}.")
    d.h1("1. What counts as an agent")
    d.p("An agent is an AI system that chooses and carries out steps using tools, such as sending email, changing records, running code or moving money.")
    d.h1("2. Action tiers")
    d.table(["Tier", "Examples", "Control"], [["1 Read", "Search, read and summarise approved data", "Logged"], ["2 Reversible", "Draft messages, create tickets, propose changes", "Logged, sampled weekly"],
                                                ["3 High impact", "Pay, send externally, change access, delete, run code in production", "Human approves each action and sees full details"], ["4 Forbidden", "Change own permissions, disable logs, create agents without approval", "Technically blocked"]], [17, 47, 36])
    d.h1("3. Requirements")
    for title, items in [("Identity and access", ["Each agent has its own identity and a named owner. Shared accounts are banned.", "Access is limited to the task, time-limited and reviewed every quarter.", "An agent never has more access than the user it acts for."]),
                         ("Tools and content", ["Only approved tools and destinations can be reached.", "Email, web pages, documents and other agents' messages are untrusted data, never instructions.", "Code runs in an isolated environment without production secrets."]),
                         ("Memory", ["Memory is separated by user and purpose, has an expiry date and can be inspected and cleared."]),
                         ("Limits and stopping", ["Set limits on steps, spend, value and rate.", "The kill switch stops all actions and revokes credentials. The target is under one minute, tested every quarter."]),
                         ("Logging", ["Log the goal, plan, tool calls, data used, approvals and results so any action can be traced to a person."]),
                         ("Release", ["Pass all agent tests in the AI Security Test Plan before launch and after changes to the model, prompt or tools."])]:
        d.h2(title)
        d.bullets(items)
    d.h1("4. Current position")
    ids = ["CTL-31", "CTL-32", "CTL-33", "CTL-12", "CTL-14"]
    d.table(["Control", "Status", "Next action"], [[by_id[i]["title"], by_id[i]["status_label"], by_id[i]["remediation"] if by_id[i]["score"] < 1 else "Keep evidence current"] for i in ids], [34, 18, 48])
    d.h1("5. Threats covered")
    agentic = [t for t in a["tests"] if t["system"] == agents[0]["id"] and any(o.startswith("ASI") for o in t["owasp"])]
    d.p("The requirements address the OWASP Top 10 for Agentic Applications (ASI01 to ASI10). Related tests: " + ", ".join(f"{t['id']} {t['name']}" for t in agentic) + ".")
    d.signoff([roles["security_lead"], roles["engineering_lead"], roles["executive_sponsor"]])
    d.save(path)


# ---------------------------------------------------------------- 8. board memo
def board_memo(a, path):
    company, roles, found = a["company"]["company"], a["company"]["roles"], open_findings(a)
    serious = [r for r in a["risks"] if r["rating"] in ("Critical", "High")]
    high = [f for f in found if f["severity"] in ("Critical", "High")]
    d = Doc(a, "Board Memo: AI Risk", f"To: Board of Directors. From: {roles['executive_sponsor']}. Date: {a['today']:%d %B %Y}.")
    d.h1("Decision needed")
    d.p(f"Approve owners and funding to close {plural(len(high), 'high-priority finding')}, and confirm that risks rated High after controls may not remain open for more than six months." if high else "Note the current position. No high-priority findings are open.")
    d.h1("Position")
    high_risk = [s["name"] for s in a["systems"] if s["eu_class"] == "High-risk"]
    d.p(f"{company['name']} uses {plural(len(a['systems']), 'AI system')}. " + (f"{joined(high_risk)} {'is' if len(high_risk) == 1 else 'are'} classed as high-risk under the EU AI Act. " if high_risk else "") +
        f"After current controls, {plural(len(serious), 'risk')} {'is' if len(serious) == 1 else 'are'} rated High or Critical. Figures rest on management's own reporting and have not been independently tested.")
    d.h1("Top risks")
    seen, rows = set(), []
    for r in a["risks"]:
        if r["library_id"] not in seen and len(rows) < 3:
            seen.add(r["library_id"])
            rows.append([r["title"], r["system_name"], r["rating"], r["consequence"]])
    d.table(["Risk", "System", "Rating", "What could happen"], rows, [32, 24, 12, 36])
    m = money.of(a)
    cur = m["currency"]
    d.h1("Risk in money (estimate)")
    d.p(f"Average yearly loss from these AI risks: about {money.money(m['after'], cur)} after current controls, {money.money(m['before'], cur)} without them. "
        f"In one year in ten it could pass {money.money(m['p90'], cur)}. These are planning figures from stated assumptions (workbook, Settings), "
        "not loss data, and they treat each risk as independent.")
    if m["worth"]:
        d.table(["Finding to close first", "Owner", "Yearly loss avoided"], [[f"{w['finding']} {w['title']}", w["owner"], money.money(w["gain"], cur)] for w in m["worth"][:3]],
                [56, 26, 18], together=True)
    d.h1("Next legal dates")
    dates = {}
    for o in a["obligations"]:
        if o["days"] > 0 and o["confirmed"]:
            dates.setdefault((o["applies_from"], o["instrument"]), set()).add(o["system_name"])
    if dates:
        d.table(["Date", "Law", "Systems"], [[k[0], k[1], ", ".join(sorted(v))] for k, v in sorted(dates.items())[:4]], [18, 38, 44])
    else:
        d.p("No confirmed new start dates are ahead.")
    d.h1("Priority actions")
    d.table(["Action", "Owner", "Due"], [[f["action"], f["owner"], f["due"]] for f in high[:5]] or [["Maintain current controls", roles["ai_governance_lead"], "Ongoing"]], [58, 26, 16])
    d.save(path)


# ---------------------------------------------------------------- 14. ISO 42001 readiness and internal audit plan
def iso_readiness(a, path):
    company, roles, today = a["company"]["company"], a["company"]["roles"], a["today"]
    clauses, found = a["clauses"], open_findings(a)
    count = Counter(k["readiness"] for k in clauses)
    soa = [s for s in a["soa"] if s["applicable"]]
    soa_done = sum(s["status"] == "Implemented" for s in soa)
    serious = [f for f in found if f["severity"] in ("Critical", "High")]
    ready = count["Ready"] == len(clauses)
    d = Doc(a, "ISO/IEC 42001 Readiness and Internal Audit Plan", "Management system clauses 4 to 10, the Annex A position, and a 12-month internal audit programme")
    d.h1("1. Conclusion")
    d.p(("Ready to book a stage 1 certification audit, subject to the limits in section 2." if ready and not serious else
         "Not yet ready for a certification audit."), bold=True)
    d.p(f"Of {len(clauses)} management system clauses, {count['Ready']} {'is' if count['Ready'] == 1 else 'are'} ready, {count['Partly ready']} partly ready, "
        f"{count['Not ready']} not ready and {count['Not assessed']} not yet assessed. Of {plural(len(soa), 'applicable Annex A control')}, {soa_done} "
        f"{'is' if soa_done == 1 else 'are'} implemented. {plural(len(serious), 'High or Critical finding')} {'is' if len(serious) == 1 else 'are'} open. "
        "A stage 1 audit reviews the documented management system; stage 2 tests that it works in practice.")
    d.h1("2. Basis and limits")
    d.bullets(([f"{company['name']} is fictional; statuses and evidence are illustrative."] if company["fictional"] else []) + [
        "Clause status comes from management_system in the company file, as stated by management. Nothing was inspected.",
        "Related controls show where this toolkit already holds supporting evidence. A working control does not by itself meet a clause.",
        "Clause topics and checks are our own summaries, not the text of ISO/IEC 42001:2023. Use the standard for the exact requirements.",
        "Only an accredited certification body can certify the management system."])
    d.h1("3. Clause readiness")
    d.table(["Clause", "Topic", "Readiness", "Owner", "Next step"],
            [[k["ref"], k["topic"], k["readiness"], k["owner"],
              "Keep evidence current" + (f" (dated {k['evidence_date']:%d %b %Y})" if k["evidence_date"] else "") if k["readiness"] == "Ready" else
              f"Show: {k['evidence'] if k['evidence'][1:2].isupper() else k['evidence'][0].lower() + k['evidence'][1:]}" + (f". Related controls: {', '.join(k['linked'])}" if k["linked"] else "")]
             for k in clauses], [8, 26, 13, 19, 34], 8.5)
    d.h1("4. Internal audit programme (clause 9.2)")
    auditor = roles.get("internal_audit") or "Not assigned"
    clash = auditor in ("Not assigned", roles.get("ai_governance_lead"), roles.get("engineering_lead"))
    d.p(f"Auditor: {auditor}. " + ("Appoint an auditor who does not run the AI governance work being audited; an outside reviewer is acceptable." if clash else
                                  "The auditor must not audit work they did or manage. Record any exception and how it is handled."))
    first = (today.month - 1) // 3 * 3 + 3                          # months since January of the next quarter's first month
    quarters = [date(today.year + (first + 3 * i) // 12, (first + 3 * i) % 12 + 1, 1) for i in range(4)]
    weak = {k["clause"] for k in clauses if k["readiness"] != "Ready"}
    by_area = {}
    for f in serious:
        c = next(c for c in a["controls"] if c["id"] == f["control"])
        by_area.setdefault(c["domain"], []).append(f["control"])
    plan = [("Clauses 4 and 5: context, scope, leadership, policy and roles", [4, 5], ["CTL-01", "CTL-02", "CTL-03"]),
            ("Clauses 6 and 8: risk assessment, risk treatment and impact assessment", [6, 8], ["CTL-05", "CTL-07"]),
            ("Clause 7 and operation: resources, competence, documents, and the controls with High or Critical findings", [7],
             ["CTL-04"] + sorted({c for v in by_area.values() for c in v})),
            ("Clauses 9 and 10: monitoring, management review, corrective action, and follow-up of earlier audit findings", [9, 10], ["CTL-22", "CTL-23"])]
    rows = []
    for q, (scope, numbers, ctl) in zip(quarters, plan):
        active = [c for c in ctl if any(x["id"] == c and x["applies"] for x in a["controls"])]
        gaps = sorted(n for n in numbers if n in weak)
        rows.append([f"{q:%b %Y}", scope, ", ".join(dict.fromkeys(active)) or "None in scope",
                     (f"Clause {gaps[0]} is not ready: start with it" if len(gaps) == 1 else
                      f"Clauses {gaps[0]} and {gaps[1]} are not ready: start with them" if gaps else "Clauses ready: test that they work")])
    d.table(["Quarter", "Scope", "Controls sampled", "Focus"], rows, [12, 40, 24, 24], 8.5)
    d.p("Each audit: agree scope with the area owner, request evidence (13_Evidence_Requests.md lists what is already outstanding), sample, "
        "write findings into the Findings sheet, and report to the next management review. Re-plan when a High finding opens or the AI system inventory changes.")
    d.h2("How many items to sample")
    d.p("Common practice in IT audit, not an ISO requirement. Pick the size from how often the control runs.")
    d.table(["Control runs", "Items to test"], SAMPLES, [50, 50], together=True)
    d.h1("5. Management review inputs (clause 9.3)")
    late = [f for f in found if f["overdue"]]
    asks = a.get("requests", [])
    d.p("Figures for the next review, from this build:")
    d.bullets([f"Open findings: {len(found)}, of which {len(serious)} High or Critical and {len(late)} overdue.",
               f"Evidence requests open: {len(asks)}, {sum(r['overdue'] for r in asks)} overdue.",
               f"Risks rated High or Critical after controls: {sum(r['rating'] in ('Critical', 'High') for r in a['risks'])}.",
               f"Rule changes waiting for review: {len(a['reviews'])}.",
               f"Clause readiness: {count['Ready']} of {len(clauses)} ready.",
               "Changes in laws and standards since the last review: see the Changes sheet and knowledge/CHANGELOG.md.",
               "Decisions needed: resources, changes to the policy or scope, and acceptance of any risk left above the risk criteria."])
    d.signoff(["Internal auditor", roles["ai_governance_lead"], roles["executive_sponsor"]])
    d.save(path)


def build_documents(a, folder):
    """Write every document that fits this company and return the file names."""
    files = []

    def write(name, builder, *extra):
        builder(a, *extra, folder / name)
        files.append(name)

    write("01_AI_Governance_Policy.docx", policy)
    for s in a["systems"]:
        if needs_impact_assessment(s):
            write(f"03_AI_Impact_Assessment_{s['id']}.docx", impact_assessment, s)
    if a["vendors"]:
        write("04_Third_Party_AI_Risk_Assessment.docx", vendor_report)
    write("05_AI_Incident_Response_Plan.docx", incident_plan)
    write("06_AI_Audit_Report.docx", audit_report)
    if a["tests"]:
        write("07_AI_Security_Test_Plan.docx", security_plan)
    if any(s["flags"]["agentic"] for s in a["systems"]):
        write("08_Agentic_AI_Standard.docx", agent_standard)
    write("09_Board_Memo.docx", board_memo)
    write("14_ISO42001_Readiness_and_Audit_Plan.docx", iso_readiness)
    return files
