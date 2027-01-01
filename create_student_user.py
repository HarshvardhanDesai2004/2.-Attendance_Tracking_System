from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User, Student


def main():
    app = create_app()
    with app.app_context():
        user = User.query.filter_by(email="rahul@attendance.com").first()
        if user is None:
            user = User(
                name="Rahul",
                email="rahul@attendance.com",
                password_hash=generate_password_hash("Student@123"),
                role="Student",
                is_active=True,
                approval_status="Approved",
            )
            db.session.add(user)
            db.session.flush()

        student = Student.query.filter_by(roll_number="STU001").first()
        if student is None:
            student = Student(
                roll_number="STU001",
                name=user.name,
                email=user.email,
                user_id=user.id,
            )
            db.session.add(student)
        elif student.user_id is None:
            student.user_id = user.id
        elif student.user_id != user.id:
            raise RuntimeError("STU001 is already linked to another account.")

        db.session.commit()
        print("Student account ready: rahul@attendance.com / Student@123")


if __name__ == "__main__":
    main()
