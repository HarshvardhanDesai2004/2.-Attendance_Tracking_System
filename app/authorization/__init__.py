from functools import wraps

from flask import flash, redirect, session, url_for

from app import db
from app.models import User


def _current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = _current_user()
        if not user or not user.is_active:
            session.clear()
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))

        # Refresh role/name from the database; do not trust stale session values.
        session["user_role"] = user.role
        session["user_name"] = user.name
        return view(*args, **kwargs)

    return wrapped_view


def role_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            user = _current_user()
            if not user or not user.is_active:
                session.clear()
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login"))

            session["user_role"] = user.role
            session["user_name"] = user.name

            if user.role not in allowed_roles:
                flash("You are not authorized to access this page.", "danger")
                return redirect(url_for("auth.dashboard"))

            return view(*args, **kwargs)
        return wrapped_view
    return decorator
