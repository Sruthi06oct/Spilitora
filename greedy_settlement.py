"""Greedy settlement using max-heaps."""

import heapq


def greedy_settlement(balances: dict[int, int]) -> list[dict[str, int]]:
    """Match largest debtors and creditors; returns {from,to,amount_paise}.

    Time: O(n log n); space: O(n).
    """
    if any(not isinstance(value, int) for value in balances.values()):
        raise ValueError("Balances must be integer paise.")
    if sum(balances.values()) != 0:
        raise ValueError("Net balances must sum to zero.")
    creditors = [(-amount, member) for member, amount in balances.items() if amount > 0]
    debtors = [(amount, member) for member, amount in balances.items() if amount < 0]
    heapq.heapify(creditors)
    heapq.heapify(debtors)
    result = []
    while creditors and debtors:
        credit, creditor = heapq.heappop(creditors)
        debt, debtor = heapq.heappop(debtors)
        credit = -credit
        debt = -debt
        amount = min(credit, debt)
        result.append({"from": debtor, "to": creditor, "amount_paise": amount})
        if credit > amount:
            heapq.heappush(creditors, (-(credit - amount), creditor))
        if debt > amount:
            heapq.heappush(debtors, (-(debt - amount), debtor))
    return result
