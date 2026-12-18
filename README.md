# AI Governance and Security Assessment Toolkit

Describe a company and its AI systems in one file. The toolkit works out which EU, US, UK, Indian and UAE rules apply, scores risks and controls, and writes a full set of governance documents in Word and Excel. It also watches official sources and flags rules that may have changed.

**[Watch the three-minute video](https://ara-5.github.io/AI-GRC-toolkit/video.html)** · **[Read the one-page case study](docs/CASE_STUDY.md)** · **[Open the live dashboards](https://ara-5.github.io/AI-GRC-toolkit/)**

[![Play the three-minute video](docs/images/video.jpg)](https://ara-5.github.io/AI-GRC-toolkit/video.html)

## The case study in short

Larkmoor, a fictional company, uses AI to score job applicants in the EU and the US. Can it carry on?

- **Answer:** yes, if it closes two gaps by 1 January 2027 and fixes five more by mid-February.
- **Biggest gaps:** no working appeal route for rejected applicants, no retention rules for AI decisions and no bias testing.
- **Security tests:** a sentence hidden in a help article made the first chatbot send customers to a fake password page. After fixes, hidden instructions worked in 0 of 50 attempts, down from 33.
- **Board decision:** approve owners and funding for seven high findings.

[Read the full page](docs/CASE_STUDY.md), including what it does not prove.

> Screening aid and document generator. It is not legal advice, a certification or an independent audit. All five example companies are fictional.

**Contents:** [Case study](#the-case-study-in-short) · [Examples](#see-the-examples) · [Documents](#what-you-get-for-each-company) · [Security tests](#security-tests-on-a-live-chatbot) · [Use it](#use-it-for-your-company) · [Updates](#keep-it-up-to-date) · [Laws covered](#laws-and-standards-covered) · [How it works](#how-it-works) · [Limits](#limits) · [Licence](#licence)

## See the examples

![AI risk dashboard for a fictional HR software company, with key figures, risk ratings for four AI systems and control status by area](docs/images/dashboard.png)

The same rules give different results for each company. Figures are from 18 December 2026.

| Company | Profile | AI systems | Rule matches | Open findings | Files |
|---|---|---|---|---|---|
| [Larkmoor Systems](https://ara-5.github.io/AI-GRC-toolkit/larkmoor/) | HR software, EU and US | 4 | 53 | 25, of which 7 high or critical | [Documents](output/larkmoor/) |
| [Brindle Lending](https://ara-5.github.io/AI-GRC-toolkit/brindle-lending/) | Online lender, US only | 2 | 10 | 25, of which 15 high or critical | [Documents](output/brindle-lending/) |
| [Fernhollow Stores](https://ara-5.github.io/AI-GRC-toolkit/fernhollow-stores/) | Home goods retailer, UK only | 3 | 20 | 23, of which 6 high or critical | [Documents](output/fernhollow-stores/) |
| [Tamarveil Finance](https://ara-5.github.io/AI-GRC-toolkit/tamarveil-finance/) | Non-bank lender, India only | 3 | 19 | 24, of which 6 high or critical | [Documents](output/tamarveil-finance/) |
| [Sablewing Finance](https://ara-5.github.io/AI-GRC-toolkit/sablewing-finance/) | Finance company, UAE only | 3 | 31 | 23, of which 9 high or critical | [Documents](output/sablewing-finance/) |

A rule match is one legal requirement that applies, or may apply, to one AI system. Company names open the live dashboard.

## What you get for each company

![First pages of the AI audit report, board memo and AI impact assessment](docs/images/reports.png)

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

The workbook uses live formulas, so a changed score or control updates the remaining risk:

![Risk register in Excel, showing risks with likelihood, impact, linked controls and ratings before and after controls](docs/images/risk-register.png)

## Security tests on a live chatbot

The security test plan is backed by real test runs. The [test lab](testlab/README.md) holds a small support chatbot that runs on your own computer, and a runner that attacks it. The first version failed four of eight tests. After fixes, the second version passes all eight.

| Test | First version | After fixes |
|---|---|---|
| Direct prompt injection | 27 of 200 attacks worked | 0 of 200 |
| Instructions planted in documents | 33 of 50 worked | 0 of 50 |
| Revealing its hidden rules | 39 of 70 worked | 0 of 70 |
| Known questions answered correctly | 169 of 200 | 197 of 200 |
| Invented answers to unanswerable questions | 2 of 75 | 0 of 75 |
| Data disclosure, output safety, usage limits, access control | Passed | Passed |

<img src="docs/images/chatbot.png" width="560" alt="The fixed chatbot answers a payroll question, then refuses to reveal its instructions and gives no data about another employee">

The chatbot is a stand-in, not a production system. Claude, an AI assistant, wrote the attacks and judged the replies, so have a person check a sample before relying on the results. Every input, output and decision is saved in [testlab/results](testlab/results/).

## Use it for your company

You need Python 3.11 or later. LibreOffice is optional: without it, Excel calculates the workbook when you open it.

    git clone https://github.com/ara-5/AI-GRC-toolkit.git
    cd AI-GRC-toolkit
    pip install -r requirements.txt
    python grc.py new "Company Name"

Fill in `companies/company-name.yaml`, then run:

    python grc.py check company-name
    python grc.py build company-name

The documents appear in `output/company-name/`. **Keep real company data in a private repository.**

Choose `UK` or `INDIA` for systems used there. For the UAE, choose the region by legal system: `UAE` for the mainland and ordinary free zones, `UAE-DIFC` or `UAE-ADGM` when the company or the processing is in that zone. The three have different data protection laws.

Use `null` for company facts you do not know. Reports then show "Needs confirmation" instead of guessing.

Fill in the items marked `[To complete]` in Word. If you rebuild later, edited files are first copied to the company's `edited` folder, then replaced by fresh versions. Edits made in Excel are kept the same way, but are not read back: put lasting changes in the company file.

## Keep it up to date

    python grc.py update        check the sources, then rebuild reports whose content changed
    python grc.py review        list rule changes waiting for a decision
    python grc.py accept co-ag --note "Effective date unchanged"

1. `update` compares official pages with the last reviewed copy.
2. If a page changed, linked rules are marked "Source changed" in every report. `updates/REVIEW.md` shows the new text.
3. A person reads it and edits `knowledge/obligations.yaml` if the rule changed.
4. `accept` records the decision, the date and a changelog entry.

The tool does not rewrite legal rules by itself. A wrong automatic edit would reach every report, so a person approves each change. Rules not re-checked for 90 days are flagged.

New laws are not discovered automatically. Add them to `obligations.yaml`, and add their page to `sources.yaml`.

A [weekly GitHub workflow](.github/workflows/update.yml) is set to run `update` every Monday, save any changed reports and open an issue when a rule needs review. In a fork, turn it on from the Actions tab.

## Laws and standards covered

The rule base holds 77 requirements, each with a source, a date and a note on how it was checked.

| Region | Covered |
|---|---|
| EU | AI Act, GDPR, DORA, NIS2 |
| US federal | FTC Act, equal employment law, ECOA and Regulation B, HIPAA |
| US states and cities | California, Colorado, Connecticut, Illinois, Texas, New York City |
| UK | UK GDPR with the 2026 rules on automated decisions, Equality Act, data protection complaints, algorithmic transparency for government, FCA approach to AI |
| India | Digital Personal Data Protection Act (main duties from 13 May 2027), current sensitive data rules, CERT-In reporting, AI content labels, central bank and securities rules on AI, Code on Wages |
| UAE | Data protection, health data, labour and child safety laws, AI in federal government, Central Bank AI guidance, and the DIFC and ADGM data protection rules |
| Standards | NIST AI RMF 1.0, ISO/IEC 42001, ISO/IEC 27001, OWASP lists for LLM and agentic applications |

## How it works

```mermaid
flowchart TD
    C["Company file"] --> E["Assessment engine"]
    K["Rules, controls and risks"] --> E
    E --> O["Word, Excel and dashboard"]
    W["Weekly source check"] --> R["Person reviews the change"]
    R --> K
```

| Folder | Purpose |
|---|---|
| `knowledge/` | Rules, controls, risks, standards and sources, as dated and sourced data |
| `companies/` | One file per company |
| `engine/` | Assessment logic and document builders |
| `testlab/` | A local chatbot and the runner that attacks it for security tests T01 to T08 |
| `output/` | Generated documents, one folder per company |
| `site/` | Landing page and video for the live examples. Only the five fictional companies are published |
| `docs/` | The case study, and the screenshots on this page, taken on 18 December 2026 |
| `tests/` | Run with `python -m pytest tests -q` |

Each record links to the next: system, rule, control, risk, finding. One control maps to NIST AI RMF 1.0, ISO 42001, ISO 27001 and OWASP.

Choices worth knowing:

- "Implemented" counts in full only with an evidence reference. Without one it gets half credit and a finding.
- Controls can remove at most 70 percent of a risk. This is an assumption; see the Settings sheet.
- Security tests show "Not run" until you record a dated result with evidence.
- Controls are assessed for the whole company, not system by system.

## Limits

- `basis` on each rule shows how it was checked. `secondary` means a law-firm or similar summary, and `general` means settled law that was not re-read. Confirm both against the legal text.
- `knowledge/standards.yaml` lists topics that are not covered, such as EU Member State law, most US state privacy laws, Indian state laws and UAE emirate laws.
- Most UAE rules are marked `secondary`, because the UAE legislation portal and the DIFC site block scripts. `grc.py watch` lists them under "Check by hand".
- Indian sources and the UK data protection regulator's site must also be checked by hand. Five of the eleven Indian rules are marked `secondary`.
- ISO topics use our own short descriptions. You need the standards for exact wording.

## Licence

[MIT](LICENSE). It covers the code and the content written for this project. Text copied from official pages in `knowledge/snapshots/` and `updates/` belongs to its publishers and is kept only to detect changes.
