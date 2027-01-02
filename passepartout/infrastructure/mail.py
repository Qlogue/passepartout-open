"""Account emails through Resend. Off until RESEND_API_KEY and MAIL_FROM are set on the server."""

import logging
import os
from urllib.parse import urlsplit

import httpx

log = logging.getLogger("uvicorn.error")


def setting(name, default=""):
    return os.getenv(name, default).strip()


def enabled():
    try:
        public = urlsplit(setting("PUBLIC_URL"))
        valid = (
            public.scheme == "https"
            and bool(public.hostname)
            and not (public.username or public.password or public.query or public.fragment)
        )
    except ValueError:
        valid = False
    return bool(valid and setting("RESEND_API_KEY") and setting("MAIL_FROM"))


def link(kind, token):
    # a fixed address, never the request's Host header; the token sits after # so it stays out of server logs
    if kind not in {"confirm", "reset"} or not enabled():
        raise ValueError("Account email links require a configured HTTPS origin.")
    return f"{setting('PUBLIC_URL').rstrip('/')}/account#{kind}={token}"


def send(to, subject, text):
    try:
        httpx.post(
            "https://api.resend.com/emails",
            timeout=15,
            headers={"Authorization": "Bearer " + setting("RESEND_API_KEY")},
            json={"from": setting("MAIL_FROM"), "to": [to], "subject": subject, "text": text},
        ).raise_for_status()
    except httpx.HTTPError as err:
        log.error(
            "email not sent: %s %s",
            type(err).__name__,
            getattr(getattr(err, "response", None), "status_code", ""),
        )
