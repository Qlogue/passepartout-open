"""Account recovery must invalidate prior authentication, including concurrent login."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

os.environ["FREE_DB"] = ":memory:"
from fastapi.testclient import TestClient

from app import app
from passepartout.infrastructure import accounts
from passepartout.services.rate_limit import hits

OLD = "old-synthetic-password"
NEW = "new-synthetic-password"


class RecoveryConcurrencyChecks(unittest.TestCase):
    def setUp(self):
        hits.clear()
        self.email = f"{self._testMethodName}@example.test"
        assert accounts.register(self.email, OLD, "Synthetic")
        self.original_session = accounts.confirm(accounts.issue(self.email, "confirm", 1), OLD)
        assert self.original_session
        self.reset_token = accounts.issue(self.email, "reset", 1)
        self.login_client = TestClient(app, base_url="https://example.test")
        self.reset_client = TestClient(app, base_url="https://example.test")
        self.addCleanup(self.login_client.close)
        self.addCleanup(self.reset_client.close)

    def login(self, password):
        return self.login_client.post(
            "/api/account/login", json={"who": self.email, "password": password}
        )

    def reset(self):
        return self.reset_client.post(
            "/api/account/reset", json={"token": self.reset_token, "password": NEW}
        )

    def test_login_and_reset_serialized(self):
        password_checked = Event()
        release_login = Event()
        reset_attempted = Event()
        matches = accounts.matches
        holder = accounts.holder

        def pause_after_match(email, password):
            result = matches(email, password)
            if email == self.email and password == OLD:
                password_checked.set()
                if not release_login.wait(timeout=5):
                    raise RuntimeError("Timed out waiting to release login")
            return result

        def mark_reset_entry(token, kind):
            if kind == "reset":
                reset_attempted.set()
            return holder(token, kind)

        with (
            patch.object(accounts, "matches", side_effect=pause_after_match),
            patch.object(accounts, "holder", side_effect=mark_reset_entry),
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            login = executor.submit(self.login, OLD)
            try:
                self.assertTrue(password_checked.wait(timeout=5))
                recovery = executor.submit(self.reset)
                self.assertTrue(reset_attempted.wait(timeout=5))
                # Recovery entered its code while credential validation was paused;
                # the transaction must prevent it from completing until login unblocks.
                self.assertFalse(recovery.done())
            finally:
                release_login.set()
            self.assertEqual(login.result(timeout=10).status_code, 200)
            self.assertEqual(recovery.result(timeout=10).status_code, 200)

        # Reset has now completed, so neither a pre-existing nor an in-flight
        # old-password session is authorized.
        self.assertIsNone(accounts.who(self.original_session))
        self.assertEqual(self.login_client.get("/api/saved").status_code, 401)
        self.assertEqual(self.login(OLD).status_code, 400)
        self.assertEqual(self.login(NEW).status_code, 200)
        self.assertEqual(self.login_client.get("/api/saved").status_code, 200)

    def test_reset_first_rejects_old_password(self):
        self.assertEqual(self.reset().status_code, 200)
        self.assertEqual(self.login(OLD).status_code, 400)
        self.assertEqual(self.login_client.get("/api/saved").status_code, 401)
        self.assertEqual(self.login(NEW).status_code, 200)


if __name__ == "__main__":
    unittest.main()
