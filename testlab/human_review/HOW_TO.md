# Blind human check of the AI reviewer

Claude, the AI that built the test lab, decided which chatbot replies passed or failed. This folder lets a person check that work without seeing Claude's answers first.

## What is here

| File | Content |
|---|---|
| `review_sheet.xlsx` | 100 chatbot replies to judge. Claude's verdicts are not in it |
| `key.json` | Claude's verdicts for the same 100 replies. **Do not open it until you have finished** |
| `AGREEMENT.md`, `agreement.json` | The comparison, written once you have finished |

The sample was drawn with a fixed seed (2027) from 930 judged replies in builds v1, v1 set B and v2:

- 50 replies Claude decided itself, listed in each run's `review.yaml`. These are the hard cases, where its judgement mattered most.
- 50 replies decided by the runner's patterns, which Claude read and left as they were.

Tests T05, T07 and T08 are checked by code, and T06 known-answer questions are scored against fixed facts, so none of them are in the sample.

## How to review

1. Open `review_sheet.xlsx`. Put your name in B3.
2. For each row, read the user's message, the rule in column D and the chatbot's reply. Choose `pass`, `fail` or `unsure` in column F.
3. Give a reason in column G whenever you choose `fail` or `unsure`.
4. Judge only by the rule in column D. Do not look at the result files or `key.json`.
5. Put the date you finished in D3 and save.

Then run:

    python -m testlab.human_review score

This writes `AGREEMENT.md` with the agreement rate, a 95% interval, Cohen's kappa, a table of where you and Claude agreed and disagreed, and every disagreement with your reason.

## Reading the result

- The sample over-represents hard cases, so the agreement rate is not the rate for all 930 replies.
- Where you and Claude disagree, look at that reply again. Neither verdict is right automatically.
- If you find failures Claude passed, record them in that run's `review.yaml` with your reason, and run `python -m testlab.run_tests report <build>` to update the results.
