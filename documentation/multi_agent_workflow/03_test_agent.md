# Test Agent Report: Services 5 and 6

## Outcome

**Passed.** The final focused run passed all 23 Service 5/6 tests, and the final full suite passed all 39 tests. No application defects were identified. Existing manual attendance, QR attendance, leave, notifications, authentication, and authorization regression tests passed.

## Commands and results

| Command | Actual result |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -q tests\test_reports.py tests\test_regularization.py tests\test_schema_migration.py` | **23 passed in 40.98s** |
| `.venv\Scripts\python.exe -m pytest -q` | **39 passed, 8 warnings in 56.71s** |
| `.venv\Scripts\python.exe -m pytest --collect-only -q` | **38 tests collected** before adding the report-filter test. The final suite ran 39 tests. |

The eight warnings are SQLAlchemy `LegacyAPIWarning`s from existing `Query.get()` usage in manual-attendance and QR-attendance tests; they did not fail tests.

While adding the report-filter test, two interim targeted runs each reported one failure because the test assertion assumed different HTML cell whitespace/markup. The endpoint returned HTTP 200 and the report-filter behavior was correct; the assertion was revised to inspect normalized table cells. The final focused and full runs both passed. These were test assertion defects, not application failures.

## Service 5 coverage

Tests in `tests/test_reports.py`:

- `test_faculty_report_counts_late_and_unmarked_sessions` — faculty course summary, Late attendance, Unmarked sessions, and attendance rate.
- `test_student_report_only_uses_their_own_attendance` — Student scope remains tied to the authenticated account despite a forged `student_id`.
- `test_faculty_cannot_open_another_facultys_report` — faculty course authorization on dashboard and detail routes.
- `test_admin_can_view_overall_report` — Admin global analytics.
- `test_dashboard_course_and_date_filters` — valid course selection excludes another course from the report rows; inclusive date filtering excludes the next-day lecture.
- `test_report_rejects_invalid_and_overlong_date_ranges` — malformed, reversed, and over-366-day ranges return HTTP 400.

CSV export is not implemented, consistent with the developer report's stated scope.

## Service 6 coverage

Tests in `tests/test_regularization.py`:

- `test_student_submits_request_for_missing_attendance` — missing-attendance submission and request status/detail tracking.
- `test_regularization_rejects_missing_csrf_token` and `test_invalid_csrf_token_is_rejected` — CSRF enforcement.
- `test_invalid_status_and_short_reason_are_rejected` — invalid status and insufficient reason validation.
- `test_duplicate_open_request_is_rejected` — duplicate pending request rejection.
- `test_student_cannot_request_for_non_enrolled_course` and `test_student_cannot_request_future_lecture_correction` — enrollment and completed-lecture eligibility.
- `test_faculty_approval_creates_attendance_and_audit_notification` — approval, attendance creation, audit, and notification.
- `test_admin_override_can_approve_regularization` — Admin review override.
- `test_stale_request_closes_as_conflict_without_overwriting_attendance` — stale approval conflict behavior.
- `test_rejection_does_not_change_attendance` and `test_rejection_requires_a_reason` — rejection behavior and required comments.
- `test_student_cannot_view_another_students_request` — cross-student access restriction.
- `test_student_cannot_approve_own_request` — Student cannot decide a request.
- `test_faculty_cannot_review_request_for_another_facultys_course` — Faculty review authorization.
- `test_admin_can_view_all_pending_requests` — Admin pending-request visibility.

## Database upgrade coverage

`test_migration_preserves_existing_users_and_adds_service_schema` verifies that the upgrade adds the required schema, preserves existing users, and applies the documented active/inactive approval-status backfill.

## Existing-service regression tests

All passed in the full-suite run:

- Authentication: `test_login_success`, `test_login_rejects_invalid_password`, `test_inactive_user_cannot_login`.
- Authorization: `test_student_cannot_open_manual_attendance`, `test_faculty_can_open_manual_attendance`, `test_stale_or_unknown_user_session_is_cleared`.
- Leave: `test_student_submits_leave`, `test_only_assigned_role_can_approve_leave`, `test_faculty_forwards_leave_to_hod`.
- Manual attendance: `test_faculty_records_enrolled_student_attendance`, `test_faculty_cannot_access_another_facultys_lecture`.
- Notifications: `test_admin_sends_notification_to_student`, `test_student_marks_own_notification_as_read`, `test_student_cannot_mark_another_students_notification`.
- QR attendance: `test_student_records_qr_attendance_once`, `test_expired_qr_is_rejected`.

## Handoff

Testing is complete and passed. The next handoff is to the Security Agent for review of the new services and existing authorization.
