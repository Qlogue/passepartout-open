"""Email confirmation and password reset, with a stand-in for the mail service. Run: python test_mail.py"""

import os
import re
import secrets

os.environ.update(
    FREE_DB=":memory:",
    RESEND_API_KEY="test-not-a-key",
    MAIL_FROM="test@example.test",
    PUBLIC_URL="https://example.test",
)
from fastapi.testclient import TestClient

import app
from passepartout.infrastructure import mail
from passepartout.services.rate_limit import hits

sent = []
mail.send = lambda to, subject, text: sent.append((to, text))


def c():
    return TestClient(app.app, base_url="https://t")


def post(client, path, **body):
    hits.clear()
    if path == "register":
        body = {
            "name": "Sam",
            "username": "sam",
            "confirm": body["password"],
            "agree": True,
            **body,
        }
    return client.post("/api/account/" + path, json=body)


def token():
    return re.search(r"#(?:confirm|reset)=(\S+)", sent[-1][1])[1]


mine, other = (secrets.token_urlsafe(12) for _ in range(2))
e = "a@example.test"

a = c()
r = post(a, "register", email=e, password=mine)
assert r.status_code == 200 and a.get("/api/saved").status_code == 401
assert post(c(), "login", who=e, password=mine).status_code == 400
assert "ppa" not in a.cookies
assert (
    len(sent) == 1
    and post(c(), "register", email=e, password=other, username="sam2").status_code == 400
)
link = token()
assert post(c(), "confirm", token=link, password=other).status_code == 400
b = c()
assert (
    post(b, "confirm", token=link, password=mine).status_code == 200
    and b.get("/api/saved").status_code == 200
)
assert post(c(), "confirm", token=link, password=mine).status_code == 400  # once only

n = len(sent)
x, y = post(c(), "forgot", email=e), post(c(), "forgot", email="nobody@example.test")
assert x.json() == y.json() and len(sent) == n + 1
link = token()
f = c()
assert (
    post(f, "reset", token=link, password=other).status_code == 200
    and f.get("/api/saved").status_code == 401
)
assert (
    b.get("/api/saved").status_code == 401
    and post(c(), "reset", token=link, password=mine).status_code == 400
)
assert post(c(), "login", who=e, password=mine).status_code == 400
assert post(c(), "login", who="SAM", password=other).status_code == 200
print("all email checks pass")
