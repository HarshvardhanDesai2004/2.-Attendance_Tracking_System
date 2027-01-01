import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User, Student, Course, CourseEnrollment, Lecture


@pytest.fixture()
def app():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
    })
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def seed(app):
    with app.app_context():
        admin = User(name="Admin User", email="admin@test.com",
                     password_hash=generate_password_hash("AdminPass123!"),
                     role="Admin", is_active=True,
                     approval_status="Approved")
        faculty = User(name="Faculty User", email="faculty@test.com",
                       password_hash=generate_password_hash("FacultyPass123!"),
                       role="Faculty", is_active=True,
                       approval_status="Approved")
        student_user = User(name="Student User", email="student@test.com",
                            password_hash=generate_password_hash("StudentPass123!"),
                            role="Student", is_active=True,
                            approval_status="Approved")
        hod = User(name="HoD User", email="hod@test.com",
                   password_hash=generate_password_hash("HodPass123!"),
                   role="HoD", is_active=True,
                   approval_status="Approved")
        db.session.add_all([admin, faculty, student_user, hod])
        db.session.flush()

        student = Student(roll_number="STU001", name="Student User",
                          email="student@test.com", user_id=student_user.id)
        course = Course(course_code="SE501", course_name="Software Engineering",
                        faculty_id=faculty.id)
        db.session.add_all([student, course])
        db.session.flush()
        enrollment = CourseEnrollment(student_id=student.id, course_id=course.id)
        lecture = Lecture(course_id=course.id)
        from datetime import date, time
        lecture.lecture_date = date.today()
        lecture.start_time = time(9, 0)
        lecture.end_time = time(10, 0)
        lecture.venue = "Room 101"
        db.session.add_all([enrollment, lecture])
        db.session.commit()
        return {
            "admin_id": admin.id, "faculty_id": faculty.id,
            "student_user_id": student_user.id, "hod_id": hod.id,
            "student_id": student.id, "course_id": course.id,
            "lecture_id": lecture.id,
        }


def login_as(client, app, user_id, role, name="Test User"):
    with client.session_transaction() as session:
        session["user_id"] = user_id
        session["user_role"] = role
        session["user_name"] = name


def csrf_token_from_page(client, path):
    response = client.get(path)
    assert response.status_code == 200
    with client.session_transaction() as session:
        return session["_csrf_token"]
