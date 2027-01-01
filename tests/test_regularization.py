from datetime import date, datetime, time, timedelta, timezone

from app import db
from app.models import (
    Attendance,
    AttendanceRegularizationRequest,
    AuditLog,
    Course,
    CourseEnrollment,
    Lecture,
    Notification,
    Student,
    User,
)
from conftest import csrf_token_from_page, login_as


def _make_lecture_past(app, seed):
    with app.app_context():
        lecture = db.session.get(Lecture, seed["lecture_id"])
        lecture.lecture_date = date.today() - timedelta(days=1)
        lecture.start_time = time(9)
        lecture.end_time = time(10)
        enrollment = CourseEnrollment.query.filter_by(
            student_id=seed["student_id"],
            course_id=seed["course_id"],
        ).first()
        enrollment.enrolled_at = datetime.combine(
            lecture.lecture_date,
            time.min,
            tzinfo=timezone.utc,
        )
        db.session.commit()
        return lecture.id


def _create_request(app, seed, original_status=None, requested_status="Present"):
    with app.app_context():
        item = AttendanceRegularizationRequest(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
            original_status=original_status,
            requested_status=requested_status,
            reason="Attendance was recorded incorrectly",
            status="Submitted",
        )
        db.session.add(item)
        db.session.commit()
        return item.id


def _set_csrf(client, token="test-csrf-token"):
    with client.session_transaction() as session:
        session["_csrf_token"] = token
    return token


