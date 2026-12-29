"""Load a company file, check it, and turn it into yes / no / unknown flags.

True = yes, False = no, None = unknown. Unknown is kept all the way through, so a
missing fact shows up as "Needs confirmation" instead of quietly becoming "no".
"""
import ast
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = ROOT / "knowledge"

ROLES = ["executive_sponsor", "ai_governance_lead", "risk_manager", "security_lead", "privacy_officer",
         "legal_counsel", "engineering_lead", "procurement_lead", "hr_lead", "internal_audit", "business_owner"]
COMPANY_FACTS = ["ccpa_business", "ccpa_audit_threshold", "sells_data", "public_company",
                 "dora_entity", "nis2_entity", "hipaa_entity", "public_service",
                 "cbuae_licensed", "uae_government_work", "uae_digital_platform",
                 "uk_finance_firm", "uk_public_body", "rbi_regulated", "sebi_regulated", "india_platform", "india_sdf", "india_child_data",
                 "kr_domestic_rep"]
FEATURES = ["generative", "human_facing", "public_chatbot", "agentic", "retrieval", "code_generation",
            "generates_content", "profiling", "trains_on_personal_data", "gpai_provider"]
DATA = ["personal", "special_category", "confidential"]
DECISION_DOMAINS = ["employment", "credit", "education", "housing", "healthcare", "insurance", "public_services"]
DOMAINS = DECISION_DOMAINS + ["biometric", "critical_infrastructure", "none"]
DECISION_ROLES = ["decides", "influences", "supports", "none"]
REGIONS = ["EU", "US", "US-CA", "US-CO", "US-CT", "US-IL", "US-NY", "US-NYC", "US-TX", "US-OTHER",
           "UK", "INDIA", "KR", "UAE", "UAE-DIFC", "UAE-ADGM"]    # KR = South Korea. UAE = mainland and ordinary free zones; DIFC and ADGM have their own laws
CONTROL_STATUS = ["implemented", "partial", "planned", "not_implemented", "unknown"]
ANSWERS = ["yes", "partial", "no", "unknown", "n/a"]
TEST_RESULTS = ["pass", "fail", "not_run"]
FINDING_STATUS = ["Open", "In progress", "Closed", "Risk accepted"]
EVIDENCE_TYPES = ["github"]

LABELS = {
    "eu": "used in the EU", "us": "used in the US", "ca": "used in California", "co": "used in Colorado",
    "il": "used in Illinois", "ct": "used in Connecticut", "nyc": "used in New York City", "tx": "used in Texas",
    "is_provider": "company builds or supplies it", "is_deployer": "company uses it",
    "personal_data": "personal data", "special_category": "sensitive data", "confidential_data": "confidential data",
    "consequential": "affects important decisions about people", "material_influence": "influences the decision",
    "replaces_human": "replaces human decision-making", "annex_iii": "EU Annex III area", "high_risk": "EU high-risk",
    "exemption_claimed": "EU high-risk exemption claimed", "human_facing": "interacts with people",
    "public_chatbot": "public chatbot", "generates_content": "generates content", "generative": "generative AI",
    "agentic": "acts through tools", "third_party": "uses an outside vendor", "profiling": "profiles people",
    "ccpa_business": "CCPA-covered business", "ccpa_decision": "CCPA significant decision",
    "ccpa_audit_threshold": "over the CCPA audit threshold", "sells_data": "sells or shares personal data",
    "trains_on_personal_data": "trained on personal data", "employment": "employment decisions",
    "credit": "credit decisions", "insurance": "life or health insurance decisions", "public_service": "provides public services",
    "gpai_provider": "supplies a general-purpose model", "dora_entity": "EU financial entity (DORA)",
    "nis2_entity": "NIS2 entity", "hipaa_entity": "HIPAA entity", "public_company": "US-listed company",
    "retrieval": "retrieves documents", "code_generation": "generates code", "production": "live or in pilot", "any_system": "AI system in use",
    "uae": "used in the UAE", "uae_onshore": "under UAE federal law", "difc": "under DIFC law", "adgm": "under ADGM law",
    "healthcare": "health-care decisions", "cbuae_licensed": "licensed by the Central Bank of the UAE",
    "uae_government_work": "does UAE federal government work", "uae_digital_platform": "UAE digital platform or internet provider",
    "difc_high_risk": "DIFC high-risk processing", "uk": "used in the UK", "india": "used in India",
    "uk_finance_firm": "UK-authorised financial firm", "uk_public_body": "UK public body or public function",
    "rbi_regulated": "regulated by the Reserve Bank of India", "sebi_regulated": "registered with India's securities regulator",
    "india_platform": "online platform in India", "india_sdf": "notified as a Significant Data Fiduciary in India",
    "india_child_data": "uses data of under-18s in India", "korea": "used in South Korea",
    "kr_high_impact": "high-impact AI under Korea's AI Basic Act", "kr_domestic_rep": "must name a domestic representative in Korea",
}


