"""Real-browser integration with an isolated synthetic backend; no external services.

Run in a temporary environment with Playwright and installed Edge, as documented.
The API process is stopped in finally; no credentials are saved in screenshots.
"""

import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect


def main():
    root = Path(__file__).resolve().parents[1]
    directory = root / ".test-data" / ("frontend-browser-" + secrets.token_hex(4))
    directory.mkdir(parents=True)
    token = secrets.token_urlsafe(32)
    environment = os.environ.copy()
    environment.update(
        AGENTTRADE_WEB_DIRECTORY=str(directory),
        AGENTTRADE_WEB_PRINCIPALS=json.dumps(
            [{"actor": "design-review", "role": "operator", "token": token}]
        ),
        AGENTTRADE_WEB_BACKEND="mock",
        AGENTTRADE_WEB_ACCOUNT="synthetic-ui-test",
        AGENTTRADE_LLM_PROVIDER="mock",
        AGENTTRADE_FINANCIAL_PROVIDER="mock",
        AGENTTRADE_RAG_EMBEDDING="mock",
    )
    environment.pop("AGENTTRADE_WEB_LIMITS", None)
    python = (
        root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    base = "http://127.0.0.1:8137"

    def call(path):
        req = urllib.request.Request(
            base + path, headers={"Authorization": "Bearer " + token}
        )
        return json.load(urllib.request.urlopen(req, timeout=10))

    screenshots = root.parents[1] / "docs" / "screenshots"
    screenshots.mkdir(exist_ok=True)
    with (directory / "api.log").open("w") as log:
        process = subprocess.Popen(
            [str(python), "-m", "langgraph_fin_agent.api", "--port", "8137"],
            cwd=root,
            env=environment,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(60):
                if process.poll() is not None:
                    raise RuntimeError(
                        "Test server failed to start; inspect isolated API log"
                    )
                try:
                    call("/health")
                    break
                except OSError:
                    time.sleep(0.5)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                context = browser.new_context(
                    viewport={"width": 1440, "height": 1024}, device_scale_factor=1
                )
                context.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if route.request.url.startswith(base + "/")
                        else route.abort()
                    ),
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base + "/ui", wait_until="networkidle")
                page.get_by_role(
                    "button", name="Connect workspace →", exact=True
                ).click()
                page.get_by_label("API access token", exact=True).fill(token)
                page.locator("#access-form button[type=submit]").click()
                page.get_by_text("Portfolio equity", exact=True).wait_for()
                assert page.locator("#access-token").input_value() == ""

                def navigate(name):
                    page.get_by_role("link", name=name, exact=True).click()
                    page.locator(".loading").wait_for(state="hidden")

                def screenshot(name):
                    page.locator("#notice").wait_for(state="hidden", timeout=8000)
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(
                        path=str(screenshots / ("design-" + name + ".png")),
                        full_page=True,
                    )

                def confirm():
                    page.locator("#confirm-check").check()
                    page.locator("#confirm-action").click()

                navigate("AI Research")
                page.locator("#research-form textarea[name=query]").fill("DEMO profile")
                page.locator("#research-form input[name=symbol]").fill("DEMO")
                page.get_by_role("button", name="Start research →", exact=True).click()
                page.locator("#research-output").get_by_text(
                    "COMPLETE", exact=True
                ).wait_for(timeout=45000)
                assert len(call("/memory/episode")["items"]) == 1
                screenshot("research")
                navigate("Agent Studio")
                page.locator("#scene").wait_for()
                page.locator('[data-act="node"]').nth(1).click()
                assert (
                    "Financial Data" in page.locator("#studio-inspector").inner_text()
                )
                page.get_by_role("button", name="Pause animation", exact=True).click()
                screenshot("studio")

                navigate("RAG & Memory")
                form = page.locator("#ingest-form")
                for name, value in {
                    "document_id": "ui-cash",
                    "title": "DEMO liquidity and cash reserves",
                    "symbol": "DEMO",
                    "published_at": "2025-01-01T12:00",
                    "available_at": "2025-01-01T12:00",
                    "source": "fixture://frontend/cash",
                    "text": "Synthetic DEMO cash reserves support operations with uncertain demand.",
                }.items():
                    form.locator(f'[name="{name}"]').fill(value)
                form.get_by_role(
                    "button", name="Ingest into my corpus →", exact=True
                ).click()
                page.get_by_text("1 document versions", exact=False).wait_for()
                page.locator("#search-form input[name=query]").fill("cash reserves")
                page.get_by_role("button", name="Search corpus", exact=True).click()
                page.get_by_text(
                    "Synthetic DEMO cash reserves support operations with uncertain demand.",
                    exact=True,
                ).wait_for()
                assert page.locator("#content img").count() == 0
                assert call("/documents")["items"][0]["chunks"] == 1
                screenshot("memory")

                navigate("Paper Terminal")
                page.locator('svg[aria-label="Completed daily price bars"]').wait_for()
                ticket = page.locator("#ticket-form")
                ticket.locator('[name="limit_price"]').fill("42.00")
                ticket.locator('[name="quantity"]').fill("2")
                ticket.locator('[name="rationale"]').fill(
                    "Synthetic UI integration test; explicit human controls."
                )
                screenshot("terminal")
                ticket.get_by_role(
                    "button", name="Submit to Risk & Human Review", exact=True
                ).click()
                confirm()
                page.get_by_role(
                    "button", name="Approve proposal", exact=True
                ).wait_for()
                assert call("/orders")["items"] == []
                assert page.get_by_role(
                    "button", name="Execute approved simulation", exact=True
                ).is_disabled()
                screenshot("approvals")
                page.get_by_role("button", name="Approve proposal", exact=True).click()
                confirm()
                expect(page.locator("[data-act=execute]")).to_be_enabled()
                assert call("/orders")["items"] == []
                page.get_by_role(
                    "button", name="Execute approved simulation", exact=True
                ).click()
                confirm()
                page.locator("#content").get_by_text("FILLED", exact=True).wait_for()
                assert len(call("/orders")["items"]) == 1
                assert call("/portfolio")["cash"] == "9916"

                navigate("Risk Engine")
                page.get_by_role("button", name="Arm kill switch", exact=True).click()
                confirm()
                page.get_by_role(
                    "button", name="Disarm kill switch", exact=True
                ).wait_for()
                assert call("/controls/risk")["kill_switch"] is True
                screenshot("risk")
                page.get_by_role(
                    "button", name="Disarm kill switch", exact=True
                ).click()
                confirm()
                page.get_by_role(
                    "button", name="Arm kill switch", exact=True
                ).wait_for()

                navigate("Portfolio Overview")
                page.get_by_role(
                    "button", name="＋ Capture snapshot", exact=True
                ).click()
                confirm()
                page.locator('svg[aria-label="Captured account equity"]').wait_for()
                screenshot("portfolio")
                page.set_viewport_size({"width": 390, "height": 844})
                screenshot("mobile")
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth + 1"
                )
                for name in (
                    "AI Research",
                    "Paper Terminal",
                    "Approvals",
                    "Risk Engine",
                    "Agent Studio",
                    "RAG & Memory",
                ):
                    navigate(name)
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth + 1"
                    ), name
                assert page.locator("#mobile-access").inner_text() == "Disconnect"
                # Refresh loses the in-memory credential; no browser storage persistence.
                page.reload(wait_until="networkidle")
                page.get_by_role(
                    "button", name="Connect workspace →", exact=True
                ).wait_for()
                assert page.evaluate(
                    "localStorage.length === 0 && sessionStorage.length === 0"
                )
                assert not errors, errors
                browser.close()
            print(
                "Frontend browser smoke passed: research, activity, ingestion/search, risk-gated proposal, separate approval/execution, kill switch, portfolio capture, mobile layout, logout-on-reload. One synthetic mock fill; no external calls."
            )
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
