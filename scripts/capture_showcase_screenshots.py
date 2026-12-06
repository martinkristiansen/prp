"""
Repeatable HiDPI Showcase Screenshot Generator for Personal Resource Planner (PRP).

Creates an isolated disposable SQLite database + media uploads folder, seeds a rich,
realistic "Family Home" Space across all modules (Inventory + Photos, Food & Recipes,
Tasks/KCS + Rewards, Shopping/Procurement, Household People & Temporary Guests),
serves the compiled React SPA (`frontend/dist`), and captures curated desktop (1440x900,
Dark & Light) and mobile (390x844) screenshots into `screenshots/`.
"""
from __future__ import annotations

import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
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
        return p.chromium.launch(channel="chrome", headless=True)


def _make_demo_image_bytes(bg_rgb: tuple[int, int, int], accent_rgb: tuple[int, int, int]) -> bytes:
    """Generates a clean, crisp synthetic product photo (JPEG bytes) for WebP media upload."""
    img = Image.new("RGB", (640, 480), bg_rgb)
    draw = ImageDraw.Draw(img)
    # Soft geometric card / device silhouette
    draw.rounded_rectangle([90, 70, 550, 410], radius=36, fill=accent_rgb)
    draw.rounded_rectangle([140, 120, 500, 360], radius=24, fill=bg_rgb)
    draw.ellipse([255, 175, 385, 305], fill=accent_rgb)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _seed_showcase_data(db_url: str, uploads_dir: Path) -> None:
    os.environ["DATABASE_URL"] = db_url
    os.environ["APP_ENV"] = "development"
    os.environ["PRP_AUTH_MODE"] = "development"
    os.environ["PRP_UPLOADS_DIR"] = str(uploads_dir)

    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.database import bootstrap_database, engine
    from app.models.food import MealPlanEntry, Recipe
    from app.models.identity import MemberProfile, Space, SpaceMembership
    from app.models.inventory import Container, Item
    from app.models.procurement import ProcurementItem
    from app.models.tasks import TaskInstance
    from app.schemas.people import MemberProfileCreateInput
    from app.services.food_service import bootstrap_kitchen_locations
    from app.services.media_service import create_image_attachment
    from app.services.people_service import create_member_profile
    from app.services.recipes.crud import seed_starter_recipes
    from app.services.task_seed_service import seed_household_tasks
    from app.services.tasks import complete_task_instance

    bootstrap_database(engine, is_production=False)

    space_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    today = date.today()
    now_utc = datetime.now(timezone.utc)

    with Session(engine) as session:
        space = session.get(Space, space_id)
        space.name = "Family Home"

        owner_mem = session.execute(
            select(SpaceMembership).where(SpaceMembership.space_id == space_id)
        ).scalars().first()
        owner_prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == owner_mem.id,
            )
        ).scalar_one()
        owner_prof.display_name = "Alex"

        # Household People: passive resident child + active temporary guest
        emma = create_member_profile(
            session,
            space_id,
            owner_mem.id,
            "OWNER",
            MemberProfileCreateInput(
                display_name="Emma",
                profile_kind="RESIDENT",
                household_role="Child",
                eligible_for_rotation=True,
            ),
        )
        create_member_profile(
            session,
            space_id,
            owner_mem.id,
            "OWNER",
            MemberProfileCreateInput(
                display_name="Visiting Aunt",
                profile_kind="GUEST",
                household_role="Guest",
                eligible_for_rotation=False,
                expires_at=now_utc + timedelta(days=5),
            ),
        )

        # Clean up default demo containers so our Family Home hierarchy is super crisp
        existing_root = session.execute(
            select(Container).where(Container.space_id == space_id, Container.parent_id.is_(None))
        ).scalars().first()
        if existing_root:
            existing_root.name = "Garage & Workshop"
            existing_root.code = "GAR-01"
            garage = existing_root
        else:
            garage = Container(
                id=uuid.uuid4(),
                space_id=space_id,
                name="Garage & Workshop",
                code="GAR-01",
                container_type="LOCATION",
            )
            session.add(garage)
        session.flush()

        workbench = Container(
            id=uuid.uuid4(),
            space_id=space_id,
            parent_id=garage.id,
            name="Workbench & Power Tools",
            code="GAR-WB",
            container_type="LOCATION",
        )
        elec_box = Container(
            id=uuid.uuid4(),
            space_id=space_id,
            parent_id=garage.id,
            name="Electronics & Cables Box",
            code="BOX-EL1",
            container_type="STORAGE_UNIT",
        )
        laundry = Container(
            id=uuid.uuid4(),
            space_id=space_id,
            name="Laundry Room",
            code="LND-01",
            container_type="LOCATION",
        )
        session.add_all([workbench, elec_box, laundry])
        session.flush()

        # Rich Inventory items (with warranty, service dates, restock thresholds, and tags)
        drill = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=workbench.id,
            name="Bosch 18V Cordless Drill",
            domain="ASSET",
            quantity=Decimal("1.00"),
            unit="pcs",
            status="AVAILABLE",
            tags=["power-tool", "drill", "18v"],
            item_metadata={
                "brand": "Bosch",
                "model": "GSR 18V-55",
                "warranty_until": (today + timedelta(days=12)).isoformat(),
                "next_service_date": (today + timedelta(days=20)).isoformat(),
                "doc_url": "https://www.bosch-professional.com/manuals",
            },
        )
        multimeter = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=workbench.id,
            name="Fluke 117 Digital Multimeter",
            domain="ASSET",
            quantity=Decimal("1.00"),
            unit="pcs",
            status="AVAILABLE",
            tags=["electronics", "measurement"],
            item_metadata={
                "brand": "Fluke",
                "model": "117 True RMS",
                "serial_number": "FLK-99421",
            },
        )
        batteries = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=workbench.id,
            name="AA Alkaline Batteries",
            domain="CONSUMABLE",
            quantity=Decimal("2.00"),
            unit="pcs",
            status="AVAILABLE",
            tags=["battery", "consumable"],
            item_metadata={"restock_threshold": 8, "brand": "Varta"},
        )
        usbc = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=elec_box.id,
            name="USB-C 100W Braided Cables",
            domain="ASSET",
            quantity=Decimal("4.00"),
            unit="pcs",
            status="AVAILABLE",
            tags=["cable", "usb-c"],
            item_metadata={"length": "2m"},
        )
        detergent = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=laundry.id,
            name="Color Laundry Detergent",
            domain="CONSUMABLE",
            quantity=Decimal("1.50"),
            unit="l",
            status="AVAILABLE",
            tags=["laundry", "consumable"],
            item_metadata={"restock_threshold": 0.5},
        )
        session.add_all([drill, multimeter, batteries, usbc, detergent])
        session.flush()

        # Upload crisp synthetic thumbnails for drill & multimeter
        create_image_attachment(
            session=session,
            space_id=space_id,
            actor_id=owner_mem.id,
            raw_bytes=_make_demo_image_bytes((30, 58, 138), (56, 189, 248)),
            filename="bosch_drill.jpg",
            item_id=drill.id,
        )
        create_image_attachment(
            session=session,
            space_id=space_id,
            actor_id=owner_mem.id,
            raw_bytes=_make_demo_image_bytes((120, 53, 15), (251, 191, 36)),
            filename="fluke_117.jpg",
            item_id=multimeter.id,
        )

        # Kitchen + Food lots + Starter Recipes + Today's Meal Plan
        bootstrap_kitchen_locations(session, space_id, owner_mem.id)
        containers_by_name = {
            c.name.lower(): c
            for c in session.execute(select(Container).where(Container.space_id == space_id)).scalars().all()
        }
        fridge = next((c for k, c in containers_by_name.items() if "kjøleskap" in k or "fridge" in k), garage)
        pantry = next((c for k, c in containers_by_name.items() if "tørrvare" in k or "pantry" in k or "matbod" in k), garage)

        food_lots = [
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=fridge.id,
                name="Whole Milk",
                domain="FOOD",
                precision_level="CONFIRMED",
                quantity=Decimal("1.00"),
                unit="l",
                status="AVAILABLE",
                tags=["dairy", "milk"],
                item_metadata={
                    "ingredient_key": "melk",
                    "expiry_date": (today + timedelta(days=1)).isoformat(),
                    "opened": True,
                    "allergens_verified": True,
                    "allergens": ["milk"],
                },
            ),
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=fridge.id,
                name="Free-Range Eggs",
                domain="FOOD",
                precision_level="CONFIRMED",
                quantity=Decimal("8.00"),
                unit="stk",
                status="AVAILABLE",
                tags=["eggs"],
                item_metadata={
                    "ingredient_key": "egg",
                    "expiry_date": (today + timedelta(days=9)).isoformat(),
                    "allergens_verified": True,
                    "allergens": ["egg"],
                },
            ),
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=fridge.id,
                name="Fresh Salmon Fillet",
                domain="FOOD",
                precision_level="CONFIRMED",
                quantity=Decimal("600.00"),
                unit="g",
                status="AVAILABLE",
                tags=["fish", "dinner"],
                item_metadata={
                    "ingredient_key": "laks",
                    "expiry_date": (today + timedelta(days=2)).isoformat(),
                    "allergens_verified": True,
                    "allergens": ["fish"],
                },
            ),
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=pantry.id,
                name="Spaghetti Pasta",
                domain="FOOD",
                precision_level="CONFIRMED",
                quantity=Decimal("500.00"),
                unit="g",
                status="AVAILABLE",
                tags=["pasta", "dry"],
                item_metadata={
                    "ingredient_key": "pasta",
                    "expiry_date": (today + timedelta(days=180)).isoformat(),
                    "allergens_verified": True,
                    "allergens": ["gluten"],
                },
            ),
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=pantry.id,
                name="Crushed Tomatoes",
                domain="FOOD",
                precision_level="ESTIMATED",
                quantity=Decimal("800.00"),
                unit="g",
                status="AVAILABLE",
                tags=["tomato", "canned"],
                item_metadata={
                    "ingredient_key": "hakkede tomater",
                    "expiry_date": (today + timedelta(days=240)).isoformat(),
                    "allergens_verified": True,
                    "allergens": [],
                },
            ),
            Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=pantry.id,
                name="Rolled Oats",
                domain="FOOD",
                precision_level="AVAILABLE_ONLY",
                quantity=Decimal("1.00"),
                unit="kg",
                status="AVAILABLE",
                tags=["oats", "breakfast"],
                item_metadata={"ingredient_key": "havregryn"},
            ),
        ]
        session.add_all(food_lots)
        session.flush()

        seed_starter_recipes(session, space_id, owner_mem.id)
        first_recipe = session.execute(
            select(Recipe).where(Recipe.space_id == space_id)
        ).scalars().first()
        if first_recipe is not None:
            session.add(
                MealPlanEntry(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    planned_date=today,
                    meal_slot="DINNER",
                    recipe_id=first_recipe.id,
                    servings=4,
                    status="PLANNED",
                    created_by=owner_mem.id,
                )
            )

        # Tasks, KCS & Rewards (complete 2 tasks so Alex & Emma both have balances)
        seed_household_tasks(session, space_id, owner_mem.id, spawn_initial_instances=True)
        open_tasks = session.execute(
            select(TaskInstance)
            .where(TaskInstance.space_id == space_id, TaskInstance.status == "OPEN")
            .order_by(TaskInstance.created_at.asc())
        ).scalars().all()
        if len(open_tasks) >= 2:
            complete_task_instance(
                session, space_id, open_tasks[0].id, beneficiary_profile_id=owner_prof.id, actor_id=owner_mem.id
            )
            complete_task_instance(
                session, space_id, open_tasks[1].id, beneficiary_profile_id=emma.id, actor_id=owner_mem.id
            )

        # Shopping / Procurement items (suggested, planned, in-cart)
        session.add_all(
            [
                ProcurementItem(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    title="AA Alkaline Batteries",
                    domain="CONSUMABLE",
                    quantity=Decimal("12.00"),
                    unit="pcs",
                    status="SUGGESTED",
                    source="LOW_STOCK",
                    linked_item_id=batteries.id,
                    preferred_container_id=workbench.id,
                    estimated_price=Decimal("89.00"),
                    created_by=owner_mem.id,
                ),
                ProcurementItem(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    title="Oat Milk (Barista)",
                    domain="FOOD",
                    quantity=Decimal("2.00"),
                    unit="l",
                    status="IN_CART",
                    source="MANUAL",
                    preferred_container_id=fridge.id,
                    estimated_price=Decimal("58.00"),
                    created_by=owner_mem.id,
                ),
                ProcurementItem(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    title="Whole Coffee Beans",
                    domain="FOOD",
                    quantity=Decimal("500.00"),
                    unit="g",
                    status="PLANNED",
                    source="MANUAL",
                    preferred_container_id=pantry.id,
                    estimated_price=Decimal("119.00"),
                    created_by=owner_mem.id,
                ),
                ProcurementItem(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    title="Dishwasher Tablets",
                    domain="CONSUMABLE",
                    quantity=Decimal("1.00"),
                    unit="pcs",
                    status="PLANNED",
                    source="MANUAL",
                    preferred_container_id=laundry.id,
                    estimated_price=Decimal("95.00"),
                    created_by=owner_mem.id,
                ),
            ]
        )
        session.commit()

    engine.dispose()


