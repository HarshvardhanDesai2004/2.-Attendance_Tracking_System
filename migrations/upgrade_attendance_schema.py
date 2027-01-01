from sqlalchemy import create_engine, inspect, text

from app import db
import app.models  # noqa: F401
from config import Config


def upgrade_schema(engine):
    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "This migration currently supports SQLite databases only."
        )

    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        raise RuntimeError(
            "The users table is missing. Initialize the existing schema first."
        )

    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "approval_status" not in user_columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE users ADD COLUMN approval_status "
                "VARCHAR(20) NOT NULL DEFAULT 'Approved'"
            ))
            connection.execute(text(
                "UPDATE users SET approval_status = "
                "CASE WHEN is_active = 1 THEN 'Approved' ELSE 'Pending' END"
            ))

    db.metadata.create_all(engine)


def main():
    engine = create_engine(Config.SQLALCHEMY_DATABASE_URI)
    try:
        upgrade_schema(engine)
    finally:
        engine.dispose()
    print("Attendance schema upgrade completed.")


if __name__ == "__main__":
    main()
