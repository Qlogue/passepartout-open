"""Executable adversarial checks at the ASGI boundary; no external service calls."""

import concurrent.futures
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

for key in (
    "HOUSE_API_KEY",
    "PASSEPARTOUT_MODEL",
    "TURNSTILE_SITE_KEY",
    "TURNSTILE_SECRET",
    "VISITOR_SALT",
    "RESEND_API_KEY",
    "MAIL_FROM",
    "PUBLIC_URL",
):
    os.environ.pop(key, None)
os.environ["FREE_DB"] = ":memory:"
from fastapi.testclient import TestClient

from app import app
from passepartout.api import plan
from passepartout.domain.evidence import tidy
from passepartout.domain.schemas import Trip
from passepartout.infrastructure import mail, quota
from passepartout.services.rate_limit import hits

REQ = {"message": "A hotel near town", "acknowledge_external_processing": True}
OPT = {
    "title": "Example hotel",
    "url": "https://example.test/hotel",
    "price": "GBP 100",
    "amount": 100,
    "currency": "GBP",
}


class APIChecks(unittest.TestCase):
    def setUp(self):
        hits.clear()
        quota.db.execute("delete from uses")
        self.client = TestClient(app, base_url="https://example.test")
        self.addCleanup(self.client.close)

    def test_health_and_pages(self):
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        self.assertIn("single reference search", self.client.get("/").text)
        self.assertEqual(self.client.get("/account").headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(self.client.get("/api/saved").headers["Cache-Control"], "no-store")
        for route in ("/privacy", "/join", "/static/manifest.webmanifest"):
            self.assertEqual(self.client.get(route).status_code, 200)

    def test_public_licence_and_source_links(self):
        for route in ("/", "/account", "/join", "/privacy"):
            body = self.client.get(route).text
            self.assertIn('href="/license"', body)
            self.assertIn('href="/source"', body)
        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", self.client.get("/license").text)
        with patch.dict(os.environ, {"PUBLIC_SOURCE_REVISION": "a" * 40}):
            target = self.client.get("/source", follow_redirects=False).headers["location"]
            self.assertEqual(target, "https://github.com/Qlogue/passepartout-open/tree/" + "a" * 40)
        with patch.dict(os.environ, {"PUBLIC_SOURCE_REVISION": "https://evil.example.test"}):
            target = self.client.get("/source", follow_redirects=False).headers["location"]
            self.assertEqual(target, "https://github.com/Qlogue/passepartout-open")

    def test_disabled_provider(self):
        self.assertEqual(self.client.post("/api/plan", json=REQ).status_code, 402)

    def test_acknowledgement_required(self):
        self.assertEqual(
            self.client.post("/api/plan", json={"message": "A hotel"}).status_code, 400
        )

    def test_reject_oversized_payload(self):
        self.assertEqual(
            self.client.post("/api/account/name", content=b"x" * 16385).status_code, 413
        )

    def test_required_configuration_for_mail(self):
        with patch.dict(
            os.environ,
            {
                "RESEND_API_KEY": "fake",
                "MAIL_FROM": "a@example.test",
                "PUBLIC_URL": "http://localhost:8000",
            },
        ):
            self.assertFalse(mail.enabled())
        body = {
            "email": "x@example.test",
            "password": "test-only-secret",
            "confirm": "test-only-secret",
            "name": "Test",
            "username": "test",
            "agree": True,
        }
        self.assertEqual(self.client.post("/api/account/register", json=body).status_code, 503)

    def run_offline(self, discovery, synthesis):
        def deny_external(request):
            self.fail("unexpected external request")

        client = httpx.AsyncClient(transport=httpx.MockTransport(deny_external))
        with (
            patch.object(plan.httpx, "AsyncClient", return_value=client),
            patch.object(plan.free, "enabled", return_value=True),
            patch.object(plan.free, "human", new=AsyncMock(return_value=True)),
            patch.object(plan, "run_search", new=AsyncMock(return_value=discovery)),
            patch.object(
                plan, "ask_model", new=AsyncMock(return_value=(synthesis, {}, 0))
            ) as choose,
        ):
            response = self.client.post("/api/plan", json=REQ)
            self.assertEqual(response.status_code, 200)
            return [json.loads(line) for line in response.text.splitlines()], choose.await_count

    def test_completed_search(self):
        events, count = self.run_offline(
            ("source", {OPT["url"]: "GBP 100"}, True), json.dumps({"top": [OPT]})
        )
        self.assertEqual(count, 1)
        self.assertEqual(events[-1]["result"]["top"][0]["title"], OPT["title"])
        self.assertEqual(events[-1]["result"]["top"][0]["url"], OPT["url"])

    def test_incomplete_search_does_not_synthesise(self):
        events, count = self.run_offline(
            ("partial", {OPT["url"]: "GBP 100"}, False), json.dumps({"top": [OPT]})
        )
        self.assertEqual(count, 0)
        self.assertIn("error", events[-1])
        self.assertEqual(
            quota.db.execute("select count(*) from uses where who='empty'").fetchone()[0], 2
        )

    def test_malformed_synthesis_fails_closed(self):
        events, _ = self.run_offline(("source", {OPT["url"]: "GBP 100"}, True), '{"top":[3]}')
        self.assertIn("error", events[-1])

    def test_unseen_link_rejected(self):
        events, _ = self.run_offline(
            ("source", {"https://example.test/else": "GBP 100"}, True), json.dumps({"top": [OPT]})
        )
        self.assertEqual(events[-1]["result"]["top"], [])

    def test_embedded_credentials_rejected(self):
        result = tidy(
            {"top": [{**OPT, "url": "https://example.test@evil.test/a"}]},
            {"https://example.test@evil.test/a": "GBP 100"},
            Trip(message="A hotel"),
        )
        self.assertEqual(result["top"], [])

    def test_decimal_limit_and_iso_currency(self):
        result = tidy(
            {"top": [{**OPT, "price": "GBP 101", "amount": 101}]},
            {OPT["url"]: "GBP 101"},
            Trip(message="hotel under GBP 100.50"),
        )
        self.assertEqual(result["top"], [])

    def test_conflicting_price_marked_unconfirmed(self):
        option = {**OPT, "amount": 75}
        result = tidy({"top": [option]}, {OPT["url"]: "GBP 100"}, Trip(message="A hotel"))
        self.assertEqual(result["top"][0]["flag"], "unconfirmed")

    def test_quota_concurrent_reservations(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(
                ex.map(lambda _: quota.claim("same-cookie", "same-visitor")[0], range(12))
            )
        self.assertEqual(sum(result is not None for result in results), quota.FREE)


if __name__ == "__main__":
    unittest.main()
