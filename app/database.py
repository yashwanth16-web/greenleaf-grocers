"""Database setup and shared SQLAlchemy helpers.

Two important SQLite design choices are implemented here:
1. PRAGMA foreign_keys = ON: SQLite ignores foreign key constraints unless
   explicitly enabled on every connection.
2. MoneyType: Stores INR values as exact integer paise (1 rupee = 100 paise)
   inside SQLite so floating-point bugs like 0.1 + 0.2 = 0.30000000000000004
   can never corrupt a bill or sales report.
"""

from decimal import Decimal
import sqlite3

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Integer, event
from sqlalchemy.engine import Engine
from sqlalchemy.types import TypeDecorator

from app.utils.money import to_decimal, to_paise

db = SQLAlchemy()


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """Turn on foreign key enforcement for every SQLite connection."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()


class MoneyType(TypeDecorator):
    """SQLAlchemy column type mapping Python Decimal rupees <-> SQLite INTEGER paise."""

    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Convert Decimal/str/int rupees into exact integer paise before saving."""
        if value is None:
            return None
        return to_paise(value)

    def process_result_value(self, value, dialect):
        """Convert stored integer paise back into a 2-decimal-place Decimal rupee value."""
        if value is None:
            return None
        if isinstance(value, Decimal):
            return to_decimal(value)
        return (Decimal(int(value)) / Decimal("100")).quantize(Decimal("0.01"))
