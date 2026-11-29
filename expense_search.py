"""Searching across expense history."""


def search_expenses(expenses: list[dict], query: str = "", category: str = "") -> list[dict]:
    """Case-insensitive text/category search. Time O(n*m), space O(n)."""
    needle = query.strip().casefold()
    category_needle = category.strip().casefold()
    return [
        expense for expense in expenses
        if needle in " ".join(str(expense.get(key, "")) for key in ("title", "category", "payer_name")).casefold()
        and (not category_needle or str(expense.get("category", "")).casefold() == category_needle)
    ]
