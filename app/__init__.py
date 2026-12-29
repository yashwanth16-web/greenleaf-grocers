"""GreenLeaf Grocers Flask application factory.

Using an app factory (`create_app`) lets us build separate app instances
for development, production, and pytest testing without global state leaks.
"""

from datetime import date, datetime
import os

from flask import Flask, render_template
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app.database import db
from app.utils.money import format_inr
from config import CONFIG_MAP, INSTANCE_DIR

login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask application instance."""
    app = Flask(__name__)

    env = config_name or os.environ.get("FLASK_ENV", "default")
    config_cls = CONFIG_MAP.get(env, CONFIG_MAP["default"])
    app.config.from_object(config_cls)

    # Ensure instance/ exists for the SQLite database file (not needed for :memory: tests).
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

    # Initialize Flask extensions
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to access GreenLeaf Grocers."
    login_manager.login_message_category = "warning"

    # Import models so SQLAlchemy registers metadata before create_all().
    from app.models.user import User  # noqa: F401
    from app.models.supplier import Supplier  # noqa: F401
    from app.models.product import Product  # noqa: F401
    from app.models.sale import Sale, SaleItem  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # Register template filters and global template context
    app.jinja_env.filters["inr"] = format_inr

    @app.context_processor
    def inject_globals():
        return {
            "store_name": app.config["STORE_NAME"],
            "store_address": app.config["STORE_ADDRESS"],
            "store_phone": app.config["STORE_PHONE"],
            "store_email": app.config["STORE_EMAIL"],
            "store_gst": app.config["STORE_GST"],
            "current_year": datetime.now().year,
            "today": date.today(),
        }

    # Register blueprints
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.billing import billing_bp
    from app.routes.products import products_bp
    from app.routes.reports import reports_bp
    from app.routes.suppliers import suppliers_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(suppliers_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(reports_bp)

    # Custom friendly error pages — never expose raw tracebacks to users.
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        db.create_all()

    return app
