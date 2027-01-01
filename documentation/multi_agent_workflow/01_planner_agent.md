# Planner Agent Report: Services 5 and 6

## Purpose and planning scope

This report plans the addition of:

5. Attendance Reports and Analytics.
6. Attendance Regularization.

It is based on the current worktree's Flask application, models, routes, templates, tests, project documentation, and a read-only inspection of the checked-in `attendance.db` schema. No application code or database data was changed, and no tests were run as part of this planning task.

## Current application baseline

### Architecture and service map

The application uses the Flask app factory in `app/__init__.py`, Flask-SQLAlchemy, blueprints, server-rendered Jinja templates, and SQLite by default. Blueprints currently registered by the app factory are:

| Service | Blueprint / current routes | Main behavior |
|---|---|---|
| Authentication | `auth` in `app/auth/routes.py` | Login, registration, admin registration approvals, dashboard, logout |
| Manual attendance | `attendance` in `app/attendance/routes.py` | Faculty/Admin lecture selection and attendance recording |
| QR attendance | `qr` in `app/qr_attendance/routes.py` | Faculty/Admin QR creation/display and Student scan/confirmation |
| Leave management | `leave` in `app/leave/routes.py` | Student leave submission/tracking and staged approval |
| Notifications | `notifications` in `app/notifications/routes.py` | Student inbox/read state; Admin message/broadcast; staff history |

The app factory imports all current models before `db.create_all()`, registers only the five blueprints above, and creates missing tables on startup. The `migrations/` directory currently contains only a placeholder; there is no configured migration runner. `create_all()` does not update existing table schemas.

### Existing data model and relationships

`app/models.py` defines `User`, `Student`, `Course`, `CourseEnrollment`, `Lecture`, `Attendance`, `LeaveApplication`, `Notification`, `AuditLog`, and `QRAttendanceSession`.

- A `Student` optionally maps one-to-one to a `User`; a `Course` references its assigned faculty `User`.
- `CourseEnrollment` joins students to courses and has a unique `(student_id, course_id)` constraint.
- `Lecture` belongs to a course.
- `Attendance` references a student and lecture and has a unique `(student_id, lecture_id)` constraint. Its status defaults to `Unmarked`; manual attendance writes `Present`, `Absent`, or `Late`; QR attendance creates `Present` records only.
- Leave, notification, audit, and QR-session rows reference their associated student, user, or lecture through foreign keys.
- Model relationships are represented mainly by foreign keys and explicit joins; there are no declared SQLAlchemy `relationship()` properties.

The inspected SQLite database has these existing columns:

| Table | Current columns |
|---|---|
| `users` | `id, name, email, password_hash, role, is_active, created_at` |
| `students` | `id, roll_number, name, email, user_id` |
| `courses` | `id, course_code, course_name, faculty_id` |
| `course_enrollments` | `id, student_id, course_id, enrolled_at` |
| `lectures` | `id, course_id, lecture_date, start_time, end_time, venue` |
| `attendance` | `id, student_id, lecture_id, status, method, marked_at` |
| `leave_applications` | `id, student_id, leave_type, from_date, to_date, reason, status, current_approver_role, comments, created_at` |
| `notifications` | `id, student_id, message, notification_type, delivery_status, created_at` |
| `audit_logs` | `id, user_id, action, entity_type, entity_id, details, created_at` |
| `qr_attendance_sessions` | `id, lecture_id, token, created_by, created_at, expires_at, is_active` |

### Authentication and authorization

`app/authorization/__init__.py` provides `login_required` and `role_required`. Both load the `User` from `session["user_id"]`, reject inactive/missing users, and refresh role/name from the database. Existing routes use these decorators for the attendance, QR, leave, and notification services.

Current service boundaries include:

- Manual attendance is restricted to Faculty/Admin; Faculty lecture access is checked against `Course.faculty_id`. Only enrolled students are listed for that lecture.
- QR generation is restricted to Faculty/Admin, with faculty lecture selection scoped to assigned courses. Student scans require a linked student profile and course enrollment.
- Students see only their own leave applications and notifications; leave decisions are staged by role, and notification ownership is checked on updates.
- `HoD` and `Dean` are used by the existing leave workflow and staff notification routes. They are not currently authorized for manual or QR attendance.
- Admin can perform global manual/QR attendance operations.

