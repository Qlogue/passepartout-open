import json, math, os, re, time
from collections import defaultdict, deque
from datetime import date
import logging
import asyncio

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import accounts
import free
import mail
try:
    from method import BASE, PATHS, PUBLIC, step_task  # your own, kept out of git
except ImportError:
    from method_basic import BASE, PATHS, PUBLIC, step_task

log = logging.getLogger("uvicorn.error")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory="static"), name="static")
MODEL = os.getenv("PASSEPARTOUT_MODEL", "claude-sonnet-5-6")
HOURLY_PER_VISITOR = 6
ACCOUNT_TRIES = 20  # log-ins and sign-ups an hour, per visitor and per account
hits = defaultdict(deque)


class Trip(BaseModel):
    message: str = Field(min_length=3, max_length=800)
    budget: str = Field("", max_length=60)
    when: str = Field("", max_length=80)
    ftc: int = Field(50, ge=0, le=100)
    oob: int = Field(20, ge=0, le=100)
    passes: int = Field(2, ge=1, le=4)


def limit(ip, most=HOURLY_PER_VISITOR):
    now = time.time()
    q = hits[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= most:
        raise HTTPException(429, "Passepartout needs a rest. Please try again later.")
    q.append(now)


async def ask_model(client, key, prompt, searches):
    """One step. Returns (text, links the search returned, searches that returned results on a finished reply).
    links maps url to whatever text the reply cited from that page."""
    messages, text, links, used, stop = [{"role": "user", "content": prompt}], "", {}, 0, None
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": searches}] if searches else []
    for _ in range(4):  # resume paused turns
        for attempt in range(4):
            r = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={"model": MODEL, "max_tokens": 4000, "system": BASE, "messages": messages, "tools": tools},
            )
            if r.status_code not in (429, 529) or attempt == 3:  # busy or rate limited: wait and retry
                break
            wait = r.headers.get("retry-after", "")
            await asyncio.sleep(min(int(wait), 60) if wait.isdigit() else 10 * (attempt + 1))
        r.raise_for_status()
        data = r.json()
        for block in data["content"]:
            if block["type"] == "web_search_tool_result" and isinstance(block.get("content"), list):
                good = [i["url"] for i in block["content"] if str(i.get("url", "")).startswith("https://")]
                used += bool(good)
                for url in good:
                    links.setdefault(url, "")
            if block["type"] == "text":
                text += block["text"]
                for c in block.get("citations") or []:
                    if str(c.get("url", "")).startswith("https://"):
                        links[c["url"]] = links.get(c["url"], "") + " " + str(c.get("cited_text", ""))
        stop = data.get("stop_reason")
        if stop != "pause_turn":
            break
        messages.append({"role": "assistant", "content": data["content"]})
    return text, links, used if stop == "end_turn" else 0


async def run_path(client, key, name, trip):
    """One path, step by step. A step that made no search leaves the path labelled incomplete."""
    found, links, complete, searches = [], {}, True, 0
    for i, kind in enumerate(PATHS[name]):
        prompt = (f"Today is {date.today()}.\nRequest: {trip.message}\nBudget: {trip.budget or 'not given'}\n"
                  f"Dates: {trip.when or 'not given'}\n\nThis path's findings so far:\n{chr(10).join(found) or 'none'}\n\n"
                  f"Task (step {i + 1} of {len(PATHS[name])}): {step_task(kind, trip.ftc, trip.oob)}\n"
                  "List up to 6 options, one line "
                  "each: name, price with currency, one short reason, and the full https link. Under each, add any times, connections, baggage, fees "
                  "and cancellation terms the pages actually state.")
        text, seen, used = await ask_model(client, key, prompt, 1 + (max(trip.ftc, trip.oob) >= 85))
        found.append(f"[{name} step {i + 1} {kind}] {text}")
        for url, quoted in seen.items():
            links[url] = links.get(url, "") + quoted
        searches += used
        complete = complete and used > 0
    log.info("path %s complete=%s searches=%d", name, complete, searches)
    return name, "\n".join(found), links, complete


