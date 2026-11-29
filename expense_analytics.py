"""Expense aggregation, ranking, and prefix sums."""

from collections import defaultdict


def summarize_expenses(expenses: list[dict]) -> dict:
    """Build category/month totals and cumulative prefix sums. Time/space O(n)."""
    categories: dict[str, int] = defaultdict(int)
    months: dict[str, int] = defaultdict(int)
    prefix = []
    running = 0
    spenders: dict[str, int] = defaultdict(int)
    for expense in sorted(expenses, key=lambda row: row["created_at"]):
        amount = int(expense["amount_paise"])
        categories[expense.get("category", "Other")] += amount
        months[str(expense["created_at"])[:7]] += amount
        spenders[expense.get("payer_name", "Unknown")] += amount
        running += amount
        prefix.append(running)
    return {
        "total_paise": running,
        "categories": dict(categories),
        "months": dict(months),
        "prefix": prefix,
        "top_spenders": sorted(spenders.items(), key=lambda item: (-item[1], item[0])),
    }


def prefix_range_sum(prefix: list[int], start: int, end: int) -> int:
    """Return the sum over the half-open range [start, end) in O(1) time."""
    if start < 0 or end < start or end > len(prefix):
        raise ValueError("Prefix range must satisfy 0 <= start <= end <= length.")
    before = prefix[start - 1] if start else 0
    return prefix[end - 1] - before if end else 0