# Asked in the reports when a fact is unknown.
QUESTIONS = {
    "ccpa_business": "Is the company covered by California's privacy law (CCPA)?",
    "ccpa_audit_threshold": "Is the company over the CCPA cybersecurity audit thresholds?",
    "sells_data": "Does the company sell or share personal data for advertising?",
    "public_company": "Is the company listed on a US exchange?",
    "dora_entity": "Is the company an EU-regulated financial entity under DORA?",
    "nis2_entity": "Is the company an essential or important entity under NIS2?",
    "hipaa_entity": "Is the company a HIPAA covered entity or business associate?",
    "public_service": "Is the company a public body or a private provider of public services?",
    "cbuae_licensed": "Is the company licensed by the Central Bank of the UAE?",
    "uae_government_work": "Is the company a UAE federal entity, or entrusted with federal government tasks?",
    "uae_digital_platform": "Is the company a digital platform or internet provider under the UAE Child Digital Safety Law?",
    "uk_finance_firm": "Is the company authorised by the UK financial regulators?",
    "uk_public_body": "Is the company a UK public body, or does it carry out public functions in the UK?",
    "rbi_regulated": "Is the company a bank, lender or other firm regulated by the Reserve Bank of India?",
    "sebi_regulated": "Is the company registered with India's securities regulator (SEBI)?",
    "india_platform": "Does the company run an online platform in India where people create or share content?",
    "india_sdf": "Has India's government notified the company as a Significant Data Fiduciary?",
    "india_child_data": "Does the company use personal data of people under 18 in India?",
    "kr_domestic_rep": "Is the company based outside South Korea with no office there, and over a threshold for naming a domestic representative (revenue of 1 trillion won, AI service revenue of 10 billion won, or 1 million daily users in Korea)?",
    "kr_high_impact": "{system}: is it high-impact AI under Korea's AI Basic Act (for example hiring, loan screening, health care, energy, transport or school assessments)?",
    "difc_high_risk": "{system}: does it use new technology in a way that raises the risk to people (DIFC high-risk processing)?",
    "replaces_human": "{system}: do reviewers truly decide for themselves, or do they mostly follow the AI result?",
    "nyc": "{system}: is it used for jobs or people in New York City?",
    "annex_iii": "{system}: does the use fall within EU AI Act Annex III?",
    "high_risk": "{system}: is it high-risk under the EU AI Act?",
}


def question(flag, system):
    text = QUESTIONS.get(flag) or "{system}: is this true: " + LABELS.get(flag, flag) + "?"
    return text.replace("{system}", system["name"])