def test_student_submits_request_for_missing_attendance(client, app, seed):
    _make_lecture_past(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    token = csrf_token_from_page(client, "/regularization/request")
    response = client.post(
        "/regularization/request",
        data={
            "csrf_token": token,
            "lecture_id": seed["lecture_id"],
            "requested_status": "Present",
            "reason": "I attended but was not marked",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        item = AttendanceRegularizationRequest.query.one()
        assert item.student_id == seed["student_id"]
        assert item.original_status is None
        assert item.status == "Submitted"
        request_id = item.id
    assert b"Submitted" in response.data
    assert client.get(
        "/regularization/view/{}".format(request_id)
    ).status_code == 200


def test_regularization_rejects_missing_csrf_token(client, app, seed):
    _make_lecture_past(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    response = client.post(
        "/regularization/request",
        data={
            "lecture_id": seed["lecture_id"],
            "requested_status": "Present",
            "reason": "I attended but was not marked",
        },
    )
    assert response.status_code == 400


def test_invalid_csrf_token_is_rejected(client, app, seed):
    _make_lecture_past(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    _set_csrf(client, "expected-token")
    response = client.post(
        "/regularization/request",
        data={
            "csrf_token": "attacker-token",
            "lecture_id": seed["lecture_id"],
            "requested_status": "Present",
            "reason": "I attended but was not marked",
        },
    )
    assert response.status_code == 400


def test_invalid_status_and_short_reason_are_rejected(client, app, seed):
    _make_lecture_past(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    token = _set_csrf(client)
    for requested_status, reason in (
        ("Excused", "I attended"),
        ("Present", "No"),
    ):
        response = client.post(
            "/regularization/request",
            data={
                "csrf_token": token,
                "lecture_id": seed["lecture_id"],
                "requested_status": requested_status,
                "reason": reason,
            },
            follow_redirects=True,
        )
        assert b"valid requested attendance status" in response.data or b"5 to 2000" in response.data
    with app.app_context():
        assert AttendanceRegularizationRequest.query.count() == 0


def test_duplicate_open_request_is_rejected(client, app, seed):
    _make_lecture_past(app, seed)
    _create_request(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    token = _set_csrf(client)
    response = client.post(
        "/regularization/request",
        data={
            "csrf_token": token,
            "lecture_id": seed["lecture_id"],
            "requested_status": "Late",
            "reason": "The attendance record is incorrect",
        },
        follow_redirects=True,
    )
    assert b"already pending" in response.data
    with app.app_context():
        assert AttendanceRegularizationRequest.query.count() == 1


def test_student_cannot_request_for_non_enrolled_course(client, app, seed):
    _make_lecture_past(app, seed)
    with app.app_context():
        faculty = db.session.get(User, seed["faculty_id"])
        course = Course(
            course_code="SE503",
            course_name="Unenrolled Course",
            faculty_id=faculty.id,
        )
        db.session.add(course)
        db.session.flush()
        lecture = Lecture(
            course_id=course.id,
            lecture_date=date.today() - timedelta(days=1),
            start_time=time(9),
            end_time=time(10),
        )
        db.session.add(lecture)
        db.session.commit()
        lecture_id = lecture.id
    login_as(client, app, seed["student_user_id"], "Student")
    token = _set_csrf(client)
    response = client.post(
        "/regularization/request",
        data={
            "csrf_token": token,
            "lecture_id": lecture_id,
            "requested_status": "Present",
            "reason": "I attended but was not marked",
        },
        follow_redirects=True,
    )
    assert b"not enrolled" in response.data
    with app.app_context():
        assert AttendanceRegularizationRequest.query.count() == 0


def test_student_cannot_request_future_lecture_correction(client, app, seed):
    with app.app_context():
        lecture = db.session.get(Lecture, seed["lecture_id"])
        lecture.lecture_date = date.today() + timedelta(days=1)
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
        db.session.commit()
    login_as(client, app, seed["student_user_id"], "Student")
    token = _set_csrf(client)
    response = client.post(
        "/regularization/request",
        data={
            "csrf_token": token,
            "lecture_id": seed["lecture_id"],
            "requested_status": "Present",
            "reason": "I attended but was not marked",
        },
        follow_redirects=True,
    )
    assert b"only after the lecture ends" in response.data
    with app.app_context():
        assert AttendanceRegularizationRequest.query.count() == 0


def test_faculty_approval_creates_attendance_and_audit_notification(
    client, app, seed
):
    _make_lecture_past(app, seed)
    request_id = _create_request(app, seed)
    login_as(client, app, seed["faculty_id"], "Faculty")
    token = csrf_token_from_page(
        client, "/regularization/view/{}".format(request_id)
    )
    response = client.post(
        "/regularization/approve/{}".format(request_id),
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        record = Attendance.query.filter_by(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
        ).one()
        assert record.status == "Present"
        assert record.method == "Regularization"
        item = db.session.get(AttendanceRegularizationRequest, request_id)
        assert item.status == "Approved"
        assert item.reviewed_by == seed["faculty_id"]
        assert AuditLog.query.filter_by(
            entity_type="AttendanceRegularizationRequest",
            entity_id=request_id,
        ).count() == 1
        assert Notification.query.filter_by(
            student_id=seed["student_id"],
            notification_type="Attendance Regularization",
        ).count() == 1


def test_admin_override_can_approve_regularization(client, app, seed):
    _make_lecture_past(app, seed)
    request_id = _create_request(app, seed)
    login_as(client, app, seed["admin_id"], "Admin")
    token = csrf_token_from_page(
        client, "/regularization/view/{}".format(request_id)
    )
    response = client.post(
        "/regularization/approve/{}".format(request_id),
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        item = db.session.get(AttendanceRegularizationRequest, request_id)
        assert item.status == "Approved"
        assert item.reviewed_by == seed["admin_id"]


def test_stale_request_closes_as_conflict_without_overwriting_attendance(
    client, app, seed
):
    _make_lecture_past(app, seed)
    with app.app_context():
        db.session.add(Attendance(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
            status="Absent",
            method="Manual",
        ))
        db.session.commit()
    request_id = _create_request(app, seed, original_status="Absent")
    with app.app_context():
        record = Attendance.query.filter_by(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
        ).one()
        record.status = "Late"
        db.session.commit()

    login_as(client, app, seed["faculty_id"], "Faculty")
    token = csrf_token_from_page(
        client, "/regularization/view/{}".format(request_id)
    )
    client.post(
        "/regularization/approve/{}".format(request_id),
        data={"csrf_token": token},
    )
    with app.app_context():
        record = Attendance.query.filter_by(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
        ).one()
        item = db.session.get(AttendanceRegularizationRequest, request_id)
        assert record.status == "Late"
        assert item.status == "Conflict"
        assert "Attendance changed" in item.reviewer_comments


def test_rejection_does_not_change_attendance(client, app, seed):
    _make_lecture_past(app, seed)
    with app.app_context():
        db.session.add(Attendance(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
            status="Absent",
            method="Manual",
        ))
        db.session.commit()
    request_id = _create_request(app, seed, original_status="Absent")
    login_as(client, app, seed["faculty_id"], "Faculty")
    token = csrf_token_from_page(
        client, "/regularization/view/{}".format(request_id)
    )
    response = client.post(
        "/regularization/reject/{}".format(request_id),
        data={"csrf_token": token, "comments": "No supporting information"},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(
            AttendanceRegularizationRequest, request_id
        ).status == "Rejected"
        assert Attendance.query.filter_by(
            student_id=seed["student_id"],
            lecture_id=seed["lecture_id"],
        ).one().status == "Absent"


def test_rejection_requires_a_reason(client, app, seed):
    _make_lecture_past(app, seed)
    request_id = _create_request(app, seed)
    login_as(client, app, seed["faculty_id"], "Faculty")
    token = csrf_token_from_page(
        client, "/regularization/view/{}".format(request_id)
    )
    response = client.post(
        "/regularization/reject/{}".format(request_id),
        data={"csrf_token": token, "comments": " "},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(
            AttendanceRegularizationRequest, request_id
        ).status == "Submitted"


def test_student_cannot_view_another_students_request(client, app, seed):
    _make_lecture_past(app, seed)
    with app.app_context():
        other_user = User(
            name="Other Student",
            email="other-student@test.com",
            password_hash="hashed",
            role="Student",
            is_active=True,
            approval_status="Approved",
        )
        db.session.add(other_user)
        db.session.flush()
        other_student = Student(
            roll_number="STU002",
            name="Other Student",
            email="other-student@test.com",
            user_id=other_user.id,
        )
        db.session.add(other_student)
        db.session.flush()
        request_row = AttendanceRegularizationRequest(
            student_id=other_student.id,
            lecture_id=seed["lecture_id"],
            original_status=None,
            requested_status="Present",
            reason="I attended but was not marked",
            status="Submitted",
        )
        db.session.add(request_row)
        db.session.commit()
        request_id = request_row.id
        other_user_id = other_user.id

    login_as(client, app, seed["student_user_id"], "Student")
    response = client.get("/regularization/view/{}".format(request_id))
    assert response.status_code == 404


def test_student_cannot_approve_own_request(client, app, seed):
    _make_lecture_past(app, seed)
    request_id = _create_request(app, seed)
    login_as(client, app, seed["student_user_id"], "Student")
    token = _set_csrf(client)
    response = client.post(
        "/regularization/approve/{}".format(request_id),
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(
            AttendanceRegularizationRequest, request_id
        ).status == "Submitted"


def test_faculty_cannot_review_request_for_another_facultys_course(
    client, app, seed
):
    with app.app_context():
        other_faculty = User(
            name="Other Faculty",
            email="other-reviewer@test.com",
            password_hash="hashed",
            role="Faculty",
            is_active=True,
            approval_status="Approved",
        )
        db.session.add(other_faculty)
        db.session.flush()
        course = Course(
            course_code="SE504",
            course_name="Other Faculty Course",
            faculty_id=other_faculty.id,
        )
        db.session.add(course)
        db.session.flush()
        lecture = Lecture(
            course_id=course.id,
            lecture_date=date.today() - timedelta(days=1),
            start_time=time(9),
            end_time=time(10),
        )
        db.session.add(lecture)
        db.session.flush()
        enrollment = CourseEnrollment(
            student_id=seed["student_id"],
            course_id=course.id,
            enrolled_at=datetime.combine(
                lecture.lecture_date,
                time.min,
                tzinfo=timezone.utc,
            ),
        )
        db.session.add(enrollment)
        item = AttendanceRegularizationRequest(
            student_id=seed["student_id"],
            lecture_id=lecture.id,
            original_status=None,
            requested_status="Present",
            reason="I attended but was not marked",
            status="Submitted",
        )
        db.session.add(item)
        db.session.commit()
        request_id = item.id

    login_as(client, app, seed["faculty_id"], "Faculty")
    token = _set_csrf(client)
    response = client.post(
        "/regularization/approve/{}".format(request_id),
        data={"csrf_token": token},
    )
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(
            AttendanceRegularizationRequest, request_id
        ).status == "Submitted"


def test_admin_can_view_all_pending_requests(client, app, seed):
    _make_lecture_past(app, seed)
    _create_request(app, seed)
    login_as(client, app, seed["admin_id"], "Admin")
    response = client.get("/regularization/pending")
    assert response.status_code == 200
    assert b"Student User" in response.data
