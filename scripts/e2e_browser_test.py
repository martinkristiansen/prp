import os
import re
import shutil
import time
import uuid
import json
import sqlite3
import requests
import tempfile
from playwright.sync_api import sync_playwright
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.module_registry import seed_default_space_modules
from app.database import engine, SessionLocal
from app.models import Space, Role, Container, Item, Event
from app.services.identity_service import create_membership_with_identity

CHROME_PATH = (os.getenv("CHROME_PATH") or "").strip() or None
BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
API_URL = os.getenv("API_URL", "http://localhost:5000")
ARTIFACT_DIR = os.getenv("ARTIFACT_DIR") or os.path.join(tempfile.gettempdir(), "prp_e2e_artifacts")
SCREENSHOTS_DIR = os.path.abspath(os.getenv("SCREENSHOTS_DIR", "screenshots"))


def copy_to_artifacts(src_path: str):
    os.makedirs(ARTIFACT_DIR, exist_ok=True)
    filename = os.path.basename(src_path)
    dest_path = os.path.join(ARTIFACT_DIR, filename)
    shutil.copy2(src_path, dest_path)
    print(f"  [Evidence] Copied to artifact directory: {dest_path}")
    return dest_path


def setup_clean_qa_space() -> uuid.UUID:
    """Creates a clean, isolated Space with OWNER role and initialized user."""
    clean_space_id = uuid.uuid4()
    with SessionLocal() as session:
        space = Space(id=clean_space_id, name="Clean QA Space")
        session.add(space)
        session.flush()

        owner_role = Role(id=uuid.uuid4(), space_id=space.id, name="OWNER")
        member_role = Role(id=uuid.uuid4(), space_id=space.id, name="MEMBER")
        viewer_role = Role(id=uuid.uuid4(), space_id=space.id, name="VIEWER")
        session.add_all([owner_role, member_role, viewer_role])
        session.flush()

        create_membership_with_identity(
            session=session,
            space_id=space.id,
            role_id=owner_role.id,
            subject_id="dev-owner",
            email="dev@prp.local",
            identity_provider="dev-local",
            display_name="Owner",
        )
        seed_default_space_modules(session, space.id)
        session.commit()
    print(f"[Setup] Created clean isolated Space {clean_space_id} with initialized owner.")
    return clean_space_id


