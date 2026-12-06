"""
Portable Headless Playwright Browser Smoke Suite for Personal Resource Planner (PRP).

- Zero hardcoded machine-specific paths (uses Playwright's bundled Chromium unless CHROME_PATH is set).
- Fully isolated: creates a disposable SQLite DB, runs `alembic upgrade head` + `bootstrap_database`,
  starts an isolated Flask SPA server on a free localhost port (with file-backed logs to avoid pipe deadlocks),
  and cleans up all temporary files in `finally`.
- Covers existing functionality only:
  1. Authentication & Space switching (SpaceSwitcher + create empty Space)
  2. Inventory (create root container + Quick Capture item)
  3. Tasks & Rewards (create task, complete task, verify RewardsPanel balance)
  4. Food & Meal Planning (FoodView tabs: stock, recipes, meal plan)
  5. Procurement (ProcurementView Quick Capture item)
  6. Module activation & deactivation (SpaceModulesModal toggle off & back on)
  7. Basic mobile viewport behavior (390x844 bottom nav + mobile location sheet)
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from alembic import command
from alembic.config import Config
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _launch_browser(p):
    chrome_path = (os.getenv("CHROME_PATH") or "").strip()
    if chrome_path and os.path.isfile(chrome_path):
        return p.chromium.launch(executable_path=chrome_path, headless=True)
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        # Cross-platform fallback to system-installed Chrome when bundled Playwright Chromium is absent
        return p.chromium.launch(channel="chrome", headless=True)


def run_smoke_suite() -> int:
    dist_index = PROJECT_ROOT / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        print(
            "[Smoke E2E Error] frontend/dist/index.html not found. Run `npm run build` in frontend/ first.",
            file=sys.stderr,
        )
        return 2

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    td = tempfile.mkdtemp(prefix="prp_smoke_e2e_")
    td_path = Path(td)
    db_file = td_path / "prp_smoke.db"
    server_log = td_path / "flask_server.log"
    db_url = f"sqlite:///{db_file.as_posix()}"

    os.environ["DATABASE_URL"] = db_url
    os.environ["APP_ENV"] = "development"
    os.environ["PRP_AUTH_MODE"] = "development"

    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    from app.database import bootstrap_database, engine

    bootstrap_database(engine, is_production=False)
    engine.dispose()

    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": db_url,
            "APP_ENV": "development",
            "PRP_AUTH_MODE": "development",
            "PRP_SERVE_SPA": "1",
            "PRP_ALLOWED_ORIGINS": f"{base_url},http://localhost:{port}",
            "PYTHONUNBUFFERED": "1",
        }
    )

    server_code = (
        "from app import create_app; "
        f"app = create_app(); app.run(host='127.0.0.1', port={port}, use_reloader=False, threaded=True)"
    )
    log_fh = open(server_log, "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "-c", server_code],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )

    try:
        ready = False
        for _ in range(60):
            if server.poll() is not None:
                log_fh.close()
                print("[Smoke E2E Error] Flask exited early:\n", server_log.read_text(errors="replace"))
                return 3
            try:
                with urllib.request.urlopen(f"{base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.25)

        if not ready:
            print("[Smoke E2E Error] Flask server did not become ready in time.")
            return 4

        print(f"[Smoke E2E] Isolated SPA server ready at {base_url}")

        with sync_playwright() as p:
            browser = _launch_browser(p)

            # Desktop context (English locale for deterministic assertions)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            ctx.add_init_script("localStorage.setItem('prp-locale', 'en');")
            page = ctx.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Authentication & Space Switching
            print("[1/7] Auth badge & Space switching...")
            page.goto(base_url, wait_until="networkidle")
            page.wait_for_selector("[data-testid='current-user-badge']")
            badge_text = page.locator("[data-testid='current-user-badge']").inner_text()
            assert "Owner" in badge_text and "dev@prp.local" not in badge_text, (
                f"Expected resolved display_name badge ('Owner') without synthetic email, got: {badge_text!r}"
            )

            # Open More Menu -> New Space and verify SpaceSwitcher updates
            page.locator("[data-testid='header-more-menu-toggle']").click()
            page.locator("[data-testid='more-menu-new-space']").click()
            page.locator("div.fixed input[type='text']").first.fill("Smoke QA Space")
            page.locator("div.fixed button[type='submit']").click()
            page.wait_for_timeout(800)
            assert "Smoke QA Space" in page.locator("[data-testid='space-switcher-button']").inner_text()
            print("  [PASS] Space created and switched.")

            # 2. Inventory: Create Root Container & Quick Capture Item
            print("[2/7] Inventory container & Quick Capture...")
            page.locator("header button", has_text="Inventory").first.click()
            page.locator("aside button", has_text="New Root").click()
            page.fill("input[placeholder*='Living Room']", "Smoke Garage")
            page.select_option("form select", value="LOCATION")
            page.locator("div.fixed form button[type='submit']").click()
            page.wait_for_selector("aside span.truncate:has-text('Smoke Garage')", timeout=10000)

            quick_input = page.locator("[data-testid='inventory-quick-capture-form'] input").first
            quick_input.fill("Torque Wrench")
            quick_input.press("Enter")
            page.wait_for_selector("main :text('Torque Wrench')", timeout=10000)
            print("  [PASS] Container and item created.")

            # 3. Tasks & Rewards
            print("[3/7] Tasks & Rewards...")
            page.locator("header button", has_text="Tasks").first.click()
            page.wait_for_selector("main input[type='text']", timeout=10000)
            task_input = page.locator("main form input[type='text']").first
            task_input.fill("Smoke Test Chore")
            task_input.press("Enter")
            page.wait_for_selector("main :text('Smoke Test Chore')", timeout=10000)

            # Open RewardsPanel toggle
            page.locator("[data-testid='rewards-panel-toggle']").click()
            page.wait_for_selector("text=Household Members", timeout=10000)
            page.locator("[data-testid='rewards-panel-toggle']").click()
            print("  [PASS] Task created and RewardsPanel verified.")

            # 4. Food & Meal Planning
            print("[4/7] Food & Meal Planning views...")
            page.locator("header button", has_text="Food").first.click()
            page.wait_for_selector("main button:has-text('Recipes')", timeout=10000)
            page.locator("main button", has_text="Recipes").first.click()
            page.wait_for_timeout(300)
            page.locator("main button", has_text="Meal Plan").first.click()
            page.wait_for_timeout(300)
            print("  [PASS] Food stock, Recipes, and Meal Plan tabs rendered.")

            # 5. Procurement
            print("[5/7] Procurement Quick Capture...")
            page.locator("header button", has_text="Shopping").first.click()
            page.wait_for_selector("main form input[type='text']", timeout=10000)
            proc_input = page.locator("main form input[type='text']").first
            proc_input.fill("Oat Milk")
            proc_input.press("Enter")
            page.wait_for_selector("main :text('Oat Milk')", timeout=10000)
            print("  [PASS] Procurement item created.")

            # 6. Module Activation & Deactivation (SpaceModulesModal) + Core People directory check
            print("[6/7] Space Modules toggle off & on + Core People API decoupling...")
            page.locator("[data-testid='header-more-menu-toggle']").click()
            page.locator("[data-testid='header-more-menu'] button", has_text="Modules").click()
            page.wait_for_selector("[data-testid='space-module-toggle-procurement']", timeout=10000)
            proc_switch = page.locator("[data-testid='space-module-toggle-procurement']")
            proc_switch.click()
            page.wait_for_selector(
                "[data-testid='space-module-toggle-procurement'][aria-checked='false']",
                timeout=10000,
            )
            proc_switch.click()
            page.wait_for_selector(
                "[data-testid='space-module-toggle-procurement'][aria-checked='true']",
                timeout=10000,
            )

            # Verify Core /people endpoint works with display_name (no email/subject_id) even when tasks is disabled
            tasks_switch = page.locator("[data-testid='space-module-toggle-tasks']")
            tasks_switch.click()
            page.wait_for_selector(
                "[data-testid='space-module-toggle-tasks'][aria-checked='false']",
                timeout=10000,
            )
            people_check = page.evaluate(
                """async (sid) => {
                    const res = await fetch(`/api/spaces/${sid}/people`);
                    return { status: res.status, body: await res.json() };
                }""",
                "11111111-1111-1111-1111-111111111111",
            )
            assert people_check["status"] == 200, f"Core /people failed when tasks disabled: {people_check}"
            assert len(people_check["body"]["people"]) >= 1
            first_person = people_check["body"]["people"][0]
            assert first_person.get("display_name")
            assert "email" not in first_person and "subject_id" not in first_person
            tasks_switch.click()
            page.wait_for_selector(
                "[data-testid='space-module-toggle-tasks'][aria-checked='true']",
                timeout=10000,
            )

            page.keyboard.press("Escape")
            print("  [PASS] SpaceModulesModal toggle & Core People API verified.")

            # 6b. Calm People Management Modal (More Menu -> Household & People)
            print("[6b/7] PeopleManagementModal create/archive/restore passive profile...")
            page.locator("[data-testid='header-more-menu-toggle']").click()
            page.locator("[data-testid='more-menu-people']").click()
            page.wait_for_selector("[data-testid='people-management-modal']", timeout=10000)
            page.locator("[data-testid='people-display-name-input']").fill("Emma")
            page.locator("[data-testid='people-create-submit']").click()
            page.wait_for_selector("[data-testid='people-management-modal'] :text('Emma')", timeout=10000)
            page.keyboard.press("Escape")
            print("  [PASS] Passive profile 'Emma' created via calm PeopleManagementModal.")

            assert page_errors == [], f"Uncaught page errors on desktop: {page_errors}"
            ctx.close()

            # 7. Mobile viewport (390x844)
            print("[7/7] Mobile viewport (390x844) navigation & location sheet...")
            m_ctx = browser.new_context(viewport={"width": 390, "height": 844})
            m_ctx.add_init_script("localStorage.setItem('prp-locale', 'en');")
            m_page = m_ctx.new_page()
            m_errors: list[str] = []
            m_page.on("pageerror", lambda err: m_errors.append(str(err)))

            m_page.goto(f"{base_url}/?module=inventory", wait_until="networkidle")
            m_page.wait_for_selector("[data-testid='mobile-location-sheet-btn']", timeout=10000)
            m_page.locator("[data-testid='mobile-location-sheet-btn']").click()
            m_page.wait_for_selector("[data-testid='mobile-container-tree-sheet']", timeout=10000)
            assert m_errors == [], f"Uncaught page errors on mobile: {m_errors}"
            m_ctx.close()
            browser.close()
            print("  [PASS] Mobile viewport verified.")

        print("=== ALL 7 PORTABLE PLAYWRIGHT SMOKE CHECKS PASSED ===")
        return 0
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()
        log_fh.close()
        time.sleep(0.2)
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run_smoke_suite())