New report and regularization handlers should use the shared decorators and derive the student profile and course authorization from database rows on every request. Do not rely on session role alone, UI visibility, submitted student IDs, or a report filter to enforce access.

### Existing test conventions

Tests are pytest-based in `tests/`, with an in-memory SQLite app fixture in `tests/conftest.py`. The fixture seeds Admin, Faculty, Student, and HoD identities, a linked student, an assigned course, an enrollment, and a lecture. `login_as()` populates the session. Existing tests cover login/role checks, manual attendance, QR attendance and expiry, leave submission/approval routing, and notification ownership/read behavior.

There are no tests yet for reports or attendance regularization. Add focused route, database-state, and cross-role/ownership tests following the existing fixture style, then run the complete suite after implementation.

## Current worktree findings and compatibility risks

1. The worktree is already dirty: `app/auth/routes.py`, `app/models.py`, `app/templates/base.html`, `app/templates/dashboard.html`, and `run.py` are modified, and `.github/` is untracked. Their changes were not inspected beyond reading the current contents and should be preserved by the Developer Agent. This report does not attribute those edits to this planning task.
2. The current `base.html` and `dashboard.html` refer to `reports.*` and `regularization.*` endpoints, but the current app factory registers no corresponding blueprints and no such route modules were present in the inspected source. Rendering those templates may therefore fail with a URL-build error until matching blueprints/endpoints are implemented and registered. Keep endpoint names aligned with the existing template references or update those references consistently.
3. The current `app/models.py` view places the `User.approval_status` and `User.created_at` assignments at module indentation, while `app/auth/routes.py` accesses `User.approval_status` and creates users with that keyword. The inspected database also has no `users.approval_status` column. This is a pre-existing compatibility issue in the current worktree, likely relevant to app/test startup and migration planning; it should be isolated and resolved safely before relying on registration behavior, not silently broadened as part of these services.
4. `auth/routes.py` also refers to registration templates that were not present in the inspected template inventory (`register.html` and `admin/registration_requests.html`). This is outside Services 5 and 6, but is a baseline defect to flag separately rather than expand the services' scope.
5. The schema inventory is from the local SQLite file and may differ from other deployments. Existing databases must not be deleted or assumed to match the current ORM model.
6. Reports must account for the QR service's data shape: QR scans create rows only for attendees. Missing rows cannot safely be counted as present or treated as a fully populated attendance register without joining eligible enrollments and scheduled lectures.
7. The existing app has no CSRF extension or form-token convention in the inspected dependencies/templates. Require CSRF protection for every new state-changing report/regularization POST; choose and implement a token mechanism rather than treating this as an optional deployment concern.
8. Existing `Notification` and `AuditLog` models can support regularization status updates and reviewer actions. Keep those writes in the same transaction as the status transition.

## Requirements and role policy

### Service 5: Attendance Reports and Analytics

- Student: view only their own attendance, grouped by courses/lectures and within validated date/course filters. Resolve their `Student` profile using the authenticated user.
- Faculty: view attendance only for courses where `Course.faculty_id` equals the authenticated user's ID. Enforce this in every report query and export, including direct course-ID access.
- Admin: view institution-wide reports and analytics.
- HoD/Dean: no new access is implied by their existing leave permissions. Exclude unless the assignment explicitly requires their report access.
- Filters: course (where authorized), date range, and optionally student/status for authorized Faculty/Admin views. Treat date bounds as inclusive, default HTML reports to the preceding 30 days, paginate results, and reject malformed, inverted, or over-366-day ranges. CSV exports, if implemented, must use the same bounded filter rules.
- Suggested metrics: scheduled lecture count, attendance status counts, and attendance percentage per eligible student/course. Treat `Present` and `Late` as attended; show missing attendance records separately as `Unmarked` rather than silently treating them as a recorded absence. Denominator should come from scheduled lectures for a student's enrolled course within the period, not merely the number of `Attendance` rows.
- Respect `CourseEnrollment.enrolled_at` when computing eligibility: do not include lectures before the student enrolled. Use a consistent institution date/time policy when comparing this timestamp with `Lecture.lecture_date`; the current application does not configure an institution timezone or enrollment end date.
- Approved leave is not currently linked to a course lecture; do not exclude those dates from the attendance denominator without an institution-approved rule.
- CSV export is optional for the initial scope. If included, reuse the same authorization and filters as the HTML report, stream a bounded result, and test the export path as well as the page.