def choose(trip, found):
    return ('Do not search. From the findings below, choose for this traveller. Reply with JSON only: '
            '{"top":[{"title":"","price":"","amount":null,"currency":"","why":"","url":"","details":{}}],"others":[{"title":"","price":"","amount":null,"currency":"","url":"","details":{}}],"suggest":[{"label":"","ask":""}]}. '
            'top has at most 3, others at most 5. title under 8 words, why under 14 words. url copied exactly from '
            'details holds any of the keys times, connections, baggage, fees, cancellation, each a short plain phrase, '
            'only where the findings state it for that option; leave a key out otherwise. '
            'amount is that figure as a plain number and currency its ISO code, or null and "" with no figure. '
            'price is at most 12 words, saying per night, per person or one way when that is what the figure is: one figure from the findings, the lowest if sources differ, written as "from X", with a rough '
            'pound figure marked "about" if X is not in pounds. If that figure was for other dates or none, add "not your dates". '
            'With no figure, write "Check price". Never list competing sources or ranges of doubt. why describes the place or option; '
            'do not repeat that dates or availability are unconfirmed, the page already says so. '
            'the findings; leave out any option that has no such link. Merge duplicates: the same property, or the same route on the same date, is one option. Hard requirements do not change. Never invent anything.\n'
            f'suggest has {extras(trip.oob)} next things this traveller may not have thought of, specific to the destination and trip, '
            'from: hotels, hourly or day-use rooms, restaurants, luggage storage near the airport, airport transfer, currency '
            'exchange, travel SIM or eSIM, VPN (for example China; say to check local rules), visa and entry rules, travel '
            'insurance, power adaptor, transit card, lounge. Skip what was already asked for. label is a short friendly question '
            'with no prices or claimed facts. ask is a search request under 15 words naming the place.\n\n'
            f"Request: {trip.message}\nBudget: {trip.budget or 'not given'}\nDates: {trip.when or 'not given'}\n\n"
            + "\n\n".join(found[k] for k in sorted(found)))


def extras(oob):
    return 4 if oob < 40 else 6 if oob < 70 else 8


SIGNS = {"£": "GBP", "$": "USD", "€": "EUR"}


def ceilings(trip):
    """Every limit the traveller gave, as {currency: lowest amount}, from the budget boxes and the request."""
    given = re.findall(r"^(\S+) [\d.,]+ to ([\d.,]+)$", trip.budget)
    given += re.findall(r"(?:under|below|up to|no more than|budget of|max(?:imum)?(?: of)?)\s*([£$€])\s?([\d,]+)", trip.message, re.I)
    out = {}
    for cur, amount in given:
        try:
            cur, amount = SIGNS.get(cur, cur.upper()), float(amount.replace(",", ""))
        except ValueError:
            continue
        out[cur] = min(amount, out.get(cur, amount))
    return out


def figures(price, amount, currency):
    """Money figures in an option, as (currency, number). Nonsense numbers are ignored."""
    found = [(code, float(x.replace(",", ""))) for sign, code in SIGNS.items()
             for x in re.findall(re.escape(sign) + r"\s?(\d[\d,]*(?:\.\d+)?)", price)]
    if type(amount) in (int, float) and math.isfinite(amount) and amount > 0:
        found.append((str(currency).upper(), float(amount)))
    return found


def on_page(price, quoted):
    """Was the first figure, in the same currency, among the words cited from the linked page?"""
    first = re.search(r"([£$€¥₩]|\b[A-Z]{3}\b)\s?(\d[\d,]*(?:\.\d+)?)", price)
    if not first:
        return False
    code = SIGNS.get(first[1], first[1])
    forms = "|".join([rf"\b{code}\b"] + [r"(?<![A-Za-z])" + re.escape(s) for s, c in SIGNS.items() if c == code]
                     + ([re.escape(first[1])] if first[1] in "¥₩" else []))
    number = re.escape(first[2].replace(",", "")) + r"(?!\.?\d)"
    quoted = quoted.replace(",", "")
    return bool(re.search(rf"(?:{forms})\s?{number}|(?<![\d.]){number}\s?(?:{forms})", quoted))


