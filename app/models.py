
from datetime import datetime, timezone

from app import db

# --------------------------------------------------
# 1. USER MODEL
# --------------------------------------------------

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False)

    is_active = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    approval_status = db.Column(
        db.String(20),
        default="Pending",
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

# --------------------------------------------------
# 2. STUDENT MODEL
# --------------------------------------------------

class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)

    roll_number = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120))

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        unique=True
    )

# --------------------------------------------------
# 3. COURSE MODEL
# --------------------------------------------------

class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)

    course_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    course_name = db.Column(db.String(150), nullable=False)

    faculty_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

# --------------------------------------------------
# 4. COURSE ENROLLMENT MODEL
# --------------------------------------------------

class CourseEnrollment(db.Model):
    __tablename__ = "course_enrollments"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("courses.id"),
        nullable=False
    )

    enrolled_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "course_id",
            name="unique_student_course_enrollment"
        ),
    )

# --------------------------------------------------
# 5. LECTURE MODEL
# --------------------------------------------------

class Lecture(db.Model):
    __tablename__ = "lectures"

    id = db.Column(db.Integer, primary_key=True)

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("courses.id"),
        nullable=False
    )

    lecture_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    venue = db.Column(db.String(100))

# --------------------------------------------------
# 6. ATTENDANCE MODEL
# --------------------------------------------------

class Attendance(db.Model):
    __tablename__ = "attendance"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )

    lecture_id = db.Column(
        db.Integer,
        db.ForeignKey("lectures.id"),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="Unmarked"
    )

    method = db.Column(
        db.String(30),
        default="Manual"
    )

    marked_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "lecture_id",
            name="unique_student_lecture_attendance"
        ),
    )

# --------------------------------------------------
# 7. ATTENDANCE REGULARIZATION REQUEST MODEL
# --------------------------------------------------

class AttendanceRegularizationRequest(db.Model):
    __tablename__ = "attendance_regularization_requests"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )
    lecture_id = db.Column(
        db.Integer,
        db.ForeignKey("lectures.id"),
        nullable=False
    )
    original_status = db.Column(db.String(30))
    requested_status = db.Column(db.String(30), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(
        db.String(30),
        nullable=False,
        default="Submitted"
    )
    reviewed_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id")
    )
    reviewer_comments = db.Column(db.Text)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    reviewed_at = db.Column(db.DateTime)

    __table_args__ = (
        db.CheckConstraint(
            "requested_status IN ('Present', 'Absent', 'Late')",
            name="ck_regularization_requested_status"
        ),
        db.CheckConstraint(
            "status IN ('Submitted', 'Approved', 'Rejected', 'Conflict')",
            name="ck_regularization_status"
        ),
        db.Index(
            "uq_regularization_open_student_lecture",
            "student_id",
            "lecture_id",
            unique=True,
            sqlite_where=db.text("status = 'Submitted'"),
            postgresql_where=db.text("status = 'Submitted'")
        ),
        db.Index(
            "ix_regularization_status_lecture",
            "status",
            "lecture_id"
        ),
    )

# --------------------------------------------------
# 8. LEAVE APPLICATION MODEL
# --------------------------------------------------

class LeaveApplication(db.Model):
    __tablename__ = "leave_applications"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )

    leave_type = db.Column(db.String(50), nullable=False)
    from_date = db.Column(db.Date, nullable=False)
    to_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.Text, nullable=False)

    status = db.Column(
        db.String(30),
        default="Submitted",
        nullable=False
    )

    current_approver_role = db.Column(db.String(30))
    comments = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

# --------------------------------------------------
# 9. NOTIFICATION MODEL
# --------------------------------------------------

class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )

    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50))

    delivery_status = db.Column(
        db.String(30),
        default="Pending"
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

# --------------------------------------------------
# 10. AUDIT LOG MODEL
# --------------------------------------------------

class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id")
    )

    action = db.Column(db.String(150), nullable=False)
    entity_type = db.Column(db.String(50))
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

# --------------------------------------------------
# 11. QR ATTENDANCE SESSION MODEL
# --------------------------------------------------

class QRAttendanceSession(db.Model):
    __tablename__ = "qr_attendance_sessions"

    id = db.Column(db.Integer, primary_key=True)

    lecture_id = db.Column(
        db.Integer,
        db.ForeignKey("lectures.id"),
        nullable=False
    )

    token = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    is_active = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )