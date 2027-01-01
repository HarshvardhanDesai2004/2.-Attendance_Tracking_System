from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User


def main():
    app = create_app()
    with app.app_context():
        user = User.query.filter_by(email="admin@attendance.com").first()
        if user is None:
            user = User(
                name="System Admin",
                email="admin@attendance.com",
                password_hash=generate_password_hash("Admin@123"),
                role="Admin",
                is_active=True,
                approval_status="Approved",
            )
            db.session.add(user)
            db.session.commit()
            print("Admin account created: admin@attendance.com / Admin@123")
        else:
            print("Admin account already exists; password was not changed.")


if __name__ == "__main__":
    main()
