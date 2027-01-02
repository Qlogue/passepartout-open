"""Public page and registration-interest routes."""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

from ..domain.schemas import Signup
from ..infrastructure import mail
from ..infrastructure import quota as free
from ..services.rate_limit import limit

router = APIRouter()
STATIC = Path(__file__).resolve().parents[2] / "static"


@router.get("/")
def home():
    return FileResponse(STATIC / "index.html")


PUBLIC_REPOSITORY = "https://github.com/Qlogue/passepartout-open"


@router.get("/source")
def source():
    """Link only to the approved public repository, preferably an exact published revision."""
    revision = free.setting("PUBLIC_SOURCE_REVISION")
    target = (
        f"{PUBLIC_REPOSITORY}/tree/{revision}"
        if re.fullmatch(r"[0-9a-f]{40}", revision)
        else PUBLIC_REPOSITORY
    )
    return RedirectResponse(target, status_code=302)


@router.get("/license")
def licence():
    return FileResponse(STATIC.parent / "LICENSE", media_type="text/plain")


@router.get("/api/config")
def config():
    return {"sitekey": free.setting("TURNSTILE_SITE_KEY"), "mail": mail.enabled()}


@router.get("/privacy")
def privacy_page():
    return FileResponse(STATIC / "privacy.html")


@router.get("/join")
def join_page():
    return FileResponse(STATIC / "join.html")


@router.post("/api/join")
async def join(signup: Signup, request: Request):
    ip = request.client.host if request.client else "unknown"
    limit("join:" + ip)
    if not signup.consent:
        raise HTTPException(400, "Please tick the box so we may email you.")
    if free.setting("TURNSTILE_SECRET") and not await free.human(
        request.headers.get("x-turnstile", ""), ip
    ):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")
    free.join(signup.email, signup.pricing)
    return {"ok": True}