def capture_all() -> int:
    dist_index = PROJECT_ROOT / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        print("frontend/dist/index.html missing — run `npm run build` in frontend/ first.", file=sys.stderr)
        return 2

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    td = tempfile.mkdtemp(prefix="prp_showcase_")
    td_path = Path(td)
    db_file = td_path / "prp_showcase.db"
    uploads_dir = td_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    server_log = td_path / "flask.log"
    db_url = f"sqlite:///{db_file.as_posix()}"

    _seed_showcase_data(db_url, uploads_dir)

    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": db_url,
            "APP_ENV": "development",
            "PRP_AUTH_MODE": "development",
            "PRP_SERVE_SPA": "1",
            "PRP_UPLOADS_DIR": str(uploads_dir),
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
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"{base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)

        with sync_playwright() as p:
            browser = _launch_browser(p)

            # 1. Desktop Dark Mode shots
            ctx_dark = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=2,
            )
            ctx_dark.add_init_script(
                "localStorage.setItem('prp-locale', 'en');"
                "localStorage.setItem('prp-theme', 'dark');"
                "localStorage.setItem('prp-activity-open', 'false');"
                "localStorage.setItem('prp-rewards-open', 'false');"
            )
            page = ctx_dark.new_page()

            # 01: Hero Home & Today (Dark)
            page.goto(f"{base_url}/?module=today", wait_until="networkidle")
            page.wait_for_selector("[data-testid='today-view']", timeout=10000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOTS_DIR / "01_today_overview_dark.png"))
            print("Saved 01_today_overview_dark.png")

            # 03: Food & Recipes (Dark - Recipes tab with stock match & allergen safety)
            page.goto(f"{base_url}/?module=food", wait_until="networkidle")
            page.wait_for_timeout(500)
            recipes_btn = page.locator("main button", has_text="Recipes").first
            if recipes_btn.count() > 0:
                recipes_btn.click()
                page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOTS_DIR / "03_food_and_recipes.png"))
            print("Saved 03_food_and_recipes.png")

            # 04: Tasks & KCS with Rewards Panel open (Dark)
            page.goto(f"{base_url}/?module=tasks", wait_until="networkidle")
            page.wait_for_timeout(500)
            rewards_btn = page.locator("[data-testid='rewards-panel-toggle']")
            if rewards_btn.count() > 0:
                rewards_btn.click()
                page.wait_for_selector("[data-testid='rewards-panel']", timeout=5000)
                page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOTS_DIR / "04_tasks_kcs_rewards.png"))
            print("Saved 04_tasks_kcs_rewards.png")

            # 06: Household & People Modal (Dark)
            if rewards_btn.count() > 0:
                close_r = page.locator("[data-testid='rewards-panel-close']")
                if close_r.count() > 0:
                    close_r.click()
            page.locator("[data-testid='header-more-menu-toggle']").click()
            page.locator("[data-testid='more-menu-people']").click()
            page.wait_for_selector("[data-testid='people-management-modal']", timeout=10000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOTS_DIR / "06_people_and_guests.png"))
            print("Saved 06_people_and_guests.png")
            ctx_dark.close()

            # 2. Desktop Light Mode shots
            ctx_light = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=2,
            )
            ctx_light.add_init_script(
                "localStorage.setItem('prp-locale', 'en');"
                "localStorage.setItem('prp-theme', 'light');"
                "localStorage.setItem('prp-activity-open', 'false');"
                "localStorage.setItem('prp-rewards-open', 'false');"
            )
            page_l = ctx_light.new_page()

            # 02: Inventory & Boxes (Light - select Workbench so thumbnails & metadata shine)
            page_l.goto(f"{base_url}/?module=inventory", wait_until="networkidle")
            page_l.wait_for_timeout(500)
            wb = page_l.locator("aside", has_text="Workbench").locator("text=Workbench").first
            if wb.count() > 0:
                wb.click()
                page_l.wait_for_timeout(500)
            page_l.screenshot(path=str(SCREENSHOTS_DIR / "02_inventory_and_boxes.png"))
            print("Saved 02_inventory_and_boxes.png")

            # 05: Shopping / Procurement (Light)
            page_l.goto(f"{base_url}/?module=procurement", wait_until="networkidle")
            page_l.wait_for_timeout(500)
            page_l.screenshot(path=str(SCREENSHOTS_DIR / "05_shopping_procurement.png"))
            print("Saved 05_shopping_procurement.png")
            ctx_light.close()

            # 3. Mobile (390x844) Dark & Light shots
            ctx_m_dark = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
            )
            ctx_m_dark.add_init_script(
                "localStorage.setItem('prp-locale', 'en');"
                "localStorage.setItem('prp-theme', 'dark');"
                "localStorage.setItem('prp-activity-open', 'false');"
                "localStorage.setItem('prp-rewards-open', 'false');"
            )
            mp = ctx_m_dark.new_page()

            # 07: Mobile Home & Today (Dark)
            mp.goto(f"{base_url}/?module=today", wait_until="networkidle")
            mp.wait_for_selector("[data-testid='today-view']", timeout=10000)
            mp.wait_for_timeout(500)
            mp.screenshot(path=str(SCREENSHOTS_DIR / "07_mobile_today.png"))
            print("Saved 07_mobile_today.png")

            # 09: Mobile Shopping List (Dark)
            mp.goto(f"{base_url}/?module=procurement", wait_until="networkidle")
            mp.wait_for_timeout(500)
            mp.screenshot(path=str(SCREENSHOTS_DIR / "09_mobile_shopping.png"))
            print("Saved 09_mobile_shopping.png")
            ctx_m_dark.close()

            # 08: Mobile Inventory + Bottom Location Sheet (Light)
            ctx_m_light = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
            )
            ctx_m_light.add_init_script(
                "localStorage.setItem('prp-locale', 'en');"
                "localStorage.setItem('prp-theme', 'light');"
                "localStorage.setItem('prp-activity-open', 'false');"
                "localStorage.setItem('prp-rewards-open', 'false');"
            )
            mpl = ctx_m_light.new_page()
            mpl.goto(f"{base_url}/?module=inventory", wait_until="networkidle")
            mpl.wait_for_selector("[data-testid='mobile-location-sheet-btn']", timeout=10000)
            mpl.locator("[data-testid='mobile-location-sheet-btn']").click()
            mpl.wait_for_selector("[data-testid='mobile-container-tree-sheet']", timeout=5000)
            mpl.wait_for_timeout(400)
            mpl.screenshot(path=str(SCREENSHOTS_DIR / "08_mobile_inventory_drawer.png"))
            print("Saved 08_mobile_inventory_drawer.png")
            ctx_m_light.close()

            browser.close()
        return 0
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
        log_fh.close()
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(capture_all())
