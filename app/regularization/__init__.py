from flask import Blueprint

regularization_bp = Blueprint(
    "regularization",
    __name__,
    url_prefix="/regularization"
)

from app.regularization import routes  # noqa: E402,F401
