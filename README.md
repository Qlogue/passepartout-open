# Passepartout (open core)

An AI travel agent: a web app with accounts, saved places, email confirmation, password reset and checks on prices and budgets.

The search method included here, `method_basic.py`, is a simple single pass. To use your own, add `method.py` defining `BASE`, `PATHS`, `PUBLIC` and `step_task`.

## Run it

    pip install -r requirements.txt
    uvicorn app:app --reload

Server settings: `HOUSE_API_KEY` (Anthropic), `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET`, `VISITOR_SALT`, `FREE_DB`, and optionally `RESEND_API_KEY`, `MAIL_FROM`, `PUBLIC_URL`. Searching and log-ins behind the bot check need the keys above.

Tests: `python test_rules.py`, `python test_accounts.py`, `python test_mail.py`.

The Passepartout name is not part of the licence. Use your own name and logo, and write your own privacy notice.

## Licence

GNU AGPL v3.0, see `LICENSE`.
