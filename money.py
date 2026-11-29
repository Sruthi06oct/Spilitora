"""Money parsing and formatting helpers. All internal values are integer paise."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def to_paise(value: object) -> int:
    """Convert a rupee amount to paise, rounding half-up to the nearest paisa."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Enter a valid monetary amount.") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError("Amounts must be finite and non-negative.")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_rupees(paise: int) -> str:
    """Format integer paise as a two-decimal rupee amount."""
    return f"₹{paise / 100:,.2f}"