### Service 6: Attendance Regularization

- A Student may request correction only for a lecture in a course in which they are enrolled. Student identity must come from the authenticated user.
- Accept requests only after the scheduled lecture has ended. Define the institution timezone used to combine `Lecture.lecture_date` and `Lecture.end_time`; the current application has no timezone setting. A correction deadline beyond that minimum is an institution policy to confirm.
- Support correction of an existing attendance row and a missing row (notably possible with QR-based attendance), using requested statuses consistent with current attendance (`Present`, `Absent`, `Late`). Capture the prior value as nullable so missing and existing records can be distinguished.
- Allow at most one open (`Submitted`) request for a student/lecture at a time. Preserve completed request history; do not overwrite a prior request.
- Assigned Faculty can view and decide requests only for their own courses. Admin has a global review override, as explicitly confirmed for this implementation. HoD/Dean have no regularization decision access.
- Students can list and inspect only their own request records and see `Submitted`, `Approved`, `Rejected`, or `Conflict` status and reviewer comments.
- On approval, re-read the attendance row and compare its existence/status with the request's `original_status` snapshot inside the decision transaction. If it changed since submission, do not overwrite it: close the request with a `Conflict` status, explain the conflict to the reviewer/student, and record the audit/notification. Otherwise update or create the target attendance row atomically with the request transition, retain source-method metadata for existing records, and create an audit record. On rejection, do not change attendance. Notify the student of either final decision.
- Require a non-empty reason and reviewer rejection comment; validate status values, request state, student/course enrollment, and authorization server-side.
- Prevent duplicate decisions/races by performing a conditional state transition from `Submitted` and confirming one row changed (or an equivalent database-supported concurrency guard), and using an appropriate database uniqueness constraint for open requests where supported.
- Protect every state-changing POST with CSRF validation; add dependency/configuration only if required by the selected protection mechanism and test missing/invalid tokens.

## Proposed implementation design

### Database changes and migration

Add a dedicated `AttendanceRegularizationRequest` model in `app/models.py`. Proposed fields:

| Field | Purpose |
|---|---|
| `id` | Primary key |
| `student_id` | Request owner, FK to `students.id` |
| `lecture_id` | Target lecture, FK to `lectures.id` |
| `original_status` | Nullable snapshot of the attendance status at submission; `NULL` means no attendance row existed |
| `requested_status` | Requested status, limited to `Present`, `Absent`, or `Late` |
| `reason` | Student explanation |
| `status` | `Submitted`, `Approved`, `Rejected`, or terminal `Conflict` |
| `reviewed_by` | Nullable FK to `users.id` |
| `reviewer_comments` | Reviewer decision notes |
| `created_at`, `reviewed_at` | Submission and decision timestamps using the existing UTC convention |

Recommended constraints/indexes:

- Foreign keys for the student, lecture, and reviewer.
- An index for owner/status and course-review queue access (course is derived through lecture).
- One open request per `(student_id, lecture_id)` using a partial unique index where `status = 'Submitted'` if the deployed database supports it; otherwise implement a transactionally safe equivalent and document the limitation. A stale request closed as `Conflict` remains in history and no longer blocks a new request.
- Validate the student's enrollment and that the request target corresponds to the same student/lecture in application logic. The existing attendance uniqueness on `(student_id, lecture_id)` remains the guard against duplicate attendance rows.

Do not modify the existing `Attendance` table unless necessary. Apply approved changes to the existing row or create the row when missing. Preserve `method` on an existing record. For a newly created row, use a clearly defined method value (recommended `Regularization`) and keep the request/audit record as the source of decision history.

