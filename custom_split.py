"""Custom and percentage expense allocation."""

from decimal import Decimal, InvalidOperation


def _allocate_by_weights(total_paise: int, weights: dict[int, Decimal]) -> dict[int, int]:
    if not isinstance(total_paise, int) or total_paise < 0:
        raise ValueError("Total must be a non-negative integer number of paise.")
    if not weights or any(weight < 0 for weight in weights.values()):
        raise ValueError("Provide non-negative shares for at least one member.")
    weight_total = sum(weights.values(), Decimal(0))
    if weight_total <= 0:
        raise ValueError("Shares must add up to more than zero.")
    exact = {member: Decimal(total_paise) * weight / weight_total for member, weight in weights.items()}
    allocated = {member: int(value) for member, value in exact.items()}
    difference = total_paise - sum(allocated.values())
    order = sorted(weights, key=lambda member: (-(exact[member] - allocated[member]), member))
    for member in order[:difference]:
        allocated[member] += 1
    return allocated


def custom_split(total_paise: int, shares: dict[int, object]) -> dict[int, int]:
    """Validate explicit member amounts against the exact bill total.

    Inputs and result are integer paise. Time: O(n); space: O(n).
    """
    try:
        normalized = {member: Decimal(str(value)) for member, value in shares.items()}
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Custom shares must be valid numbers.") from exc
    if not isinstance(total_paise, int) or total_paise < 0:
        raise ValueError("Total must be a non-negative integer number of paise.")
    if not normalized or any(not value.is_finite() or value < 0 or value != value.to_integral_value()
                              for value in normalized.values()):
        raise ValueError("Custom shares must be non-negative integer paise.")
    result = {member: int(value) for member, value in normalized.items()}
    if sum(result.values()) != total_paise:
        raise ValueError("Custom shares must add up exactly to the bill total.")
    return result


def percentage_split(total_paise: int, percentages: dict[int, object]) -> dict[int, int]:
    """Allocate by percentages; percentages must total exactly 100.

    Time: O(n log n); space: O(n).
    """
    try:
        weights = {member: Decimal(str(value)) for member, value in percentages.items()}
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Percentages must be valid numbers.") from exc
    if any(not value.is_finite() or value < 0 for value in weights.values()):
        raise ValueError("Percentages must be finite and non-negative.")
    if sum(weights.values(), Decimal(0)) != Decimal("100"):
        raise ValueError("Percentages must add up to exactly 100.")
    return _allocate_by_weights(total_paise, weights)
