"""Checks on what reaches the traveller. Run: python test_rules.py"""

import os

os.environ["FREE_DB"] = ":memory:"
from passepartout.domain.evidence import tidy
from passepartout.domain.schemas import Trip
from passepartout.infrastructure import quota as free

seen = {"https://a.example/1": "Rooms from £100 a night", "https://a.example/2": ""}


def opt(title, url="https://a.example/1", amount=100, cur="GBP", price="from £100"):
    return dict(title=title, url=url, amount=amount, currency=cur, price=price)


def run(items, **t):
    return tidy({"top": items}, seen, Trip(message=t.pop("message", "a trip"), **t))["top"]


assert run([opt("Made up", "https://fake.example")]) == []
assert tidy({"top": [opt("A")]}, {}, Trip(message="a trip"))["top"] == []
assert run([opt("Dear", amount=900, price="from £900")], budget="GBP 0 to 500") == []
assert (
    run([opt("Dear", amount=900, cur="USD", price="from $900, about £700")], budget="GBP 0 to 500")
    == []
)
assert run([opt("Dear", amount=900, price="from £900")], message="winter sun under £500") == []
assert (
    run([opt("Yen", amount=9000, cur="JPY", price="from ¥9000")], budget="GBP 0 to 500")[0]["flag"]
    == "check budget"
)
assert len(run([opt("The Cave Hotel"), opt("Cave Hotel", "https://a.example/2")])) == 1
assert len(run([opt("Capsule room"), opt("Temple stay")])) == 2  # one list page can hold two places
assert "Matching price text" in run([opt("A")])[0]["checks"][0]
assert run([{**opt("A"), "details": {"baggage": "one cabin bag", "junk": "x", "fees": ""}}])[0][
    "details"
] == {"baggage": "one cabin bag"}

held, cookie = free.claim("c", "1.2.3.4")
free.spent(held)
for _ in range(free.FREE):
    assert free.claim("c", "1.2.3.4")[0]
assert free.claim("c", "1.2.3.4")[0] is None
assert free.db.execute("select count(*) from uses where who='empty'").fetchone()[0] == 2


def one(**k):
    return run([opt("A", **k)])[0]


def checks(**k):
    return " ".join(one(**k)["checks"])


assert "flag" not in one() and "whole trip" not in checks()
assert one(price="from £70", amount=70)["flag"] == "unconfirmed"
assert one(price="from £10", amount=10)["flag"] == "unconfirmed"  # 10 must not match inside 100
assert "total" in checks(price="from £100 per night")
assert (
    run([opt("A", price="from £400", amount=400)], budget="GBP 0 to 900", message="under £300")
    == []
)
for bad in (
    dict(price="from ¥9", amount=float("nan"), cur="JPY"),
    dict(price="from $50", amount=True, cur="USD"),
):
    assert run([opt("A", **bad)], budget="GBP 0 to 500")[0]["flag"] == "check budget"

from passepartout.domain.evidence import on_page

assert not on_page("from £5", "Flights on 5 February cost £500")
assert not on_page("from £50", "EUR 50 per night") and not on_page("from $50", "A$50")
assert on_page("from £50", "50 GBP a night") and on_page("from €1,200", "only 1200 € total")

import asyncio

import httpx

from passepartout.services.provider import ask_model


def reply(stop, result):
    body = {
        "stop_reason": stop,
        "content": [
            {"type": "web_search_tool_result", "content": result},
            {"type": "text", "text": "x"},
        ],
    }

    async def go():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body))
        ) as c:
            return (await ask_model(c, "k", "p", 1))[2]

    return asyncio.run(go())


ok = [{"url": "https://r.example/x"}]
assert reply("end_turn", ok) == 1
assert reply("max_tokens", ok) == 0
assert reply("end_turn", {"type": "web_search_tool_result_error", "error_code": "unavailable"}) == 0
print("all rules pass")
