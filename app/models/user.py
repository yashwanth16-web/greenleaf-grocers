"""User model for authentication and role-based access control."""

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.database import db


class User(UserMixin, db.Model):
    """Represents a store staff account (admin or cashier)."""

    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('admin', 'cashier')", name="ck_users_role"),
    )

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="cashier")

    sales = db.relationship("Sale", back_populates="cashier", lazy="dynamic")

    def get_id(self):
        """Required by Flask-Login because our primary key is user_id, not id."""
        return str(self.user_id)

    def set_password(self, plain_password: str) -> None:
        """Hash and store the password using Werkzeug's salted PBKDF2/scrypt hash."""
        self.password_hash = generate_password_hash(plain_password)

    def check_password(self, plain_password: str) -> bool:
        """Verify a plaintext password against the stored hash."""
        return check_password_hash(self.password_hash, plain_password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"
