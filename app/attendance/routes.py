
from datetime import datetime, timezone

from flask import (
    render_template, request,
    redirect, url_for, flash, session
)

from app import db
from app.models import Course, CourseEnrollment, Lecture, Student, Attendance, AuditLog
from app.attendance import attendance_bp
from app.authorization import login_required, role_required



@attendance_bp.route("/manual")
@login_required
@role_required("Faculty", "Admin")
def manual_attendance():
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

    return render_template(
        "manual_attendance.html",
        lectures=lectures
    )


@attendance_bp.route(
    "/manual/<int:lecture_id>",
    methods=["GET", "POST"]
)
@login_required
@role_required("Faculty", "Admin")
def mark_manual_attendance(lecture_id):

    lecture = Lecture.query.get_or_404(lecture_id)
    course = Course.query.get_or_404(lecture.course_id)

    # Faculty can only manage their own course lectures.
    if (
        session["user_role"] == "Faculty"
        and course.faculty_id != session["user_id"]
    ):
        flash("You are not authorized to manage this lecture.", "danger")
        return redirect(url_for("attendance.manual_attendance"))

    students = (
        Student.query
        .join(CourseEnrollment, CourseEnrollment.student_id == Student.id)
        .filter(CourseEnrollment.course_id == course.id)
        .order_by(Student.roll_number)
        .all()
    )

    if request.method == "POST":
        allowed_statuses = {"Present", "Absent", "Late"}

        for student in students:
            status = request.form.get(f"status_{student.id}")

            if status not in allowed_statuses:
                flash(
                    f"Invalid attendance status for {student.name}.",
                    "danger"
                )
                return redirect(
                    url_for(
                        "attendance.mark_manual_attendance",
                        lecture_id=lecture.id
                    )
                )

            record = Attendance.query.filter_by(
                student_id=student.id,
                lecture_id=lecture.id
            ).first()

            if record is None:
                record = Attendance(
                    student_id=student.id,
                    lecture_id=lecture.id
                )
                db.session.add(record)

            record.status = status
            record.method = "Manual"
            record.marked_at = datetime.now(timezone.utc)

        audit = AuditLog(
            user_id=session["user_id"],
            action="Manual attendance recorded or updated",
            entity_type="Lecture",
            entity_id=lecture.id,
            details=f"Attendance updated for course {course.course_code}"
        )

        db.session.add(audit)
        db.session.commit()

        flash("Attendance saved successfully.", "success")

        return redirect(
            url_for(
                "attendance.mark_manual_attendance",
                lecture_id=lecture.id
            )
        )

    existing_records = Attendance.query.filter_by(
        lecture_id=lecture.id
    ).all()

    attendance_map = {
        record.student_id: record.status
        for record in existing_records
    }

    return render_template(
        "mark_attendance.html",
        lecture=lecture,
        course=course,
        students=students,
        attendance_map=attendance_map
    )
