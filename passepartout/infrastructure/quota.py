"""Three free searches per visitor, paid for by whoever runs the site. Off unless every setting is present.
Also keeps the sign-up list for the wider release."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date
from threading import RLock

import httpx

FREE = 3  # searches each visitor gets before signing up
DAILY = int(os.getenv("DAILY_FREE", "10"))  # request ceiling, NOT a monetary spend guarantee
db = sqlite3.connect(os.getenv("FREE_DB", "free.db"), check_same_thread=False, isolation_level=None)
db.execute("create table if not exists uses (who text, day text)")

db.execute("create table if not exists signups (email text primary key, day text)")


if "pricing" not in [c[1] for c in db.execute("pragma table_info(signups)")]:
    db.execute("alter table signups add column pricing integer not null default 0")

# The reference store is single-process. Serialize all SQL, including readers,
# while a compound operation holds the transaction lock.
_lock = RLock()


class Result:
    """Rows already read, so no cursor is used after the lock is released."""

    def __init__(self, cursor):
        self.rows = iter(cursor.fetchall())
        self.rowcount, self.lastrowid = cursor.rowcount, cursor.lastrowid

    def fetchone(self):
        return next(self.rows, None)

    def __iter__(self):
        return self.rows


class LockedConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, *args, **kwargs):
        with _lock:
            return Result(self.connection.execute(*args, **kwargs))

    def executemany(self, *args, **kwargs):
        with _lock:
            return Result(self.connection.executemany(*args, **kwargs))


db = LockedConnection(db)


@contextmanager
def transaction():
    with _lock:
        if db.connection.in_transaction:  # only this thread can be here: join its transaction
            yield
            return
        db.execute("BEGIN IMMEDIATE")
        try:
            yield
            db.execute("COMMIT")
        except BaseException:
            # A failed COMMIT leaves the transaction open; close it or every later one fails.
            if db.connection.in_transaction:
                db.execute("ROLLBACK")
            raise


def join(email, pricing=False):
    db.execute(
        "insert into signups (email, day, pricing) values (?, ?, ?) "
        "on conflict(email) do update set pricing = max(pricing, excluded.pricing)",
        (email.strip().lower(), str(date.today()), int(pricing)),
    )


def setting(name):
    return os.getenv(name, "").strip()


def enabled():
    return (
        all(
            setting(n)
            for n in (
                "HOUSE_API_KEY",
                "PASSEPARTOUT_MODEL",
                "TURNSTILE_SITE_KEY",
                "TURNSTILE_SECRET",
                "VISITOR_SALT",
            )
        )
        and DAILY > 0
    )


def hashed(value):
    return hmac.new(setting("VISITOR_SALT").encode(), value.encode(), hashlib.sha256).hexdigest()


async def human(token, ip):
    if not token:
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={"secret": setting("TURNSTILE_SECRET"), "response": token, "remoteip": ip},
            )
        return r.json().get("success") is True
    except (httpx.HTTPError, ValueError):
        return False


def claim(cookie, ip):
    """Reserve one free search. Returns (row ids to release on failure, cookie) or (None, reason)."""
    cookie = cookie or secrets.token_urlsafe(24)
    whos = [hashed("c" + cookie), hashed("i" + ip)]
    today = str(date.today())
    with transaction():
        db.execute("delete from uses where day < date('now', '-365 days')")
        for who in whos:
            if db.execute("select count(*) from uses where who = ?", (who,)).fetchone()[0] >= FREE:
                return None, "That is your 3 free searches. Stay tuned for more,"
        if (
            db.execute("select count(*) from uses where day = ?", (today,)).fetchone()[0]
            >= DAILY * 2
        ):
            return None, "Today's free searches have all gone. Stay tuned, or try tomorrow."
        return [
            db.execute("insert into uses values (?, ?)", (w, today)).lastrowid for w in whos
        ], cookie


def spent(ids):
    """Nothing to show: give the visitor the search back, but keep it in today's total because it cost money."""
    db.executemany("update uses set who = 'empty' where rowid = ?", [(i,) for i in ids])


def release(ids):
    db.executemany("delete from uses where rowid = ?", [(i,) for i in ids])
