from datetime import date, timedelta
from conftest import login_as
from app import db
from app.models import LeaveApplication, Notification


def test_student_submits_leave(client, app, seed):
    login_as(client, app, seed["student_user_id"], "Student")
    future = (date.today() + timedelta(days=2)).isoformat()
    response = client.post("/leave/apply", data={
        "leave_type": "Medical Leave", "from_date": future,
        "to_date": future, "reason": "Medical appointment"
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        leave = LeaveApplication.query.first()
        assert leave is not None
        assert leave.status == "Submitted"
        assert leave.current_approver_role == "Faculty"


def test_only_assigned_role_can_approve_leave(client, app, seed):
    with app.app_context():
        leave = LeaveApplication(
            student_id=seed["student_id"], leave_type="Personal Leave",
            from_date=date.today() + timedelta(days=1),
            to_date=date.today() + timedelta(days=1), reason="Personal matter",
            status="Submitted", current_approver_role="Faculty"
        )
        db.session.add(leave)
        db.session.commit()
        leave_id = leave.id
    login_as(client, app, seed["hod_id"], "HoD")
    response = client.post(f"/leave/approve/{leave_id}", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        leave = db.session.get(LeaveApplication, leave_id)
        assert leave.current_approver_role == "Faculty"


def test_faculty_forwards_leave_to_hod(client, app, seed):
    with app.app_context():
        leave = LeaveApplication(
            student_id=seed["student_id"], leave_type="Personal Leave",
            from_date=date.today() + timedelta(days=1),
            to_date=date.today() + timedelta(days=1), reason="Personal matter",
            status="Submitted", current_approver_role="Faculty"
        )
        db.session.add(leave)
        db.session.commit()
        leave_id = leave.id
    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.post(f"/leave/approve/{leave_id}", data={"comments": "Reviewed"})
    assert response.status_code == 302
    with app.app_context():
        leave = db.session.get(LeaveApplication, leave_id)
        assert leave.current_approver_role == "HoD"
        assert Notification.query.filter_by(student_id=seed["student_id"]).count() == 1
