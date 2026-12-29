"""Exact INR money helpers using Python's Decimal module.

Why not float?
Binary floating-point cannot represent 0.10 or 0.20 exactly, which causes
totals to drift by a paisa. Using Decimal with ROUND_HALF_UP (standard retail
rounding) guarantees every bill, discount, and report matches to the paisa.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def to_decimal(value) -> Decimal:
    """Safely parse a string, int, float, or Decimal into a 2-decimal Decimal."""
    if value is None or value == "":
        raise ValueError("Amount cannot be empty.")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    else:
        try:
            dec = Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid currency amount: {value!r}") from exc

    if dec.is_nan() or dec.is_infinite():
        raise ValueError(f"Invalid currency amount: {value!r}")

    return dec.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def to_paise(value) -> int:
    """Convert a rupee amount to exact integer paise."""
    dec = to_decimal(value)
    return int((dec * 100).to_integral_value(rounding=ROUND_HALF_UP))


def from_paise(paise: int) -> Decimal:
    """Convert integer paise back to Decimal rupees."""
    return (Decimal(int(paise or 0)) / Decimal("100")).quantize(TWO_PLACES)


def format_inr(value, symbol: str = "₹") -> str:
    """Format a rupee amount using Indian numbering (e.g., ₹1,23,456.50).

    Indian grouping puts the first comma after 3 digits from the right,
    then every 2 digits (lakhs, crores).
    """
    dec = to_decimal(value if value is not None else ZERO)
    negative = dec < 0
    dec = abs(dec)
    rupees_str, paise_str = f"{dec:.2f}".split(".")

    if len(rupees_str) > 3:
        last_three = rupees_str[-3:]
        rest = rupees_str[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted_int = ",".join(groups) + "," + last_three
    else:
        formatted_int = rupees_str

    sign = "-" if negative else ""
    return f"{sign}{symbol}{formatted_int}.{paise_str}"
