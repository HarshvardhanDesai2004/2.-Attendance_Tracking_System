# Testing

## Executed result

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: **38 passed, 8 warnings**.

The warnings are SQLAlchemy `LegacyAPIWarning` messages from existing `Query.get()` usage in manual/QR attendance tests. No test failures were reported.

## Coverage

The suite covers login and authorization; manual attendance; QR attendance and expiry; leave workflows; notification ownership/read state; student and Faculty/Admin reports; report date boundaries and authorization; regularization submission, CSRF, duplicate/conflicting requests, Faculty/Admin decisions, ownership, audit and notification side effects; and the SQLite schema upgrade.

The schema-upgrade test uses a temporary SQLite database with a legacy-shaped users table. The repository's local `attendance.db` was not migrated or modified during this run. Back it up and run `python -m migrations.upgrade_attendance_schema` before using the updated application with an existing database.
