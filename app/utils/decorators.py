"""Server-side authorization decorators.

Hiding a link in HTML never secures a page — a user can always type the URL
directly. These decorators enforce role permissions inside Flask before any
view logic executes, returning HTTP 403 Forbidden if unauthorized.
"""

from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def role_required(*allowed_roles):
    """Allow access only to authenticated users with one of allowed_roles."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped_view(*args, **kwargs):
            if current_user.role not in allowed_roles:
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator


def admin_required(view_func):
    """Shorthand decorator for admin-only routes."""
    return role_required("admin")(view_func)
