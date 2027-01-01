import pytest

from app import db
from app.models import User
from conftest import login_as


def test_login_success(client, seed):
    response = client.post("/login", data={
        "email": "student@test.com", "password": "StudentPass123!"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Dashboard" in response.data or b"Student User" in response.data


def test_login_rejects_invalid_password(client, seed):
    response = client.post("/login", data={
        "email": "student@test.com", "password": "wrong"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_inactive_user_cannot_login(client, app, seed):
    with app.app_context():
        user = User.query.filter_by(email="student@test.com").first()
        user.is_active = False
        from app import db
        db.session.commit()
    response = client.post("/login", data={
        "email": "student@test.com", "password": "StudentPass123!"
    }, follow_redirects=True)
    assert b"Invalid email or password" in response.data


@pytest.mark.parametrize(
    "path,method",
    [
        ("/admin/registrations", "get"),
        ("/admin/registrations/approve/{}", "post"),
        ("/admin/registrations/reject/{}", "post"),
    ],
)
@pytest.mark.parametrize("revocation", ["deactivated", "demoted"])
def test_admin_registration_routes_recheck_current_user(
    client, app, seed, path, method, revocation
):
    with app.app_context():
        admin = db.session.get(User, seed["admin_id"])
        if revocation == "deactivated":
            admin.is_active = False
        else:
            admin.role = "Faculty"

        pending_user = User(
            name="Pending Student",
            email="pending@test.com",
            password_hash="hashed",
            role="Student",
            is_active=False,
            approval_status="Pending",
        )
        db.session.add(pending_user)
        db.session.commit()
        pending_user_id = pending_user.id

    login_as(client, app, seed["admin_id"], "Admin")
    target_path = path.format(pending_user_id) if "{}" in path else path
    response = getattr(client, method)(
        target_path,
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with app.app_context():
        pending_user = db.session.get(User, pending_user_id)
        assert pending_user.approval_status == "Pending"
        assert pending_user.is_active is False