DETAILS = ("times", "connections", "baggage", "fees", "cancellation")


def tidy(data, seen, trip):
    """The rules the model cannot talk its way past: a searched link, within budget, no repeats, dated prices."""
    limits, today, kept = ceilings(trip), date.today(), []

    def clean(o):
        out = {k: str(o.get(k, ""))[:200] for k in ("title", "price", "why")}
        out["url"] = str(o.get("url", ""))
        if not out["url"].startswith("https://") or out["url"] not in seen:
            return None  # no evidence from this search, so it is not offered
        facts = o.get("details") if isinstance(o.get("details"), dict) else {}
        out["details"] = {k: str(facts[k])[:200] for k in DETAILS if facts.get(k)}
        out["checks"] = []
        money = figures(out["price"], o.get("amount"), o.get("currency"))
        if any(cur in limits and value > limits[cur] for cur, value in money):
            return None
        words = set(re.findall(r"\w+", out["title"].lower())) - {"the", "a"}
        for other, url in kept:
            if words == other or (url == out["url"] and len(words & other) * 2 >= len(words | other)):
                return None
        kept.append((words, out["url"]))
        if re.search(r"\d", out["price"]):
            if on_page(out["price"], seen[out["url"]]):
                out["checks"].append(f"Price seen on the web {today.day} {today:%b %Y}.")
            else:
                out["checks"].append(f"Found {today.day} {today:%b %Y}, but the price is not confirmed on the linked page.")
                out["flag"] = "unconfirmed"
            if re.search(r"night|per person|\bpp\b|one[- ]way|each way", out["price"], re.I):
                out["checks"].append("Check the total for your whole trip.")
        if limits and not any(cur in limits for cur, _ in money):
            out["checks"].append("Check that it fits your budget.")
            out["flag"] = "check budget"
        return out

    options = lambda key, n: [c for c in (clean(o) for o in data.get(key, [])) if c][:n]
    top, others = options("top", 3), options("others", 5)
    while len(top) < 3 and others:
        top.append({"why": "", **others.pop(0)})
    ideas = [{"label": str(o.get("label", ""))[:90], "ask": str(o.get("ask", ""))[:160]} for o in data.get("suggest", [])]
    return {"top": top, "others": others, "suggest": [i for i in ideas if i["label"] and i["ask"]][:8]}


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/api/config")
def config():
    return {"sitekey": free.setting("TURNSTILE_SITE_KEY"), "mail": mail.enabled()}


@app.get("/privacy")
def privacy_page():
    return FileResponse("static/privacy.html")


@app.get("/join")
def join_page():
    return FileResponse("static/join.html")


