
import io
import secrets
from datetime import datetime, timedelta, timezone

import qrcode

from flask import (
    render_template,
    render_template_string,
    redirect,
    url_for,
    flash,
    send_file,
    session,
    request
)

from app import db
from app.models import (
    Course,
    CourseEnrollment,
    Lecture,
    QRAttendanceSession,
    Student,
    Attendance,
    AuditLog
)
from app.authorization import login_required, role_required
from app.qr_attendance import qr_bp


@qr_bp.route("/generate", methods=["GET", "POST"])
@login_required
@role_required("Faculty", "Admin")
def generate_qr():

    if session["user_role"] == "Admin":
        lectures = Lecture.query.order_by(
            Lecture.lecture_date.desc()
        ).all()
    else:
        lectures = (
            Lecture.query
            .join(Course, Lecture.course_id == Course.id)
            .filter(Course.faculty_id == session["user_id"])
            .order_by(Lecture.lecture_date.desc())
            .all()
        )

    if not lectures:
        flash("No lectures are available.", "warning")
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        lecture_id = request.form.get("lecture_id", type=int)
        duration = request.form.get("duration", type=int)

        lecture = Lecture.query.filter_by(id=lecture_id).first()

        if not lecture or lecture not in lectures:
            flash("Invalid lecture selected.", "danger")
            return redirect(url_for("qr.generate_qr"))

        if duration not in (5, 10, 15, 30):
            flash("Invalid QR expiration duration.", "danger")
            return redirect(url_for("qr.generate_qr"))

        QRAttendanceSession.query.filter_by(
            lecture_id=lecture.id,
            is_active=True
        ).update({"is_active": False})

        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)

        qr_session = QRAttendanceSession(
            lecture_id=lecture.id,
            token=token,
            created_by=session["user_id"],
            created_at=now,
            expires_at=now + timedelta(minutes=duration),
            is_active=True
        )

        db.session.add(qr_session)
        db.session.commit()

        return redirect(
            url_for("qr.show_qr", session_id=qr_session.id)
        )

    return render_template(
        "generate_qr.html",
        lectures=lectures
    )


@qr_bp.route("/show/<int:session_id>")
@login_required
@role_required("Faculty", "Admin")
def show_qr(session_id):

    qr_session = QRAttendanceSession.query.get_or_404(session_id)

    if (
        session["user_role"] == "Faculty"
        and qr_session.created_by != session["user_id"]
    ):
        flash("You cannot view this QR session.", "danger")
        return redirect(url_for("auth.dashboard"))

    return render_template(
        "show_qr.html",
        qr_session=qr_session
    )


@qr_bp.route("/image/<int:session_id>")
@login_required
@role_required("Faculty", "Admin")
def qr_image(session_id):

    qr_session = QRAttendanceSession.query.get_or_404(session_id)

    if (
        session["user_role"] == "Faculty"
        and qr_session.created_by != session["user_id"]
    ):
        return "Unauthorized", 403

    scan_url = url_for(
        "qr.scan_qr",
        token=qr_session.token,
        _external=True
    )

    qr = qrcode.make(scan_url)

    image_buffer = io.BytesIO()
    qr.save(image_buffer, format="PNG")
    image_buffer.seek(0)

    return send_file(
        image_buffer,
        mimetype="image/png",
        download_name="attendance_qr.png"
    )


@qr_bp.route("/scan/<token>", methods=["GET", "POST"])
@login_required
@role_required("Student")
def scan_qr(token):

    qr_session = QRAttendanceSession.query.filter_by(
        token=token
    ).first()

    if not qr_session:
        flash("Invalid QR code.", "danger")
        return redirect(url_for("auth.dashboard"))

    expires_at = qr_session.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    # Reject expired or inactive QR sessions.
    if (
        not qr_session.is_active
        or expires_at <= datetime.now(timezone.utc)
    ):
        message = "This QR code has expired or inactive."

        return render_template_string(
            """
            <!DOCTYPE html>
            <html lang="en">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport"
                      content="width=device-width, initial-scale=1">
                <title>QR Attendance Error</title>
                <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css"
                      rel="stylesheet">
            </head>
            <body class="bg-light">
                <div class="container mt-5">
                    <div class="alert alert-danger">
                        <h4>QR Attendance Unavailable</h4>
                        <p>{{ message }}</p>
                    </div>
                    <a href="{{ url_for('auth.dashboard') }}"
                       class="btn btn-primary">
                        Return to Dashboard
                    </a>
                </div>
            </body>
            </html>
            """,
            message=message
        ), 400

    student = Student.query.filter_by(
        user_id=session["user_id"]
    ).first()

    if not student:
        flash(
            "Student profile not linked to your account.",
            "danger"
        )
        return redirect(url_for("auth.dashboard"))

    lecture = Lecture.query.get_or_404(qr_session.lecture_id)

    enrolled = CourseEnrollment.query.filter_by(
        student_id=student.id,
        course_id=lecture.course_id
    ).first()

    if not enrolled:
        flash(
            "You are not enrolled in this course.",
            "danger"
        )
        return redirect(url_for("auth.dashboard"))

    existing = Attendance.query.filter_by(
        student_id=student.id,
        lecture_id=qr_session.lecture_id
    ).first()

    if existing:
        flash(
            "Attendance has already been recorded.",
            "info"
        )
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        now = datetime.now(timezone.utc)

        attendance = Attendance(
            student_id=student.id,
            lecture_id=qr_session.lecture_id,
            status="Present",
            method="QR",
            marked_at=now
        )

        db.session.add(attendance)

        audit = AuditLog(
            user_id=session["user_id"],
            action="QR attendance recorded",
            details=(
                f"Student ID: {student.id}, "
                f"Lecture ID: {qr_session.lecture_id}"
            )
        )

        db.session.add(audit)
        db.session.commit()

        flash(
            "Your attendance has been recorded successfully.",
            "success"
        )
        return redirect(url_for("auth.dashboard"))

    return render_template(
        "scan_attendance.html",
        lecture=lecture,
        student=student
    )
