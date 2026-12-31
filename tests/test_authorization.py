from conftest import login_as


def test_student_cannot_open_manual_attendance(client, app, seed):
    login_as(client, app, seed["student_user_id"], "Student")
    response = client.get("/manual", follow_redirects=False)
    assert response.status_code == 302


def test_faculty_can_open_manual_attendance(client, app, seed):
    login_as(client, app, seed["faculty_id"], "Faculty")
    response = client.get("/manual")
    assert response.status_code == 200


def test_stale_or_unknown_user_session_is_cleared(client):
    with client.session_transaction() as session:
        session["user_id"] = 99999
        session["user_role"] = "Admin"
    response = client.get("/manual", follow_redirects=False)
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert "user_id" not in session
