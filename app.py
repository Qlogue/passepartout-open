"""ASGI composition root; start with uvicorn app:app."""

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from passepartout.api import accounts, pages, plan
from passepartout.api.middleware import RequestBodyLimit

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(RequestBodyLimit)
app.mount("/static", StaticFiles(directory=pages.STATIC), name="static")


@app.middleware("http")
async def response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' https://challenges.cloudflare.com; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self' https://challenges.cloudflare.com; "
        "frame-src https://challenges.cloudflare.com; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    if request.url.path.startswith("/api/account") or request.url.path == "/api/saved":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(pages.router)
app.include_router(accounts.router)
app.include_router(plan.router)
