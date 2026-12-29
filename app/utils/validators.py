"""Input validation helpers for forms and CSV product imports."""

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io
import re

from app.utils.money import to_decimal

REQUIRED_CSV_COLUMNS = [
    "name",
    "category",
    "unit_price",
    "stock_qty",
    "reorder_level",
    "expiry_date",
    "supplier_name",
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def parse_positive_price(raw_value: str, field_name: str = "Unit price") -> Decimal:
    """Validate that a price string is a decimal > 0 with at most 2 decimals."""
    text = (raw_value or "").strip()
    if not text:
        raise ValueError(f"{field_name} is required.")
    try:
        raw_dec = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid number.") from exc
    if raw_dec.is_nan() or raw_dec.is_infinite():
        raise ValueError(f"{field_name} must be a valid finite number.")
    if raw_dec.as_tuple().exponent < -2:
        raise ValueError(f"{field_name} can have at most 2 decimal places.")
    if raw_dec <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return to_decimal(raw_dec)


def parse_non_negative_decimal(raw_value: str, field_name: str = "Amount") -> Decimal:
    """Validate a decimal >= 0 with at most 2 decimals."""
    text = (raw_value or "").strip()
    if text == "":
        return Decimal("0.00")
    try:
        raw_dec = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid number.") from exc
    if raw_dec.is_nan() or raw_dec.is_infinite():
        raise ValueError(f"{field_name} must be a valid finite number.")
    if raw_dec.as_tuple().exponent < -2:
        raise ValueError(f"{field_name} can have at most 2 decimal places.")
    if raw_dec < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return to_decimal(raw_dec)


def parse_non_negative_int(raw_value: str, field_name: str) -> int:
    """Validate an integer >= 0 (rejects floats, text, and negatives)."""
    text = (raw_value or "").strip()
    if text == "":
        raise ValueError(f"{field_name} is required.")
    if not re.fullmatch(r"-?\d+", text):
        raise ValueError(f"{field_name} must be a whole number.")
    num = int(text)
    if num < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return num


def parse_positive_int(raw_value: str, field_name: str) -> int:
    """Validate an integer > 0."""
    num = parse_non_negative_int(raw_value, field_name)
    if num <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return num


def parse_optional_date(raw_value: str, field_name: str = "Expiry date") -> date | None:
    """Parse an optional YYYY-MM-DD date string."""
    text = (raw_value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format.") from exc


def validate_email(email: str) -> bool:
    """Simple RFC-friendly email format check."""
    return bool(EMAIL_RE.match((email or "").strip()))


def validate_phone(phone: str) -> bool:
    """Validate phone number contains allowed characters and length."""
    return bool(PHONE_RE.match((phone or "").strip()))


def validate_products_csv(csv_text: str, supplier_lookup: dict[str, int]):
    """Validate every row in a products CSV upload before any database write.

    Args:
        csv_text: Decoded UTF-8 contents of the uploaded CSV file.
        supplier_lookup: Mapping of lowercase supplier name -> supplier_id.

    Returns:
        Tuple (valid_rows, errors) where:
          - valid_rows is a list of dicts ready for Product(...) creation.
          - errors is a list of friendly error strings with exact CSV row numbers.
    """
    errors: list[str] = []
    valid_rows: list[dict] = []

    cleaned = (csv_text or "").lstrip("\ufeff")  # Handle Excel UTF-8 BOM
    if not cleaned.strip():
        return [], ["The uploaded CSV file is empty."]

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return [], ["Missing CSV header row."]

    normalized_headers = [h.strip() for h in reader.fieldnames if h is not None]
    missing_cols = [c for c in REQUIRED_CSV_COLUMNS if c not in normalized_headers]
    if missing_cols:
        return [], [
            "Missing required column(s): "
            + ", ".join(missing_cols)
            + ". Expected columns: "
            + ", ".join(REQUIRED_CSV_COLUMNS)
        ]

    # Track row numbers starting at 2 (row 1 is the header).
    row_count = 0
    for row_num, raw_row in enumerate(reader, start=2):
        # Skip completely blank trailing lines.
        if not any((v or "").strip() for v in raw_row.values() if isinstance(v, str)):
            continue
        row_count += 1
        row_errors = []

        # Strip keys & values safely
        row = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
        }

        if None in raw_row:
            row_errors.append(f"Row {row_num}: Extra columns detected.")

        name = row.get("name", "")
        category = row.get("category", "")
        supplier_name = row.get("supplier_name", "")

        if not name:
            row_errors.append(f"Row {row_num}: Product name is required.")
        elif len(name) > 120:
            row_errors.append(f"Row {row_num}: Product name exceeds 120 characters.")

        if not category:
            row_errors.append(f"Row {row_num}: Category is required.")
        elif len(category) > 60:
            row_errors.append(f"Row {row_num}: Category exceeds 60 characters.")

        unit_price = None
        try:
            unit_price = parse_positive_price(row.get("unit_price", ""), "unit_price")
        except ValueError as exc:
            row_errors.append(f"Row {row_num}: {exc}")

        stock_qty = None
        try:
            stock_qty = parse_non_negative_int(row.get("stock_qty", ""), "stock_qty")
        except ValueError as exc:
            row_errors.append(f"Row {row_num}: {exc}")

        reorder_level = None
        try:
            reorder_level = parse_non_negative_int(row.get("reorder_level", ""), "reorder_level")
        except ValueError as exc:
            row_errors.append(f"Row {row_num}: {exc}")

        expiry_date = None
        try:
            expiry_date = parse_optional_date(row.get("expiry_date", ""), "expiry_date")
        except ValueError as exc:
            row_errors.append(f"Row {row_num}: {exc}")

        supplier_id = None
        if not supplier_name:
            row_errors.append(f"Row {row_num}: supplier_name is required.")
        else:
            supplier_id = supplier_lookup.get(supplier_name.lower())
            if supplier_id is None:
                row_errors.append(
                    f"Row {row_num}: Unknown supplier '{supplier_name}'. "
                    "Add the supplier first or check spelling."
                )

        if row_errors:
            errors.extend(row_errors)
        else:
            valid_rows.append(
                {
                    "name": name,
                    "category": category,
                    "unit_price": unit_price,
                    "stock_qty": stock_qty,
                    "reorder_level": reorder_level,
                    "expiry_date": expiry_date,
                    "supplier_id": supplier_id,
                }
            )

    if row_count == 0 and not errors:
        errors.append("The CSV file contains headers but no product rows.")

    # All-or-nothing guarantee: return empty valid_rows if any error exists.
    if errors:
        return [], errors
    return valid_rows, []
