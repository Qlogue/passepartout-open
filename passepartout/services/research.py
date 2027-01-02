"""Single-pass reference research and orchestration; no proprietary method is shipped."""

from __future__ import annotations

import logging
from datetime import date

import httpx

from ..domain.method_basic import describe_search
from ..domain.schemas import Trip
from .provider import ask_model

log = logging.getLogger(__name__)


async def run_search(
    client: httpx.AsyncClient, key: str, trip: Trip
) -> tuple[str, dict[str, str], bool]:
    """Make one bounded discovery request; unfinished replies are not usable."""
    prompt = (
        f"Today is {date.today()}.\nRequest: {trip.message}\nBudget: {trip.budget or 'not given'}\n"
        f"Dates: {trip.when or 'not given'}\n{describe_search(trip.detail, trip.breadth)}\n"
        "List up to 6 options: name, currency and price, reason, HTTPS source link. "
        "Include times, connections, baggage, fees and cancellation only when the source states them."
    )
    text, links, completed_searches = await ask_model(client, key, prompt, 1)
    return text, links, completed_searches > 0


def choose(trip: Trip, findings: str) -> str:
    return (
        "Do not search. From the findings below, choose for this traveller. Reply with JSON only: "
        '{"top":[{"title":"","price":"","amount":null,"currency":"","why":"","url":"","details":{}}],"others":[{"title":"","price":"","amount":null,"currency":"","url":"","details":{}}],"suggest":[{"label":"","ask":""}]}. '
        "top has at most 3, others at most 5. title under 8 words, why under 14 words. url copied exactly from the findings. "
        "details holds any of the keys times, connections, baggage, fees, cancellation, each a short plain phrase, "
        "only where the findings state it for that option; leave a key out otherwise. "
        'amount is that figure as a plain number and currency its ISO code, or null and "" with no figure. '
        'price is at most 12 words, saying per night, per person or one way when that is what the figure is: one figure from the findings, the lowest if sources differ, written as "from X", with a rough '
        'pound figure marked "about" if X is not in pounds. If that figure was for other dates or none, add "not your dates". '
        'With no figure, write "Check price". Never list competing sources or ranges of doubt. why describes the place or option; '
        "do not repeat that dates or availability are unconfirmed, the page already says so. "
        "Leave out any option that has no such link. Merge duplicates: the same property, or the same route on the same date, is one option. Hard requirements do not change. Never invent anything.\n"
        f"suggest has {extras(trip.breadth)} next things this traveller may not have thought of, specific to the destination and trip, "
        "from: hotels, hourly or day-use rooms, restaurants, luggage storage near the airport, airport transfer, currency "
        "exchange, travel SIM or eSIM, VPN (for example China; say to check local rules), visa and entry rules, travel "
        "insurance, power adaptor, transit card, lounge. Skip what was already asked for. label is a short friendly question "
        "with no prices or claimed facts. ask is a search request under 15 words naming the place.\n\n"
        f"Request: {trip.message}\nBudget: {trip.budget or 'not given'}\nDates: {trip.when or 'not given'}\n\n"
        + findings
    )


def extras(breadth: int) -> int:
    return 4 if breadth < 40 else 6 if breadth < 70 else 8
