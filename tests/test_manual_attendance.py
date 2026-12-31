from conftest import login_as
from app.models import Attendance


def test_faculty_records_enrolled_student_attendance(client, app, seed):
    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.post(
        f"/manual/{seed['lecture_id']}",
        data={f"status_{seed['student_id']}": "Present"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        record = Attendance.query.filter_by(
            student_id=seed["student_id"], lecture_id=seed["lecture_id"]
        ).first()
        assert record is not None
        assert record.status == "Present"
        assert record.method == "Manual"


def test_faculty_cannot_access_another_facultys_lecture(client, app, seed):
    # The seeded lecture belongs to the seeded faculty; another faculty has no ownership.
    from app import db
    from app.models import User, Course, Lecture
    from datetime import date, time
    from werkzeug.security import generate_password_hash
    with app.app_context():
        other = User(name="Other Faculty", email="other@test.com",
                     password_hash=generate_password_hash("password"),
                     role="Faculty", is_active=True)
        db.session.add(other)
        db.session.flush()
        course = Course(course_code="SE502", course_name="Other Course",
                        faculty_id=other.id)
        db.session.add(course)
        db.session.flush()
        lecture = Lecture(course_id=course.id, lecture_date=date.today(),
                          start_time=time(11), end_time=time(12), venue="Room 2")
        db.session.add(lecture)
        db.session.commit()
        other_id, lecture_id = other.id, lecture.id
    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.get(f"/manual/{lecture_id}", follow_redirects=False)
    assert response.status_code == 302