class Signup(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    consent: bool
    pricing: bool = False


@app.post("/api/join")
async def join(signup: Signup, request: Request):
    ip = request.client.host if request.client else "unknown"
    limit("join:" + ip)
    if not signup.consent:
        raise HTTPException(400, "Please tick the box so we may email you.")
    if free.setting("TURNSTILE_SECRET") and not await free.human(request.headers.get("x-turnstile", ""), ip):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")
    free.join(signup.email, signup.pricing)
    return {"ok": True}


class Login(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(min_length=1, max_length=40)
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{3,30}$")
    confirm: str = Field(max_length=200)
    agree: bool


class SignIn(BaseModel):
    who: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)


class Name(BaseModel):
    name: str = Field(max_length=40)


class Bookmark(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    price: str = Field("", max_length=300)
    url: str = Field(max_length=2000, pattern=r"^https://")
    why: str = Field("", max_length=200)
    details: dict[str, str] = Field(default_factory=dict, max_length=5)
    checks: list[str] = Field(default_factory=list, max_length=5)


def member(request):
    email = accounts.who(request.cookies.get("ppa", ""))
    if not email:
        raise HTTPException(401, "Please log in.")
    return email


@app.get("/account")
def account_page():
    return FileResponse("static/account.html")


async def gate(request, email):
    ip = request.client.host if request.client else "unknown"
    limit("account:" + ip, ACCOUNT_TRIES)
    limit("account:" + email, ACCOUNT_TRIES)
    if free.setting("TURNSTILE_SECRET") and not await free.human(request.headers.get("x-turnstile", ""), ip):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")


def signed_in(response, token):
    response.set_cookie("ppa", token, max_age=accounts.DAYS * 86400, httponly=True, secure=True, samesite="lax")
    return {"ok": True}


def send_confirmation(jobs, email):
    link = mail.link("confirm", accounts.issue(email, "confirm", 24))
    jobs.add_task(mail.send, email, "Confirm your Passepartout account",
                  f"Open this link within 24 hours, then enter your password to confirm your account:\n\n{link}\n\n"
                  "If you did not sign up, ignore this email.")


@app.post("/api/account/register")
async def register(details: Login, request: Request, response: Response, jobs: BackgroundTasks):
    email = details.email.strip().lower()
    await gate(request, email)
    if details.password != details.confirm:
        raise HTTPException(400, "The two passwords do not match.")
    if not details.agree:
        raise HTTPException(400, "Please tick the box to agree to the privacy notice.")
    if not details.name.strip():
        raise HTTPException(400, "Please tell us your name.")
    if accounts.exists(email):
        raise HTTPException(400, "There is already an account with that email. Log in, or reset your password.")
    if accounts.taken(details.username):
        raise HTTPException(400, "That username is taken. Please try another.")
    token = accounts.register(email, details.password, details.name.strip(), details.username)
    if not token:
        raise HTTPException(400, "We could not create that account. Please try again.")
    if mail.enabled():
        send_confirmation(jobs, email)
    return signed_in(response, token)


@app.post("/api/account/login")
async def login(details: SignIn, request: Request, response: Response):
    email = accounts.find(details.who.strip().lower())
    await gate(request, email)
    if not accounts.matches(email, details.password):
        raise HTTPException(400, "Those log-in details do not match.")
    return signed_in(response, accounts.start(email))


class Email(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Proof(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=200)


@app.post("/api/account/forgot")
async def forgot(details: Email, request: Request, jobs: BackgroundTasks):
    email = details.email.strip().lower()
    await gate(request, email)
    if not mail.enabled():
        raise HTTPException(503, "Password reset is not available yet.")
    if accounts.exists(email):
        link = mail.link("reset", accounts.issue(email, "reset", 1))
        jobs.add_task(mail.send, email, "Reset your Passepartout password",
                      f"Open this link within one hour to choose a new password:\n\n{link}\n\n"
                      "If you did not ask for this, ignore this email.")
    return {"message": "If that email has an account, a reset link is on its way."}


def use_link(details, request, response, action, refusal):
    limit("link:" + (request.client.host if request.client else "unknown"))
    token = action(details.token, details.password)
    if not token:
        raise HTTPException(400, refusal)
    return signed_in(response, token)


@app.post("/api/account/confirm")
def confirm(details: Proof, request: Request, response: Response):
    return use_link(details, request, response, accounts.confirm,
                    "That password or link did not work. Use the newest email, or reset your password.")


@app.post("/api/account/reset")
def reset(details: Proof, request: Request, response: Response):
    return use_link(details, request, response, accounts.reset, "That link has expired or been used. Ask for a new one.")


@app.post("/api/account/logout")
def logout(request: Request, response: Response):
    accounts.logout(request.cookies.get("ppa", ""))
    response.delete_cookie("ppa")
    return {"ok": True}


@app.delete("/api/account")
def close_account(request: Request, response: Response):
    accounts.close(member(request))
    response.delete_cookie("ppa")
    return {"ok": True}


@app.get("/api/saved")
def saved(request: Request, response: Response):
    email = member(request)
    token = request.cookies.get("ppa", "")
    accounts.renew(token)  # stay logged in while they keep visiting
    signed_in(response, token)
    return {"email": email, "name": accounts.name_of(email), "saved": accounts.bookmarks(email)}


@app.post("/api/account/name")
def set_name(details: Name, request: Request):
    accounts.rename(member(request), details.name.strip())
    return {"ok": True}


@app.post("/api/saved")
def save(item: Bookmark, request: Request):
    if not accounts.save(member(request), item.model_dump()):
        raise HTTPException(400, "Your list is full. Remove something first.")
    return {"ok": True}


@app.delete("/api/saved/{number}")
def unsave(number: int, request: Request):
    accounts.forget(member(request), number)
    return {"ok": True}


@app.post("/api/plan")
async def plan(trip: Trip, request: Request):
    ip = request.client.host if request.client else "unknown"
    limit(ip)
    if not free.enabled():
        raise HTTPException(402, "Searching is not open yet. Join the list to hear when it is.")
    if not await free.human(request.headers.get("x-turnstile", ""), ip):
        raise HTTPException(403, "Please complete the check that you are human, then try again.")
    held, cookie = free.claim(request.cookies.get("pp", ""), ip)
    if held is None:
        raise HTTPException(402, cookie)
    key = free.setting("HOUSE_API_KEY")

    async def stream():
        found, seen, finished = {}, {}, 0
        async with httpx.AsyncClient(timeout=240) as client:
            yield json.dumps({"status": PUBLIC[0] + "…", "pass": 1}) + "\n"
            tasks = [asyncio.create_task(run_path(client, key, name, trip)) for name in PATHS]
            try:
                for n, next_done in enumerate(asyncio.as_completed(tasks), 1):
                    try:
                        name, text, links, complete = await next_done
                        found[name] = text
                        for url, quoted in links.items():
                            seen[url] = seen.get(url, "") + quoted
                        finished += complete
                    except (httpx.HTTPError, KeyError, ValueError) as err:
                        log.error("a path failed: %s %s", type(err).__name__, getattr(getattr(err, "response", None), "status_code", ""))
                    if n < len(tasks):
                        yield json.dumps({"status": PUBLIC[n] + "…", "pass": n + 1}) + "\n"
            finally:
                for t in tasks:
                    t.cancel()
            if len(found) < min(2, len(PATHS)):
                free.spent(held)  # the visitor gets it back; the cost stays in today's total
                yield json.dumps({"error": "The search failed. Please try again."}) + "\n"
                return
            yield json.dumps({"status": "Bringing it home…", "pass": 4}) + "\n"
            try:
                data = {}
                if seen:  # with no links there is nothing to choose from
                    text, _, _ = await ask_model(client, key, choose(trip, found), 0)
                    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
                result = tidy(data, seen, trip)
                empty = not result["top"]
                if empty:
                    free.spent(held)
                    result["note"] = "This one has not used up a free search."
                elif finished < len(PATHS):
                    result["note"] = f"Only {finished} of his {len(PATHS)} searches completed."
            except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError) as err:
                log.error("final step failed: %s", type(err).__name__)
                free.spent(held)
                yield json.dumps({"error": "He muddled his notes. Please try again."}) + "\n"
                return
            log.info("result: top=%d others=%d links=%d seen=%d", len(result["top"]), len(result["others"]),
                     sum(bool(o["url"]) for o in result["top"] + result["others"]), len(seen))
            yield json.dumps({"result": result}) + "\n"

    response = StreamingResponse(stream(), media_type="application/x-ndjson")
    response.set_cookie("pp", cookie, max_age=31536000, httponly=True, secure=True, samesite="lax")
    return response