def read_yaml(path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_knowledge(folder=KNOWLEDGE):
    names = ["obligations", "controls", "risks", "reporting_clocks", "standards", "iso42001_annex_a",
             "vendor_questions", "security_tests", "sources", "impacts", "evidence_checks", "soc2_tsc", "ai_packages", "iso42001_clauses", "fair", "questionnaire"]
    return {n: read_yaml(Path(folder) / f"{n}.yaml") for n in names}


# ---------------------------------------------------------------- three-valued logic
def evaluate(expression, flags):
    """Evaluate 'a and (b or not c)' with unknowns. Returns (result, flags that were used)."""
    used = []

    def walk(node):
        if isinstance(node, ast.BoolOp):
            values = [walk(v) for v in node.values]
            if isinstance(node.op, ast.And):
                return False if False in values else (None if None in values else True)
            return True if True in values else (None if None in values else False)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            value = walk(node.operand)
            return None if value is None else not value
        if isinstance(node, ast.Name):
            if node.id not in flags:
                raise KeyError(f"Unknown flag '{node.id}' in rule: {expression}")
            used.append(node.id)
            return flags[node.id]
        raise ValueError(f"Only and / or / not are allowed in rules: {expression}")

    return walk(ast.parse(expression, mode="eval").body), used


# ---------------------------------------------------------------- validation
def validate(data, knowledge):
    """Return a list of plain-language problems. An empty list means the file is usable."""
    problems = []

    def need(ok, message):
        if not ok:
            problems.append(message)

    def one_of(value, allowed, where):
        need(value in allowed, f"{where}: '{value}' is not valid. Use one of: {', '.join(map(str, allowed))}")

    if not isinstance(data, dict):
        return ["The file is empty or is not valid YAML."]
    company = data.get("company") or {}
    for key in ["name", "industry", "headquarters", "description"]:
        need(company.get(key), f"company.{key} is missing")
    need(isinstance(company.get("fictional"), bool), "company.fictional must be true or false")
    facts = company.get("facts") or {}
    for key, value in facts.items():
        need(key in COMPANY_FACTS, f"company.facts.{key} is not a known fact")
        need(value in (True, False, None), f"company.facts.{key} must be true, false or null")
    roles = data.get("roles") or {}
    for key in roles:
        need(key in ROLES, f"roles.{key} is not a known role")

    vendors = {v.get("id"): v for v in data.get("vendors") or []}
    questions = {q["id"] for q in knowledge["vendor_questions"]}
    for vid, vendor in vendors.items():
        need(vid and vendor.get("name"), "every vendor needs an id and a name")
        for qid, answer in (vendor.get("answers") or {}).items():
            need(qid in questions, f"{vid}: question {qid} does not exist")
            one_of(answer, ANSWERS, f"{vid} {qid}")

    systems = data.get("systems") or []
    need(systems, "add at least one AI system under systems")
    seen = set()
    for s in systems:
        sid = s.get("id", "?")
        need(sid not in seen, f"{sid} is used twice")
        seen.add(sid)
        for key in ["id", "name", "purpose", "owner", "regions"]:
            need(s.get(key), f"{sid}: {key} is missing")
        one_of(s.get("role"), ["provider", "deployer", "both"], f"{sid} role")
        one_of(s.get("domain"), DOMAINS, f"{sid} domain")
        one_of(s.get("decision_role"), DECISION_ROLES, f"{sid} decision_role")
        one_of(s.get("status"), ["production", "pilot", "planned", "retired"], f"{sid} status")
        for value in s.get("regions") or []:
            one_of(value, REGIONS, f"{sid} regions")
        for value in s.get("features") or []:
            one_of(value, FEATURES, f"{sid} features")
        for value in s.get("data") or []:
            one_of(value, DATA, f"{sid} data")
        for value in s.get("unknown") or []:
            one_of(value, FEATURES + DATA, f"{sid} unknown")
        for value in s.get("vendors") or []:
            need(value in vendors, f"{sid}: vendor {value} is not in the vendors list")
        need(s.get("difc_high_risk") in (True, False, None), f"{sid}: difc_high_risk must be true, false or null")
        need(s.get("kr_high_impact") in (True, False, None), f"{sid}: kr_high_impact must be true, false or null")
        if s.get("annex_iii_exemption") and "profiling" in (s.get("features") or []):
            problems.append(f"{sid}: the EU high-risk exemption cannot be claimed for a system that profiles people (Art. 6(3))")
        if s.get("domain") not in (None, "none") and s.get("decision_role") == "none":
            problems.append(f"{sid}: domain is '{s['domain']}' so decision_role cannot be 'none'")

    control_ids = {c["id"] for c in knowledge["controls"]}
    for cid, c in (data.get("controls") or {}).items():
        need(cid in control_ids, f"controls.{cid} does not exist")
        one_of((c or {}).get("status"), CONTROL_STATUS, f"controls.{cid} status")
        for key in set(c or {}) - {"status", "evidence", "evidence_date", "tested", "owner"}:
            problems.append(f"controls.{cid}: '{key}' is not a known field. If it is part of the evidence text, put the text in quotes")
        for key in ("evidence_date", "tested"):
            value = (c or {}).get(key)
            need(value is None or isinstance(value, date), f"controls.{cid} {key} must be a date like 2027-01-15")
    frequencies = ["annual", "quarterly", "monthly", "weekly", "daily", "many_times_a_day", "automated"]
    for cid, entries in (data.get("control_tests") or {}).items():
        need(cid in control_ids, f"control_tests.{cid} does not exist")
        need(isinstance(entries, list) and entries, f"control_tests.{cid} must be a list of tests, one per line starting with -")
        for n, e in enumerate(entries if isinstance(entries, list) else [], 1):
            where = f"control_tests.{cid} test {n}"
            e = e if isinstance(e, dict) else {}
            for key in set(e) - {"period", "tested_on", "frequency", "sample", "exceptions", "tester", "evidence", "note"}:
                problems.append(f"{where}: '{key}' is not a known field. If it is part of the note, put the note in quotes")
            need(isinstance(e.get("tested_on"), date), f"{where}: tested_on must be a date like 2027-01-15")
            one_of(e.get("frequency"), frequencies, f"{where} frequency")
            need(isinstance(e.get("sample"), int) and e["sample"] >= 1, f"{where}: sample must be the number of items tested")
            need(isinstance(e.get("exceptions"), int) and 0 <= e["exceptions"] <= (e.get("sample") if isinstance(e.get("sample"), int) else 0),
                 f"{where}: exceptions must be a number from 0 to the sample size")
            need(all(str(e.get(k) or "").strip() for k in ("period", "tester", "evidence")), f"{where}: give the period, the tester and the evidence")
    clause_ids = {c["ref"] for c in knowledge["iso42001_clauses"]}
    for ref, c in (data.get("management_system") or {}).items():
        need(str(ref) in clause_ids, f"management_system.{ref} is not an ISO 42001 clause in knowledge/iso42001_clauses.yaml. Write it in quotes, like \"9.2\"")
        one_of((c or {}).get("status"), [s for s in CONTROL_STATUS], f"management_system.{ref} status")
        need((c or {}).get("evidence_date") is None or isinstance(c["evidence_date"], date), f"management_system.{ref} evidence_date must be a date like 2027-01-15")
        for key in set(c or {}) - {"status", "evidence", "evidence_date", "owner"}:
            problems.append(f"management_system.{ref}: '{key}' is not a known field. If it is part of the evidence text, put the text in quotes")
    q = data.get("quantification") or {}
    for key in set(q) - {"currency", "size_factor", "events_per_year", "loss_per_event"}:
        problems.append(f"quantification: '{key}' is not a known field")
    need(q.get("size_factor") is None or isinstance(q["size_factor"], (int, float)) and q["size_factor"] > 0, "quantification.size_factor must be a number above 0")
    for key in ("events_per_year", "loss_per_event"):
        bands = q.get(key)
        if bands is not None:
            need(isinstance(bands, dict) and sorted(map(int, bands)) == [1, 2, 3, 4, 5] and all(
                isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) and 0 <= v[0] <= v[1] <= v[2] for v in bands.values()),
                f"quantification.{key} needs levels 1 to 5, each [lowest, most likely, highest] in rising order")
    test_ids = {t["id"] for t in knowledge["security_tests"]}
    for sid, results in (data.get("security_tests") or {}).items():
        need(sid in seen, f"security_tests.{sid} is not a listed system")
        for tid, result in (results or {}).items():
            need(tid in test_ids, f"security_tests.{sid}.{tid} does not exist")
            one_of((result or {}).get("result"), TEST_RESULTS, f"security_tests.{sid}.{tid}")
            if (result or {}).get("result") in ("pass", "fail"):
                need(result.get("evidence") and result.get("date"), f"security_tests.{sid}.{tid}: a result needs a date and evidence")
    source_ids = set()
    for s in data.get("evidence_sources") or []:
        eid = (s or {}).get("id", "?")
        need(eid not in source_ids, f"evidence_sources: {eid} is used twice")
        source_ids.add(eid)
        one_of((s or {}).get("type"), EVIDENCE_TYPES, f"evidence_sources {eid} type")
        if (s or {}).get("type") == "github":
            need(re.fullmatch(r"[\w.-]+/[\w.-]+", str(s.get("repo", ""))), f"evidence_sources {eid}: repo must look like owner/name")
        declared = (s or {}).get("declared_ai") or {}
        need(isinstance(declared, dict) and all(isinstance(v, str) and v.strip() for v in declared.values()),
             f"evidence_sources {eid}: declared_ai must map each AI package to where it is recorded, for example  anthropic: SYS-001 inventory entry")
    for fid, f in (data.get("findings") or {}).items():
        f = f or {}
        one_of(f.get("status"), FINDING_STATUS, f"findings.{fid} status")
        for key in set(f) - {"status", "note", "due", "approved_by", "approved_on", "expires"}:
            problems.append(f"findings.{fid}: '{key}' is not a known field. If it is part of the note, put the note in quotes")
        need(f.get("due") is None or isinstance(f["due"], date), f"findings.{fid} due must be a date like 2027-03-01")
        if f.get("status") == "Risk accepted":
            on, until = f.get("approved_on"), f.get("expires")
            need(isinstance(f.get("approved_by"), str) and f["approved_by"].strip() and str(f.get("note") or "").strip(),
                 f"findings.{fid}: a risk acceptance needs approved_by (who accepted it) and a note (why)")
            need(isinstance(on, date) and isinstance(until, date) and on < until <= on + timedelta(days=366),
                 f"findings.{fid}: a risk acceptance needs approved_on and expires dates, at most 12 months apart")
    return problems


