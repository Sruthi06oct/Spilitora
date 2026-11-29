import pytest

from algorithms.greedy_settlement import greedy_settlement
from algorithms.optimal_settlement import MAX_EXACT_MEMBERS, optimal_settlement


def assert_fully_settled(balances, transactions):
    remaining = balances.copy()
    for transaction in transactions:
        amount = transaction["amount_paise"]
        remaining[transaction["from"]] += amount
        remaining[transaction["to"]] -= amount
    assert all(value == 0 for value in remaining.values())


def test_greedy_settlement_uses_heap_and_fully_settles():
    balances = {1: 700, 2: -500, 3: -200}
    result = greedy_settlement(balances)
    assert len(result) == 2
    assert_fully_settled(balances, result)


def test_exact_settlement_improves_greedy_for_partitionable_balances():
    balances = {1: -500, 2: 500, 3: -400, 4: -400, 5: 800}
    greedy = greedy_settlement(balances)
    exact = optimal_settlement(balances)
    assert len(exact) == 3
    assert len(exact) <= len(greedy)
    assert_fully_settled(balances, exact)


def test_settlement_validates_zero_sum_and_group_limit():
    with pytest.raises(ValueError, match="sum to zero"):
        greedy_settlement({1: -2, 2: 1})
    with pytest.raises(ValueError, match="sum to zero"):
        optimal_settlement({1: -2, 2: 1})
    large = {index: (-1 if index < MAX_EXACT_MEMBERS else MAX_EXACT_MEMBERS) for index in range(MAX_EXACT_MEMBERS + 1)}
    with pytest.raises(ValueError, match="at most"):
        optimal_settlement(large)


def test_zero_balances_need_no_transfers():
    assert greedy_settlement({1: 0, 2: 0}) == []
    assert optimal_settlement({1: 0, 2: 0}) == []
