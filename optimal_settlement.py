"""Exact minimum transaction count using bitmask dynamic programming."""

from functools import lru_cache

MAX_EXACT_MEMBERS = 14


def optimal_settlement(balances: dict[int, int], max_members: int = MAX_EXACT_MEMBERS) -> list[dict[str, int]]:
    """Find a minimum-cardinality settlement for a small group.

    The DP partitions non-zero balances into the maximum number of zero-sum
    subsets; each subset needs k-1 transfers. Time O(3^n), space O(2^n).
    """
    if any(not isinstance(value, int) for value in balances.values()):
        raise ValueError("Balances must be integer paise.")
    if sum(balances.values()) != 0:
        raise ValueError("Net balances must sum to zero.")
    if not isinstance(max_members, int) or max_members < 1:
        raise ValueError("Exact settlement member limit must be a positive integer.")
    entries = [(member, amount) for member, amount in balances.items() if amount]
    safe_limit = min(max_members, MAX_EXACT_MEMBERS)
    if len(entries) > safe_limit:
        raise ValueError(f"Exact settlement supports at most {safe_limit} non-zero balances.")
    n = len(entries)
    if n < 2:
        return []
    full = (1 << n) - 1
    sums = [0] * (1 << n)
    for mask in range(1, 1 << n):
        bit = mask & -mask
        index = bit.bit_length() - 1
        sums[mask] = sums[mask ^ bit] + entries[index][1]

    @lru_cache(maxsize=None)
    def best(mask: int) -> int:
        if not mask:
            return 0
        first = mask & -mask
        answer = -1
        subset = mask
        while subset:
            if subset & first and sums[subset] == 0:
                answer = max(answer, 1 + best(mask ^ subset))
            subset = (subset - 1) & mask
        return answer

    groups = []
    mask = full
    while mask:
        first = mask & -mask
        subset = mask
        target = best(mask)
        selected = 0
        while subset:
            if subset & first and sums[subset] == 0 and 1 + best(mask ^ subset) == target:
                selected = subset
                break
            subset = (subset - 1) & mask
        groups.append([index for index in range(n) if selected & (1 << index)])
        mask ^= selected

    transactions = []
    for group in groups:
        debtors = [[-entries[i][1], entries[i][0]] for i in group if entries[i][1] < 0]
        creditors = [[entries[i][1], entries[i][0]] for i in group if entries[i][1] > 0]
        di = ci = 0
        while di < len(debtors) and ci < len(creditors):
            amount = min(debtors[di][0], creditors[ci][0])
            transactions.append({"from": debtors[di][1], "to": creditors[ci][1], "amount_paise": amount})
            debtors[di][0] -= amount
            creditors[ci][0] -= amount
            if not debtors[di][0]:
                di += 1
            if not creditors[ci][0]:
                ci += 1
    return transactions
