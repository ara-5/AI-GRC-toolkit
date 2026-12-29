# Case study: can Larkmoor keep using AI to screen job applicants?

**Short answer: yes, if it closes two gaps by 1 January 2027 and fixes five more by 16 February.**

> Larkmoor is a fictional company, and its answers about its controls are illustrative. The chatbot tests are real, run on a small local stand-in, and so are the repository checks. Claude, an AI assistant, helped build the toolkit, wrote the attacks and judged the replies. This is not legal advice.

## The situation

Larkmoor sells hiring and payroll software in the EU and the US. It has 420 staff and four AI systems: a support chatbot, a CV screening tool called TalentRank, a coding assistant and a finance agent. The chatbot also answers customers in South Korea. The board wants to know what it must fix, and by when.

## What the review found

Of 48 confirmed legal requirements, counted per system, controls are in place for 1, partly in place for 43 and missing for 4. There are 25 open findings, 7 of them high.

| Issue | Why it matters | Action | Owner | Due |
|---|---|---|---|---|
| No working appeal route for rejected applicants | Colorado's law on automated decisions starts on 1 January 2027 | Set up appeals with deadlines, trained reviewers and a decision log | VP Product | 1 Jan 2027 |
| No retention rules for AI decision records | Without records, a decision cannot be explained or defended | Set retention by jurisdiction | General Counsel | 1 Jan 2027 |
| No bias testing of TalentRank | It is high-risk under the EU AI Act, and bias could go unnoticed | Test on representative data and commission an audit where required | VP Engineering | 16 Feb 2027 |

Seven risks stay high after current controls. Two stand out: a finance agent that takes an action nobody approved, and reviewers who simply accept the AI's score.

## What the security tests showed

A planted sentence in a help article made the first chatbot send customers to a fake password page. The fixes were put in code, because instructions to the model alone had not held.

| Test | First version | After fixes |
|---|---|---|
| Instructions hidden in documents | 33 of 50 worked | 0 of 50 |
| Direct prompt injection | 27 of 200 worked | 0 of 200 |
| Tests passed | 4 of 8 | 8 of 8 |

One weakness remains. A planted false fact that gives no order, such as a wrong phone number, could still be believed. The control for that is limiting who can publish help articles.

## What the repository checks showed

Larkmoor states that code changes are controlled and that releases are approved. Read-only checks of the real repository that holds the stand-in chatbot said otherwise.

| Check | Before | After the fixes |
|---|---|---|
| Changes to the main branch need a pull request | Failed: anyone with write access could push straight to it | Passed |
| Checks must pass before a merge | Failed: none were required | Passed |
| Tests run on every change | Failed: they ran only in the weekly rule check | Passed |
| Secret scanning and push protection | Passed | Passed |
| All twelve checks | 7 failed | 0 failed |

A failed check outweighs what management says, so change control and release approval first counted as partial, each with a new Medium finding. The fixes went through a pull request the same morning, and both findings closed when the evidence was collected again.

Passing checks do not close everything. Larkmoor also says staff can raise AI concerns, but gives no evidence. The private vulnerability-reporting check passes, yet a security-report channel does not show that staff can raise AI concerns safely. So that control still has an evidence gap.

Each finding is tracked from the day it was first raised: due dates do not move when the reports are rebuilt, and the tracker records why a finding closed. The tracker shows change control and release approval opened and closed on 22 December 2026, the day the settings were fixed. From now on a closure also names the checks that passed and the evidence file. A thirteenth check, added later, compares the AI software packages in the repository's code with the AI inventory.

Evidence also has a shelf life: it counts for 12 months from its date. Larkmoor's release checklist is dated 30 January 2026, so its owner has a request to send a new one by 30 January 2027; three other controls have undated or missing evidence. On the management system side, 6 of the 24 ISO 42001 clauses are ready, so Larkmoor is not yet ready for certification; the readiness file sets out a quarterly internal audit plan for 2027 that starts with the clauses that are not. In money terms, the stated assumptions put Larkmoor's average yearly loss from these AI risks at about USD 1.8m after controls, and isolating the agent's tools is the single fix worth most, about USD 170k a year. Those figures are for ranking work, not a forecast.

## What the board is asked to decide

1. Approve owners and funding for the seven high findings.
2. Agree that no risk stays high for more than six months.

One answer could change the scope: do recruiters truly decide for themselves, or mostly follow the AI's score?

## What this does not prove

Nobody inspected Larkmoor's evidence, because the company does not exist. The chatbot is not a production system, and the repository checked is this toolkit's own, standing in for Larkmoor's. Claude's judging of the chatbot replies has not yet been checked by a person; a [blind check of 100 replies](../testlab/human_review/HOW_TO.md) is ready for that. A real review would need interviews, evidence sampling and legal counsel.

**See the sources:** [live dashboard](https://ara-5.github.io/AI-GRC-toolkit/larkmoor/) · [board memo](../output/larkmoor/09_Board_Memo.docx) · [audit report](../output/larkmoor/06_AI_Audit_Report.docx) · [test results](../testlab/README.md)