Because `db.create_all()` does not migrate existing schemas and no migration runner is configured, explicitly plan a forward migration for the new request table and indexes before deployment to an existing database. Select/configure the migration mechanism or provide a reviewed, repeatable migration script consistent with the project's chosen setup. Back up the database before applying it, verify it against both a fresh test database and a copy of the existing schema, and do not delete `attendance.db`. Separately resolve the pre-existing `User.approval_status` mismatch as a migration issue if registration paths are to be exercised.

### Proposed blueprints and routes

Use existing blueprint conventions, register both blueprints in `app/__init__.py`, and keep route endpoint names compatible with the links already in `base.html` and `dashboard.html`.

| Service | Method / URL | Endpoint | Access |
|---|---|---|---|
| Reports | `GET /reports/` | `reports.dashboard` | Faculty, Admin; Faculty query scoped to assigned courses |
| Reports | `GET /reports/student` | `reports.student_report` | Student; own profile only |
| Reports | `GET /reports/course/<course_id>` | `reports.course_report` | Assigned Faculty or Admin |
| Reports | `GET /reports/export.csv` (optional) | `reports.export_csv` | Same policy and filters as corresponding report |
| Regularization | `GET, POST /regularization/request` | `regularization.request_attendance_correction` | Student; own enrollment only |
| Regularization | `GET /regularization/my-requests` | `regularization.my_requests` | Student; own requests only |
| Regularization | `GET /regularization/pending` | `regularization.pending_requests` | Faculty; own courses only, or Admin globally |
| Regularization | `GET /regularization/view/<request_id>` | `regularization.view_request` | Owner Student, assigned Faculty, or Admin |
| Regularization | `POST /regularization/approve/<request_id>` | `regularization.approve_request` | Assigned Faculty or Admin; `Submitted` only |
| Regularization | `POST /regularization/reject/<request_id>` | `regularization.reject_request` | Assigned Faculty or Admin; `Submitted` only |

Use `role_required` for coarse role checks and a scoped query/ownership check for each course, student, and request. Never accept a user ID, role, reviewer ID, or requested attendance owner from form data. Require CSRF tokens on every state-changing form submission.

### UI and documentation changes

Add reports templates for the role-appropriate dashboard/detail views and (if approved) export controls. Add regularization templates for student submission, own request history/detail, and faculty pending/detail decision forms. Integrate them with `base.html`, the Student dashboard, and the Faculty/Admin dashboard using the actual route endpoint names. Do not expose Faculty/Student-only links to other roles or treat hidden links as security enforcement.

Use `app/static/css/style.css` for shared styles where needed. Follow the current Bootstrap/Jinja conventions and preserve existing pages and navigation. Update the directly related project overview, architecture, database design, and testing documentation after implementation; this planner report is not an implementation or test report.

## Affected file plan

### Existing files expected to change

- `app/__init__.py` — import/register the reports and regularization blueprints.
- `app/models.py` — add the regularization model and constraints; resolve only tightly coupled model/schema defects.
- New `app/csrf.py` and `app/time_utils.py` — CSRF token validation and configured institution-time handling shared by the new services.
- New `app/reports/__init__.py` and `app/reports/routes.py`.
- New `app/regularization/__init__.py` and `app/regularization/routes.py`.
- `config.py`, `.env.example`, and `requirements.txt` — institution timezone and Windows timezone database support.
- `app/templates/base.html`, `app/templates/dashboard.html` — align navigation with implemented role and endpoint policy.
- New role-appropriate report and regularization templates under `app/templates/`.
- `app/static/css/style.css` — only if shared styles need additions.
- `tests/conftest.py` — additional seed rows/helpers only if required; preserve fixture behavior.
- New `tests/test_reports.py`, `tests/test_regularization.py`, and `tests/test_schema_migration.py`.
- `migrations/upgrade_attendance_schema.py` — repeatable SQLite forward upgrade for the missing approval-status column and new model schema.
- `documentation/database_design.md`, `documentation/system_architecture.md`, `documentation/project_overview.md`, and `documentation/testing_report.md` — update only after implementation/evidence exists.

