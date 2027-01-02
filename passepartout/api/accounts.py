"""Account and bookmark routes; persistence and mail delivery remain separate adapters."""

from contextlib import contextmanager

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from ..domain.schemas import Bookmark, Email, Login, Name, Proof, SignIn
from ..infrastructure import accounts, mail
from ..infrastructure import quota as free
from ..infrastructure.quota import transaction
from ..services.rate_limit import ACCOUNT_TRIES, limit
from .pages import STATIC

router = APIRouter()


@contextmanager
def member(request):
    """The member's email. The session check and the work inside are one transaction."""
    with accounts.as_member(request.cookies.get("ppa", "")) as email:
        if not email:
            raise HTTPException(401, "Please log in.")
        yield email


@router.get("/account")
def account_page():
    return FileResponse(STATIC / "account.html")


async def gate(request, email):
    ip = request.client.host if request.client else "unknown"
    limit("account:" + ip, ACCOUNT_TRIES)
    limit("account:" + email, ACCOUNT_TRIES)
    if free.setting("TURNSTILE_SECRET") and not await free.human(
        request.headers.get("x-turnstile", ""), ip
    ):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")


def signed_in(response, token):
    response.set_cookie(
        "ppa", token, max_age=accounts.DAYS * 86400, httponly=True, secure=True, samesite="lax"
    )
    return {"ok": True}


def send_confirmation(jobs, email):
    link = mail.link("confirm", accounts.issue(email, "confirm", 24))
    jobs.add_task(
        mail.send,
        email,
        "Confirm your Passepartout account",
        f"Open this link within 24 hours, then enter your password to confirm your account:\n\n{link}\n\n"
        "If you did not sign up, ignore this email.",
    )


@router.post("/api/account/register")
async def register(details: Login, request: Request, response: Response, jobs: BackgroundTasks):
    email = details.email.strip().lower()
    await gate(request, email)
    if not mail.enabled():
        raise HTTPException(503, "Account registration requires configured email verification.")
    if details.password != details.confirm:
        raise HTTPException(400, "The two passwords do not match.")
    if not details.agree:
        raise HTTPException(400, "Please tick the box to agree to the privacy notice.")
    if not details.name.strip():
        raise HTTPException(400, "Please tell us your name.")
    if accounts.exists(email):
        raise HTTPException(
            400, "There is already an account with that email. Log in, or reset your password."
        )
    if accounts.taken(details.username):
        raise HTTPException(400, "That username is taken. Please try another.")
    with transaction():  # no deletion between making the account and issuing its link
        created = accounts.register(email, details.password, details.name.strip(), details.username)
        if not created:
            raise HTTPException(400, "We could not create that account. Please try again.")
        send_confirmation(jobs, email)
    return {"message": "Account created. Open the confirmation email before logging in."}


@router.post("/api/account/login")
async def login(details: SignIn, request: Request, response: Response):
    email = accounts.find(details.who.strip().lower())
    await gate(request, email)
    token = await run_in_threadpool(accounts.authenticate, email, details.password)
    if token is None:
        raise HTTPException(
            400, "Those log-in details do not match or the account is not verified."
        )
    return signed_in(response, token)


@router.post("/api/account/forgot")
async def forgot(details: Email, request: Request, jobs: BackgroundTasks):
    email = details.email.strip().lower()
    await gate(request, email)
    if not mail.enabled():
        raise HTTPException(503, "Password reset is not available yet.")
    with transaction():  # the account cannot be deleted between finding it and issuing its link
        if accounts.exists(email):
            link = mail.link("reset", accounts.issue(email, "reset", 1))
            jobs.add_task(
                mail.send,
                email,
                "Reset your Passepartout password",
                f"Open this link within one hour to choose a new password:\n\n{link}\n\n"
                "If you did not ask for this, ignore this email.",
            )
    return {"message": "If that email has an account, a reset link is on its way."}


def use_link(details, request, response, action, refusal):
    limit("link:" + (request.client.host if request.client else "unknown"))
    token = action(details.token, details.password)
    if not token:
        raise HTTPException(400, refusal)
    return signed_in(response, token)


@router.post("/api/account/confirm")
def confirm(details: Proof, request: Request, response: Response):
    return use_link(
        details,
        request,
        response,
        accounts.confirm,
        "That password or link did not work. Use the newest email, or reset your password.",
    )


@router.post("/api/account/reset")
def reset(details: Proof, request: Request, response: Response):
    limit("link:" + (request.client.host if request.client else "unknown"))
    if not accounts.reset(details.token, details.password):
        raise HTTPException(400, "That link has expired or been used. Ask for a new one.")
    response.delete_cookie("ppa")
    return {"message": "Password changed. Please log in using your new password."}


@router.post("/api/account/logout")
def logout(request: Request, response: Response):
    accounts.logout(request.cookies.get("ppa", ""))
    response.delete_cookie("ppa")
    return {"ok": True}


@router.delete("/api/account")
def close_account(request: Request, response: Response):
    with member(request) as email:
        accounts.close(email)
    response.delete_cookie("ppa")
    return {"ok": True}


@router.get("/api/saved")
def saved(request: Request, response: Response):
    token = request.cookies.get("ppa", "")
    with member(request) as email:
        accounts.renew(token)  # stay logged in while they keep visiting
        signed_in(response, token)
        return {"email": email, "name": accounts.name_of(email), "saved": accounts.bookmarks(email)}


@router.post("/api/account/name")
def set_name(details: Name, request: Request):
    if not details.name.strip():
        raise HTTPException(400, "Please enter a name.")
    with member(request) as email:
        accounts.rename(email, details.name.strip())
    return {"ok": True}


@router.post("/api/saved")
def save(item: Bookmark, request: Request):
    with member(request) as email:
        added = accounts.save(email, item.model_dump())
    if not added:
        raise HTTPException(400, "Your list is full. Remove something first.")
    return {"ok": True}


@router.delete("/api/saved/{number}")
def unsave(number: int, request: Request):
    with member(request) as email:
        accounts.forget(email, number)
    return {"ok": True}
