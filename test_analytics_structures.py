import pytest

from algorithms.expense_analytics import prefix_range_sum, summarize_expenses
from algorithms.expense_search import search_expenses
from data_structures.balance_heap import highest_balances
from data_structures.expense_graph import ExpenseGraph
from data_structures.transaction_queue import TransactionQueue


def test_expense_search_and_prefix_sum_analytics():
    expenses = [
        {"title": "Late dinner", "category": "Dining", "payer_name": "Ari",
         "amount_paise": 2500, "created_at": "2026-02-02 12:00:00"},
        {"title": "Market fruit", "category": "Groceries", "payer_name": "Bea",
         "amount_paise": 500, "created_at": "2026-01-03 12:00:00"},
        {"title": "Noodles", "category": "Dining", "payer_name": "Bea",
         "amount_paise": 1000, "created_at": "2026-02-01 12:00:00"},
    ]
    assert [row["title"] for row in search_expenses(expenses, "DIN")] == ["Late dinner", "Noodles"]
    assert [row["title"] for row in search_expenses(expenses, category="Groceries")] == ["Market fruit"]
    summary = summarize_expenses(expenses)
    assert summary["total_paise"] == 4000
    assert summary["prefix"] == [500, 1500, 4000]
    assert summary["categories"] == {"Groceries": 500, "Dining": 3500}
    assert summary["top_spenders"] == [("Ari", 2500), ("Bea", 1500)]
    assert prefix_range_sum(summary["prefix"], 1, 3) == 3500
    assert prefix_range_sum(summary["prefix"], 0, 0) == 0
    with pytest.raises(ValueError):
        prefix_range_sum(summary["prefix"], -1, 2)


def test_queue_graph_and_heap_helpers():
    queue = TransactionQueue()
    queue.enqueue({"id": 1})
    queue.enqueue({"id": 2})
    assert queue.dequeue() == {"id": 1}
    assert len(queue) == 1

    graph = ExpenseGraph()
    graph.add_edge(1, 2, 300)
    graph.add_edge(1, 2, 200)
    assert graph.edges() == [(1, 2, 500)]

    assert highest_balances({1: 300, 2: -200, 3: 700}, limit=1) == [(700, 3)]
