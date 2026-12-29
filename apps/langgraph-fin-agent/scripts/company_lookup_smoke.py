"""Local-browser company lookup smoke test; mock backend, no orders."""

import json, os, secrets, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
folder = root / ".test-data" / ("company-browser-" + secrets.token_hex(4))
folder.mkdir(parents=True)
token = secrets.token_urlsafe(32)
env = os.environ.copy()
env.update(
    AGENTTRADE_WEB_DIRECTORY=str(folder),
    AGENTTRADE_WEB_ACCOUNT="lookup-test",
    AGENTTRADE_WEB_BACKEND="mock",
    AGENTTRADE_LLM_PROVIDER="mock",
    AGENTTRADE_FINANCIAL_PROVIDER="mock",
    AGENTTRADE_RAG_EMBEDDING="mock",
    AGENTTRADE_WEB_PRINCIPALS=json.dumps(
        [{"actor": "test", "role": "operator", "token": token}]
    ),
)
env.pop("AGENTTRADE_WEB_LIMITS", None)
base = "http://127.0.0.1:8138"
with (folder / "api.log").open("w") as log:
    process = subprocess.Popen(
        [
            str(root / ".venv/Scripts/python.exe"),
            "-m",
            "langgraph_fin_agent.api",
            "--port",
            "8138",
        ],
        cwd=root,
        env=env,
        stdout=log,
        stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/health", timeout=1).close()
                break
            except OSError:
                time.sleep(0.5)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(base + "/")
                    else route.abort()
                ),
            )
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base + "/ui")
            page.get_by_role("button", name="Connect workspace →", exact=True).click()
            page.get_by_label("API access token", exact=True).fill(token)
            page.locator("#access-form button[type=submit]").click()
            page.get_by_text("Portfolio equity", exact=True).wait_for()
            for route, form in [
                ("research", "research-form"),
                ("terminal", "market-form"),
            ]:
                page.evaluate("location.hash = " + json.dumps(route))
                page.locator("#company-search-form input").fill("Demo Company")
                page.get_by_role("button", name="Find company", exact=True).click()
                expect(
                    page.locator("#company-results option[value=DEMO]")
                ).to_have_text("Demo Company (synthetic) — DEMO · MOCK · USD")
                page.locator("#company-results").select_option("DEMO")
                expect(page.locator(f"#{form} input[name=symbol]")).to_have_value(
                    "DEMO"
                )
                expect(page.locator("#company-selection")).to_contain_text(
                    "Demo Company"
                )
            assert not errors, errors
            browser.close()
        print(
            "Browser lookup passed: research and terminal names, explicit listing selection, symbol propagation; no orders."
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
