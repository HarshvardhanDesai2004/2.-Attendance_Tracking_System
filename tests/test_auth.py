from app.models import User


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
