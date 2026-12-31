# System Architecture

Browser → Flask routes/blueprints → authorization decorators → SQLAlchemy models → SQLite database.

Blueprints:
- `auth`: login, dashboard, logout
- `attendance`: faculty/admin manual attendance
- `qr`: QR generation, display, image and student scan
- `leave`: student leave and role-based approval
- `notifications`: student inbox and admin send/broadcast

Templates are under `app/templates`; shared styles are in `app/static/css/style.css`.
