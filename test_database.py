import json
import re
import sqlite3
from datetime import date, timedelta
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from algorithms.receipt_scanner import extract_receipt_fields
from database.db import get_db


def test_database_seeds_and_preserves_data(app, client):
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3
        assert db.execute("SELECT COUNT(*) FROM groups").fetchone()[0] == 1
        db.execute("INSERT INTO users(name) VALUES (?)", ("Riya",))
        db.commit()
        database_path = app.config["DATABASE"]

    from app import create_app

    restarted = create_app({"TESTING": True, "DATABASE": database_path})
    with restarted.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users WHERE name='Riya'").fetchone()[0] == 1
        assert get_db().execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 1


def test_remove_user(client):
    response = client.post("/users", data={"name": "Temporary Person"}, follow_redirects=True)
    assert response.status_code == 200
    with client.application.app_context():
        db = get_db()
        user_id = db.execute(
            "SELECT id FROM users WHERE name=?",
            ("Temporary Person",),
        ).fetchone()["id"]

    response = client.post(
        f"/users/{user_id}/remove",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Temporary Person was removed" in response.data
    with client.application.app_context():
        assert get_db().execute(
            "SELECT COUNT(*) FROM users WHERE id=?",
            (user_id,),
        ).fetchone()[0] == 0


def test_add_new_member_from_group_details(client):
    with client.application.app_context():
        group_id = get_db().execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]

    page = client.get(f"/groups/{group_id}")
    assert b"Or add a new person" in page.data

    response = client.post(
        f"/groups/{group_id}/members",
        data={"name": "New Group Person"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"was created and added to the group" in response.data
    with client.application.app_context():
        db = get_db()
        user = db.execute(
            "SELECT id FROM users WHERE name=?",
            ("New Group Person",),
        ).fetchone()
        assert user is not None
        assert db.execute(
            "SELECT COUNT(*) FROM group_members WHERE group_id=? AND user_id=?",
            (group_id, user["id"]),
        ).fetchone()[0] == 1


def test_delete_group_removes_its_data(client, app, seeded_people):
    with app.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]
        db.execute(
            "INSERT INTO settlements(group_id, payer_id, payee_id, amount_paise) VALUES (?, ?, ?, ?)",
            (group_id, seeded_people["Aarav"], seeded_people["Mira"], 100),
        )
        db.commit()

    page = client.get(f"/groups/{group_id}")
    assert b"Delete group" in page.data
    response = client.post(f"/groups/{group_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert b"and its group data were deleted" in response.data
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM groups WHERE id=?", (group_id,)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM expenses WHERE group_id=?", (group_id,)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM settlements WHERE group_id=?", (group_id,)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM budgets WHERE group_id=?", (group_id,)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM group_members WHERE group_id=?", (group_id,)).fetchone()[0] == 0


def test_in_app_payment_reminder_can_be_scheduled_and_dismissed(client, app, seeded_people):
    with app.app_context():
        group_id = get_db().execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]

    due_date = (date.today() + timedelta(days=2)).isoformat()
    invalid_response = client.post(
        f"/groups/{group_id}/reminders",
        data={"user_id": str(seeded_people["Mira"]), "due_date": due_date},
        follow_redirects=True,
    )
    assert b"Choose a member who currently owes this group" in invalid_response.data

    response = client.post(
        f"/groups/{group_id}/reminders",
        data={"user_id": str(seeded_people["Aarav"]), "due_date": due_date, "note": "Dinner share"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"In-app payment reminder scheduled" in response.data

    with app.app_context():
        db = get_db()
        reminder_id = db.execute(
            "SELECT id FROM payment_reminders WHERE group_id=?",
            (group_id,),
        ).fetchone()["id"]
    dashboard = client.get("/")
    assert b"Payment reminders" in dashboard.data
    assert b"Dinner share" in dashboard.data

    response = client.post(
        f"/groups/{group_id}/reminders/{reminder_id}/dismiss",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Payment reminder marked as done" in response.data
    with app.app_context():
        assert get_db().execute(
            "SELECT is_dismissed FROM payment_reminders WHERE id=?",
            (reminder_id,),
        ).fetchone()["is_dismissed"] == 1


def test_receipt_ocr_extracts_shop_and_labeled_total():
    result = extract_receipt_fields(
        "Saffron House\nSubtotal Rs. 1,000.00\nTotal items 3\n"
        "Tax Rs. 50.00\nGrand Total Rs. 1,050.00"
    )
    assert result["suggested_title"] == "Saffron House"
    assert result["suggested_amount"] == "1050.00"
    assert extract_receipt_fields("Cafe\nTotal items 3")["suggested_amount"] is None


def test_receipt_scan_endpoint_returns_local_ocr_suggestions(client):
    image = BytesIO()
    Image.new("RGB", (20, 20), "white").save(image, format="PNG")
    image.seek(0)
    with patch(
        "app.scan_receipt_image",
        return_value={
            "text": "Saffron House\nGrand Total Rs. 1,050.00",
            "suggested_title": "Saffron House",
            "suggested_amount": "1050.00",
        },
    ):
        response = client.post(
            "/groups/1/receipts/scan",
            data={"receipt": (image, "receipt.png")},
            content_type="multipart/form-data",
        )
    assert response.status_code == 200
    assert response.json["suggested_amount"] == "1050.00"


def test_expense_receipt_is_saved_and_viewable(client, app, seeded_people):
    image = BytesIO()
    Image.new("RGB", (20, 20), "white").save(image, format="PNG")
    image.seek(0)
    group_id = 1
    participants = [seeded_people["Aarav"], seeded_people["Mira"]]
    response = client.post(
        f"/groups/{group_id}/expenses/new",
        data={
            "title": "Receipt test",
            "category": "Dining",
            "subtotal": "12.50",
            "tax": "0",
            "discount": "0",
            "payer_id": str(participants[0]),
            "participants": [str(member_id) for member_id in participants],
            "split_method": "equal",
            "receipt": (image, "meal-receipt.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"View receipt" in response.data
    with app.app_context():
        expense_id = get_db().execute(
            "SELECT id FROM expenses WHERE group_id=? AND title=?",
            (group_id, "Receipt test"),
        ).fetchone()["id"]

    receipt = client.get(f"/groups/{group_id}/expenses/{expense_id}/receipt")
    assert receipt.status_code == 200
    assert receipt.mimetype == "image/png"
    assert receipt.data


def test_member_with_expense_history_cannot_be_removed(client, seeded_people):
    with client.application.app_context():
        group_id = get_db().execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]
        member_id = seeded_people["Mira"]

    response = client.post(
        f"/groups/{group_id}/members/{member_id}/remove",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"recorded group activity cannot be removed" in response.data
    with client.application.app_context():
        assert get_db().execute(
            "SELECT COUNT(*) FROM group_members WHERE group_id=? AND user_id=?",
            (group_id, member_id),
        ).fetchone()[0] == 1


def test_clear_payment_updates_history_and_balances(client, app, seeded_people):
    from app import _group_data

    payer_id = seeded_people["Aarav"]
    payee_id = seeded_people["Mira"]
    with app.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]
        original_balances = _group_data(group_id)[3].copy()

    client.post(
        f"/groups/{group_id}/settlements",
        data={"payer_id": str(payer_id), "payee_id": str(payee_id), "amount": "1.00"},
    )
    page = client.get(f"/groups/{group_id}/settlements")
    assert b"Clear payment" in page.data

    with app.app_context():
        db = get_db()
        payment_id = db.execute(
            "SELECT id FROM settlements WHERE group_id=? ORDER BY id DESC LIMIT 1",
            (group_id,),
        ).fetchone()["id"]
        updated_balances = _group_data(group_id)[3]
        assert updated_balances[payer_id] == original_balances[payer_id] + 100
        assert updated_balances[payee_id] == original_balances[payee_id] - 100
        confirmation_form = db.execute(
            "SELECT is_confirmed FROM settlements WHERE id=?",
            (payment_id,),
        ).fetchone()
        assert confirmation_form["is_confirmed"] == 0

    response = client.post(
        f"/groups/{group_id}/settlements/{payment_id}/toggle-confirmation",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Payment marked as confirmed" in response.data
    with app.app_context():
        db = get_db()
        assert db.execute(
            "SELECT is_confirmed FROM settlements WHERE id=?",
            (payment_id,),
        ).fetchone()["is_confirmed"] == 1
        assert _group_data(group_id)[3] == updated_balances

    response = client.post(
        f"/groups/{group_id}/settlements/{payment_id}/toggle-confirmation",
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        db = get_db()
        assert db.execute(
            "SELECT is_confirmed FROM settlements WHERE id=?",
            (payment_id,),
        ).fetchone()["is_confirmed"] == 0

    response = client.post(
        f"/groups/{group_id}/settlements/{payment_id}/delete",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Payment cleared" in response.data
    with app.app_context():
        db = get_db()
        assert db.execute(
            "SELECT COUNT(*) FROM settlements WHERE id=?",
            (payment_id,),
        ).fetchone()[0] == 0
        assert _group_data(group_id)[3] == original_balances


def test_existing_settlement_table_gets_confirmation_column(tmp_path):
    from app import create_app

    database_path = tmp_path / "legacy-settlements.sqlite3"
    with sqlite3.connect(database_path) as db:
        db.execute(
            """CREATE TABLE settlements (
                   id INTEGER PRIMARY KEY,
                   group_id INTEGER NOT NULL,
                   payer_id INTEGER NOT NULL,
                   payee_id INTEGER NOT NULL,
                   amount_paise INTEGER NOT NULL,
                   created_at TEXT NOT NULL DEFAULT (datetime('now')),
                   CHECK(payer_id != payee_id)
               )"""
        )
        db.execute(
            """CREATE TABLE expenses (
                   id INTEGER PRIMARY KEY,
                   group_id INTEGER NOT NULL,
                   title TEXT NOT NULL,
                   category TEXT NOT NULL DEFAULT 'Meals',
                   payer_id INTEGER NOT NULL,
                   amount_paise INTEGER NOT NULL,
                   split_method TEXT NOT NULL,
                   created_at TEXT NOT NULL DEFAULT (datetime('now'))
               )"""
        )

    migrated_app = create_app({
        "TESTING": True,
        "DATABASE": str(database_path),
        "SECRET_KEY": "test-key",
    })
    with migrated_app.app_context():
        db = get_db()
        columns = {row["name"] for row in db.execute("PRAGMA table_info(settlements)")}
        expense_columns = {row["name"] for row in db.execute("PRAGMA table_info(expenses)")}
        assert "is_confirmed" in columns
        assert {"receipt_data", "receipt_mimetype", "receipt_filename"} <= expense_columns


def test_all_main_pages_render(client, seeded_people):
    assert client.get("/").status_code == 200
    dashboard = client.get("/")
    assert b"Smart Splitora tools" in dashboard.data
    assert b"Settlement history" in dashboard.data
    assert client.get("/groups").status_code == 200
    assert client.get("/users").status_code == 200
    with client.application.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups LIMIT 1").fetchone()["id"]
    group_page = client.get(f"/groups/{group_id}")
    assert group_page.status_code == 200
    assert b"Settlement network" in group_page.data
    graph_json = re.search(
        rb'<script type="application/json" id="debt-graph-data">(.*?)</script>',
        group_page.data,
    )
    assert graph_json is not None
    graph_data = json.loads(graph_json.group(1))
    assert len(graph_data["nodes"]) == 3
    assert graph_data["edges"]
    settlement_page = client.get(f"/groups/{group_id}/settlements")
    assert settlement_page.status_code == 200
    assert b"Settlement flow graphs" in settlement_page.data
    plan_graph_json = re.search(
        rb'<script type="application/json" id="settlement-plan-graph-data">(.*?)</script>',
        settlement_page.data,
    )
    assert plan_graph_json is not None
    plan_graph_data = json.loads(plan_graph_json.group(1))
    assert set(plan_graph_data["plans"]) == {"greedy", "optimal"}
    member_ids = {node["id"] for node in plan_graph_data["nodes"]}
    for edges in plan_graph_data["plans"].values():
        assert edges
        assert all(edge["from"] in member_ids and edge["to"] in member_ids for edge in edges)
    assert client.get(f"/groups/{group_id}/analytics").status_code == 200
    assert client.get(f"/groups/{group_id}/expenses/new").status_code == 200


def test_group_creation_with_custom_member_names(client):
    response = client.post("/groups/new", data={
        "name": "Custom table",
        "description": "Names entered during setup",
        "member_mode": "custom",
        "custom_names": "Priya\nRahul, Priya\nArjun",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Your group is ready" in response.data
    with client.application.app_context():
        db = get_db()
        names = [row["name"] for row in db.execute(
            "SELECT u.name FROM users u "
            "JOIN group_members gm ON gm.user_id=u.id "
            "JOIN groups g ON g.id=gm.group_id "
            "WHERE g.name=? ORDER BY u.name",
            ("Custom table",),
        )]
        assert names == ["Arjun", "Priya", "Rahul"]


def test_group_creation_and_custom_expense(client, seeded_people):
    ids = list(seeded_people.values())[:2]
    response = client.post("/groups/new", data={
        "name": "Test table",
        "description": "A test group",
        "members": [str(member_id) for member_id in ids],
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Your group is ready" in response.data
    with client.application.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups WHERE name='Test table'").fetchone()["id"]

    response = client.post(f"/groups/{group_id}/expenses/new", data={
        "title": "Shared lunch",
        "category": "Dining",
        "subtotal": "10.00",
        "tax": "1.00",
        "discount": "0",
        "payer_id": str(ids[0]),
        "participants": [str(ids[0]), str(ids[1])],
        "split_method": "custom",
        f"value_{ids[0]}": "5.50",
        f"value_{ids[1]}": "5.50",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Expense added" in response.data
    with client.application.app_context():
        db = get_db()
        assert db.execute("SELECT amount_paise FROM expenses WHERE group_id=?", (group_id,)).fetchone()[0] == 1100
        assert db.execute(
            """SELECT SUM(s.amount_paise) FROM splits s JOIN expenses e ON e.id=s.expense_id
               WHERE e.group_id=?""", (group_id,)
        ).fetchone()[0] == 1100


def test_invalid_split_does_not_create_expense(client, seeded_people):
    ids = list(seeded_people.values())[:2]
    client.post("/groups/new", data={"name": "Invalid test", "members": list(map(str, ids))})
    with client.application.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups WHERE name='Invalid test'").fetchone()["id"]
    response = client.post(f"/groups/{group_id}/expenses/new", data={
        "title": "Bad split", "subtotal": "10", "tax": "0", "discount": "0",
        "payer_id": str(ids[0]), "participants": list(map(str, ids)),
        "split_method": "custom", f"value_{ids[0]}": "4", f"value_{ids[1]}": "5",
    })
    assert response.status_code == 200
    assert b"add up exactly" in response.data
    with client.application.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM expenses WHERE group_id=?", (group_id,)).fetchone()[0] == 0


def test_percentage_and_item_expense_forms(client, seeded_people):
    ids = list(seeded_people.values())[:2]
    client.post("/groups/new", data={"name": "Split methods", "members": list(map(str, ids))})
    with client.application.app_context():
        db = get_db()
        group_id = db.execute("SELECT id FROM groups WHERE name='Split methods'").fetchone()["id"]

    response = client.post(f"/groups/{group_id}/expenses/new", data={
        "title": "Percentage lunch", "category": "Dining", "subtotal": "10",
        "tax": "0", "discount": "0", "payer_id": str(ids[0]),
        "participants": list(map(str, ids)), "split_method": "percentage",
        f"value_{ids[0]}": "25", f"value_{ids[1]}": "75",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Expense added" in response.data

    response = client.post(f"/groups/{group_id}/expenses/new", data={
        "title": "Item lunch", "category": "Dining", "subtotal": "9",
        "tax": "1", "discount": "0", "payer_id": str(ids[1]),
        "participants": list(map(str, ids)), "split_method": "item",
        "items_json": json.dumps([
            {"name": "Noodles", "price": "6", "participants": [ids[0]]},
            {"name": "Dumplings", "price": "3", "participants": [ids[0], ids[1]]},
        ]),
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Expense added" in response.data

    with client.application.app_context():
        db = get_db()
        expenses = db.execute(
            "SELECT id,amount_paise,split_method FROM expenses WHERE group_id=? ORDER BY id", (group_id,)
        ).fetchall()
        assert [(row["amount_paise"], row["split_method"]) for row in expenses] == [
            (1000, "percentage"), (1000, "item")
        ]
        item_expense_id = expenses[1]["id"]
        assert db.execute("SELECT COUNT(*) FROM expense_items WHERE expense_id=?", (item_expense_id,)).fetchone()[0] == 2
        assert db.execute(
            "SELECT SUM(amount_paise) FROM splits WHERE expense_id=?", (item_expense_id,)
        ).fetchone()[0] == 1000
