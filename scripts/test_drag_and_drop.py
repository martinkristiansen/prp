import os
import shutil
import time
import uuid
import tempfile
from playwright.sync_api import sync_playwright
from sqlalchemy import select

import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models import Space, Role, Container, Item, Event
from app.services.identity_service import create_membership_with_identity

CHROME_PATH = (os.getenv("CHROME_PATH") or "").strip() or None
BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
API_URL = os.getenv("API_URL", "http://localhost:5000")
ARTIFACT_DIR = os.getenv("ARTIFACT_DIR") or os.path.join(tempfile.gettempdir(), "prp_dnd_artifacts")
SCREENSHOTS_DIR = os.path.abspath(os.getenv("SCREENSHOTS_DIR", "screenshots"))


def copy_to_artifacts(src_path: str):
    os.makedirs(ARTIFACT_DIR, exist_ok=True)
    filename = os.path.basename(src_path)
    dest_path = os.path.join(ARTIFACT_DIR, filename)
    shutil.copy2(src_path, dest_path)
    print(f"  [Evidence] Saved to artifacts: {dest_path}")
    return dest_path


def setup_test_space():
    space_id = uuid.uuid4()
    with SessionLocal() as session:
        space = Space(id=space_id, name="DnD Test Space")
        session.add(space)
        session.flush()

        owner_role = Role(id=uuid.uuid4(), space_id=space.id, name="OWNER")
        session.add(owner_role)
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

        # Create hierarchy:
        # Warehouse (Location)
        #   -> Shelf A (Furniture)
        #        -> Bin 1 (Container)
        #   -> Shelf B (Furniture)
        wh = Container(id=uuid.uuid4(), space_id=space_id, name="Warehouse", container_type="LOCATION")
        shelf_a = Container(id=uuid.uuid4(), space_id=space_id, parent_id=wh.id, name="Shelf A", container_type="FURNITURE")
        bin_1 = Container(id=uuid.uuid4(), space_id=space_id, parent_id=shelf_a.id, name="Bin 1", container_type="CONTAINER")
        shelf_b = Container(id=uuid.uuid4(), space_id=space_id, parent_id=wh.id, name="Shelf B", container_type="FURNITURE")
        session.add_all([wh, shelf_a, bin_1, shelf_b])
        session.flush()

        # Create Items
        item_drill = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=shelf_a.id,
            name="Cordless Drill",
            quantity=1.0,
            unit="pcs",
            status="AVAILABLE",
            tags=["tools", "power"],
            item_metadata={"voltage": "18V"},
        )
        item_meter = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=bin_1.id,
            name="Digital Multimeter",
            quantity=1.0,
            unit="pcs",
            status="AVAILABLE",
            tags=["test", "electronics"],
            item_metadata={"brand": "Fluke"},
        )
        session.add_all([item_drill, item_meter])
        wh_id = str(wh.id)
        shelf_a_id = str(shelf_a.id)
        bin_1_id = str(bin_1.id)
        shelf_b_id = str(shelf_b.id)
        drill_id = str(item_drill.id)
        meter_id = str(item_meter.id)
        session.commit()

    print(f"[Setup] Created test space {space_id} with Warehouse, Shelf A, Bin 1, Shelf B, Drill, and Multimeter.")
    return space_id, wh_id, shelf_a_id, bin_1_id, shelf_b_id, drill_id, meter_id


