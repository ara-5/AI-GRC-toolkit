# Case study: can Larkmoor keep using AI to screen job applicants?

**Short answer: yes, if it closes two gaps by 1 January 2027 and fixes five more by mid-February.**

> Larkmoor is a fictional company, and its answers about its controls are illustrative. The chatbot tests are real, run on a small local stand-in. Claude, an AI assistant, helped build the toolkit, wrote the attacks and judged the replies. This is not legal advice.

## The situation

Larkmoor sells hiring and payroll software in the EU and the US. It has 420 staff and four AI systems: a support chatbot, a CV screening tool called TalentRank, a coding assistant and a finance agent. The board wants to know what it must fix, and by when.

## What the review found

Of 45 confirmed legal requirements, counted per system, controls are in place for 1, partly in place for 40 and missing for 4. There are 25 open findings, 7 of them high.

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

## What the board is asked to decide

1. Approve owners and funding for the seven high findings.
2. Agree that no risk stays high for more than six months.

One answer could change the scope: do recruiters truly decide for themselves, or mostly follow the AI's score?

## What this does not prove

Nobody inspected Larkmoor's evidence, because the company does not exist. The chatbot is not a production system. A real review would need interviews, evidence sampling and legal counsel.

**See the sources:** [live dashboard](https://ara-5.github.io/AI-GRC-toolkit/larkmoor/) · [board memo](../output/larkmoor/09_Board_Memo.docx) · [audit report](../output/larkmoor/06_AI_Audit_Report.docx) · [test results](../testlab/README.md)
