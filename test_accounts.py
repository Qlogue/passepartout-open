"""Accounts and bookmarks. Run: python test_accounts.py"""
import os, secrets
os.environ["FREE_DB"] = ":memory:"
from fastapi.testclient import TestClient
import app, accounts

pw = secrets.token_urlsafe(12)
a, b = TestClient(app.app, base_url="https://t"), TestClient(app.app, base_url="https://t")
def sign(c, path, email, password=pw):
    app.hits.clear()
    name = email.split("@")[0].lower()
    body = {"who": email, "password": password} if path == "login" else {
        "email": email, "password": password, "confirm": password, "name": "Sam", "username": name + "_user", "agree": True}
    return c.post("/api/account/" + path, json=body).status_code
item = {"title": "Temple stay", "url": "https://example.com/x", "price": "from £80"}

assert a.get("/api/saved").status_code == 401 and a.post("/api/saved", json=item).status_code == 401
assert sign(a, "register", "A@x.com") == 200 and sign(b, "register", "a@x.com") == 400
assert sign(b, "login", "a@x.com", "wrong-password") == 400 and sign(b, "login", "nobody@x.com") == 400
assert pw.encode() not in accounts.db.execute("select hash from accounts").fetchone()[0]
assert a.post("/api/saved", json=item).status_code == 200 and a.post("/api/saved", json=item).status_code == 200
assert len(a.get("/api/saved").json()["saved"]) == 1
assert a.post("/api/saved", json={**item, "url": "javascript:alert(1)"}).status_code == 422
number = a.get("/api/saved").json()["saved"][0]["id"]
assert sign(b, "register", "b@x.com") == 200
b.delete(f"/api/saved/{number}")
assert len(a.get("/api/saved").json()["saved"]) == 1 and b.get("/api/saved").json()["saved"] == []
assert a.get("/api/saved").json()["name"] == "Sam"
assert sign(b, "login", "A_user") == 200  # username works too
assert a.post("/api/account/name", json={"name": " Kit "}).status_code == 200 and a.get("/api/saved").json()["name"] == "Kit"
app.hits.clear()
bad = {"email": "c@x.com", "password": pw, "confirm": pw, "name": "C", "username": "cee", "agree": True}
for wrong in ({"confirm": pw + "x"}, {"agree": False}, {"username": "a_user"}, {"username": "has space"}):
    assert b.post("/api/account/register", json={**bad, **wrong}).status_code in (400, 422)
assert not accounts.exists("c@x.com")
old = a.cookies.get("ppa"); a.post("/api/account/logout")
assert accounts.who(old) is None and sign(a, "login", "a@x.com") == 200
assert a.delete("/api/account").status_code == 200 and sign(a, "login", "a@x.com") == 400
assert accounts.db.execute("select count(*) from saved").fetchone()[0] == 0
app.hits.clear()
codes = [b.post("/api/account/login", json={"who": "b@x.com", "password": "wrong-password"}).status_code for _ in range(22)]
assert codes[-1] == 429
print("all account checks pass")
