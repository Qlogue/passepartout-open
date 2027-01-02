"""Accounts and bookmarks. Passwords are stored only as salted scrypt hashes, sessions only as hashes."""

import hashlib
import hmac
import json
import secrets
import time
from contextlib import contextmanager

from .quota import db, transaction

DAYS = 30  # since the last visit
MOST_SAVED = 100
db.execute(
    "create table if not exists accounts (email text primary key, salt blob, hash blob, created text)"
)
if "name" not in [c[1] for c in db.execute("pragma table_info(accounts)")]:
    db.execute("alter table accounts add column name text not null default ''")
if "verified" not in [c[1] for c in db.execute("pragma table_info(accounts)")]:
    db.execute("alter table accounts add column verified integer not null default 0")
if "username" not in [c[1] for c in db.execute("pragma table_info(accounts)")]:
    db.execute("alter table accounts add column username text not null default ''")
db.execute(
    "create unique index if not exists usernames on accounts (username) where username != ''"
)
db.execute(
    "create table if not exists tokens (token text primary key, email text, kind text, expires real)"
)
db.execute("create table if not exists sessions (token text primary key, email text, expires real)")
db.execute(
    "create table if not exists saved (id integer primary key, email text, item text, unique(email, item))"
)


def scramble(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start(email):
    token = secrets.token_urlsafe(32)
    db.execute("delete from sessions where expires < ?", (time.time(),))
    db.execute(
        "insert into sessions values (?, ?, ?)", (digest(token), email, time.time() + DAYS * 86400)
    )
    return token


def authenticate(email: str, password: str) -> str | None:
    """Validate credentials and issue a session atomically with password reset."""
    with transaction():
        if not matches(email, password) or not verified(email):
            return None
        return start(email)


def register(email: str, password: str, name: str = "", username: str = "") -> bool:
    """Create an unverified account; no authenticated session is issued."""
    salt = secrets.token_bytes(16)
    made = db.execute(
        "insert or ignore into accounts (email, salt, hash, created, name, username) "
        "values (?, ?, ?, date('now'), ?, ?)",
        (email, salt, scramble(password, salt), name, username.lower()),
    ).rowcount
    return bool(made)


def exists(email):
    return db.execute("select 1 from accounts where email = ?", (email,)).fetchone() is not None


def find(who_typed):
    """The email for whatever someone typed to log in: their email or their username."""
    if "@" in who_typed:
        return who_typed
    row = db.execute(
        "select email from accounts where username = ? and username != ''", (who_typed,)
    ).fetchone()
    return row[0] if row else who_typed


def taken(username):
    return (
        db.execute("select 1 from accounts where username = ?", (username.lower(),)).fetchone()
        is not None
    )


def verified(email):
    return (
        db.execute("select 1 from accounts where email = ? and verified = 1", (email,)).fetchone()
        is not None
    )


def issue(email, kind, hours):
    """A one-time link token. Any earlier one of the same kind stops working."""
    token = secrets.token_urlsafe(32)
    with transaction():
        db.execute(
            "delete from tokens where (email = ? and kind = ?) or expires < ?",
            (email, kind, time.time()),
        )
        db.execute(
            "insert into tokens values (?, ?, ?, ?)",
            (digest(token), email, kind, time.time() + hours * 3600),
        )
    return token


def holder(token, kind):
    row = db.execute(
        "select email from tokens where token = ? and kind = ? and expires > ?",
        (digest(token), kind, time.time()),
    ).fetchone()
    return row[0] if row else None


def confirm(token, password):
    """The link proves the mailbox, the password proves it is the same person who signed up."""
    email = holder(token, "confirm")
    if not email or not matches(email, password):
        return None
    with transaction():
        claimed = db.execute(
            "delete from tokens where token = ? and kind = 'confirm' and expires > ? returning email",
            (digest(token), time.time()),
        ).fetchone()
        if not claimed or claimed[0] != email or not matches(email, password):
            return None
        db.execute("update accounts set verified = 1 where email = ?", (email,))
        db.execute("delete from tokens where email = ?", (email,))
        return start(email)


def reset(token: str, password: str) -> bool:
    email = holder(token, "reset")
    if not email:
        return False
    salt = secrets.token_bytes(16)
    password_hash = scramble(password, salt)
    with transaction():
        claimed = db.execute(
            "delete from tokens where token = ? and kind = 'reset' and expires > ? returning email",
            (digest(token), time.time()),
        ).fetchone()
        if not claimed or claimed[0] != email:
            return False
        db.execute(
            "update accounts set salt = ?, hash = ?, verified = 1 where email = ?",
            (salt, password_hash, email),
        )
        db.execute("delete from tokens where email = ?", (email,))
        db.execute("delete from sessions where email = ?", (email,))
    return True


def matches(email, password):
    row = db.execute("select salt, hash from accounts where email = ?", (email,)).fetchone()
    salt, known = row or (b"0" * 16, b"")  # same work either way, so timing says nothing
    return hmac.compare_digest(scramble(password, salt), known)


def renew(token):
    db.execute(
        "update sessions set expires = ? where token = ?",
        (time.time() + DAYS * 86400, digest(token)),
    )


def who(token):
    row = db.execute(
        "select sessions.email from sessions join accounts on accounts.email = sessions.email where token = ? and expires > ? and verified = 1",
        (digest(token), time.time()),
    ).fetchone()
    return row[0] if row else None


@contextmanager
def as_member(token):
    """The signed-in email, or None. Writes made inside cannot outlive a reset or deletion."""
    with transaction():
        yield who(token)


def name_of(email):
    return db.execute("select name from accounts where email = ?", (email,)).fetchone()[0]


def rename(email, name):
    db.execute("update accounts set name = ? where email = ?", (name, email))


def logout(token):
    db.execute("delete from sessions where token = ?", (digest(token),))


def save(email, item):
    with transaction():
        if (
            db.execute("select count(*) from saved where email = ?", (email,)).fetchone()[0]
            >= MOST_SAVED
        ):
            return False
        db.execute(
            "insert or ignore into saved (email, item) values (?, ?)",
            (email, json.dumps(item, sort_keys=True)),
        )
        return True


def bookmarks(email):
    rows = db.execute("select id, item from saved where email = ? order by id desc", (email,))
    return [{"id": i, **json.loads(item)} for i, item in rows]


def forget(email, number):
    db.execute("delete from saved where email = ? and id = ?", (email, number))


def close(email):
    with transaction():
        for table in ("saved", "sessions", "tokens", "accounts"):
            db.execute(f"delete from {table} where email = ?", (email,))
