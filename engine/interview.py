"""Set up a company file by answering plain-language questions, instead of editing YAML by hand.

    python grc.py new "Company Name"          asks the questions (use --blank for the empty template)

Only the questions that matter are asked: company facts follow from where the AI systems are used.
Any answer can be "not sure"; it is saved as unknown and the reports turn it into a question.
The file is checked before it is saved, and can be edited later like any other company file.
"""
import yaml

from .facts import validate

REGION_CHOICES = [("EU", "European Union"), ("US", "United States, all states"), ("US-CA", "California"), ("US-CO", "Colorado"),
                  ("US-CT", "Connecticut"), ("US-IL", "Illinois"), ("US-NY", "New York State"), ("US-NYC", "New York City"),
                  ("US-TX", "Texas"), ("US-OTHER", "Other US states"), ("UK", "United Kingdom"), ("INDIA", "India"), ("KR", "South Korea"),
                  ("UAE", "UAE mainland or an ordinary free zone"), ("UAE-DIFC", "Dubai International Financial Centre"),
                  ("UAE-ADGM", "Abu Dhabi Global Market")]
DOMAIN_CHOICES = [("none", "None of these"), ("employment", "Hiring, promotion or managing staff"), ("credit", "Loans or credit"),
                  ("insurance", "Life or health insurance"), ("housing", "Housing"), ("education", "Education or exams"),
                  ("healthcare", "Health care"), ("public_services", "Public services or benefits"),
                  ("biometric", "Identifying people by face, voice or body"), ("critical_infrastructure", "Running critical infrastructure")]
DECISION_CHOICES = [("decides", "It makes the decision about a person"), ("influences", "It scores or ranks people for someone who decides"),
                    ("supports", "It gives minor help to the person deciding"), ("none", "It makes no decisions about people")]
FEATURE_QUESTIONS = [("generative", "Does it write text, images, audio or code?"), ("human_facing", "Do people talk to it or read its replies directly?"),
                     ("public_chatbot", "Is it a chatbot open to the public or to customers?"), ("agentic", "Can it take actions through tools, such as sending email or changing records?"),
                     ("retrieval", "Does it look up documents or records to answer?"), ("code_generation", "Does it write code that people run?"),
                     ("generates_content", "Does it publish or send content people will see as real (text, images, voice)?"),
                     ("profiling", "Does it evaluate people's behaviour, performance or preferences?"),
                     ("trains_on_personal_data", "Is it trained or fine-tuned on personal data?"), ("gpai_provider", "Do you supply a general-purpose AI model to others?")]
DATA_QUESTIONS = [("personal", "Does it use personal data (about identifiable people)?"),
                  ("special_category", "Does it use sensitive data, such as health, ethnicity, religion or biometrics?"),
                  ("confidential", "Does it use confidential business data?")]
FACTS_BY_REGION = {
    "EU": [("dora_entity", "Is the company an EU-regulated financial entity (DORA)?"), ("nis2_entity", "Is it an essential or important entity under NIS2?")],
    "US": [("ccpa_business", "Is it covered by California's privacy law (CCPA)?"), ("ccpa_audit_threshold", "Is it over the CCPA cybersecurity audit thresholds?"),
           ("sells_data", "Does it sell or share personal data for advertising?"), ("public_company", "Is it listed on a US stock exchange?"),
           ("hipaa_entity", "Is it a HIPAA covered entity or business associate?")],
    "UK": [("uk_finance_firm", "Is it authorised by the UK financial regulators (FCA or PRA)?"), ("uk_public_body", "Is it a UK public body, or does it carry out public functions?")],
    "INDIA": [("rbi_regulated", "Is it regulated by the Reserve Bank of India?"), ("sebi_regulated", "Is it registered with India's securities regulator (SEBI)?"),
              ("india_platform", "Does it run an online platform in India where people create or share content?"),
              ("india_sdf", "Has India's government notified it as a Significant Data Fiduciary?"),
              ("india_child_data", "Does it use personal data of people under 18 in India?")],
    "KR": [("kr_domestic_rep", "Is it based outside South Korea with no office there, and over a threshold for naming a domestic representative "
                                "(revenue of 1 trillion won, AI service revenue of 10 billion won, or 1 million daily users in Korea)?")],
    "UAE": [("cbuae_licensed", "Is it licensed by the Central Bank of the UAE?"), ("uae_government_work", "Is it a UAE federal entity, or does it do federal government work?"),
            ("uae_digital_platform", "Is it a digital platform or internet provider under the UAE Child Digital Safety Law?")],
}
ROLE_QUESTIONS = [("executive_sponsor", "Which executive sponsors AI governance?", "Chief Executive Officer"),
                  ("ai_governance_lead", "Who leads AI governance day to day?", "Head of AI Governance"),
                  ("risk_manager", "Who manages risk?", "Risk Manager"), ("security_lead", "Who leads information security?", "Head of Information Security"),
                  ("privacy_officer", "Who is responsible for privacy?", "Data Protection Officer"), ("legal_counsel", "Who gives legal advice?", "General Counsel"),
                  ("engineering_lead", "Who leads engineering or IT?", "Head of Engineering"), ("procurement_lead", "Who runs purchasing and vendors?", "Head of Procurement"),
                  ("hr_lead", "Who leads HR?", "Head of People"), ("internal_audit", "Who does internal audit?", "Head of Internal Audit"),
                  ("business_owner", "Which business leader owns the AI products?", "Chief Operating Officer")]