def run_dnd_tests():
    space_id, wh_id, shelf_a_id, bin_1_id, shelf_b_id, drill_id, meter_id = setup_test_space()
    test_url = f"{BASE_URL}/?space_id={space_id}"

    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

    with sync_playwright() as p:
        launch_kwargs = {"headless": True}
        if CHROME_PATH and os.path.isfile(CHROME_PATH):
            launch_kwargs["executable_path"] = CHROME_PATH
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("console", lambda msg: print("CONSOLE:", msg.type, msg.text, flush=True))
        page.on("pageerror", lambda err: print("PAGE ERROR:", err, flush=True))

        print(f"Navigating to {test_url}...", flush=True)
        page.goto(test_url, wait_until="domcontentloaded")
        page.wait_for_selector("header")
        time.sleep(0.5)

        # 1. Initial State Screenshot
        s1 = os.path.join(SCREENSHOTS_DIR, "dnd_01_initial_dashboard.png")
        page.screenshot(path=s1)
        copy_to_artifacts(s1)

        # Select Shelf A to view items and sub-containers
        print("Selecting 'Shelf A'...", flush=True)
        page.locator("aside span.truncate:has-text('Shelf A')").first.click()
        page.wait_for_selector(f"[data-testid='item-row-{drill_id}']")
        page.wait_for_selector(f"[data-testid='subcontainer-card-{bin_1_id}']")

        # 2. Test DnD Move Item -> Sub-container card
        print("Test 1: Dragging 'Cordless Drill' onto 'Bin 1' subcontainer card...", flush=True)
        source_item = page.locator(f"[data-testid='item-row-{drill_id}']")
        target_subcontainer = page.locator(f"[data-testid='subcontainer-card-{bin_1_id}']")

        source_item.drag_to(target_subcontainer)
        page.wait_for_selector("text=Moved \"Cordless Drill\" to \"Bin 1\"")
        time.sleep(0.3)

        s2 = os.path.join(SCREENSHOTS_DIR, "dnd_02_item_moved_to_subcontainer.png")
        page.screenshot(path=s2)
        copy_to_artifacts(s2)

        with SessionLocal() as session:
            drill_row = session.execute(select(Item).where(Item.id == uuid.UUID(drill_id))).scalar_one()
            assert str(drill_row.container_id) == bin_1_id, f"Expected Drill in Bin 1 ({bin_1_id}), got {drill_row.container_id}"
            print("  [Pass] Test 1: 'Cordless Drill' successfully moved to 'Bin 1' via card drop!", flush=True)

        # 3. Test DnD Move Item -> Sidebar Tree Node
        print("Selecting 'Bin 1'...", flush=True)
        page.locator(f"[data-testid='subcontainer-card-{bin_1_id}']").first.click()
        page.wait_for_selector(f"[data-testid='item-row-{meter_id}']")

        source_meter = page.locator(f"[data-testid='item-row-{meter_id}']")
        target_tree_shelf_b = page.locator(f"[data-testid='tree-node-{shelf_b_id}']")

        print("Test 2: Dragging 'Digital Multimeter' from items list to 'Shelf B' tree node...", flush=True)
        source_meter.drag_to(target_tree_shelf_b)
        page.wait_for_selector("text=Moved \"Digital Multimeter\" to \"Shelf B\"")
        time.sleep(0.3)

        s3 = os.path.join(SCREENSHOTS_DIR, "dnd_03_item_moved_to_tree_node.png")
        page.screenshot(path=s3)
        copy_to_artifacts(s3)

        with SessionLocal() as session:
            meter_row = session.execute(select(Item).where(Item.id == uuid.UUID(meter_id))).scalar_one()
            assert str(meter_row.container_id) == shelf_b_id, f"Expected Multimeter in Shelf B ({shelf_b_id}), got {meter_row.container_id}"
            print("  [Pass] Test 2: 'Digital Multimeter' successfully moved to 'Shelf B' via sidebar tree drop!", flush=True)

        # 4. Test DnD Move Container -> Another Container (Tree Node to Tree Node)
        print("Test 3: Dragging 'Bin 1' tree node onto 'Shelf B' tree node...", flush=True)
        tree_bin_1 = page.locator(f"[data-testid='tree-node-{bin_1_id}']")
        tree_shelf_b = page.locator(f"[data-testid='tree-node-{shelf_b_id}']")

        tree_bin_1.drag_to(tree_shelf_b)
        page.wait_for_selector("text=Moved \"Bin 1\" to Shelf B")
        time.sleep(0.3)

        s4 = os.path.join(SCREENSHOTS_DIR, "dnd_04_container_moved_to_container.png")
        page.screenshot(path=s4)
        copy_to_artifacts(s4)

        with SessionLocal() as session:
            bin_row = session.execute(select(Container).where(Container.id == uuid.UUID(bin_1_id))).scalar_one()
            assert str(bin_row.parent_id) == shelf_b_id, f"Expected Bin 1 parent to be Shelf B ({shelf_b_id}), got {bin_row.parent_id}"
            print("  [Pass] Test 3: 'Bin 1' successfully moved under 'Shelf B' via tree node drop!", flush=True)

        # 5. Test Circular Move Prevention via DnD (Dragging 'Warehouse' onto descendant 'Shelf A')
        print("Test 4: Testing circular move prevention by dragging 'Warehouse' onto descendant 'Shelf A'...", flush=True)
        tree_wh = page.locator(f"[data-testid='tree-node-{wh_id}']")
        tree_shelf_a = page.locator(f"[data-testid='tree-node-{shelf_a_id}']")
        tree_wh.drag_to(tree_shelf_a)
        page.wait_for_selector("text=Circular reference")
        time.sleep(0.3)

        with SessionLocal() as session:
            wh_row = session.execute(select(Container).where(Container.id == uuid.UUID(wh_id))).scalar_one()
            assert wh_row.parent_id is None, "Warehouse parent_id must remain None after rejected circular drop!"
            print("  [Pass] Test 4: Circular drop onto descendant was properly blocked!", flush=True)

        # 6. Test DnD Move Container -> Top-Level Root Drop Zone
        print("Test 5: Dragging nested container 'Shelf B' to Top-Level Root drop zone...", flush=True)
        tree_shelf_b = page.locator(f"[data-testid='tree-node-{shelf_b_id}']")
        root_drop_zone = page.locator("[data-testid='root-drop-zone']")
        tree_shelf_b.drag_to(root_drop_zone)
        page.wait_for_selector("text=Moved \"Shelf B\" to Top-level Root")
        time.sleep(0.3)

        s5 = os.path.join(SCREENSHOTS_DIR, "dnd_05_container_moved_to_root.png")
        page.screenshot(path=s5)
        copy_to_artifacts(s5)

        with SessionLocal() as session:
            shelf_b_row = session.execute(select(Container).where(Container.id == uuid.UUID(shelf_b_id))).scalar_one()
            assert shelf_b_row.parent_id is None, f"Expected Shelf B to have parent_id=None, got {shelf_b_row.parent_id}"
            print("  [Pass] Test 5: 'Shelf B' successfully moved to Top-Level Root via root drop zone!", flush=True)

        # 7. Verify audit events emitted
        with SessionLocal() as session:
            events = session.execute(
                select(Event).where(Event.space_id == space_id).order_by(Event.timestamp)
            ).scalars().all()
            event_types = [e.event_type for e in events]
            print(f"Audit events recorded: {event_types}", flush=True)
            assert "ITEM_MOVED" in event_types, "ITEM_MOVED must be recorded"
            assert "CONTAINER_MOVED" in event_types, "CONTAINER_MOVED must be recorded"
            assert event_types.count("ITEM_MOVED") >= 2, f"Expected at least 2 ITEM_MOVED, got {event_types.count('ITEM_MOVED')}"
            assert event_types.count("CONTAINER_MOVED") >= 2, f"Expected at least 2 CONTAINER_MOVED, got {event_types.count('CONTAINER_MOVED')}"
            print("  [Pass] Test 6: Verified CONTAINER_MOVED and ITEM_MOVED events in append-only audit log!", flush=True)

        browser.close()
        print("\n=== ALL DRAG AND DROP E2E TESTS PASSED SUCCESSFULLY! ===", flush=True)


if __name__ == "__main__":
    run_dnd_tests()
