
from flask import Flask, redirect, url_for, render_template
from flask_sqlalchemy import SQLAlchemy

from config import Config

db = SQLAlchemy()


def create_app(config_class=Config):
    app = Flask(__name__)

    # Load default configuration
    app.config.from_object(Config)

    # Support dictionary configuration used by pytest
    if isinstance(config_class, dict):
        app.config.update(config_class)
    elif config_class is not Config:
        app.config.from_object(config_class)

    # Ensure a database URL is always configured
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///attendance.db"

    app.config.setdefault("SQLALCHEMY_TRACK_MODIFICATIONS", False)

    # Initialize database
    db.init_app(app)

    # Import models before creating tables
    from app import models

    # Import blueprints
    from app.auth import auth_bp
    from app.attendance.routes import attendance_bp
    from app.qr_attendance import qr_bp
    from app.leave import leave_bp
    from app.notifications import notifications_bp
    from app.reports import reports_bp
    from app.regularization import regularization_bp

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(qr_bp)
    app.register_blueprint(leave_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(regularization_bp)

    from app.csrf import csrf_token

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": csrf_token}

    # Create database tables
    with app.app_context():
        db.create_all()

    # Health check
    @app.route("/health")
    def health():
        try:
            db.session.execute(db.text("SELECT 1"))
            return {
                "status": "healthy",
                "database": "connected"
            }, 200
        except Exception:
            db.session.rollback()
            return {
                "status": "unhealthy",
                "database": "disconnected"
            }, 500

    # Home page
    @app.route("/")
    def index():
        return redirect(url_for("auth.dashboard"))

    # Error handlers
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    return app
