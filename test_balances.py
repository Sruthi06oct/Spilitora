import pytest

from algorithms.balance_calculator import calculate_balances


def test_unequal_expenses_and_multiple_expenses_net_to_zero():
    # Expense 1: A paid 1200, A/B owe 600 each.
    # Expense 2: B paid 900, B/C owe 450 each.
    balances = calculate_balances(
        [1, 2, 3],
        {1: 1200, 2: 900},
        {1: 600, 2: 1050, 3: 450},
    )
    assert balances == {1: 600, 2: -150, 3: -450}
    assert sum(balances.values()) == 0


def test_zero_balance_and_member_validation():
    assert calculate_balances([1, 2], {1: 500}, {1: 250, 2: 250}) == {1: 250, 2: -250}
    assert calculate_balances([1], {1: 250}, {1: 250}) == {1: 0}
    with pytest.raises(ValueError, match="same total"):
        calculate_balances([1], {1: 10}, {1: 9})
    with pytest.raises(ValueError, match="group members"):
        calculate_balances([1], {2: 10}, {1: 10})
    with pytest.raises(ValueError):
        calculate_balances([1], {1: -1}, {})
