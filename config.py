"""Application configuration classes for GreenLeaf Grocers.

Using separate config classes (Development, Testing, Production) keeps
test databases completely isolated from the store's real SQLite file.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


class Config:
    """Base configuration shared across all environments."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "greenleaf-dev-secret-key-change-in-prod")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'greenleaf.db').as_posix()}"
    )
    WTF_CSRF_ENABLED = True
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB limit for CSV uploads
    STORE_NAME = "GreenLeaf Grocers"
    STORE_ADDRESS = "14 MG Road, Indiranagar, Bengaluru 560038"
    STORE_PHONE = "+91 80 4123 5678"
    STORE_EMAIL = "hello@greenleafgrocers.in"
    STORE_GST = "29AABCG1234F1Z5"
    CURRENCY_SYMBOL = "₹"
    EXPIRY_ALERT_DAYS = 15
    SLOW_MOVING_DAYS = 30
    SLOW_MOVING_THRESHOLD = 5
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class DevelopmentConfig(Config):
    """Local development settings."""

    DEBUG = True


class TestingConfig(Config):
    """Isolated settings for automated pytest runs."""

    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = False  # Disabled in unit tests for simpler form POST checks; CSRF tested separately if needed
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    """Production settings (expects SECRET_KEY from environment)."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
