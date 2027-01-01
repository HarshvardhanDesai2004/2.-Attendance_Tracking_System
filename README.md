# Attendance Tracking System
## Higher Education ERP – Module 5

A Flask-based attendance module with shared login/role authorization and four priority services:
1. Manual attendance recording
2. QR-based attendance
3. Student leave management
4. In-app attendance notifications
5. Attendance reports and analytics
6. Attendance regularization

### Requirements
- Python 3.10 or later
- Packages listed in `requirements.txt`

### Windows setup (PowerShell)
```powershell
cd "C:\Users\<your-user>\OneDrive\Desktop\Attendance_Tracking_System"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create a `.env` file in the project root:
```env
SECRET_KEY=replace-with-a-long-random-secret
INSTITUTION_TIMEZONE=Asia/Kolkata
```
Do not commit `.env` or the SQLite database.

### Initialize database and run
```powershell
python -c "from app import create_app; app=create_app(); print(app.url_map)"
python run.py
```
Open `http://127.0.0.1:5000`.

The app factory creates missing tables using `db.create_all()`. This does not migrate existing table schemas. Back up `attendance.db` before applying the forward schema upgrade:

```powershell
python -m migrations.upgrade_attendance_schema
```

The upgrade is SQLite-only, creates the new regularization table/indexes, and adds `users.approval_status` if absent while keeping active legacy users approved. It does not delete existing data. Do not run it against a production database without a verified backup.

### Test
```powershell
pytest -v
```

### Roles
Supported role strings are `Admin`, `Faculty`, `Student`, `HoD`, and `Dean`. The demo seed account creation scripts are not included in this archive; create users through a controlled setup process or add your institution's approved seed data.

### Service behavior
- Faculty can manage attendance only for lectures belonging to their courses.
- Manual and QR attendance are restricted to students enrolled in the relevant course.
- QR sessions expire according to the selected duration and cannot record duplicate attendance for the same student/lecture.
- Leave approval advances through Faculty → HoD → Dean. Confirm this sequence with the institution before operational use.
- Notifications are stored in the application database and displayed in the app. They are not email or SMS delivery.
- Students see attendance reports only for their own linked profile; Faculty reports are scoped to assigned courses; Admin reports are institution-wide.
- `Present` and `Late` count as attended; missing attendance rows count as `Unmarked`. Report dates are inclusive, default to the preceding 30 days, and are limited to 366 days.
- Students may request corrections for completed lectures in which they were enrolled. Assigned Faculty and Admin can approve/reject; Admin has a global override. Every decision is audited and the student is notified.
- The institution timezone defaults to `Asia/Kolkata` and can be set with `INSTITUTION_TIMEZONE`. Correction requests have no additional deadline after the lecture end. CSV export is not included.

### Important deployment notes
This is an academic project baseline. Before public deployment, configure a strong `SECRET_KEY`, HTTPS, production WSGI server, CSRF protection, database migrations, backups, and institution-approved approval rules. The development server in `run.py` is not intended for production.