### Preserve and regression-test

Do not remove or replace the existing manual attendance, QR attendance, leave, notification, or authentication modules. Existing tests and the existing attendance uniqueness constraint must continue to hold.

## Focused test plan

### Reports

- Student report returns only the authenticated student's records; direct attempts to use another student/course identifier cannot expose another student's data.
- Student with no linked profile receives the established user-facing error/redirect rather than a global result.
- Faculty can see analytics for their assigned course and cannot access another faculty's course by changing a URL/filter/export parameter.
- Admin can view cross-course analytics; Faculty and Students cannot access Admin-wide output.
- Date range and course filters are applied consistently; invalid dates, reversed ranges, and unauthorized course filters are rejected.
- Metrics include only lectures on/after enrollment, distinguish missing attendance as unmarked, and calculate the documented attended-status rule correctly.
- Date defaults, inclusive boundaries, maximum ranges, and pagination are tested.
- If CSV is implemented, check response type/content, filter parity, role scope, and spreadsheet formula-injection protection; test direct unauthorized access.

### Regularization

- Student can submit a valid correction for an enrolled lecture with and without an existing Attendance row.
- Student cannot request a correction before the scheduled lecture ends; test the selected institution timezone/date boundary.
- Student cannot submit for a non-enrolled lecture, impersonate another student, or submit an invalid status/reason.
- A duplicate open request is rejected; completed request history remains visible and new submission behavior follows the documented policy.
- Student can list/view only their own requests and status.
- Assigned Faculty can see and approve/reject a request in their own course; another Faculty member cannot view or decide it.
- Requests already decided cannot be processed again; approval updates/creates attendance exactly once, rejection leaves attendance unchanged.
- If attendance changes after request submission, approval closes as `Conflict`, does not overwrite the newer value, and produces the documented audit/notification.
- Missing/invalid CSRF tokens cannot submit or decide a request.
- Reviewer metadata, audit log, notifications, and request state are committed consistently; rollback/invalid transition does not leave partial writes.
- Add Admin/HoD/Dean authorization tests matching the final documented role policy.

### Regression

Run the existing auth, authorization, manual attendance, QR, leave, and notifications tests unchanged, then run the complete `pytest` suite. Capture actual command output in the Test Agent report; this plan does not report test results.

## Recommended implementation sequence

1. Reconcile the current dirty worktree with the task owner; preserve existing modified files and avoid reverting any unrelated work. Confirm the current database/model mismatch and isolate the smallest required compatibility fix.
2. Confirmed policy: `Asia/Kolkata` institution timezone; Admin may review all regularization requests; students may submit after the lecture ends with no additional deadline. CSV was not answered in the policy form and is omitted as an optional out-of-scope feature for this release. The implementation also supports missing-attendance correction, counts `Late` as attended, treats unmarked rows as unmarked in the denominator, and does not adjust the denominator for leave. Report dates are inclusive, default to the preceding 30 days, paginate, and cap at 366 days.
3. Define and review the new request model, DB constraints, and a forward migration; verify the migration plan against the existing SQLite schema without replacing the database.
4. Implement and register report routes with role-scoped database queries and clear date/metric semantics.
5. Implement regularization routes with ownership/enrollment checks, transactional approval/rejection, audit records, notifications, and duplicate-open-request protection.
6. Add templates/navigation that match actual endpoints and authorized role access.
7. Add focused report/regularization tests, then regression-test all six services. Fix failures without weakening authorization or changing unrelated service behavior.
8. Update architecture/database/testing docs with actual implementation and executed test evidence; request independent review of code, security, and reports.

## Completion criteria for development

- Both blueprints are registered and every navigation `url_for` endpoint resolves.
- Student report and request access is restricted to the authenticated student's linked profile.
- Faculty report and request-review access is restricted to courses assigned to that faculty member.
- Admin report scope and regularization override are global, as explicitly approved.
- Regularization decisions are auditable and atomic, and do not directly mutate attendance before approval.
- Existing four services and their tests remain intact.
- A non-destructive migration path exists and is checked against the existing database schema.
- Test and review reports contain only commands actually run and results actually observed.