def run_negative_tests(space_id: uuid.UUID):
    print("\n=== Running Negative Cases & Security Invariant Tests ===")
    headers = {
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # 1. Invalid input: Empty container name
    res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers",
        headers=headers,
        json={"name": "   ", "container_type": "LOCATION"},
    )
    assert res.status_code in (400, 422), f"Expected 400/422 for empty name, got {res.status_code}"
    print("  [Pass] Negative 1: Rejected whitespace-only container name (HTTP 400/422)")

    # Create a valid test container for payload testing
    c1_res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers",
        headers=headers,
        json={"name": "Bin Alpha", "code": "DUP-CODE-01", "container_type": "BOX"},
    )
    assert c1_res.status_code == 201
    root_c = c1_res.json()
    valid_c_id = root_c["id"]

    # 2. Invalid input: Negative item quantity
    res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers/{valid_c_id}/items",
        headers=headers,
        json={"name": "Negative Test", "quantity": -5.0},
    )
    assert res.status_code in (400, 422), f"Expected 400/422 for negative quantity, got {res.status_code}"
    print("  [Pass] Negative 2: Rejected negative item quantity (HTTP 400/422)")

    # 3. Invalid input: Invalid item status
    res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers/{valid_c_id}/items",
        headers=headers,
        json={"name": "Bad Status", "status": "NONEXISTENT_STATUS"},
    )
    assert res.status_code in (400, 422), f"Expected 400/422 for bad status, got {res.status_code}"
    print("  [Pass] Negative 3: Rejected invalid item status enum (HTTP 400/422)")

    # 4. Duplicate container code in same space
    c2_res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers",
        headers=headers,
        json={"name": "Bin Beta", "code": "DUP-CODE-01", "container_type": "BOX"},
    )
    assert c2_res.status_code == 409, f"Expected 409 Conflict for duplicate code, got {c2_res.status_code}"
    print("  [Pass] Negative 4: Enforced unique container code within space (HTTP 409 Conflict)")

    # 5. Circular hierarchy via API
    child_res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers",
        headers=headers,
        json={"name": "Child Bin", "parent_id": root_c["id"], "container_type": "BOX"},
    )
    assert child_res.status_code == 201
    child_c = child_res.json()

    # Move root_c into child_c -> Cycle!
    cycle_res = requests.patch(
        f"{API_URL}/api/spaces/{space_id}/containers/{root_c['id']}",
        headers=headers,
        json={"parent_id": child_c["id"]},
    )
    assert cycle_res.status_code == 400, f"Expected 400 for cycle, got {cycle_res.status_code}"
    assert "cycle" in cycle_res.text.lower() or "descendant" in cycle_res.text.lower()
    print("  [Pass] Negative 5: Enforced cycle prevention in container hierarchy API (HTTP 400)")

    # 6. Cross-Space Access Protection
    other_space_id = uuid.uuid4()
    with SessionLocal() as session:
        other_space = Space(id=other_space_id, name="Other Space")
        session.add(other_space)
        session.commit()

    cross_res = requests.get(
        f"{API_URL}/api/spaces/{other_space_id}/containers/{root_c['id']}",
        headers=headers,
    )
    assert cross_res.status_code in (401, 403, 404), f"Expected rejection for cross-space access, got {cross_res.status_code}"
    print("  [Pass] Negative 6: Enforced cross-space isolation boundary (HTTP 401/403/404)")

    # 7. SSRF / Unsafe Endpoint Protection on HA Importer
    ssrf_res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/integrations/homeassistant/import",
        headers=headers,
        json={"ha_url": "http://169.254.169.254/latest/meta-data", "ha_token": "token"},
    )
    assert ssrf_res.status_code == 400
    print("  [Pass] Negative 7: Blocked SSRF link-local cloud metadata endpoint (HTTP 400)")

    # 8. Unauthorized / Insufficient Capability Access
    with SessionLocal() as session:
        viewer_role = session.execute(
            select(Role).where(Role.space_id == space_id, Role.name == "VIEWER")
        ).scalar_one()
        _, viewer_mem, _ = create_membership_with_identity(
            session=session,
            space_id=space_id,
            role_id=viewer_role.id,
            subject_id="test-viewer-neg",
            email="viewer_neg@prp.local",
            identity_provider="dev-local",
            display_name="Viewer",
        )
        session.commit()
        viewer_id_str = str(viewer_mem.id)

    unauth_res = requests.post(
        f"{API_URL}/api/spaces/{space_id}/containers",
        headers={**headers, "Remote-User": viewer_id_str},
        json={"name": "Forbidden Box", "container_type": "BOX"},
    )
    assert unauth_res.status_code == 403, f"Expected 403 Forbidden for viewer write attempt, got {unauth_res.status_code}"
    print("  [Pass] Negative 8: Enforced RBAC capability restriction (HTTP 403 Forbidden)")

    print("=== All Negative & Security Invariant Tests Passed! ===\n")


