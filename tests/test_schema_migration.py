from sqlalchemy import create_engine, inspect, text

from migrations.upgrade_attendance_schema import upgrade_schema


def test_migration_preserves_existing_users_and_adds_service_schema(tmp_path):
    database_path = tmp_path / "legacy_attendance.db"
    engine = create_engine("sqlite:///" + str(database_path))
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL, "
            "email VARCHAR(120) NOT NULL, password_hash VARCHAR(255) NOT NULL, "
            "role VARCHAR(30) NOT NULL, is_active BOOLEAN NOT NULL, "
            "created_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO users "
            "(id, name, email, password_hash, role, is_active) "
            "VALUES (1, 'Active', 'active@test.com', 'hash', 'Student', 1), "
            "(2, 'Inactive', 'inactive@test.com', 'hash', 'Student', 0)"
        ))

    upgrade_schema(engine)

    inspector = inspect(engine)
    assert "approval_status" in {
        column["name"] for column in inspector.get_columns("users")
    }
    assert "attendance_regularization_requests" in inspector.get_table_names()
    with engine.connect() as connection:
        statuses = connection.execute(text(
            "SELECT id, approval_status FROM users ORDER BY id"
        )).all()
    assert statuses == [(1, "Approved"), (2, "Pending")]
    engine.dispose()