# ---------------------------------------------------------------- flags
def korea_high_impact(system, facts):
    """Korea's AI Basic Act Art. 2(4): a recorded answer wins; otherwise a first guess from the use, left open where the Act's areas are narrower."""
    if system.get("kr_high_impact") in (True, False):
        return system["kr_high_impact"]
    domain, decision = system["domain"], system["decision_role"]
    if domain == "healthcare":                                   # health services and medical devices are listed areas
        return True
    if domain in ("employment", "credit", "insurance", "housing"):
        return True if decision in ("decides", "influences") else None     # "judgments or evaluations ... such as hiring and loan screening"
    if domain == "public_services":                              # listed only for decisions by the State and public bodies
        return None if facts.get("public_service") is not False else False
    if domain in ("education", "biometric", "critical_infrastructure"):
        return None                                              # only school assessments, criminal investigations and some sectors are listed
    return False


def system_flags(system, facts):
    regions = set(system["regions"])
    nationwide = "US" in regions
    features, data = set(system.get("features") or []), set(system.get("data") or [])
    unknown = set(system.get("unknown") or [])
    domain, decision = system["domain"], system["decision_role"]

    def listed(name, values):
        return None if name in unknown else name in values

    flags = {
        "any_system": True,
        "eu": "EU" in regions,
        "us": any(r.startswith("US") for r in regions),
        **{code.lower(): nationwide or f"US-{code}" in regions for code in ["CA", "CO", "CT", "IL", "TX"]},
        # New York State without a city answer leaves the New York City question open.
        "nyc": True if nationwide or "US-NYC" in regions else (None if "US-NY" in regions else False),
        "uk": "UK" in regions, "india": "INDIA" in regions, "korea": "KR" in regions,
        "kr_high_impact": korea_high_impact(system, facts) if "KR" in regions else False,
        "uae": any(r.startswith("UAE") for r in regions),
        "uae_onshore": "UAE" in regions, "difc": "UAE-DIFC" in regions, "adgm": "UAE-ADGM" in regions,
        # DIFC high-risk processing is a judgement, so it stays open until someone records the answer.
        "difc_high_risk": system.get("difc_high_risk") if "UAE-DIFC" in regions else False,
        "is_provider": system["role"] in ("provider", "both"),
        "is_deployer": system["role"] in ("deployer", "both"),
        "personal_data": listed("personal", data),
        "special_category": listed("special_category", data),
        "confidential_data": listed("confidential", data),
        "third_party": bool(system.get("vendors")),
        "production": system["status"] in ("production", "pilot"),
        "consequential": domain in DECISION_DOMAINS,
        "material_influence": decision in ("decides", "influences"),
        # A heavily relied-on score may or may not count as replacing the human, so it stays open.
        "replaces_human": {"decides": True, "influences": None}.get(decision, False),
        "employment": domain == "employment", "credit": domain == "credit", "insurance": domain == "insurance",
        "healthcare": domain == "healthcare",
        "ccpa_decision": domain in ("employment", "credit", "education", "housing", "healthcare"),
        "exemption_claimed": bool(system.get("annex_iii_exemption")),
    }
    flags.update({f: listed(f, features) for f in FEATURES})
    flags.update({f: facts.get(f) for f in COMPANY_FACTS})

    # Healthcare and housing fall in Annex III only for some public-benefit uses, so they need confirmation.
    if domain in ("healthcare", "housing"):
        flags["annex_iii"] = None
    else:
        flags["annex_iii"] = domain not in ("none",)
    if flags["annex_iii"] and flags["exemption_claimed"] and flags["profiling"] is not True:
        flags["high_risk"] = None if flags["profiling"] is None else False
    else:
        flags["high_risk"] = flags["annex_iii"]
    return flags


def eu_class(system, flags):
    if not flags["eu"]:
        return "Not in EU scope"
    if system.get("prohibited_practice"):
        return "Prohibited: stop use"
    if flags["high_risk"]:
        return "High-risk"
    if flags["high_risk"] is None:
        return "Needs confirmation"
    if flags["human_facing"] or flags["generates_content"]:
        return "Transparency duties"
    return "Minimal risk"


def load_company(path, knowledge):
    data = read_yaml(path)
    problems = validate(data, knowledge)
    if problems:
        raise ValueError("\n".join(f"  - {p}" for p in problems))
    data["slug"] = Path(path).stem
    facts = data["company"].get("facts") or {}
    roles = data.get("roles") or {}
    data["roles"] = {r: roles.get(r) or "Not assigned" for r in ROLES}
    data.setdefault("vendors", [])
    data["systems"] = [s for s in data["systems"] if s["status"] != "retired"]
    for s in data["systems"]:
        s["flags"] = system_flags(s, facts)
        s["eu_class"] = eu_class(s, s["flags"])
    return data
