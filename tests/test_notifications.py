from conftest import login_as
from app import db
from app.models import Notification


def test_admin_sends_notification_to_student(client, app, seed):
    login_as(client, app, seed["admin_id"], "Admin")
    response = client.post("/notifications/send", data={
        "student_id": str(seed["student_id"]),
        "message": "Attendance report is available.",
        "notification_type": "General"
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        note = Notification.query.filter_by(student_id=seed["student_id"]).first()
        assert note is not None
        assert note.delivery_status == "Pending"


def test_student_marks_own_notification_as_read(client, app, seed):
    with app.app_context():
        note = Notification(student_id=seed["student_id"],
                            message="Please check your attendance.",
                            notification_type="General",
                            delivery_status="Pending")
        db.session.add(note)
        db.session.commit()
        note_id = note.id
    login_as(client, app, seed["student_user_id"], "Student")
    response = client.post(f"/notifications/read/{note_id}", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Notification, note_id).delivery_status == "Read"


def test_student_cannot_mark_another_students_notification(client, app, seed):
    # A foreign notification ID is not accessible to the student.
    with app.app_context():
        from app.models import User, Student
        from werkzeug.security import generate_password_hash
        other_user = User(name="Other", email="other-student@test.com",
                          password_hash=generate_password_hash("password"),
                          role="Student", is_active=True)
        db.session.add(other_user)
        db.session.flush()
        other_student = Student(roll_number="STU002", name="Other",
                                email="other-student@test.com", user_id=other_user.id)
        db.session.add(other_student)
        db.session.flush()
        note = Notification(student_id=other_student.id, message="Private",
                            notification_type="General", delivery_status="Pending")
        db.session.add(note)
        db.session.commit()
        note_id = note.id
    login_as(client, app, seed["student_user_id"], "Student")
    client.post(f"/notifications/read/{note_id}", follow_redirects=True)
    with app.app_context():
        assert db.session.get(Notification, note_id).delivery_status == "Pending"
