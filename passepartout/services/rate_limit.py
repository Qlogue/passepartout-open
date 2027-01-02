"""Bounded, process-local request throttling; external production limits remain required."""

import time
from collections import OrderedDict, deque
from threading import Lock

from fastapi import HTTPException

HOURLY_PER_VISITOR = 6
ACCOUNT_TRIES = 20
MAX_KEYS = 4096
hits: OrderedDict[str, deque[float]] = OrderedDict()
_lock = Lock()


def limit(key: str, most: int = HOURLY_PER_VISITOR) -> None:
    now = time.monotonic()
    with _lock:
        if key not in hits:
            for old in list(hits):
                if not hits[old] or now - hits[old][-1] > 3600:
                    del hits[old]
            if len(hits) >= MAX_KEYS:
                raise HTTPException(429, "Request limit reached. Please try again later.")
            hits[key] = deque()
        q = hits[key]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= most:
            raise HTTPException(429, "Request limit reached. Please try again later.")
        q.append(now)