KR_QUESTION = ("Is it high-impact AI under Korea's AI Basic Act, such as hiring, loan screening, health care, energy, transport or school assessments? "
               "(not sure = the reports make a first guess from its use)")
STATUS_CHOICES = [("production", "In use"), ("pilot", "Pilot or trial"), ("planned", "Planned"), ("retired", "Retired")]
YES = {"y", "yes", "true", "1"}
NO = {"n", "no", "false", "0"}
UNSURE = {"?", "not sure", "unsure", "unknown", "u", "dk", "don't know"}


class Asker:
    def __init__(self, ask=input, say=print):
        self.ask, self.say = ask, say

    def text(self, question, default=None, required=True):
        while True:
            answer = self.ask(f"{question}{f' [{default}]' if default else ''}: ").strip()
            if answer or default is not None:
                return answer or default
            if not required:
                return ""
            self.say("  Please answer, or type a short placeholder you can change later.")

    def number(self, question):
        while True:
            answer = self.ask(f"{question} (Enter to skip): ").strip().replace(",", "")
            if not answer:
                return None
            if answer.isdigit():
                return int(answer)
            self.say("  Please type a whole number.")

    def yes_no(self, question, unsure=True):
        """True, False, or None for not sure."""
        hint = "yes / no / not sure" if unsure else "yes / no"
        while True:
            answer = self.ask(f"{question} ({hint}): ").strip().lower()
            if answer in YES:
                return True
            if answer in NO:
                return False
            if unsure and answer in UNSURE:
                return None
            self.say(f"  Please answer {hint}.")

    def choose(self, question, choices, many=False, default=None):
        self.say(question)
        for n, (_, label) in enumerate(choices, 1):
            self.say(f"  {n}. {label}")
        keys = [k for k, _ in choices]
        prompt = "Numbers, separated by commas" if many else "Number"
        while True:
            answer = self.ask(f"{prompt}{f' [{keys.index(default) + 1}]' if default else ''}: ").strip()
            if not answer and default:
                return [default] if many else default
            picked = []
            for part in answer.replace(" ", ",").split(","):
                if part.isdigit() and 1 <= int(part) <= len(choices):
                    picked.append(keys[int(part) - 1])
                elif part.upper() in keys or part in keys:
                    picked.append(part.upper() if part.upper() in keys else part)
                elif part:
                    picked = None
                    break
            if picked and (many or len(picked) == 1):
                return list(dict.fromkeys(picked)) if many else picked[0]
            self.say(f"  Please type {'one or more numbers' if many else 'one number'} from the list.")


def region_groups(regions):
    """Which sets of company facts matter, from the regions the systems are used in."""
    return {g for g in FACTS_BY_REGION if any(r == g or r.startswith(g + "-") for r in regions)}


def optional(target, key, value):
    """Leave skipped answers out, so the reports show them as still to fill in."""
    if value not in (None, ""):
        target[key] = value


