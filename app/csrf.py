import secrets
from functools import wraps

from flask import abort, request, session


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def csrf_protect(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if request.method != "POST":
            return view(*args, **kwargs)
        expected = session.get("_csrf_token")
        submitted = request.form.get("csrf_token", "")
        if (
            not expected
            or not submitted
            or not secrets.compare_digest(expected, submitted)
        ):
            abort(400, description="Invalid or missing CSRF token.")
        return view(*args, **kwargs)

    return wrapped_view
