import re
from datetime import date, datetime, time, timedelta, timezone

from app import db
from app.models import (
    Attendance,
    Course,
    CourseEnrollment,
    Lecture,
    Student,
    User,
)
from conftest import login_as


def test_faculty_report_counts_late_and_unmarked_sessions(client, app, seed):
    with app.app_context():
        first = db.session.get(Lecture, seed["lecture_id"])
        first.lecture_date = date.today()
        first.start_time = time(9)
        first.end_time = time(10)
        enrollment = CourseEnrollment.query.filter_by(
            student_id=seed["student_id"],
            course_id=seed["course_id"],
        ).first()
        enrollment.enrolled_at = datetime.combine(
            date.today(),
            time.min,
            tzinfo=timezone.utc,
        )
        second = Lecture(
            course_id=seed["course_id"],
            lecture_date=date.today(),
            start_time=time(11),
            end_time=time(12),
            venue="Room 101",
        )
        db.session.add(second)
        db.session.flush()
        db.session.add(Attendance(
            student_id=seed["student_id"],
            lecture_id=first.id,
            status="Late",
            method="Manual",
        ))
        db.session.commit()

    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.get(
        "/reports/course/{}?start_date={}&end_date={}".format(
            seed["course_id"], date.today().isoformat(), date.today().isoformat()
        )
    )
    assert response.status_code == 200
    assert b"Eligible sessions</span><strong>2" in response.data
    assert b"Unmarked</th>" in response.data
    assert b"50.0%" in response.data


def test_student_report_only_uses_their_own_attendance(client, app, seed):
    with app.app_context():
        lecture = db.session.get(Lecture, seed["lecture_id"])
        lecture.lecture_date = date.today()
        lecture.start_time = time(9)
        lecture.end_time = time(10)
        enrollment = CourseEnrollment.query.filter_by(
            student_id=seed["student_id"],
            course_id=seed["course_id"],
        ).first()
        enrollment.enrolled_at = datetime.combine(
            date.today(),
            time.min,
            tzinfo=timezone.utc,
        )
        other_user = User(
            name="Other Student",
            email="other-report@test.com",
            password_hash="hashed",
            role="Student",
            is_active=True,
            approval_status="Approved",
        )
        db.session.add(other_user)
        db.session.flush()
        other = Student(
            roll_number="STU002",
            name="Other Student",
            email="other-report@test.com",
            user_id=other_user.id,
        )
        db.session.add(other)
        db.session.flush()
        db.session.add(CourseEnrollment(
            student_id=other.id,
            course_id=seed["course_id"],
            enrolled_at=datetime.combine(
                date.today(),
                time.min,
                tzinfo=timezone.utc,
            ),
        ))
        db.session.add(Attendance(
            student_id=seed["student_id"],
            lecture_id=lecture.id,
            status="Absent",
            method="Manual",
        ))
        db.session.add(Attendance(
            student_id=other.id,
            lecture_id=lecture.id,
            status="Present",
            method="QR",
        ))
        db.session.commit()

    login_as(client, app, seed["student_user_id"], "Student")
    response = client.get(
        "/reports/student?student_id=99999&start_date={}&end_date={}".format(
            date.today().isoformat(), date.today().isoformat()
        )
    )
    assert response.status_code == 200
    assert b"Absent" in response.data
    assert b"Other Student" not in response.data


def test_faculty_cannot_open_another_facultys_report(client, app, seed):
    from app.models import Course
    from werkzeug.security import generate_password_hash

    with app.app_context():
        other = User(
            name="Other Faculty",
            email="other-faculty@test.com",
            password_hash=generate_password_hash("password"),
            role="Faculty",
            is_active=True,
            approval_status="Approved",
        )
        db.session.add(other)
        db.session.flush()
        course = Course(
            course_code="SE502",
            course_name="Other Course",
            faculty_id=other.id,
        )
        db.session.add(course)
        db.session.commit()
        course_id = course.id

    login_as(client, app, seed["faculty_id"], "Faculty")
    assert client.get("/reports/course/{}".format(course_id)).status_code == 404
    assert client.get("/reports/?course_id={}".format(course_id)).status_code == 404


def test_admin_can_view_overall_report(client, app, seed):
    login_as(client, app, seed["admin_id"], "Admin")
    response = client.get("/reports/")
    assert response.status_code == 200
    assert b"SE501" in response.data


def test_dashboard_course_and_date_filters(client, app, seed):
    report_date = date.today()
    with app.app_context():
        enrollment = CourseEnrollment.query.filter_by(
            student_id=seed["student_id"],
            course_id=seed["course_id"],
        ).first()
        enrollment.enrolled_at = datetime.combine(
            report_date,
            time.min,
            tzinfo=timezone.utc,
        )
        next_day_lecture = Lecture(
            course_id=seed["course_id"],
            lecture_date=report_date + timedelta(days=1),
            start_time=time(9),
            end_time=time(10),
            venue="Room 101",
        )
        other_course = Course(
            course_code="SE505",
            course_name="Other Course",
            faculty_id=seed["faculty_id"],
        )
        db.session.add_all([next_day_lecture, other_course])
        db.session.flush()
        db.session.add_all([
            CourseEnrollment(
                student_id=seed["student_id"],
                course_id=other_course.id,
                enrolled_at=datetime.combine(
                    report_date,
                    time.min,
                    tzinfo=timezone.utc,
                ),
            ),
            Lecture(
                course_id=other_course.id,
                lecture_date=report_date,
                start_time=time(9),
                end_time=time(10),
                venue="Room 102",
            ),
        ])
        db.session.commit()

    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.get(
        "/reports/?course_id={}&start_date={}&end_date={}".format(
            seed["course_id"],
            report_date.isoformat(),
            report_date.isoformat(),
        )
    )
    assert response.status_code == 200
    table_rows = response.data.split(b"<tbody>", 1)[1].split(b"</tbody>", 1)[0]
    assert b"SE501" in table_rows
    assert b"SE505" not in table_rows
    cells = [
        b" ".join(re.sub(rb"<[^>]+>", b"", cell).split())
        for cell in re.findall(rb"<td>(.*?)</td>", table_rows, re.S)
    ]
    assert cells == [
        b"SE501 - Software Engineering",
        b"1",
        b"1",
        b"0",
        b"0",
        b"0",
        b"1",
        b"0.0%",
    ]


def test_report_rejects_invalid_and_overlong_date_ranges(client, app, seed):
    login_as(client, app, seed["faculty_id"], "Faculty")
    assert client.get("/reports/?start_date=bad&end_date=2027-01-01").status_code == 400
    assert client.get(
        "/reports/?start_date=2027-02-01&end_date=2027-01-01"
    ).status_code == 400
    assert client.get(
        "/reports/?start_date=2025-01-01&end_date=2027-01-01"
    ).status_code == 400