def run_backup_and_restore_test():
    print("=== Running Local SQLite File Copy Test on Disposable Data ===")
    print("  [Notice] This verifies basic file-copy mechanics for local SQLite development.")
    print("  [Notice] Production PostgreSQL backup/restore must be verified separately via pg_dump/pg_restore.")
    disposable_db = "disposable_test_backup.db"
    backup_file = "disposable_test_backup.bak"

    if os.path.exists(disposable_db):
        os.remove(disposable_db)
    if os.path.exists(backup_file):
        os.remove(backup_file)

    conn = sqlite3.connect(disposable_db)
    cur = conn.cursor()
    cur.execute("CREATE TABLE items (id TEXT PRIMARY KEY, name TEXT, quantity REAL);")
    cur.execute("INSERT INTO items VALUES ('item-1', 'Backup Sensor', 10.0);")
    cur.execute("INSERT INTO items VALUES ('item-2', 'Backup Cable', 5.0);")
    conn.commit()
    conn.close()

    # Step 1: Create backup
    shutil.copy2(disposable_db, backup_file)
    print("  [Backup] Created backup of disposable database.")

    # Step 2: Destructive operation (simulate data corruption/loss)
    conn = sqlite3.connect(disposable_db)
    cur = conn.cursor()
    cur.execute("DELETE FROM items;")
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM items;")
    assert cur.fetchone()[0] == 0, "Items must be deleted for test"
    conn.close()
    print("  [Simulation] Data deleted from active database.")

    # Step 3: Restore from backup
    shutil.copy2(backup_file, disposable_db)
    conn = sqlite3.connect(disposable_db)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), name FROM items WHERE id='item-1';")
    count, name = cur.fetchone()
    assert count == 1 and name == 'Backup Sensor'
    cur.execute("SELECT COUNT(*) FROM items;")
    assert cur.fetchone()[0] == 2
    conn.close()
    print("  [Restore] Successfully restored database from backup with 100% data integrity verified.")

    # Cleanup
    if os.path.exists(disposable_db):
        os.remove(disposable_db)
    if os.path.exists(backup_file):
        os.remove(backup_file)
    print("=== Backup & Restore Verification Completed! ===\n")


def verify_event_immutability_and_history(space_id: uuid.UUID):
    print("=== Verifying Event History & Immutability Guarantees ===")
    with SessionLocal() as session:
        events = session.execute(
            select(Event).where(Event.space_id == space_id).order_by(Event.timestamp)
        ).scalars().all()

        assert len(events) >= 5, f"Expected at least 5 audit events, got {len(events)}"
        event_types = [e.event_type for e in events]
        print(f"  [Events] Found {len(events)} events: {event_types}")

        assert "CONTAINER_CREATED" in event_types, "CONTAINER_CREATED must be recorded"
        assert "ITEM_CREATED" in event_types, "ITEM_CREATED must be recorded"
        assert "ITEM_UPDATED" in event_types, "ITEM_UPDATED must be recorded"
        assert "CONTAINER_MOVED" in event_types, "CONTAINER_MOVED must be recorded"
        assert "ITEM_MOVED" in event_types, "ITEM_MOVED must be recorded"

        # Verify all events have actor_id and non-empty payload
        for e in events:
            assert e.actor_id is not None
            assert e.payload is not None and isinstance(e.payload, dict)

        # Invariant: Verify event immutability trigger blocks UPDATE and DELETE
        first_event = events[0]
        target_id = first_event.id.hex if hasattr(first_event.id, "hex") else str(first_event.id)
        try:
            session.execute(
                text("UPDATE events SET event_type='TAMPERED' WHERE id=:id"),
                {"id": target_id}
            )
            session.commit()
            raise AssertionError("FATAL: Event UPDATE succeeded! Trigger failed to enforce immutability!")
        except Exception as exc:
            session.rollback()
            assert "PRP Invariant Violation" in str(exc) or "Events are append-only" in str(exc) or "ABORT" in str(exc)
            print("  [Pass] Event immutability trigger successfully BLOCKED attempt to UPDATE event.")

        try:
            session.execute(
                text("DELETE FROM events WHERE id=:id"),
                {"id": target_id}
            )
            session.commit()
            raise AssertionError("FATAL: Event DELETE succeeded! Trigger failed to enforce immutability!")
        except Exception as exc:
            session.rollback()
            assert "PRP Invariant Violation" in str(exc) or "Events are append-only" in str(exc) or "ABORT" in str(exc)
            print("  [Pass] Event immutability trigger successfully BLOCKED attempt to DELETE event.")

    print("=== Event Immutability & History Verified! ===\n")


