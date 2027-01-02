"""No-cost Chromium smoke testing of the actual local reference entry point."""

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def local_server():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    # Explicit allowlist: the child receives no provider, mail or production credentials.
    environment = {
        "PATH": os.environ["PATH"],
        "FREE_DB": ":memory:",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    with subprocess.Popen(command, cwd=ROOT, env=environment) as server:
        try:
            for _ in range(50):
                try:
                    with urlopen(base + "/healthz", timeout=0.3) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Local server did not start")
            yield base
        finally:
            server.terminate()
            server.wait(timeout=5)


def run_viewport(browser, base: str, width: int, height: int) -> None:
    page = browser.new_page(viewport={"width": width, "height": height})
    page.set_default_timeout(10000)
    errors = []
    external = []
    failures = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "response",
        lambda response: (
            failures.append(response.status)
            if response.status >= 500 and not response.url.endswith("/api/account/register")
            else None
        ),
    )

    def block_external(route):
        address = route.request.url
        if address.startswith(base + "/"):
            route.continue_()
        else:
            external.append(address)
            route.abort()

    page.route("**/*", block_external)
    try:
        for path, selector in (
            ("/", "#go"),
            ("/account", "#go"),
            ("/join", "#j"),
            ("/privacy", "h1"),
        ):
            response = page.goto(base + path, wait_until="domcontentloaded")
            assert response and response.status == 200, path
            page.locator(selector).wait_for(state="visible")
            assert page.locator(selector).count() == 1, path
            page.locator('a[href="/license"]').wait_for(state="visible")
            page.locator('a[href="/source"]').wait_for(state="visible")
            print(f"{width}x{height}: {path} page loaded", flush=True)
        page.goto(base + "/", wait_until="domcontentloaded")
        # Exercise actual JS event handlers rather than idle-network timing;
        # the application intentionally updates state asynchronously.
        page.locator("#dates").click()
        assert page.locator("#cal").is_visible()
        page.locator("#calDone").click()
        assert not page.locator("#cal").is_visible()
        page.locator("#message").fill("A fictional hotel")
        page.locator("#agree").check()
        page.locator("#go").click()
        page.wait_for_url("**/join?why=soon")
        page.goto(base + "/account#register", wait_until="domcontentloaded")
        for field, value in {
            "#name": "Synthetic",
            "#user": "example",
            "#email": "synthetic@example.test",
            "#pw": "synthetic-test-password",
            "#pw2": "synthetic-test-password",
        }.items():
            page.locator(field).fill(value)
        page.locator("#agree").check()
        page.locator("#go").click()
        page.get_by_text("Account registration requires configured email verification.").wait_for()
        assert not errors, errors
        assert not failures, failures
        assert not external, external
        print(
            f"Browser PASS {width}x{height}: 4 pages, source notices, calendar, disabled search and registration, no JavaScript errors or external requests"
        )
    except Exception:
        print(
            f"Browser smoke failed at {page.url}; javascript={errors}; unexpected_http={failures}; external={external}",
            flush=True,
        )
        raise
    finally:
        page.close()


def main() -> None:
    with local_server() as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for width, height in ((1440, 900), (390, 844)):
                run_viewport(browser, base, width, height)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
