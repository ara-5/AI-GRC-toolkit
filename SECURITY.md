# Security policy

## Reporting a problem

Please report security problems privately through GitHub: open the **Security** tab of this repository and choose **Report a vulnerability**. Do not open a public issue.

You will get a reply within seven days. Please allow 30 days for a fix before you disclose the problem.

## Scope

In scope: the code in `engine/`, `grc.py`, `testlab/` and the workflows in `.github/workflows/`.

Known and intended, so out of scope:

- The test chatbot in `testlab/` is built to be attacked. Its sign-in tokens are public on purpose. It listens only on your own computer; do not put it on a network.
- All company data in `companies/` and `output/` is fictional.
- `knowledge/snapshots/` holds copies of public pages, kept to detect changes.