def run_e2e_journey():
    clean_space_id = setup_clean_qa_space()
    journey_url = f"{BASE_URL}/?space_id={clean_space_id}&module=inventory"

    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

    with sync_playwright() as p:
        launch_kwargs = {"headless": True}
        if CHROME_PATH and os.path.isfile(CHROME_PATH):
            launch_kwargs["executable_path"] = CHROME_PATH
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        context.add_init_script("localStorage.setItem('prp-locale', 'en');")
        page = context.new_page()

        # Step 1: Open clean space
        print(f"Step 1: Navigating to {journey_url}...")
        page.goto(journey_url, wait_until="networkidle")
        page.wait_for_selector("header")
        time.sleep(1)
        s1 = os.path.join(SCREENSHOTS_DIR, "01_initial_dashboard.png")
        page.screenshot(path=s1)
        copy_to_artifacts(s1)

        # Step 2: Create Root Container "Garage" (type LOCATION)
        print("Step 2: Creating Root Container 'Garage' (type LOCATION)...")
        page.locator("aside button", has_text="New Root").click()
        page.wait_for_selector("text=New Container")
        page.fill("input[placeholder*='Living Room']", "Garage")
        page.select_option("form select", value="LOCATION")
        page.fill("textarea[placeholder*='Notes']", "Main automotive and tool storage workshop")
        page.locator("div.fixed form button[type='submit']").click()

        page.wait_for_selector("aside span.truncate:has-text('Garage')", timeout=10000)
        time.sleep(1)
        s2 = os.path.join(SCREENSHOTS_DIR, "02_garage_created.png")
        page.screenshot(path=s2)
        copy_to_artifacts(s2)

        # Step 3: Select Garage & Create Sub-container "Shelf" (type FURNITURE)
        print("Step 3: Creating Sub-container 'Shelf' in 'Garage'...")
        page.locator("aside span.truncate:has-text('Garage')").first.click()
        time.sleep(0.5)
        page.locator("main button", has_text="Add Sub-container").click()
        page.wait_for_selector("text=Add Sub-container to \"Garage\"")
        page.fill("input[placeholder*='Living Room']", "Shelf")
        page.select_option("form select", value="FURNITURE")
        page.fill("textarea[placeholder*='Notes']", "Heavy-duty steel workshop shelving unit")
        page.locator("div.fixed form button[type='submit']").click()

        page.wait_for_selector("aside span.truncate:has-text('Shelf')", timeout=10000)
        time.sleep(1)
        s3 = os.path.join(SCREENSHOTS_DIR, "03_shelf_created.png")
        page.screenshot(path=s3)
        copy_to_artifacts(s3)

        # Step 4: Select Shelf & Create Sub-container "Box" (type CONTAINER, code "BOX-01")
        print("Step 4: Creating Sub-container 'Box' in 'Shelf'...")
        page.locator("aside span.truncate:has-text('Shelf')").first.click()
        time.sleep(0.5)
        page.locator("main button", has_text="Add Sub-container").click()
        page.wait_for_selector("text=Add Sub-container to \"Shelf\"")
        page.fill("input[placeholder*='Living Room']", "Box")
        page.select_option("form select", value="CONTAINER")
        page.fill("input[placeholder*='QR-BOX']", "BOX-01")
        page.fill("textarea[placeholder*='Notes']", "Plastic parts organizer bin #1")
        page.locator("div.fixed form button[type='submit']").click()

        page.wait_for_selector("aside span.truncate:has-text('Box')", timeout=10000)
        time.sleep(1)
        s4 = os.path.join(SCREENSHOTS_DIR, "04_box_created.png")
        page.screenshot(path=s4)
        copy_to_artifacts(s4)

        # Step 5: Select Box & Register Item "Multimeter"
        print("Step 5: Registering item 'Multimeter' in 'Box'...")
        page.locator("aside span.truncate:has-text('Box')").first.click()
        time.sleep(0.5)
        page.locator("button:has-text('Add First Item'), main button:has-text('Add Item')").first.click()
        page.wait_for_selector("text=Add Item to \"Box\"")
        page.fill("input[placeholder*='Wireless Mouse']", "Multimeter")
        page.locator("[data-testid='toggle-advanced-properties']").click()
        page.fill("#quick-capture-quantity", "1")
        page.fill("#quick-capture-unit", "pcs")
        page.select_option("#quick-capture-status", value="AVAILABLE")
        page.fill("#quick-capture-tags", "tools, electrical, test")
        page.locator("[data-testid='quick-capture-mode-json']").click()
        page.fill("#quick-capture-metadata", '{"brand": "Fluke", "model": "115"}')
        page.locator("div.fixed form button[type='submit']").click()

        page.wait_for_selector("text=Multimeter", timeout=10000)
        time.sleep(1)
        s5 = os.path.join(SCREENSHOTS_DIR, "05_multimeter_registered.png")
        page.screenshot(path=s5)
        copy_to_artifacts(s5)

        # Step 6: Edit Item Properties
        print("Step 6: Editing item properties...")
        page.locator("button[aria-label='Edit Multimeter']").click()
        page.wait_for_selector("text=Edit Item Properties")
        page.fill("#edit-item-name", "Fluke 115 True-RMS Multimeter")
        page.fill("#edit-item-quantity", "2")
        page.select_option("#edit-item-status", value="IN_USE")
        page.fill("#edit-item-tags", "tools, electrical, test, calibrated")
        page.locator("[data-testid='edit-item-mode-json']").click()
        page.fill("#edit-item-metadata", '{"brand": "Fluke", "model": "115", "calibrated": "2026-10-01"}')
        page.locator("div.fixed form button[type='submit']").click()

        page.wait_for_selector("text=Fluke 115 True-RMS Multimeter", timeout=10000)
        time.sleep(1)
        s6 = os.path.join(SCREENSHOTS_DIR, "06_multimeter_properties_edited.png")
        page.screenshot(path=s6)
        copy_to_artifacts(s6)

        # Step 7: Test Circular Move Prevention on Container
        print("Step 7: Testing circular move prevention...")
        page.locator("aside span.truncate:has-text('Garage')").first.click()
        time.sleep(0.5)
        page.locator("button[title='Move container to another parent or root']").click()
        page.wait_for_selector("[role='dialog']:has-text('Garage')")

        page.locator("[data-testid='toggle-show-all-targets']").click()
        disabled_options = page.locator("[data-testid^='incompatible-target-'][aria-disabled='true']")
        assert disabled_options.count() >= 2, "Descendants must be disabled for Garage!"
        disabled_texts = [disabled_options.nth(i).inner_text() for i in range(disabled_options.count())]
        assert any("Shelf" in t for t in disabled_texts), "Shelf option must be disabled!"
        assert any("Box" in t for t in disabled_texts), "Box option must be disabled!"
        print(f"SUCCESS: Circular move targets are strictly disabled: {disabled_texts}")

        s7 = os.path.join(SCREENSHOTS_DIR, "07_circular_move_prevented.png")
        page.screenshot(path=s7)
        copy_to_artifacts(s7)

        page.locator("[role='dialog'] button:has-text('Cancel'), [role='dialog'] button:has-text('Avbryt')").first.click()
        time.sleep(0.5)

        # Step 8: Move Container within hierarchy (Move Box directly to Garage)
        print("Step 8: Moving container 'Box' directly to 'Garage'...")
        page.locator("aside span.truncate:has-text('Box')").first.click()
        time.sleep(0.5)
        page.locator("button[title='Move container to another parent or root']").click()
        page.wait_for_selector("[role='dialog']:has-text('Box')")

        garage_target = page.locator("button[data-testid^='placement-target-']").filter(
            has=page.locator("span.font-semibold", has_text=re.compile(r"^Garage$"))
        ).first
        garage_target.click()

        page.locator("div.fixed form button[type='submit']").click()
        time.sleep(1.5)
        s8 = os.path.join(SCREENSHOTS_DIR, "08_box_moved_to_garage.png")
        page.screenshot(path=s8)
        copy_to_artifacts(s8)

        # Step 9: Move Item between containers (Move Multimeter to Shelf)
        print("Step 9: Moving item 'Fluke 115 True-RMS Multimeter' to 'Shelf'...")
        page.locator("aside span.truncate:has-text('Box')").first.click()
        time.sleep(0.5)
        page.locator("button[aria-label='Move Fluke 115 True-RMS Multimeter']").click()
        page.wait_for_selector("[role='dialog']")

        page.locator("button[data-testid^='placement-target-']:has-text('Shelf')").first.click()

        page.locator("div.fixed form button[type='submit']").click()
        time.sleep(1.5)

        # Navigate to Shelf and verify Multimeter is present
        page.locator("aside span.truncate:has-text('Shelf')").first.click()
        page.wait_for_selector("text=Fluke 115 True-RMS Multimeter", timeout=10000)
        time.sleep(1)
        s9 = os.path.join(SCREENSHOTS_DIR, "09_multimeter_moved_to_shelf.png")
        page.screenshot(path=s9)
        copy_to_artifacts(s9)

        # Step 10: Global Search & Location Path Verification
        print("Step 10: Testing Global Search for 'Multimeter'...")
        page.locator("header button[title*='Global search']").click()
        page.wait_for_selector("input[placeholder*='Search items by name']")
        page.fill("input[placeholder*='Search items by name']", "Multimeter")
        page.wait_for_selector("text=Garage > Shelf", timeout=10000)
        print("SUCCESS: Returned path 'Garage > Shelf' verified in global search!")

        s10 = os.path.join(SCREENSHOTS_DIR, "10_global_search_path_verified.png")
        page.screenshot(path=s10)
        copy_to_artifacts(s10)

        # Step 11: Jump to Item via Search Result
        print("Step 11: Clicking search result to jump and highlight...")
        page.locator(".divide-y > div:has-text('Garage > Shelf')").first.click()
        time.sleep(1)
        page.wait_for_selector("text=Match")
        s11 = os.path.join(SCREENSHOTS_DIR, "11_search_jump_and_highlight.png")
        page.screenshot(path=s11)
        copy_to_artifacts(s11)

        # Step 12: Page Reload & Persistence Verification
        print("Step 12: Refreshing page to verify data persistence across reloads...")
        page.reload(wait_until="networkidle")
        page.wait_for_selector("header")
        time.sleep(1)
        page.wait_for_selector("aside span.truncate:has-text('Garage')")
        page.wait_for_selector("aside span.truncate:has-text('Shelf')")
        page.wait_for_selector("aside span.truncate:has-text('Box')")
        page.locator("aside span.truncate:has-text('Shelf')").first.click()
        page.wait_for_selector("text=Fluke 115 True-RMS Multimeter")
        s12 = os.path.join(SCREENSHOTS_DIR, "12_page_reload_persistence_verified.png")
        page.screenshot(path=s12)
        copy_to_artifacts(s12)
        print("SUCCESS: Full inventory hierarchy and items verified after page refresh!")

        browser.close()
        print("=== Complete Browser E2E Journey Passed with 100% Success! ===\n")

    # Step 13: Run negative tests on this space
    run_negative_tests(clean_space_id)

    # Step 14: Verify event history and immutability triggers
    verify_event_immutability_and_history(clean_space_id)

    # Step 15: Run backup and restore validation
    run_backup_and_restore_test()

    print(f"=== ALL ACCEPTANCE CRITERIA AND INVARIANTS VALIDATED FOR SPACE {clean_space_id} ===")


if __name__ == "__main__":
    run_e2e_journey()
