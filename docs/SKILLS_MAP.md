# Skills map: this project against AI governance credentials

This page shows where the project gives practical evidence for two credentials, and where it does not. It is not a credential. The exams test knowledge this project does not cover, so they still have to be sat.

## IAPP AIGP (Artificial Intelligence Governance Professional)

Mapped to the [AIGP Body of Knowledge](https://iapp.org/certify/body-of-knowledge-aigp), version 2.1, effective 2 February 2026. Competency names are the IAPP's. The exam questions per domain are the IAPP's published range.

| Domain and competency | Where this project shows it | Not shown here |
|---|---|---|
| **I. Foundations of AI governance** (16 to 20 questions) | | |
| I.A What AI is and why it needs governance | Risk library and impact levels in [`knowledge/risks.yaml`](../knowledge/risks.yaml) and [`impacts.yaml`](../knowledge/impacts.yaml) | AI definitions and model types beyond the four example systems |
| I.B Organisational expectations for AI governance | 01 AI Governance Policy, roles and accountability (CTL-03), 09 Board Memo | |
| I.C Policies and procedures across the AI life cycle | Control library, intake screening (CTL-06), release approval (CTL-16), change control (CTL-29), 08 Agentic AI Standard | |
| **II. How laws, standards and frameworks apply** (19 to 23 questions) | | |
| II.A Data privacy laws | GDPR, UK GDPR with the 2026 automated-decision rules, India's DPDP Act, UAE data laws and CCPA rules in [`obligations.yaml`](../knowledge/obligations.yaml) | Most US state privacy laws |
| II.B Other existing laws | Equal employment law, ECOA and Regulation B, FTC Act, Equality Act, HIPAA | Intellectual property and product liability, listed as not covered |
| II.C AI-specific laws | EU AI Act classification in [`engine/facts.py`](../engine/facts.py), Colorado, New York City, Texas and Illinois rules, South Korea's AI Basic Act, UAE and DIFC rules | |
| II.D Industry standards and tools | NIST AI RMF 1.0, ISO/IEC 42001 Statement of Applicability, ISO/IEC 27001, OWASP lists for LLM and agentic applications, SOC 2 Trust Services Criteria | |
| **III. Governing AI development** (21 to 25 questions) | | |
| III.A Designing and building the system | 03 AI Impact Assessment, system documentation (CTL-17), provider and deployer roles | |
| III.B Data for training and testing | Data quality and provenance (CTL-10), bias testing (CTL-15), invented test data in [`testlab/data.yaml`](../testlab/data.yaml) | Training a model, or a real bias test on real data |
| III.C Release, monitoring and maintenance | Release and change controls, [automated repository checks](../knowledge/evidence_checks.yaml) collected and signed weekly, the chatbot's before-and-after test runs | Monitoring a live system's outputs over time |
| **IV. Governing AI deployment and use** (21 to 25 questions) | | |
| IV.A Deciding whether to deploy | 04 Third-Party AI Risk Assessment, risk register, applicability screening, guided intake of a new company and its systems (`grc.py new`), risk in money with the yearly loss each fix avoids | Real loss data behind the money estimates |
| IV.B Assessing the AI system | Impact assessments, 07 AI Security Test Plan with [real test runs](../testlab/README.md), the [blind human check](../testlab/human_review/HOW_TO.md) of the AI reviewer | |
| IV.C Governing deployment and use | 05 AI Incident Response Plan, 06 AI Audit Report, findings tracked to closure, evidence requests chased by owner with a 12-month evidence life, draft answers to customer AI questionnaires, weekly rule check with an optional AI first read and a person's sign-off, AI discovery in code (check G13) against the inventory, and the same check as a GitHub Action on every pull request, risk acceptances with an approver and an expiry date | Running an incident for real; finding AI used outside code |

## ISO/IEC 42001 Lead Auditor

Lead auditor courses are run by training providers such as PECB and BSI. They cover the standard's management system clauses 4 to 10, the Annex A controls, and the audit method in ISO 19011.

| Skill | Where this project shows it | Not shown here |
|---|---|---|
| Management system clauses 4 to 10 | The ISO 42001 Clauses sheet and 14 ISO 42001 Readiness file: readiness by clause from management's statement, owners and the evidence to show | Exact clause wording, which needs the standard |
| Annex A controls and the Statement of Applicability | The ISO 42001 SoA sheet in each workbook, with a reason for every exclusion | Exact control wording, which needs the standard |
| Audit programme | A 12-month internal audit programme (clause 9.2) that starts with the clauses not yet ready and the controls with High findings, and the figures for management review (clause 9.3) | Running the audits |
| Objective evidence | Read-only checks of a real repository, with each API response fingerprinted in [`evidence/`](../evidence/); a failed check overrides what management stated | Interviews, document review and observation |
| Sampling | A fixed-seed, two-part sample of 100 test verdicts for a [blind human check](../testlab/human_review/HOW_TO.md); sample sizes by control frequency in the audit plan; operating tests recorded per control and period, with the sample size checked against how often the control runs and the tester's independence from its owner | Drawing and testing the sample itself |
| Findings and reporting | 06 AI Audit Report: expected, found, why it matters, action, owner and due date; operating-test exceptions; accepted risks with approver and expiry | Grading nonconformities as major or minor |
| Follow-up | Each finding and evidence request keeps its first-found date, due date and closure reason between builds ([`tracker.json`](../output/larkmoor/tracker.json) and the Finding History sheet); overdue findings are flagged; CHANGES.md says what opened, closed or reopened and why | Verifying corrective action on site |
| Machine-readable results | Assessment results and the control library in OSCAL 1.1.3, validated against NIST's schemas in the tests | |

## SOC 2

Each workbook maps the controls to the 61 [Trust Services Criteria](https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022). The AI controls support 52 of them. The other 9, such as physical access, fraud risk and consent records, need general IT and privacy controls that this toolkit does not cover. The mapping is ours, not the AICPA's, and it is a readiness view, not a SOC 2 examination. Only a licensed CPA firm can issue a SOC 2 report.
