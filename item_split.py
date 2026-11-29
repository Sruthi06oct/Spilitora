"""Item-wise expense allocation."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation


def item_split(items: list[dict], member_ids: list[int], total_paise: int | None = None) -> dict[int, int]:
    """Allocate each item equally among its participants, then reconcile bill extras.

    When taxes/discounts make the bill differ from item subtotal, the final bill
    is distributed in proportion to item allocations. Time: O(I + M log M);
    space: O(M), where I is item count and M is distinct members.
    """
    members = sorted(set(member_ids))
    if not members:
        raise ValueError("At least one participant is required.")
    subtotals: dict[int, int] = defaultdict(int)
    item_total = 0
    for item in items:
        try:
            price = item["price_paise"]
            participants = sorted(set(item["participants"]))
        except (KeyError, TypeError) as exc:
            raise ValueError("Each item needs a price and participants.") from exc
        if not isinstance(price, int) or price < 0:
            raise ValueError("Item prices must be non-negative integer paise.")
        if not participants or not set(participants).issubset(members):
            raise ValueError("Every item must have valid group participants.")
        quotient, remainder = divmod(price, len(participants))
        for index, member in enumerate(participants):
            subtotals[member] += quotient + (index < remainder)
        item_total += price
    if not items:
        raise ValueError("At least one item is required.")
    total = item_total if total_paise is None else total_paise
    if not isinstance(total, int) or total < 0:
        raise ValueError("Total must be a non-negative integer number of paise.")
    if total == item_total:
        return {member: subtotals.get(member, 0) for member in members if subtotals.get(member, 0)}
    if item_total == 0:
        raise ValueError("A zero-price item list cannot be reconciled to a non-zero bill.")
    exact = {member: Decimal(total) * subtotals.get(member, 0) / item_total for member in members}
    result = {member: int(value) for member, value in exact.items()}
    remainder = total - sum(result.values())
    for member in sorted(members, key=lambda key: (-(exact[key] - result[key]), key))[:remainder]:
        result[member] += 1
    return {member: amount for member, amount in result.items() if amount}
