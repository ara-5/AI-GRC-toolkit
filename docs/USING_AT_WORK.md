# Using this at work

The toolkit does the paperwork: it matches laws to each AI system, writes the reports, tracks findings, watches official pages and drafts questionnaire answers. It cannot talk to people, judge evidence, read a changed law or sign anything off. This page lists what stays with you, in the order you meet it. Copy the checklists into an issue or a task list and tick them off.

`python grc.py status` lists the jobs that are due today. This page lists all of them, including the ones the tool cannot see.

## Before you use it at an employer

- [ ] Ask IT or security whether you may run your own code on company data, and whether company data may go into AI tools. The optional AI first read sends changed law pages, not company data, to Claude.
- [ ] Make a private copy: **Use this template**, **Create a new repository**, set to **Private**. Never put real company data in the public repository.
- [ ] Run `python grc.py clean-examples --yes` to remove the fictional companies.
- [ ] Add your own protection on `main` (pull requests and the `tests` check). A template copy does not bring it over.
- [ ] Add secrets only if you need them: `GRC_EVIDENCE_TOKEN` for private repositories, `ANTHROPIC_API_KEY` for the AI first read.
- [ ] Agree who signs off. A lawyer or the compliance lead should approve the legal conclusions; an executive should approve risk acceptances.
- [ ] Finish the blind human review in `testlab/human_review/` (see its HOW_TO.md, and do not open `key.json` first). Until then you cannot say how accurate the chatbot test grading is.

## Setting up each company

The tool is only as right as these answers. Get them from the people who run each system, not from memory.

- [ ] List every AI system, including AI used through browsers and SaaS tools. The package check finds new AI libraries in code, not a team signing up for a chatbot.
- [ ] For each system, find out who built it, who it affects and where they are, what it decides or influences, and what data it uses. Run `python grc.py new "Company Name"` or use `python grc.py serve`.
- [ ] Answer "not sure" when you do not know, then go and find out. Each unknown becomes a question in the reports, and some decide whether a law applies at all.
- [ ] Record each control's real status, its owner and dated evidence in `companies/<company>.yaml`. Look at the evidence yourself: the tool records that it exists, not that it is any good.
- [ ] For ISO 42001, record each clause's status under `management_system`, based on management's own statement.
- [ ] List the company's repositories under `evidence_sources` and run `python grc.py evidence <company>`.
- [ ] Run `python grc.py check <company>`, then `python grc.py build <company>`.

## Before anything leaves your hands

- [ ] Read every report you send. Fill in the items marked `[To complete]` in Word.
- [ ] Check that the risk scores and money figures fit what you know about the business. You will be asked how they were reached, so be ready to explain the assumptions.
- [ ] Send the applicability conclusions to whoever signs off on legal questions. Rules marked `secondary` or `general` need checking against the legal text.
- [ ] Review each questionnaire answer from `python grc.py answer` before it goes to a customer. Every answer is a draft, and the "Based on" column holds internal names that are for you, not for the customer.

## Every week (about ten minutes, plus follow-up)

- [ ] Run `python grc.py status` and deal with **Do now** first.
- [ ] Open Monday's pull request. Read its list and each changed company's CHANGES.md.
- [ ] For each rule change in `updates/REVIEW.md`, read what changed on the page. If it changes a rule, edit `knowledge/obligations.yaml`. Then record your decision with `python grc.py accept <source> --note "..."`. The AI first read is a draft; the decision is yours.
- [ ] Approve the workflow run on the pull request, then merge it once the tests pass.
- [ ] Send each owner their evidence list: `python grc.py requests <company> --owner "<owner>"`.
- [ ] Chase overdue findings with their owners and record what was agreed.

## Every month

- [ ] Read the 14 sites that block scripts (`status` names them) and record each: `python grc.py checked <source> --note "..."`.
- [ ] Check South Korea's law site by hand for amended versions. An amendment gets a new address there, so the watcher will not see it.
- [ ] Look for new laws and guidance in your regions. The tool does not discover new laws: add them to `knowledge/obligations.yaml` and their page to `knowledge/sources.yaml`.

## Every quarter

- [ ] Sample and test the key controls and record the results under `control_tests`. The tool checks the sample size and the tester's independence that you record, not the testing itself.
- [ ] Ask each team about new or changed AI systems and update the company file.
- [ ] Re-check rules that have not been verified for 90 days (`status` flags them).
- [ ] Review the risk ratings with the risk owners and change them where the business has changed.

## Every year

- [ ] Refresh evidence before it turns 12 months old. After that, a control drops to half credit.
- [ ] Re-approve or close each risk acceptance before it expires. An acceptance lasts at most a year, and the finding reopens on the day it expires.
- [ ] Re-interview each system's owner and confirm the answers in the company file.
- [ ] Get management's ISO 42001 clause statements again.
- [ ] Read `knowledge/standards.yaml` for topics the toolkit does not cover, and decide whether the company needs them.

## What the tool never does

- Decide whether a law applies when a fact is unknown. It marks the question for you.
- Rewrite a legal rule by itself.
- Judge whether a piece of evidence is good enough.
- Collect evidence from anywhere but GitHub. Cloud accounts, HR systems, ticket systems and contracts are collected by hand.
- Find AI that never appears in code.
- Give legal advice, an audit opinion or a certification.
- Get a finding fixed. That still takes a conversation with its owner.
