from datetime import datetime, timedelta, timezone
from conftest import login_as
from app import db
from app.models import QRAttendanceSession, Attendance


def test_student_records_qr_attendance_once(client, app, seed):
    with app.app_context():
        qr_session = QRAttendanceSession(
            lecture_id=seed["lecture_id"], token="valid-test-token",
            created_by=seed["faculty_id"],
            created_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            is_active=True,
        )
        db.session.add(qr_session)
        db.session.commit()
    login_as(client, app, seed["student_user_id"], "Student")
    response = client.post("/qr/scan/valid-test-token", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        records = Attendance.query.filter_by(
            student_id=seed["student_id"], lecture_id=seed["lecture_id"]
        ).all()
        assert len(records) == 1
        assert records[0].method == "QR"
    client.post("/qr/scan/valid-test-token", follow_redirects=True)
    with app.app_context():
        assert Attendance.query.filter_by(
            student_id=seed["student_id"], lecture_id=seed["lecture_id"]
        ).count() == 1


def test_expired_qr_is_rejected(client, app, seed):
    with app.app_context():
        qr_session = QRAttendanceSession(
            lecture_id=seed["lecture_id"], token="expired-token",
            created_by=seed["faculty_id"],
            created_at=datetime.now(timezone.utc) - timedelta(minutes=20),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            is_active=True,
        )
        db.session.add(qr_session)
        db.session.commit()
    login_as(client, app, seed["student_user_id"], "Student")
    response = client.get("/qr/scan/expired-token", follow_redirects=True)
    assert b"expired or inactive" in response.data
