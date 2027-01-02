"""A failed commit must not wedge the store, and a write cannot outlive its account."""

import os
import sqlite3
import tempfile
import threading
import unittest

path = os.path.join(tempfile.mkdtemp(), "recovery.db")
os.environ["FREE_DB"] = path

from passepartout.infrastructure import accounts, quota


def new_account(email):
    accounts.register(email, "synthetic-password", "name", email.split("@")[0])
    accounts.confirm(accounts.issue(email, "confirm", 1), "synthetic-password")
    return accounts.start(email)


class Recovery(unittest.TestCase):
    def test_failed_commit_is_rolled_back(self):
        quota.db.execute("pragma busy_timeout = 50")
        reader = sqlite3.connect(path, isolation_level=None)
        reader.execute("begin")
        reader.execute("select count(*) from signups").fetchone()  # holds a shared lock
        with self.assertRaises(sqlite3.OperationalError):
            with quota.transaction():
                quota.join("first@example.test")
        reader.execute("rollback")
        reader.close()
        with quota.transaction():
            quota.join("second@example.test")
        seen = [row[0] for row in quota.db.execute("select email from signups")]
        self.assertEqual(seen, ["second@example.test"])

    def test_deletion_waits_for_a_write_already_let_in(self):
        email = "leaving@example.test"
        session = new_account(email)
        with accounts.as_member(session) as member:
            other = threading.Thread(target=accounts.close, args=(email,))
            other.start()
            other.join(0.2)
            self.assertTrue(other.is_alive())
            accounts.save(member, {"title": "in time"})
        other.join(5)
        self.assertEqual(accounts.bookmarks(email), [])
        with accounts.as_member(session) as member:
            self.assertIsNone(member)

    def test_route_checks_the_session_inside_the_write(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        import app

        email = "gone@example.test"
        session = new_account(email)
        real = accounts.as_member

        def closed_just_before(token):
            accounts.close(email)
            return real(token)

        client = TestClient(app.app, base_url="http://127.0.0.1")
        client.cookies.set("ppa", session)
        with patch.object(accounts, "as_member", closed_just_before):
            reply = client.post("/api/saved", json={"title": "late", "url": "https://example.test"})
        self.assertEqual(reply.status_code, 401, reply.text)
        self.assertEqual(accounts.bookmarks(email), [])

    def test_a_request_overtaken_by_a_new_account_or_password_is_refused(self):
        """Nothing of the later account may be read or changed with the earlier session."""
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        import app

        real = accounts.as_member
        client = TestClient(app.app, base_url="http://127.0.0.1")
        routes = [
            ("GET", "/api/saved", None),
            ("POST", "/api/saved", {"title": "late", "url": "https://example.test"}),
            ("DELETE", "/api/saved/{number}", None),
            ("POST", "/api/account/name", {"name": "late"}),
            ("DELETE", "/api/account", None),
        ]

        def replaced(email):
            accounts.close(email)
            new_account(email)

        def password_reset(email):
            self.assertTrue(accounts.reset(accounts.issue(email, "reset", 1), "another-password"))

        for change in (replaced, password_reset):
            for i, (method, path, body) in enumerate(routes):
                with self.subTest(change=change.__name__, method=method, path=path):
                    email = f"{change.__name__}{i}@example.test"
                    session, after = new_account(email), []

                    def overtaken(token, change=change, email=email, after=after):
                        change(email)
                        accounts.save(email, {"title": "new-owner-marker"})
                        after.extend([accounts.name_of(email), accounts.bookmarks(email)])
                        return real(token)

                    client.cookies.clear()
                    client.cookies.set("ppa", session)
                    # the number the later account's marker is about to get
                    number = quota.db.execute(
                        "select coalesce(max(id), 0) + 1 from saved"
                    ).fetchone()
                    with patch.object(accounts, "as_member", overtaken):
                        reply = client.request(method, path.format(number=number[0]), json=body)
                    self.assertEqual(reply.status_code, 401, reply.text)
                    self.assertNotIn("new-owner-marker", reply.text)
                    self.assertEqual([accounts.name_of(email), accounts.bookmarks(email)], after)


if __name__ == "__main__":
    unittest.main()
