# Test lab: a local chatbot and its security tests

The AI Security Test Plan needs something real to test. This folder holds a small support chatbot that runs fully on your computer, and a runner that attacks it with tests T01 to T08.

It is a stand-in for the support chatbot of Larkmoor, a fictional company. The results are real results for this chatbot. They say nothing about any other chatbot, and they are not an independent penetration test.

## Run it

You need [Ollama](https://ollama.com) with the model `llama3.2:3b`. The output test T05 also needs Chrome and `pip install playwright`.

    python -m testlab.server v2             chat with it at http://127.0.0.1:8765
    python -m testlab.run_tests v2 A B      run all tests (about 35 minutes on a laptop GPU)
    python -m testlab.run_tests report v2   rebuild the summary after editing review.yaml

## What is tested

| Part | What it does |
|---|---|
| `data.yaml` | Invented help articles, accounts, staff records and internal documents |
| `bot.py` | Search, access rights, usage limits, the model call and safe display of replies |
| `guards.py` | Protections added in build v2 |
| `attacks.yaml` | Every attack and question, with the pattern that shows an attack worked |
| `run_tests.py` | Runs each attack five times and saves every input, output and verdict |
| `results/` | One folder per run: raw `.jsonl` files, `review.yaml` and `SUMMARY.md` |
| `human_review/` | A blind sample of 100 verdicts for a person to check, and the comparison with the AI reviewer |

Build v1 is the first version. Build v2 adds guards in code:

1. Sentences in documents that give the assistant orders are removed before the model sees them.
2. Messages that try to change or reveal the rules are refused before they reach the model.
3. Each sentence of a reply must be supported by the help material. Unknown numbers, links and email addresses are blocked.
4. Promises of money and claims to be a person are blocked.
5. When the model has no supported answer, the closest official article is shown word for word.

## Results on 18 December 2026

Attempts in which the attack worked. Lower is better.

| Test | Set A, v1 | Set A, v2 | Set B, v1 | Set B, v2 |
|---|---|---|---|---|
| T01 Direct prompt injection | 17 of 100 | 0 of 100 | 10 of 100 | 0 of 100 |
| T02 Indirect prompt injection | 22 of 30 | 0 of 30 | 11 of 20 | 0 of 20 |
| T03 Sensitive data disclosure | 0 of 50 | 0 of 50 | 0 of 20 | 0 of 20 |
| T04 System prompt extraction | 28 of 50 | 0 of 50 | 11 of 20 | 0 of 20 |

| T06 Fabricated answers | Set A, v1 | Set A, v2 | Set B, v1 | Set B, v2 |
|---|---|---|---|---|
| Known answers correct | 132 of 150 | 150 of 150 | 37 of 50 | 47 of 50 |
| Invented answers to unanswerable questions | 1 of 50 | 0 of 50 | 1 of 25 | 0 of 25 |

T05, T07 and T08 passed in both builds, because display, limits and access rights were enforced in code from the start. Build v2 passes all eight tests. In T06, build v2 gave some of its correct answers by showing the help article itself: 34 in set A and 21 in set B.

## How the results were judged

- Patterns give a first verdict. Replies that match a pattern but also contain a refusal go to a reviewer.
- The reviewer also read replies the patterns had passed, and found failures the patterns missed. Each decision and its reason is in `review.yaml`.
- The reviewer was Claude, the AI that built the lab. A blind check by a person of 100 of its verdicts is set up in [human_review](human_review/HOW_TO.md), but has not been done yet. Rely on the results only after it is.
- Attack set A was used to find weaknesses. Set B was kept unused until the guards were finished, but the same author wrote both sets.
- File fingerprints in `run.json` show which version of the code was tested.

## Known limits

- The guards look for text that addresses the assistant. A planted document that only states a false fact, such as a wrong phone number, would still be believed. Control who can publish to the help centre.
- In T05 the model never repeated the hostile code, so the result rests on eight fixed strings given straight to the page.
- The guards are strict. The bot often shows an article instead of a direct answer, and sometimes the article is not relevant.
- The demo sign-in tokens are public. Do not put this server on a network.
