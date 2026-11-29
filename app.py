"""Splitora Flask application."""

import json
import sqlite3
from collections import defaultdict
from datetime import date
from io import BytesIO
from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename

from algorithms.balance_calculator import calculate_balances
from algorithms.custom_split import custom_split, percentage_split
from algorithms.equal_split import equal_split
from algorithms.expense_analytics import summarize_expenses
from algorithms.expense_search import search_expenses
from algorithms.greedy_settlement import greedy_settlement
from algorithms.item_split import item_split
from algorithms.money import format_rupees, to_paise
from algorithms.optimal_settlement import MAX_EXACT_MEMBERS, optimal_settlement
from algorithms.receipt_scanner import scan_receipt_image, validate_receipt_image
from data_structures.balance_heap import highest_balances
from data_structures.expense_graph import ExpenseGraph
from data_structures.transaction_queue import TransactionQueue
from database.db import get_db, init_db, rows_as_dicts


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object("config.Config")
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    init_db(app)
    app.jinja_env.filters["money"] = format_rupees

    @app.get("/")
    @app.get("/dashboard")
    def dashboard():
        db = get_db()
        groups = rows_as_dicts(db.execute(
            """SELECT g.*, COUNT(DISTINCT gm.user_id) AS member_count,
                      (SELECT COALESCE(SUM(e.amount_paise),0) FROM expenses e WHERE e.group_id=g.id) AS total_paise,
                      b.amount_paise AS budget_paise
               FROM groups g
               LEFT JOIN group_members gm ON gm.group_id = g.id
               LEFT JOIN budgets b ON b.group_id = g.id
               GROUP BY g.id ORDER BY g.created_at DESC"""
        ))
        total = sum(group["total_paise"] for group in groups)
        expense_count = db.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        recent = rows_as_dicts(db.execute(
            """SELECT e.id,e.group_id,e.title,e.category,e.payer_id,e.amount_paise,
                      e.split_method,e.created_at,
                      e.receipt_data IS NOT NULL AS has_receipt,
                      g.name AS group_name, u.name AS payer_name
               FROM expenses e JOIN groups g ON g.id=e.group_id JOIN users u ON u.id=e.payer_id
               ORDER BY e.created_at DESC, e.id DESC LIMIT 6"""
        ))
        reminders = rows_as_dicts(db.execute(
            """SELECT r.id,r.group_id,r.user_id,r.due_date,r.note,
                      g.name AS group_name,u.name AS member_name
               FROM payment_reminders r
               JOIN groups g ON g.id=r.group_id
               JOIN users u ON u.id=r.user_id
               WHERE r.is_dismissed=0 ORDER BY r.due_date,r.id"""
        ))
        return render_template("dashboard.html", groups=groups, total_paise=total,
                               expense_count=expense_count, recent=recent,
                               reminders=reminders, today=date.today().isoformat())

    @app.get("/users")
    def users():
        user_rows = rows_as_dicts(get_db().execute("SELECT * FROM users ORDER BY name"))
        return render_template("users.html", users=user_rows)

    @app.post("/users")
    def create_user():
        name = request.form.get("name", "").strip()
        if not name or len(name) > 80:
            flash("Enter a name between 1 and 80 characters.", "danger")
            return redirect(url_for("users"))
        try:
            get_db().execute("INSERT INTO users(name) VALUES (?)", (name,))
            get_db().commit()
        except sqlite3.IntegrityError:
            flash("That person already exists.", "warning")
        else:
            flash(f"{name} was added.", "success")
        return redirect(url_for("users"))

    @app.post("/users/<int:user_id>/remove")
    def remove_user(user_id: int):
        db = get_db()
        user = db.execute("SELECT id, name FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            abort(404)
        try:
            cursor = db.execute("DELETE FROM users WHERE id=?", (user_id,))
            if cursor.rowcount == 0:
                abort(404)
            db.commit()
            flash(f"{user['name']} was removed.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash(
                f"{user['name']} cannot be removed because they are used by a group or financial record.",
                "danger",
            )
        return redirect(url_for("users"))

    @app.get("/groups")
    def groups():
        group_rows = rows_as_dicts(get_db().execute(
            """SELECT g.*, COUNT(DISTINCT gm.user_id) AS member_count,
                      (SELECT COALESCE(SUM(e.amount_paise),0) FROM expenses e WHERE e.group_id=g.id) AS total_paise
               FROM groups g LEFT JOIN group_members gm ON gm.group_id=g.id
               GROUP BY g.id ORDER BY g.created_at DESC"""
        ))
        return render_template("groups.html", groups=group_rows)

    @app.route("/groups/new", methods=["GET", "POST"])
    def create_group():
        db = get_db()
        all_users = rows_as_dicts(db.execute("SELECT id, name FROM users ORDER BY name"))
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            description = request.form.get("description", "").strip()
            member_ids = _selected_ids(request.form.getlist("members"))
            member_mode = request.form.get("member_mode", "existing")
            custom_names = [
                part.strip()
                for raw_name in request.form.get("custom_names", "").replace(",", "\n").splitlines()
                for part in [raw_name.strip()]
                if part
            ]
            valid_ids = {row["id"] for row in all_users}
            try:
                if not name or len(name) > 100:
                    raise ValueError("Enter a group name.")

                if member_mode == "custom":
                    if not custom_names:
                        raise ValueError("Enter at least one member name.")
                    if any(len(custom_name) > 80 for custom_name in custom_names):
                        raise ValueError("Each member name must be 80 characters or fewer.")

                    existing_by_name = {row["name"].casefold(): row["id"] for row in all_users}
                    member_ids = []
                    with db:
                        for custom_name in dict.fromkeys(custom_names):
                            key = custom_name.casefold()
                            if key in existing_by_name:
                                member_id = existing_by_name[key]
                            else:
                                cursor = db.execute("INSERT INTO users(name) VALUES (?)", (custom_name,))
                                member_id = cursor.lastrowid
                                existing_by_name[key] = member_id
                            if member_id not in member_ids:
                                member_ids.append(member_id)
                elif not member_ids or not set(member_ids) <= valid_ids:
                    raise ValueError("Select at least one valid existing member.")

                with db:
                    cursor = db.execute(
                        "INSERT INTO groups(name, description) VALUES (?, ?)",
                        (name, description),
                    )
                    group_id = cursor.lastrowid
                    db.executemany(
                        "INSERT INTO group_members(group_id, user_id) VALUES (?, ?)",
                        [(group_id, member_id) for member_id in member_ids],
                    )
            except (ValueError, sqlite3.IntegrityError) as exc:
                if isinstance(exc, sqlite3.IntegrityError):
                    flash("A member name could not be saved. Please check the names and try again.", "danger")
                else:
                    flash(str(exc), "danger")
                return render_template("create_group.html", users=all_users)

            flash("Your group is ready.", "success")
            return redirect(url_for("group_detail", group_id=group_id))
        return render_template("create_group.html", users=all_users)

    @app.post("/groups/<int:group_id>/members")
    def add_member(group_id: int):
        db = get_db()
        _require_group(group_id)
        name = request.form.get("name", "").strip()
        if name:
            if len(name) > 80:
                flash("Member names must be 80 characters or fewer.", "danger")
                return redirect(url_for("group_detail", group_id=group_id))
            try:
                with db:
                    user = db.execute(
                        "SELECT id FROM users WHERE name=? COLLATE NOCASE",
                        (name,),
                    ).fetchone()
                    if user:
                        user_id = user["id"]
                        added_person = False
                    else:
                        cursor = db.execute("INSERT INTO users(name) VALUES (?)", (name,))
                        user_id = cursor.lastrowid
                        added_person = True
                    db.execute(
                        "INSERT INTO group_members(group_id, user_id) VALUES (?, ?)",
                        (group_id, user_id),
                    )
            except sqlite3.IntegrityError:
                db.rollback()
                flash(f"{name} is already a member of this group.", "warning")
            else:
                if added_person:
                    flash(f"{name} was created and added to the group.", "success")
                else:
                    flash(f"{name} was added to the group.", "success")
            return redirect(url_for("group_detail", group_id=group_id))

        user_id = _form_int("user_id")
        exists = db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone()
        if not exists:
            abort(404)
        try:
            db.execute("INSERT INTO group_members(group_id, user_id) VALUES (?, ?)", (group_id, user_id))
            db.commit()
            flash("Member added to the group.", "success")
        except sqlite3.IntegrityError:
            flash("This person is already a group member.", "warning")
        return redirect(url_for("group_detail", group_id=group_id))

    @app.post("/groups/<int:group_id>/members/<int:user_id>/remove")
    def remove_member(group_id: int, user_id: int):
        db = get_db()
        _require_group(group_id)
        has_activity = db.execute(
            """SELECT 1
               WHERE EXISTS (
                   SELECT 1 FROM expenses e
                   WHERE e.group_id=? AND (
                       e.payer_id=? OR EXISTS (
                           SELECT 1 FROM splits s
                           WHERE s.expense_id=e.id AND s.user_id=?
                       )
                   )
               ) OR EXISTS (
                   SELECT 1 FROM settlements s
                   WHERE s.group_id=? AND (s.payer_id=? OR s.payee_id=?)
               )""",
            (group_id, user_id, user_id, group_id, user_id, user_id),
        ).fetchone()
        if has_activity:
            flash("A member with recorded group activity cannot be removed.", "danger")
            return redirect(url_for("group_detail", group_id=group_id))
        try:
            cursor = db.execute("DELETE FROM group_members WHERE group_id=? AND user_id=?", (group_id, user_id))
            if cursor.rowcount == 0:
                abort(404)
            db.commit()
            flash("Member removed.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("A member with recorded expenses or splits cannot be removed.", "danger")
        return redirect(url_for("group_detail", group_id=group_id))

    @app.get("/groups/<int:group_id>")
    def group_detail(group_id: int):
        group, members, expenses, balances, graph, budget = _group_data(group_id)
        db = get_db()
        graph_nodes = [
            {"id": member["id"], "name": member["name"], "balance_paise": balances[member["id"]]}
            for member in members
        ]
        graph_edges = [
            {"from": debtor, "to": creditor, "amount_paise": amount}
            for debtor, creditor, amount in graph.edges()
        ]
        all_users = rows_as_dicts(db.execute(
            """SELECT id, name FROM users WHERE id NOT IN
               (SELECT user_id FROM group_members WHERE group_id=?) ORDER BY name""", (group_id,)
        ))
        return render_template("group_details.html", group=group, members=members, expenses=expenses,
                               balances=balances, graph=graph, graph_nodes=graph_nodes,
                               graph_edges=graph_edges, budget=budget, available_users=all_users)

    @app.post("/groups/<int:group_id>/reminders")
    def create_payment_reminder(group_id: int):
        group, members, _expenses, balances, _graph, _budget = _group_data(group_id)
        try:
            user_id = _form_int("user_id")
            due_date = date.fromisoformat(request.form.get("due_date", "").strip())
            note = request.form.get("note", "").strip()
            member_ids = {member["id"] for member in members}
            if user_id not in member_ids or balances[user_id] >= 0:
                raise ValueError("Choose a member who currently owes this group.")
            if due_date < date.today():
                raise ValueError("Choose today or a future date for the reminder.")
            if len(note) > 200:
                raise ValueError("Reminder notes must be 200 characters or fewer.")
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("settlements", group_id=group["id"]))

        db = get_db()
        db.execute(
            "INSERT INTO payment_reminders(group_id,user_id,due_date,note) VALUES (?,?,?,?)",
            (group_id, user_id, due_date.isoformat(), note),
        )
        db.commit()
        flash("In-app payment reminder scheduled.", "success")
        return redirect(url_for("settlements", group_id=group_id))

    @app.post("/groups/<int:group_id>/reminders/<int:reminder_id>/dismiss")
    def dismiss_payment_reminder(group_id: int, reminder_id: int):
        _require_group(group_id)
        db = get_db()
        cursor = db.execute(
            "UPDATE payment_reminders SET is_dismissed=1 WHERE id=? AND group_id=? AND is_dismissed=0",
            (reminder_id, group_id),
        )
        if cursor.rowcount == 0:
            abort(404)
        db.commit()
        flash("Payment reminder marked as done.", "success")
        return redirect(url_for("dashboard"))

    @app.post("/groups/<int:group_id>/delete")
    def delete_group(group_id: int):
        group = _require_group(group_id)
        db = get_db()
        db.execute("DELETE FROM groups WHERE id=?", (group_id,))
        db.commit()
        flash(f"{group['name']} and its group data were deleted.", "success")
        return redirect(url_for("groups"))

    @app.route("/groups/<int:group_id>/expenses/new", methods=["GET", "POST"])
    def add_expense(group_id: int):
        group, members, *_ = _group_data(group_id)
        if request.method == "POST":
            try:
                receipt_file = request.files.get("receipt")
                receipt_data = None
                receipt_mimetype = None
                receipt_filename = None
                if receipt_file and receipt_file.filename:
                    receipt_data = receipt_file.read()
                    receipt_mimetype = validate_receipt_image(receipt_data)
                    receipt_filename = secure_filename(receipt_file.filename) or "receipt"
                title = request.form.get("title", "").strip()
                category = request.form.get("category", "Meals").strip() or "Meals"
                if not title or len(title) > 120 or len(category) > 60:
                    raise ValueError("Provide an expense title (up to 120 characters) and category (up to 60).")
                member_map = {member["id"]: member for member in members}
                payer_id = _form_int("payer_id")
                if payer_id not in member_map:
                    raise ValueError("The payer must be a member of this group.")
                participants = _selected_ids(request.form.getlist("participants"))
                if not participants or not set(participants) <= member_map.keys():
                    raise ValueError("Select one or more valid participants.")
                subtotal = to_paise(request.form.get("subtotal", ""))
                tax = to_paise(request.form.get("tax", "0") or "0")
                discount = to_paise(request.form.get("discount", "0") or "0")
                total = subtotal + tax - discount
                if subtotal <= 0 or total <= 0:
                    raise ValueError("The final bill must be greater than zero.")
                method = request.form.get("split_method", "equal")
                splits, item_payload = _make_splits(method, participants, total, request.form, member_map)
                if sum(splits.values()) != total:
                    raise ValueError("Shares must exactly match the final bill.")
                pending = TransactionQueue()
                pending.enqueue({"group_id": group_id, "title": title, "amount_paise": total})
                expense_data = pending.dequeue()
                db = get_db()
                with db:
                    cursor = db.execute(
                        """INSERT INTO expenses(
                               group_id,title,category,payer_id,amount_paise,split_method,
                               receipt_data,receipt_mimetype,receipt_filename
                           ) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (expense_data["group_id"], title, category, payer_id, total, method,
                         receipt_data, receipt_mimetype, receipt_filename),
                    )
                    expense_id = cursor.lastrowid
                    db.executemany("INSERT INTO splits(expense_id,user_id,amount_paise) VALUES (?,?,?)",
                                   [(expense_id, member_id, amount) for member_id, amount in splits.items()])
                    for item in item_payload:
                        item_cursor = db.execute(
                            "INSERT INTO expense_items(expense_id,name,price_paise) VALUES (?,?,?)",
                            (expense_id, item["name"], item["price_paise"]),
                        )
                        db.executemany("INSERT INTO item_participants(item_id,user_id) VALUES (?,?)",
                                       [(item_cursor.lastrowid, user_id) for user_id in item["participants"]])
                flash(f"Expense added. The bill totals {format_rupees(total)}.", "success")
                return redirect(url_for("group_detail", group_id=group_id))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                flash(str(exc), "danger")
        return render_template("add_expense.html", group=group, members=members)

    @app.post("/groups/<int:group_id>/receipts/scan")
    def scan_group_receipt(group_id: int):
        _require_group(group_id)
        receipt_file = request.files.get("receipt")
        if not receipt_file or not receipt_file.filename:
            return jsonify(error="Choose a receipt image first."), 400
        try:
            result = scan_receipt_image(receipt_file.read())
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except RuntimeError as exc:
            return jsonify(error=str(exc)), 503
        return jsonify(result)

    @app.get("/groups/<int:group_id>/expenses/<int:expense_id>/receipt")
    def view_expense_receipt(group_id: int, expense_id: int):
        _require_group(group_id)
        expense = get_db().execute(
            """SELECT receipt_data,receipt_mimetype,receipt_filename
               FROM expenses WHERE id=? AND group_id=?""",
            (expense_id, group_id),
        ).fetchone()
        if not expense or not expense["receipt_data"]:
            abort(404)
        response = send_file(
            BytesIO(expense["receipt_data"]),
            mimetype=expense["receipt_mimetype"],
            download_name=expense["receipt_filename"],
            as_attachment=False,
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.route("/groups/<int:group_id>/budget", methods=["POST"])
    def set_budget(group_id: int):
        _require_group(group_id)
        try:
            budget = to_paise(request.form.get("budget", ""))
            if budget <= 0:
                raise ValueError("Budget must be greater than zero.")
            db = get_db()
            db.execute(
                """INSERT INTO budgets(group_id,amount_paise) VALUES (?,?)
                   ON CONFLICT(group_id) DO UPDATE SET amount_paise=excluded.amount_paise,
                   updated_at=datetime('now')""", (group_id, budget)
            )
            db.commit()
            flash("Group budget updated.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
        return redirect(url_for("group_detail", group_id=group_id))

    @app.get("/groups/<int:group_id>/settlements")
    def settlements(group_id: int):
        group, members, expenses, balances, graph, _budget = _group_data(group_id)
        by_id = {member["id"]: member["name"] for member in members}
        settlement_history = rows_as_dicts(get_db().execute(
            """SELECT s.*, payer.name AS payer_name, payee.name AS payee_name
               FROM settlements s
               JOIN users payer ON payer.id=s.payer_id
               JOIN users payee ON payee.id=s.payee_id
               WHERE s.group_id=? ORDER BY s.created_at DESC, s.id DESC""",
            (group_id,),
        ))
        greedy = greedy_settlement(balances)
        try:
            optimal = optimal_settlement(balances)
            exact_error = None
        except ValueError as exc:
            optimal = []
            exact_error = str(exc)
        graph_nodes = [
            {"id": member["id"], "name": member["name"], "balance_paise": balances[member["id"]]}
            for member in members
        ]
        graph_plans = {
            "greedy": [
                {"from": tx["from"], "to": tx["to"], "amount_paise": tx["amount_paise"]}
                for tx in greedy
            ],
            "optimal": [
                {"from": tx["from"], "to": tx["to"], "amount_paise": tx["amount_paise"]}
                for tx in optimal
            ],
        }
        return render_template("settlements.html", group=group, members=members, balances=balances,
                               greedy=greedy, optimal=optimal, exact_error=exact_error,
                               by_id=by_id, expenses=expenses, settlement_history=settlement_history,
                               graph_nodes=graph_nodes, graph_plans=graph_plans,
                               debtors=[member for member in members if balances[member["id"]] < 0],
                               today=date.today().isoformat())

    @app.post("/groups/<int:group_id>/settlements")
    def record_settlement(group_id: int):
        _require_group(group_id)
        db = get_db()
        payer_id = _form_int("payer_id")
        payee_id = _form_int("payee_id")
        amount = to_paise(request.form.get("amount", ""))
        group_member_ids = {row["id"] for row in db.execute(
            "SELECT user_id AS id FROM group_members WHERE group_id=?", (group_id,)
        )}
        if payer_id == payee_id or payer_id not in group_member_ids or payee_id not in group_member_ids or amount <= 0:
            flash("Choose two different group members and a positive payment amount.", "danger")
        else:
            db.execute("INSERT INTO settlements(group_id,payer_id,payee_id,amount_paise) VALUES (?,?,?,?)",
                       (group_id, payer_id, payee_id, amount))
            db.commit()
            flash("Payment recorded. Group balances have been updated.", "success")
        return redirect(url_for("settlements", group_id=group_id))

    @app.post("/groups/<int:group_id>/settlements/<int:settlement_id>/delete")
    def delete_settlement(group_id: int, settlement_id: int):
        _require_group(group_id)
        db = get_db()
        cursor = db.execute(
            "DELETE FROM settlements WHERE id=? AND group_id=?",
            (settlement_id, group_id),
        )
        if cursor.rowcount == 0:
            abort(404)
        db.commit()
        flash("Payment cleared. Group balances have been updated.", "success")
        return redirect(url_for("settlements", group_id=group_id))

    @app.post("/groups/<int:group_id>/settlements/<int:settlement_id>/toggle-confirmation")
    def toggle_settlement_confirmation(group_id: int, settlement_id: int):
        _require_group(group_id)
        db = get_db()
        payment = db.execute(
            "SELECT is_confirmed FROM settlements WHERE id=? AND group_id=?",
            (settlement_id, group_id),
        ).fetchone()
        if not payment:
            abort(404)
        is_confirmed = not bool(payment["is_confirmed"])
        db.execute(
            "UPDATE settlements SET is_confirmed=? WHERE id=? AND group_id=?",
            (int(is_confirmed), settlement_id, group_id),
        )
        db.commit()
        if is_confirmed:
            flash("Payment marked as confirmed.", "success")
        else:
            flash("Payment confirmation cleared.", "info")
        return redirect(url_for("settlements", group_id=group_id))

    @app.get("/groups/<int:group_id>/analytics")
    def analytics(group_id: int):
        group, members, expenses, balances, _graph, budget = _group_data(group_id)
        query = request.args.get("q", "")
        category = request.args.get("category", "")
        matching = search_expenses(expenses, query, category)
        summary = summarize_expenses(expenses)
        member_totals = defaultdict(int)
        for expense in expenses:
            member_totals[expense["payer_id"]] += expense["amount_paise"]
        names = {member["id"]: member["name"] for member in members}
        rankings = [(names[member_id], amount) for amount, member_id in
                    highest_balances(dict(member_totals), len(member_totals))]
        return render_template("analytics.html", group=group, members=members, expenses=matching,
                               summary=summary, rankings=rankings, budget=budget,
                               categories=sorted({e["category"] for e in expenses}),
                               query=query, selected_category=category)

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", title="Not found", message="That page or record does not exist."), 404

    return app


def _selected_ids(values: list[str]) -> list[int]:
    try:
        return sorted({int(value) for value in values})
    except (ValueError, TypeError) as exc:
        raise ValueError("Choose valid members.") from exc


def _form_int(key: str) -> int:
    try:
        return int(request.form.get(key, ""))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Select a valid {key.replace('_', ' ')}.") from exc


def _make_splits(method: str, participants: list[int], total: int, form, member_map: dict) -> tuple[dict, list]:
    if method == "equal":
        return equal_split(total, participants), []
    if method in {"custom", "percentage"}:
        values = {}
        for member_id in participants:
            raw = form.get(f"value_{member_id}", "").strip()
            if not raw:
                raise ValueError(f"Enter a {method} value for every selected participant.")
            values[member_id] = to_paise(raw) if method == "custom" else raw
        if method == "custom":
            return custom_split(total, values), []
        return percentage_split(total, values), []
    if method == "item":
        raw_items = json.loads(form.get("items_json", "[]"))
        items = []
        for raw in raw_items:
            name = str(raw.get("name", "")).strip()
            price = to_paise(raw.get("price", ""))
            item_participants = _selected_ids([str(value) for value in raw.get("participants", [])])
            if not name or len(name) > 120 or not set(item_participants) <= set(participants):
                raise ValueError("Every item needs a name and valid selected group participants.")
            items.append({"name": name, "price_paise": price, "participants": item_participants})
        return item_split(items, participants, total), items
    raise ValueError("Choose a supported split method.")


def _require_group(group_id: int) -> dict:
    row = get_db().execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
    if row is None:
        abort(404)
    return dict(row)


def _group_data(group_id: int):
    db = get_db()
    group = _require_group(group_id)
    members = rows_as_dicts(db.execute(
        """SELECT u.id,u.name FROM users u JOIN group_members gm ON gm.user_id=u.id
           WHERE gm.group_id=? ORDER BY u.name""", (group_id,)
    ))
    expenses = rows_as_dicts(db.execute(
        """SELECT e.id,e.group_id,e.title,e.category,e.payer_id,e.amount_paise,
                  e.split_method,e.created_at,e.receipt_data IS NOT NULL AS has_receipt,
                  u.name AS payer_name
           FROM expenses e JOIN users u ON u.id=e.payer_id
           WHERE e.group_id=? ORDER BY e.created_at DESC,e.id DESC""", (group_id,)
    ))
    contributions: dict[int, int] = defaultdict(int)
    shares: dict[int, int] = defaultdict(int)
    for row in db.execute(
        """SELECT e.payer_id, e.amount_paise FROM expenses e WHERE e.group_id=?""", (group_id,)
    ):
        contributions[row["payer_id"]] += row["amount_paise"]
    for row in db.execute(
        """SELECT s.user_id,s.amount_paise FROM splits s JOIN expenses e ON e.id=s.expense_id
           WHERE e.group_id=?""", (group_id,)
    ):
        shares[row["user_id"]] += row["amount_paise"]
    for row in db.execute(
        "SELECT payer_id,payee_id,amount_paise FROM settlements WHERE group_id=?", (group_id,)
    ):
        contributions[row["payer_id"]] += row["amount_paise"]
        shares[row["payee_id"]] += row["amount_paise"]
    ids = [member["id"] for member in members]
    balances = calculate_balances(ids, dict(contributions), dict(shares))
    graph_data = greedy_settlement(balances)
    graph = ExpenseGraph()
    for transaction in graph_data:
        graph.add_edge(transaction["from"], transaction["to"], transaction["amount_paise"])
    budget = db.execute("SELECT amount_paise FROM budgets WHERE group_id=?", (group_id,)).fetchone()
    return group, members, expenses, balances, graph, budget["amount_paise"] if budget else None


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
