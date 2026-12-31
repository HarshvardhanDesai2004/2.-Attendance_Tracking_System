
from flask import Blueprint

qr_bp = Blueprint("qr", __name__, url_prefix="/qr")

from app.qr_attendance import routes
