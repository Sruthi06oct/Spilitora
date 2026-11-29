import pytest

from algorithms.custom_split import custom_split, percentage_split
from algorithms.equal_split import equal_split
from algorithms.item_split import item_split
from algorithms.money import to_paise


def test_equal_split_distributes_remainder_deterministically():
    assert equal_split(100, [9, 3, 5]) == {3: 34, 5: 33, 9: 33}
    result = equal_split(101, [1, 2, 3])
    assert result == {1: 34, 2: 34, 3: 33}
    assert sum(result.values()) == 101


def test_equal_split_validation():
    with pytest.raises(ValueError):
        equal_split(-1, [1])
    with pytest.raises(ValueError):
        equal_split(1, [])


def test_custom_split_requires_exact_nonnegative_paise():
    assert custom_split(1001, {1: 500, 2: 501}) == {1: 500, 2: 501}
    with pytest.raises(ValueError, match="exactly"):
        custom_split(100, {1: 40, 2: 50})
    with pytest.raises(ValueError):
        custom_split(100, {1: -1, 2: 101})


def test_percentage_split_rounds_to_exact_total():
    result = percentage_split(101, {1: "33.33", 2: "33.33", 3: "33.34"})
    assert sum(result.values()) == 101
    assert result == {1: 34, 2: 33, 3: 34}
    with pytest.raises(ValueError, match="exactly 100"):
        percentage_split(100, {1: 50, 2: 49})
    with pytest.raises(ValueError):
        percentage_split(100, {1: -10, 2: 110})


def test_item_split_allocates_shared_items_and_bill_extras():
    items = [
        {"price_paise": 501, "participants": [1, 2]},
        {"price_paise": 499, "participants": [2]},
    ]
    assert item_split(items, [1, 2], total_paise=1100) == {1: 276, 2: 824}
    with pytest.raises(ValueError):
        item_split([{"price_paise": -1, "participants": [1]}], [1])
    with pytest.raises(ValueError):
        item_split([], [1])


def test_money_uses_half_up_paise_rounding():
    assert to_paise("1.005") == 101
    assert to_paise("0.004") == 0
    with pytest.raises(ValueError):
        to_paise("-1.00")
    with pytest.raises(ValueError):
        to_paise("NaN")