def interview(name, ask=input, say=print):
    """Return the company data as a dict, ready to save."""
    q = Asker(ask, say)
    say(f"\nSetting up {name}. Answer in plain words; type 'not sure' when you do not know. You can edit the file later.\n")
    company = {"name": name, "fictional": q.yes_no("Is this a fictional or example company?", unsure=False),
               "industry": q.text("Industry, for example 'online lending' or 'HR software'"),
               "headquarters": q.text("Headquarters (city, country)")}
    optional(company, "employees", q.number("Number of employees"))
    company["description"] = q.text("In one or two sentences, what does the company do?")

    say("\nNow the AI systems. Add each AI tool or model the company builds, buys or uses.")
    systems, vendors = [], {}
    while True:
        n = len(systems) + 1
        say(f"\nAI system {n}")
        s = {"id": f"SYS-{n:03d}", "name": q.text("Name of the system"), "purpose": q.text("What is it used for?"),
             "owner": q.text("Who owns it (job title)?")}
        s["role"] = q.choose("Who built it?", [("deployer", "Bought or licensed from a vendor; we use it"),
                                                ("provider", "We built it and supply it to others"), ("both", "We built it and also use it ourselves")])
        vendor = q.text("Vendor or model supplier, if any (Enter for none)", required=False)
        if vendor:
            vid = next((k for k, v in vendors.items() if v["name"].lower() == vendor.lower()), f"VEN-{len(vendors) + 1:03d}")
            vendors.setdefault(vid, {"id": vid, "name": vendor, "service": q.text(f"What does {vendor} provide?", default="AI model or service")})
            s["vendors"] = [vid]
        else:
            s["vendors"] = []
        optional(s, "model", q.text("What kind of model is it? (Enter to skip)", required=False))
        s["regions"] = q.choose("Where are the people it affects? (pick all that apply)", REGION_CHOICES, many=True)
        s["domain"] = q.choose("Is it used for any of these?", DOMAIN_CHOICES, default="none")
        s["decision_role"] = q.choose("What part does it play in decisions about people?", DECISION_CHOICES,
                                      default="none" if s["domain"] == "none" else "influences")
        if s["domain"] != "none" and s["decision_role"] == "none":
            say("  A system used for that purpose plays some part in decisions, so this is recorded as 'supports'.")
            s["decision_role"] = "supports"
        features, data, unknown = [], [], []
        for key, question in FEATURE_QUESTIONS:
            answer = q.yes_no(question)
            (features if answer else unknown if answer is None else []).append(key)
        for key, question in DATA_QUESTIONS:
            answer = q.yes_no(question)
            (data if answer else unknown if answer is None else []).append(key)
        if "profiling" in features and s["domain"] == "none":
            say("  Note: profiling people can bring in extra rules; the reports will show which.")
        s.update({"features": features, "data": data, "unknown": unknown})
        optional(s, "data_sources", q.text("Where does its data come from? (Enter to skip)", required=False))
        optional(s, "affected_people", q.text("Who is affected by it? (Enter to skip)", required=False))
        optional(s, "environment", q.text("Where does it run? (Enter to skip)", required=False))
        s.update({"status": q.choose("Is it in use?", STATUS_CHOICES, default="production"),
                  "prohibited_practice": False, "annex_iii_exemption": False})
        if "UAE-DIFC" in s["regions"]:
            s["difc_high_risk"] = q.yes_no("Does it use new technology in a way that raises the risk to people (DIFC high-risk processing)?")
        if "KR" in s["regions"]:
            optional(s, "kr_high_impact", q.yes_no(KR_QUESTION))
        systems.append(s)
        if not q.yes_no("\nAdd another AI system?", unsure=False):
            break

    groups = region_groups({r for s in systems for r in s["regions"]})
    facts = {}
    say("\nA few questions about the company, based on where its AI is used.")
    facts["public_service"] = q.yes_no("Is it a public body, or a private provider of public services?")
    for group in FACTS_BY_REGION:
        for key, question in FACTS_BY_REGION[group] if group in groups else []:
            facts[key] = q.yes_no(question)
    company["facts"] = facts

    say("\nWho holds these roles? A job title is enough. Press Enter to accept the suggestion.")
    roles = {key: q.text(question, default=default) for key, question, default in ROLE_QUESTIONS}
    return {"company": company, "roles": roles, "systems": systems, "vendors": list(vendors.values()),
            "controls": {}, "evidence_sources": [], "security_tests": {}, "findings": {}}


TAIL = """
# Next steps
#  controls:  record each control's status and evidence, for example
#    CTL-01: {status: implemented, evidence: link or file name, evidence_date: 2027-01-15}
#    Control list: knowledge/controls.yaml. Anything left out is reported as "Unknown".
#  vendors:   add answers to the due-diligence questions in knowledge/vendor_questions.yaml, for example
#    answers: {V01: "yes", V02: partial}
#  evidence_sources: add a GitHub repository to check code-related controls automatically (see companies/_template.yaml)
"""


def save(data, knowledge, path):
    """Check, then write. Returns the list of problems (empty when saved)."""
    problems = validate(data, knowledge)
    if problems:
        return problems
    header = f"# Created by `python grc.py new`. Edit freely; run `python grc.py check {path.stem}` after changes.\n"
    path.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120) + TAIL, encoding="utf-8", newline="\n")
    return []
