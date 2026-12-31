# Database Design

| Table | Purpose |
|---|---|
| users | Login identity, role, active state |
| students | Student profile and roll number |
| courses | Course metadata and assigned faculty |
| course_enrollments | Student-to-course enrollment |
| lectures | Scheduled course sessions |
| attendance | One attendance row per student and lecture |
| qr_attendance_sessions | Time-limited QR token sessions |
| leave_applications | Student leave requests and approval state |
| notifications | In-app messages for students |
| audit_logs | Trace of important actions |

Attendance has a unique constraint on `(student_id, lecture_id)`. Course enrollment has a unique constraint on `(student_id, course_id)`.
