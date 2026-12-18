# AI Governance and Security Assessment Toolkit

Describe a company and its AI systems in one file. The toolkit works out which EU, US and UAE rules apply, scores risks and controls, and writes a full set of governance documents. It also watches official sources and flags rules that may have changed.

> Screening aid and document generator. It is not legal advice, a certification or an independent audit.

## See an example first

Open `output/larkmoor/10_AI_Risk_Dashboard.html`. Larkmoor is a fictional HR software company operating in the EU and US. `output/brindle-lending/` shows how the result changes for a US-only lender, and `output/sablewing-finance/` for a UAE finance company.

## What you get for each company

| File | Content |
|---|---|
| 01 AI Governance Policy | Permitted use, approvals, responsibilities |
| 02 AI GRC Workbook | Inventory, applicability, risk register, control matrix, ISO 42001 Statement of Applicability, gap assessment, vendor risk, findings |
| 03 AI Impact Assessment | One for each higher-impact system |
| 04 Third-Party AI Risk Assessment | Vendor ratings, gaps and contract clauses |
| 05 AI Incident Response Plan | Escalation, playbooks and the reporting deadlines that may apply |
| 06 AI Audit Report | Scope, control effectiveness, findings and actions |
| 07 AI Security Test Plan | OWASP-based tests and their results |
| 08 Agentic AI Standard | Only when a system acts through tools |
| 09 Board Memo | One page |
| 10 AI Risk Dashboard | Opens in any browser |
| CHANGES.md | What changed since the last build |

## Use it for your company

    pip install -r requirements.txt
    python grc.py new "Company Name"
    (fill in companies/company-name.yaml)
    python grc.py check company-name
    python grc.py build company-name

For the UAE, choose the region by legal system: `UAE` for the mainland and ordinary free zones, `UAE-DIFC` or `UAE-ADGM` when the company or the processing is in that zone. The three have different data protection laws.

Use `null` for company facts you do not know. Reports then show "Needs confirmation" instead of guessing.

Fill in the items marked `[To complete]` in Word. If you rebuild later, edited files are first copied to the company's `edited` folder, then replaced by fresh versions. Edits made in Excel are kept the same way, but are not read back: put lasting changes in the company file.

## Keep it up to date

    python grc.py update        check the sources, then rebuild every company
    python grc.py review        list rule changes waiting for a decision
    python grc.py accept co-ag --note "Effective date unchanged"

1. `update` compares official pages with the last reviewed copy.
2. If a page changed, linked rules are marked "Source changed" in every report. `updates/REVIEW.md` shows the new text.
3. A person reads it and edits `knowledge/obligations.yaml` if the rule changed.
4. `accept` records the decision, the date and a changelog entry.

The tool does not rewrite legal rules by itself. A wrong automatic edit would reach every report, so a person approves each change. Rules not re-checked for 90 days are flagged.

New laws are not discovered automatically. Add them to `obligations.yaml`, and add their page to `sources.yaml`.

To run this every week, push the folder to GitHub. `.github/workflows/update.yml` then runs each Monday and opens an issue when something needs review. Keep the repository private if it contains real company data.

## How it works

    companies/*.yaml  +  knowledge/*.yaml  ->  engine/  ->  output/<company>/

| Folder | Purpose |
|---|---|
| `knowledge/` | Rules, controls, risks, standards and sources, as dated and sourced data |
| `companies/` | One file per company |
| `engine/` | Assessment logic and document builders |
| `testlab/` | A local chatbot and the runner that attacks it for security tests T01 to T08 |
| `tests/` | `python -m pytest tests -q` |

Each record links to the next: system, rule, control, risk, finding. One control maps to NIST AI RMF 1.0, ISO 42001, ISO 27001 and OWASP.

Choices worth knowing:

- "Implemented" counts in full only with an evidence reference. Without one it gets half credit and a finding.
- Controls can remove at most 70 percent of a risk. This is an assumption; see the Settings sheet.
- Security tests show "Not run" until you record a dated result with evidence.
- Controls are assessed for the whole company, not system by system.

## Limits

- `basis` on each rule shows how it was checked. `secondary` means a law-firm or similar summary, and `general` means settled law that was not re-read. Confirm both against the legal text.
- `knowledge/standards.yaml` lists topics that are not covered, such as EU Member State law, most US state privacy laws and UAE emirate laws.
- Most UAE rules are marked `secondary`, because the UAE legislation portal and the DIFC site block scripts. `grc.py watch` lists them under "Check by hand".
- ISO topics use our own short descriptions. You need the standards for exact wording.
