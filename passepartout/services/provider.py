"""External model adapter. Network access is limited to explicit provider calls."""

from __future__ import annotations

import asyncio
import os

import httpx

from ..domain.method_basic import BASE

MODEL = os.getenv("PASSEPARTOUT_MODEL", "").strip()


async def ask_model(
    client: httpx.AsyncClient, key: str, prompt: str, searches: int, *, system: str = BASE
) -> tuple[str, dict[str, str], int]:
    """One step. Returns (text, links the search returned, searches that returned results on a finished reply).
    links maps url to whatever text the reply cited from that page."""
    messages, text, links, used, stop = [{"role": "user", "content": prompt}], "", {}, 0, None
    tools = (
        [{"type": "web_search_20250305", "name": "web_search", "max_uses": searches}]
        if searches
        else []
    )
    for _ in range(2):  # bounded continuation; never loop indefinitely
        for attempt in range(2):
            r = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={
                    "model": MODEL,
                    "max_tokens": 4000,
                    "system": system,
                    "messages": messages,
                    "tools": tools,
                },
            )
            if (
                r.status_code not in (429, 529) or attempt == 1
            ):  # busy or rate limited: wait and retry
                break
            wait = r.headers.get("retry-after", "")
            await asyncio.sleep(min(int(wait), 60) if wait.isdigit() else 10 * (attempt + 1))
        r.raise_for_status()
        data = r.json()
        for block in data["content"]:
            if block["type"] == "web_search_tool_result" and isinstance(block.get("content"), list):
                good = [
                    i["url"]
                    for i in block["content"]
                    if str(i.get("url", "")).startswith("https://")
                ]
                used += bool(good)
                for url in good:
                    links.setdefault(url, "")
            if block["type"] == "text":
                text += block["text"]
                for c in block.get("citations") or []:
                    if str(c.get("url", "")).startswith("https://"):
                        links[c["url"]] = (
                            links.get(c["url"], "") + " " + str(c.get("cited_text", ""))
                        )
        stop = data.get("stop_reason")
        if stop != "pause_turn":
            break
        messages.append({"role": "assistant", "content": data["content"]})
    return (text, links, used) if stop == "end_turn" else ("", {}, 0)
