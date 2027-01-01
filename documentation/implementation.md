# Implementation Notes

## Run locally
Install `requirements.txt`, configure `.env`, then run `python run.py`.

For an existing SQLite database, back it up and apply the forward upgrade before use:

```powershell
python -m migrations.upgrade_attendance_schema
```

Set `INSTITUTION_TIMEZONE` in `.env` when deploying outside the configured `Asia/Kolkata` default. The upgrade does not delete or replace the database.

## Demo data
Run `python create_test_user.py`, `python create_demo_data.py`, and `python create_student_user.py` from the project root.

Demo credentials are intended for local classroom demonstration only. Change/remove them before any deployment.

## Tests
Run `pytest -v`. Capture the actual result in the submission evidence.
