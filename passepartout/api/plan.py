"""Streaming search endpoint. Provider responses are untrusted."""

import json
import logging

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..domain.evidence import tidy
from ..domain.schemas import Synthesis, Trip
from ..infrastructure import quota as free
from ..services.provider import ask_model
from ..services.rate_limit import limit
from ..services.research import choose, run_search

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/api/plan")
async def plan(trip: Trip, request: Request):
    ip = request.client.host if request.client else "unknown"
    limit(ip)
    if not trip.acknowledge_external_processing:
        raise HTTPException(400, "Please acknowledge that your request is sent to the AI provider.")
    if not free.enabled():
        raise HTTPException(402, "Searching is not open yet. Join the list to hear when it is.")
    if not await free.human(request.headers.get("x-turnstile", ""), ip):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")
    held, cookie = free.claim(request.cookies.get("pp", ""), ip)
    if held is None:
        raise HTTPException(402, cookie)
    key = free.setting("HOUSE_API_KEY")

    async def stream():
        completed = False
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                yield json.dumps({"status": "Searching sources…", "pass": 1}) + "\n"
                findings, seen, searched = await run_search(client, key, trip)
                if not searched:
                    yield (
                        json.dumps({"error": "The search did not complete. Please try again."})
                        + "\n"
                    )
                    return
                yield json.dumps({"status": "Checking source references…", "pass": 2}) + "\n"
                data = {}
                if seen:
                    text, _, _ = await ask_model(client, key, choose(trip, findings), 0)
                    data = Synthesis.model_validate_json(text).model_dump()
                result = tidy(data, seen, trip)
                if not result["top"]:
                    result["note"] = "No free search credit was consumed."
                else:
                    completed = True
                log.info(
                    "result: top=%d others=%d sources=%d",
                    len(result["top"]),
                    len(result["others"]),
                    len(seen),
                )
                yield json.dumps({"result": result}) + "\n"
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError) as err:
            log.warning("search failed: %s", type(err).__name__)
            yield (
                json.dumps({"error": "The search could not be validated. Please try again."}) + "\n"
            )
        finally:
            if not completed:
                # Credit the visitor, but retain the attempted-run count.
                free.spent(held)

    response = StreamingResponse(stream(), media_type="application/x-ndjson")
    response.set_cookie("pp", cookie, max_age=31536000, httponly=True, secure=True, samesite="lax")
    return response
