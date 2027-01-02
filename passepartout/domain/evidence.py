"""Deterministic, conservative checks on untrusted model claims."""

from __future__ import annotations

import math
import re
from datetime import date

from .schemas import Trip, secure_https_url

SIGNS = {"£": "GBP", "$": "USD", "€": "EUR"}


def ceilings(trip: Trip) -> dict[str, float]:
    """Every limit the traveller gave, as {currency: lowest amount}, from the budget boxes and the request."""
    given = re.findall(r"^(\S+) [\d.,]+ to ([\d.,]+)$", trip.budget)
    given += re.findall(
        r"(?:under|below|up to|no more than|budget of|max(?:imum)?(?: of)?)\s*([£$€]|[A-Z]{3})\s?([\d,]+(?:\.\d+)?)",
        trip.message,
        re.I,
    )
    out = {}
    for cur, amount in given:
        try:
            cur, amount = SIGNS.get(cur, cur.upper()), float(amount.replace(",", ""))
        except ValueError:
            continue
        out[cur] = min(amount, out.get(cur, amount))
    return out


def figures(price: str, amount: object, currency: str) -> list[tuple[str, float]]:
    """Money figures in an option, as (currency, number). Nonsense numbers are ignored."""
    found = [
        (SIGNS.get(code, code), float(x.replace(",", "")))
        for code, x in re.findall(r"([£$€]|\b[A-Z]{3}\b)\s?(\d[\d,]*(?:\.\d+)?)", price)
    ]
    if type(amount) in (int, float) and math.isfinite(amount) and amount > 0:
        found.append((str(currency).upper(), float(amount)))
    return found


def on_page(price: str, quoted: str) -> bool:
    """Was the first figure, in the same currency, among the words cited from the linked page?"""
    first = re.search(r"([£$€¥₩]|\b[A-Z]{3}\b)\s?(\d[\d,]*(?:\.\d+)?)", price)
    if not first:
        return False
    code = SIGNS.get(first[1], first[1])
    forms = "|".join(
        [rf"\b{code}\b"]
        + [r"(?<![A-Za-z])" + re.escape(s) for s, c in SIGNS.items() if c == code]
        + ([re.escape(first[1])] if first[1] in "¥₩" else [])
    )
    number = re.escape(first[2].replace(",", "")) + r"(?!\.?\d)"
    quoted = quoted.replace(",", "")
    return bool(re.search(rf"(?:{forms})\s?{number}|(?<![\d.]){number}\s?(?:{forms})", quoted))


DETAILS = ("times", "connections", "baggage", "fees", "cancellation")


def tidy(data: dict, seen: dict[str, str], trip: Trip) -> dict:
    """The rules the model cannot talk its way past: a searched link, within budget, no repeats, dated prices."""
    limits, today, kept = ceilings(trip), date.today(), []

    def clean(o):
        out = {k: str(o.get(k, ""))[:200] for k in ("title", "price", "why")}
        out["url"] = str(o.get("url", ""))
        try:
            secure_https_url(out["url"])
        except ValueError:
            return None
        if out["url"] not in seen:
            return None  # no evidence from this search, so it is not offered
        facts = o.get("details") if isinstance(o.get("details"), dict) else {}
        out["details"] = {k: str(facts[k])[:200] for k in DETAILS if facts.get(k)}
        out["checks"] = []
        money = figures(out["price"], o.get("amount"), o.get("currency"))
        if any(cur in limits and value > limits[cur] for cur, value in money):
            return None
        conflicting = any(
            len({amount for code, amount in money if code == cur}) > 1 for cur, _ in money
        )
        words = set(re.findall(r"\w+", out["title"].lower())) - {"the", "a"}
        for other, url in kept:
            if words == other or (
                url == out["url"] and len(words & other) * 2 >= len(words | other)
            ):
                return None
        kept.append((words, out["url"]))
        if re.search(r"\d", out["price"]):
            if not conflicting and on_page(out["price"], seen[out["url"]]):
                out["checks"].append(
                    f"Matching price text found in a source excerpt on {today.day} {today:%b %Y}; option, dates and total not independently verified."
                )
            else:
                out["checks"].append(
                    f"Found {today.day} {today:%b %Y}, but a consistent price was not established in the source excerpt."
                )
                out["flag"] = "unconfirmed"
            if re.search(r"night|per person|\bpp\b|one[- ]way|each way", out["price"], re.I):
                out["checks"].append("Check the total for your whole trip.")
        if limits and (
            not any(cur in limits for cur, _ in money) or any(cur not in limits for cur, _ in money)
        ):
            out["checks"].append("Check that it fits your budget.")
            out["flag"] = "check budget"
        return out

    def options(key, n):
        return [c for c in (clean(o) for o in data.get(key, [])) if c][:n]

    top, others = options("top", 3), options("others", 5)
    while len(top) < 3 and others:
        top.append({"why": "", **others.pop(0)})
    ideas = [
        {"label": str(o.get("label", ""))[:90], "ask": str(o.get("ask", ""))[:160]}
        for o in data.get("suggest", [])
    ]
    return {
        "top": top,
        "others": others,
        "suggest": [i for i in ideas if i["label"] and i["ask"]][:8],
    }
