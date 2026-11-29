"""Heap utilities for ranking member balances."""

import heapq


def highest_balances(balances: dict[int, int], limit: int = 5) -> list[tuple[int, int]]:
    """Return up to limit biggest positive balances as (paise, member ID)."""
    if limit < 0:
        raise ValueError("Limit cannot be negative.")
    return heapq.nlargest(limit, ((value, member) for member, value in balances.items() if value > 0))
