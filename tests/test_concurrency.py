"""Requests served at the same time must never see one another's rows. Synthetic data only."""

import os
import tempfile
import threading
import unittest

os.environ["FREE_DB"] = os.path.join(tempfile.mkdtemp(), "concurrency.db")

from passepartout.infrastructure import accounts

PEOPLE = 12
ROUNDS = 400


class ConcurrentReads(unittest.TestCase):
    def test_each_session_sees_only_its_own_account(self):
        people = []
        for number in range(PEOPLE):
            email = f"person{number}@example.test"
            accounts.register(email, "synthetic-password", f"name{number}", f"person{number}")
            accounts.confirm(accounts.issue(email, "confirm", 1), "synthetic-password")
            accounts.save(email, {"title": f"only-{number}", "url": "https://example.test"})
            people.append((email, accounts.start(email)))
        failures = []

        def visit(number):
            email, token = people[number]
            try:
                for _ in range(ROUNDS):
                    seen = (
                        accounts.who(token),
                        accounts.name_of(email),
                        [item["title"] for item in accounts.bookmarks(email)],
                    )
                    if seen != (email, f"name{number}", [f"only-{number}"]):
                        failures.append("wrong rows")
                    accounts.renew(token)
            except Exception as error:
                failures.append(type(error).__name__)

        threads = [threading.Thread(target=visit, args=(n,)) for n in range(PEOPLE)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(failures[:5], [])


if __name__ == "__main__":
    unittest.main()
