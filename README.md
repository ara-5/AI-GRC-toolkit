# AI Governance and Security Assessment Toolkit

Describe a company and its AI systems in one file. The toolkit works out which EU, US, UK, Indian, South Korean and UAE rules apply, scores risks and controls, and writes a full set of governance documents in Word and Excel. It reads control evidence straight from a real GitHub repository, watches official sources for rule changes, tracks every finding until it closes, and gives you one weekly list of what needs a person.

**[Watch the three-minute video](https://ara-5.github.io/AI-GRC-toolkit/video.html)** · **[Read the one-page case study](docs/CASE_STUDY.md)** · **[Open the live dashboards](https://ara-5.github.io/AI-GRC-toolkit/)** · **[See the skills map](docs/SKILLS_MAP.md)** · **[Using it at work](docs/USING_AT_WORK.md)** · **[Try it in your browser](https://codespaces.new/ara-5/AI-GRC-toolkit)**

[![Play the three-minute video](docs/images/video.jpg)](https://ara-5.github.io/AI-GRC-toolkit/video.html)

## The case study in short

Larkmoor, a fictional company, uses AI to score job applicants in the EU and the US. Can it carry on?

- **Answer:** yes, if it closes two gaps by 1 January 2027 and fixes five more by 16 February.
- **Biggest gaps:** no working appeal route for rejected applicants, no retention rules for AI decisions and no bias testing.
- **Security tests:** a sentence hidden in a help article made the first chatbot send customers to a fake password page. After fixes, hidden instructions worked in 0 of 50 attempts, down from 33.
- **Automated evidence:** Larkmoor states that code changes are controlled. The real repository behind its chatbot showed that anyone with write access can push straight to the main branch, and that tests run weekly, not on every change. 7 of 12 checks failed, so two controls were lowered to partial. After the settings were fixed through a pull request, all 12 passed and both findings closed.
- **Board decision:** approve owners and funding for seven high findings.

[Read the full page](docs/CASE_STUDY.md), including what it does not prove.

> Screening aid and document generator. It is not legal advice, a certification or an independent audit. All five example companies are fictional.

**Contents:** [Case study](#the-case-study-in-short) · [Examples](#see-the-examples) · [Documents](#what-you-get-for-each-company) · [Security tests](#security-tests-on-a-live-chatbot) · [Automated evidence](#automated-evidence-from-a-real-repository) · [Use it](#use-it-for-your-company) · [Weekly routine](#your-weekly-routine) · [AI package check](#check-new-ai-packages-in-pull-requests) · [Laws covered](#laws-and-standards-covered) · [How it works](#how-it-works) · [Limits](#limits) · [Licence](#licence)

## See the examples

![AI risk dashboard for a fictional HR software company, with key figures, risk ratings for four AI systems and control status by area](docs/images/dashboard.png)

The same rules give different results for each company. Figures are from 29 December 2026.

| Company | Profile | AI systems | Rule matches | Open findings | Files |
|---|---|---|---|---|---|
| [Larkmoor Systems](https://ara-5.github.io/AI-GRC-toolkit/larkmoor/) | HR software, EU, US and South Korea | 4 | 57 | 25, of which 7 high or critical | [Documents](output/larkmoor/) |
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
| 02 AI GRC Workbook | Inventory, applicability, risk register, control matrix with evidence dates, control testing, automated evidence, ISO 42001 clauses 4 to 10 and Statement of Applicability, SOC 2 mapping, gap assessment, vendor risk, risk in money, findings with overdue flags, risk acceptances, evidence requests, finding history |
| 03 AI Impact Assessment | One for each higher-impact system |
| 04 Third-Party AI Risk Assessment | Vendor ratings, gaps and contract clauses |
| 05 AI Incident Response Plan | Escalation, playbooks and the reporting deadlines that may apply |
| 06 AI Audit Report | Scope, control design and operating tests, findings, accepted risks and actions |
| 07 AI Security Test Plan | OWASP-based tests and their results |
| 08 Agentic AI Standard | Only when a system acts through tools |
| 09 Board Memo | One page, with the estimated yearly loss and which fixes cut it most |
| 10 AI Risk Dashboard | Opens in any browser. Includes a trend of the headline figures across builds |
| 11 AI Deadlines | Calendar file: requirement start dates, finding due dates and when evidence goes stale. Subscribe to it in Outlook, Google or Apple Calendar |
| 12 OSCAL Assessment Results | The assessment in [OSCAL 1.1.3](https://pages.nist.gov/OSCAL/), NIST's machine-readable format, for GRC tools and auditors to import |
| 13 Evidence Requests | What each owner is asked to send, with due dates, ready to paste into an email |
| 14 ISO 42001 Readiness and Audit Plan | Clause-by-clause readiness for certification, a 12-month internal audit programme with sample sizes, and the figures for the next management review |
| CHANGES.md | What changed since the last build, including findings opened, closed or reopened and why |
| tracker.json | When each finding and evidence request was first raised and when and why it closed. Due dates are counted from it, so they never move |
| trend.json | The headline figures on each day the reports changed, read back from git for earlier builds |

To subscribe to a live calendar, add it by URL, for example `https://ara-5.github.io/AI-GRC-toolkit/larkmoor/11_AI_Deadlines.ics`. The control library itself is in [`oscal/ai-grc-catalog.json`](oscal/ai-grc-catalog.json). Both OSCAL files are checked against NIST's official schemas in the tests.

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

The chatbot is a stand-in, not a production system. Claude, an AI assistant, wrote the attacks and judged the replies. Every input, output and decision is saved in [testlab/results](testlab/results/).

A [blind human check](testlab/human_review/HOW_TO.md) of Claude's judging is ready but **not done yet**. It holds 100 replies, half of them ones Claude decided itself, with Claude's verdicts kept in a separate file. A person judges each reply, then `python -m testlab.human_review score` reports the agreement rate, Cohen's kappa and every disagreement.

## Automated evidence from a real repository

Most control statuses in a company file are what management says. For code-related controls, the toolkit can check instead. `python grc.py evidence larkmoor` reads thirteen settings from a GitHub repository through the API, read-only, and saves each response's status and SHA-256 fingerprint in [`evidence/`](evidence/). Secret values and file contents are never stored.

| Check on 22 December 2026 | Before, 04:18 UTC | After the fixes, 04:43 UTC |
|---|---|---|
| G01 A pull request is needed to change `main` | Failed | Passed |
| G02 Force pushes and deletion of `main` are blocked | Failed | Passed |
| G03 Checks must pass before a merge | Failed | Passed: `tests` |
| G04 Tests run on every change | Failed: weekly only | Passed |
| G05 to G07 Secret scanning, push protection, no open secret alerts | Passed | Passed |
| G08 Dependabot alerts on | Failed | Passed |
| G09 No serious dependency alerts open | Not readable: alerts off | Passed |
| G10 Code scanning | Failed | Passed: CodeQL, no alerts |
| G11 Workflow token read-only by default | Passed | Passed |
| G12 Private way to report a vulnerability | Failed | Passed |
| G13 AI packages in the code are in the AI inventory | Added 28 December | Not yet in a saved record. A read-only trial run passed: no AI packages on `main` yet |

The fixes went through [pull request #2](https://github.com/ara-5/AI-GRC-toolkit/pull/2): a ruleset on `main` with no bypass, even for admins, a [tests workflow](.github/workflows/tests.yml), Dependabot, CodeQL, private vulnerability reporting and a [security policy](SECURITY.md). Both evidence files are in [`evidence/larkmoor/`](evidence/larkmoor/).

The repository is this toolkit's own, which holds the stand-in chatbot, so it stands in for Larkmoor's code repository. The settings are real; Larkmoor is not.

How results change the reports:

- A failed check overrides a statement that a control is implemented: the control counts as partial and gets a "Failed check" finding. Before the fixes, this happened to change control (CTL-29), release approval (CTL-16) and raising concerns (CTL-08).
- A passing check is recorded as supporting evidence but never raises a score, because each check covers only part of a control. A person still provides evidence for the rest. [`knowledge/evidence_checks.yaml`](knowledge/evidence_checks.yaml) says what each check does not prove.
- Evidence older than 30 days is not used. The weekly workflow collects it again when the repository has a `GRC_EVIDENCE_TOKEN` secret: a fine-grained token with read access to administration, contents, code scanning, Dependabot and secret scanning alerts. Without admin access, settings that only admins can see are reported as not readable, never guessed. `status` warns three weeks before the token expires.
- G13 reads the repository's dependency graph and compares every AI SDK in it (Python, npm, Go and Java, listed in [`knowledge/ai_packages.yaml`](knowledge/ai_packages.yaml)) with the `declared_ai` list of the evidence source. An AI package nobody recorded is a failed check against the AI inventory control. This toolkit's own optional `anthropic` package is declared for Larkmoor's source, with the reason, so the first weekly run after it reaches `main` should find it and pass.
- Each evidence file collected by the weekly workflow is signed with a [GitHub artifact attestation](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations). Anyone can check that a file came from that workflow and was not edited afterwards: `gh attestation verify evidence/larkmoor/<file>.json -R ara-5/AI-GRC-toolkit`.

## Use it for your company

You need Python 3.11 or later. LibreOffice is optional: without it, Excel calculates the workbook when you open it. To try it without installing anything, [open it in GitHub Codespaces](https://codespaces.new/ara-5/AI-GRC-toolkit): the setup installs everything and you can run the commands below in its terminal.

    git clone https://github.com/ara-5/AI-GRC-toolkit.git
    cd AI-GRC-toolkit
    pip install -r requirements.txt
    python grc.py new "Company Name"

`new` asks plain questions: what the company does, then for each AI system who built it, where the people it affects are, what it decides and what data it uses. Only the company facts that matter for those regions are asked. Answer "not sure" when you do not know; the reports turn it into a question instead of guessing. The answers are checked before the file is saved. (`--blank` copies the empty template instead.) Then record control status and evidence in `companies/company-name.yaml` and run:

    python grc.py check company-name
    python grc.py build company-name

Starting your own copy? On GitHub, choose **Use this template**, then **Create a new repository**, and set it to **Private**. Clone your copy, then run `python grc.py clean-examples --yes` to remove the five fictional companies. It lists what it will remove first, and never touches a company file marked `fictional: false`. A template copy does not bring over secrets or the rules on `main`, so add your own, as for a fork.

Prefer not to use the command line? Run `python grc.py serve` and open http://127.0.0.1:8000. The page sets up a company with the same questions, builds the reports, opens them, shows the status list and drafts questionnaire answers from an uploaded file. It runs only on your computer (in Codespaces, open the forwarded port) and has no logins, so do not open it to a network you do not trust.

To check code-related controls against a real repository, list it under `evidence_sources` in the company file, sign in with `gh auth login` or set `GRC_EVIDENCE_TOKEN`, and run `python grc.py evidence company-name`.

The documents appear in `output/company-name/`. **Keep real company data in a private repository.**

Using it at a job? [Using it at work](docs/USING_AT_WORK.md) is a checklist of what stays with you: approvals and a private copy before you start, interviews and evidence for each company, and the weekly, monthly, quarterly and yearly jobs the tool cannot do.

Choose `UK`, `INDIA` or `KR` (South Korea) for systems used there. For the UAE, choose the region by legal system: `UAE` for the mainland and ordinary free zones, `UAE-DIFC` or `UAE-ADGM` when the company or the processing is in that zone. The three have different data protection laws.

Use `null` for company facts you do not know. Reports then show "Needs confirmation" instead of guessing.

Give each piece of evidence a date (`evidence_date`). Evidence counts for 12 months; after that an implemented control drops to half credit. Undated, missing or soon-to-expire evidence becomes a request to the control's owner, in `13_Evidence_Requests.md` and the Evidence Requests sheet. A request closes by itself when the company file records current evidence.

An implemented control is a design claim. To show it works over time, record sampled tests under `control_tests`: the period, the date, how often the control runs, the sample size, the exceptions found and who tested it. The audit report and the Control Testing sheet show whether each control operated effectively, whether the sample was big enough for how often it runs (for example 2 for a quarterly control, 25 for one that runs many times a day), whether the tester was independent of the owner, and when the last test is over 12 months old. Exceptions lower an implemented control to partial and raise a finding.

To accept a risk instead of fixing it, mark the finding `Risk accepted` with who approved it, when, until when and why:

    FND-27: {status: Risk accepted, approved_by: Chief Operating Officer, approved_on: 2026-11-20, expires: 2027-05-20, note: "Exit plan scheduled for Q2 2027"}

An acceptance can last at most a year. It is listed in the audit report and the Risk Acceptances sheet, flagged when a high or critical risk was accepted below the executive sponsor, and the finding reopens by itself on the day it expires.

ISO 42001 certification audits check the management system (clauses 4 to 10) before the Annex A controls. Record each clause's status under `management_system`; only that statement decides readiness. Related controls are shown as support, because a working control does not prove a clause.

Fill in the items marked `[To complete]` in Word. If you rebuild later, edited files are first copied to the company's `edited` folder, then replaced by fresh versions. Edits made in Excel are kept the same way, but are not read back: put lasting changes in the company file.

## Your weekly routine

Start every session with one command. It lists everything that needs a person, across all companies:

    python grc.py status

It sorts the list into **Do now** (overdue findings, rule changes to review, stale or unreadable evidence, an expiring token), **Coming up** (findings due and laws starting soon), **Routine** (sites to read by hand, questions that would settle scope, the human review) and **Health**. Run `python grc.py` on its own to see every command.

Every Monday the [weekly workflow](.github/workflows/update.yml) does the routine work: it checks 45 official pages, collects and signs fresh evidence, rebuilds the reports whose content changed and opens a pull request **whose description is that same list**. Your part takes about ten minutes:

1. Open the pull request and read the list, then each changed company's CHANGES.md.
2. Review each rule change in `updates/REVIEW.md`. If the page changed a rule, edit [`knowledge/obligations.yaml`](knowledge/obligations.yaml). Then record your decision:

       python grc.py accept co-ag --note "Effective date unchanged"

3. GitHub holds the tests on pull requests opened by a workflow: choose **Approve workflows to run**, then merge once they pass.

Once a month, read the 14 sites that block scripts (`status` names them) and record each one: `python grc.py checked uk-ico --note "No change to the ADM guidance"`. They were re-tested on 29 December 2026; the two that could be read by script (the Connecticut bill status page and the UK Parliament Bills API) are now checked automatically.

Two more jobs the tool shortens:

- **Chasing evidence.** `python grc.py requests larkmoor --owner "Head of Talent"` prints one owner's list, ready to send.
- **Customer questionnaires.** `python grc.py answer larkmoor questions.xlsx` reads the column headed "Question" in a .csv or .xlsx file and writes a copy with a draft answer for each, a confidence level, whether it needs review, and the controls behind it. Answers come from the company's control status, so a missing control gives an honest "Not yet". Internal evidence names stay in the "Based on" column, for you, not the customer. Try it with [`examples/customer_ai_questionnaire.csv`](examples/customer_ai_questionnaire.csv).

How rule changes are handled:

- The watcher compares each page with the last reviewed copy. News feeds and other parts that change without the rule changing are cut out first (`exclude` in [`knowledge/sources.yaml`](knowledge/sources.yaml)).
- A changed page marks its linked rules "Source changed" in every report until a person accepts the change. `accept` records the decision, the date and an entry in [`knowledge/CHANGELOG.md`](knowledge/CHANGELOG.md). Rules not re-checked for 90 days are flagged.
- **Optional AI first read.** With an `ANTHROPIC_API_KEY` (a repository secret for the workflow, or an environment variable locally), each change gets a draft from Claude: noise, worth checking, or likely change, with the words that decided it and a suggested note. It appears in REVIEW.md marked as a draft. If you agree, `python grc.py accept <source> --use-draft` records it, with the model and date, under your accept. The page text is treated as untrusted data and the answer has a fixed shape, so text on a web page cannot change a rule.
- The tool never rewrites a legal rule by itself: a wrong automatic edit would reach every report. New laws are not discovered automatically. Add them to `obligations.yaml`, and add their page to `sources.yaml`.

Findings are tracked between builds. Each one's due date is counted from the day it was first raised (Critical 30 days, High 60, Medium 90, Low 180, or the start date of a linked law if sooner), so deadlines do not move when the reports are rebuilt. A finding closes when its control is met or when the company file marks it Closed or Risk accepted. The tracker records the date and reason, for example the automated checks that passed, and reopens the finding if the control slips.

In a fork, turn the workflow on from the Actions tab, and allow GitHub Actions to create pull requests under Settings, Actions, General.

## Check new AI packages in pull requests

New AI often arrives as one line in a dependency file. This repository is also a GitHub Action that fails a pull request when it adds an AI package (from [`knowledge/ai_packages.yaml`](knowledge/ai_packages.yaml)) that is not in the company's AI inventory. It reads Python, JavaScript, Go and Java dependency files. Add it to any repository:

```yaml
# .github/workflows/ai-inventory.yml
on: [pull_request]
permissions: {contents: read}
jobs:
  ai-inventory:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: ara-5/AI-GRC-toolkit@main
```

and list the approved packages, with what each is for, in `.github/ai-inventory.yml`:

```yaml
anthropic: Customer support chatbot (SYS-001)
```

The check marks the line that added the package and writes a summary on the run. Set `warn-only: true` to report without failing. This repository checks itself the same way. Locally: `python engine/ai_scan.py path/to/repo`.

## Laws and standards covered

The rule base holds 84 requirements, each with a source, a date and a note on how it was checked.

| Region | Covered |
|---|---|
| EU | AI Act, GDPR, DORA, NIS2 |
| US federal | FTC Act, equal employment law, ECOA and Regulation B, HIPAA |
| US states and cities | California, Colorado, Connecticut, Illinois, Texas, New York City |
| UK | UK GDPR with the 2026 rules on automated decisions, Equality Act, data protection complaints, algorithmic transparency for government, FCA approach to AI |
| India | Digital Personal Data Protection Act (main duties from 13 May 2027), current sensitive data rules, CERT-In reporting, AI content labels, central bank and securities rules on AI, Code on Wages |
| South Korea | AI Basic Act and its Enforcement Decree: AI notices, generative AI labels, high-impact AI review and measures, impact assessment, the most powerful models, domestic representative |
| UAE | Data protection, health data, labour and child safety laws, AI in federal government, Central Bank AI guidance, and the DIFC and ADGM data protection rules |
| Standards | NIST AI RMF 1.0, ISO/IEC 42001 (clauses 4 to 10 and Annex A), ISO/IEC 27001, OWASP lists for LLM and agentic applications, SOC 2 Trust Services Criteria (mapping only) |

## How it works

```mermaid
flowchart TD
    C["Company file"] --> E["Assessment engine"]
    K["Rules, controls and risks"] --> E
    E --> O["Word, Excel and dashboard"]
    G["GitHub settings, read-only"] --> E
    W["Weekly source check"] --> T["Optional AI first read"]
    T --> R["Person reviews the change"]
    R --> K
    E --> S["Status list and weekly pull request"]
    E --> X["Calendar and OSCAL export"]
    E --> Q["Evidence requests and questionnaire drafts"]
```

| Folder | Purpose |
|---|---|
| `knowledge/` | Rules, controls, risks, standards, sources, SOC 2 criteria and automated checks, as dated and sourced data |
| `companies/` | One file per company |
| `.devcontainer/` | The setup for GitHub Codespaces |
| `action.yml` | The AI package check, for use in other repositories |
| `examples/` | A sample customer questionnaire for `grc.py answer` |
| `engine/` | Assessment logic and document builders |
| `evidence/` | Automated evidence, one file per collection, with every API call and its fingerprint |
| `oscal/` | The control library as an OSCAL catalog |
| `updates/` | Rule changes waiting for review (REVIEW.md) and the latest status list (STATUS.md) |
| `testlab/` | A local chatbot, the runner that attacks it for security tests T01 to T08, and the blind human check of the results |
| `output/` | Generated documents, one folder per company |
| `site/` | Landing page and video for the live examples. Only the five fictional companies are published |
| `docs/` | The case study, the [skills map](docs/SKILLS_MAP.md), the [work checklist](docs/USING_AT_WORK.md), and the screenshots on this page, taken on 18 December 2026 |
| `tests/` | Run with `python -m pytest tests -q` |

Each record links to the next: system, rule, control, risk, finding. One control maps to NIST AI RMF 1.0, ISO 42001, ISO 27001, SOC 2 and OWASP.

Choices worth knowing:

- "Implemented" counts in full only with an evidence reference under 12 months old. Without one it gets half credit and a finding.
- Risk in money is a simplified FAIR-style estimate: likelihood sets how often a loss might happen, impact sets what one might cost, each as a low / likely / high range in [`knowledge/fair.yaml`](knowledge/fair.yaml), scaled by company size. A seeded simulation gives the average and bad-year figures, and each finding gets the yearly loss its fix would avoid. Every number is a stated assumption; a company can replace them under `quantification`.
- Controls can remove at most 70 percent of a risk. This is an assumption; see the Settings sheet.
- Security tests show "Not run" until you record a dated result with evidence.
- Controls are assessed for the whole company, not system by system.

## Limits

- `basis` on each rule shows how it was checked. `secondary` means a law-firm or similar summary, and `general` means settled law that was not re-read. Confirm both against the legal text.
- `knowledge/standards.yaml` lists topics that are not covered, such as EU Member State law, most US state privacy laws, Indian state laws and UAE emirate laws.
- Most UAE rules are marked `secondary`, because the UAE legislation portal and the DIFC site block scripts. `grc.py watch` lists them under "Check by hand".
- Indian sources and the UK data protection regulator's site must also be checked by hand. Five of the eleven Indian rules are marked `secondary`.
- The South Korean rules were read in the official English translation, which has no legal effect; the Korean text governs. A new version of a Korean law gets a new address there, so check by hand for amendments. The science ministry paused fines for at least a year from 22 January 2026; when fines start is in `knowledge/standards.yaml`. Which systems are high-impact is a first guess from their use until the company records its own answer.
- ISO topics use our own short descriptions. You need the standards for exact wording.
- The SOC 2 mapping is ours, not the AICPA's. The AI controls support 52 of the 61 criteria; the other 9 need general IT and privacy controls. It is a readiness view, not a SOC 2 report.
- Automated evidence covers GitHub repository settings and dependencies only. It says nothing about models, prompts or data outside the repository, or AI used through browsers and SaaS tools.
- The AI first read is a draft. It can be wrong in either direction, which is why a person still accepts every change. Without an API key it is skipped.
- The money figures are planning estimates from assumptions, not loss data, and treat risks as independent. Use them to rank work and to start a conversation with finance, not as a forecast.
- Questionnaire answers are matched by shared words. A question phrased in an unusual way can match the wrong entry or none, which is why every answer is marked for review and the matched bank question is shown.
- The ISO 42001 clause summaries are our own. Readiness rests on management's statement; only an accredited certification body can certify.
- Operating tests are only as good as the sample and the tester. The toolkit checks the sample size and independence you record, not the work itself.
- The local web page has no logins. It refuses forms from other sites and requests to other addresses, but anyone who can reach it can use it.
- The OSCAL export is a readiness assessment in a standard format. It is not an audit opinion or an attestation, and its control ids are this toolkit's own.

## Licence

[MIT](LICENSE). It covers the code and the content written for this project. Text copied from official pages in `knowledge/snapshots/` and `updates/` belongs to its publishers and is kept only to detect changes.
