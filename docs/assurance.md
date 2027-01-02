# Assurance and release discipline

Scope: this repository and its reference application only. Tests use synthetic
data and mocked providers. Passing these checks is evidence of specific tested
properties, not exhaustive security, model validity, legal compliance or
production readiness.

Run the seven isolated test groups following dependency installation:

```sh
python -m pip install --no-deps -r requirements-dev.txt
python -m pip check
ruff check app.py export.py passepartout tests
ruff format --check app.py export.py passepartout tests
python -m tests.test_rules
python -m tests.test_accounts
python -m tests.test_mail
python -m tests.test_auth_race
python -m tests.test_api_contract
python -m tests.test_concurrency
python -m tests.test_recovery
```

| Control | Evidence |
| --- | --- |
| Source membership, duplicate and same-currency bounds | tests.test_rules |
| Account access isolation, input and quota checks | tests.test_accounts |
| Email verification, recovery and token reuse | tests.test_mail |
| Concurrent credential and session lifecycle invariants | tests.test_auth_race |
| Negative search, malformed input, request size, missing configuration, concurrent quota and page contracts | tests.test_api_contract |
| Concurrent requests never return another account's rows | tests.test_concurrency |
| A failed commit recovers, and an overtaken session cannot read or change a later account | tests.test_recovery |
| Reproducible dependency selection, Python lint/format and browser JavaScript syntax | checks workflow |

## Optional browser smoke

The separate browser CI job installs the exact test-only dependencies and
Chromium shell, then executes the real local app with synthetic input, no
provider credentials and all external browser requests blocked. This verifies
entry pages and selected fail-closed flows at desktop/mobile viewport sizes;
it is not a full accessibility or hosted-provider audit.

## Release gates

- Exact source revision, dependency versions and successful fresh-build result.
- Reproduce failures and retest fixes at the user-facing boundary.
- Independent review of architecture, controls, licensing, privacy and scope;
  separate author, reviewer and release decision where practical.
- Vulnerability review of the current dependencies, secret scan of the full
  reachable Git history and explicit review of release artefacts.
- Document unresolved risks, affected versions, disposition and responsible
  owner. Do not release through a failed mandatory gate.
- A hosted release additionally needs environment-specific provider, email,
  trusted proxy, authentication/session, logging, retention, recovery,
  accessibility, cost-control and live data tests.

Current known limitations include excerpt-level, not full itinerary validation;
no verified multi-currency or aggregate trip feasibility; no live quote service;
process-local throttling; SQLite reference persistence; and no production
security certification. The example privacy notice is illustrative, not a
substitute for an operator's actual notice. No live provider spend is exercised
by the offline tests.

Design references (not claims of conformance): [NIST SSDF](https://csrc.nist.gov/pubs/sp/800/218/final),
[OWASP authentication and recovery](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html),
[FastAPI application structure](https://fastapi.tiangolo.com/tutorial/bigger-applications/),
[pip repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/).
