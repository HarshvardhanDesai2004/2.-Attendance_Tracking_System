from datetime import datetime, timezone

from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app import db
from app.authorization import login_required, role_required
from app.csrf import csrf_protect
from app.models import (
    Attendance,
    AttendanceRegularizationRequest,
    AuditLog,
    Course,
    CourseEnrollment,
    Lecture,
    Notification,
    Student,
    User,
)
from app.regularization import regularization_bp
from app.time_utils import as_institution_time, institution_timezone, lecture_datetime


PAGE_SIZE = 20
ALLOWED_STATUSES = {"Present", "Absent", "Late"}
REVIEW_ROLES = ("Faculty", "Admin")


def _lecture_end(lecture):
    return lecture_datetime(lecture, lecture.end_time)


def _student_for_user(user_id):
    return Student.query.filter_by(user_id=user_id).first()


def _enrollment_date(enrollment):
    enrolled_at = enrollment.enrolled_at
    if enrolled_at is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return as_institution_time(enrolled_at)


def _eligible_lectures(student):
    now = datetime.now(institution_timezone())
    rows = (
        db.session.query(Lecture, Course, CourseEnrollment)
        .join(Course, Lecture.course_id == Course.id)
        .join(
            CourseEnrollment,
            CourseEnrollment.course_id == Course.id
        )
        .filter(CourseEnrollment.student_id == student.id)
        .order_by(Lecture.lecture_date.desc(), Lecture.start_time.desc())
        .all()
    )
    open_requests = {
        request_row.lecture_id
        for request_row in AttendanceRegularizationRequest.query.filter_by(
            student_id=student.id,
            status="Submitted",
        ).all()
    }
    eligible = []
    for lecture, course, enrollment in rows:
        if (
            lecture.id not in open_requests
            and _enrollment_date(enrollment)
            <= lecture_datetime(lecture, lecture.start_time)
            and _lecture_end(lecture) <= now
        ):
            eligible.append((lecture, course))
    return eligible


def _request_with_context(request_id):
    item = db.session.get(AttendanceRegularizationRequest, request_id)
    if item is None:
        abort(404)
    lecture = db.session.get(Lecture, item.lecture_id)
    if lecture is None:
        abort(404)
    course = db.session.get(Course, lecture.course_id)
    student = db.session.get(Student, item.student_id)
    if course is None or student is None:
        abort(404)
    return item, lecture, course, student


def _can_review(course, user, student=None):
    if student is not None and student.user_id == user.id:
        return False
    return user.role == "Admin" or (
        user.role == "Faculty" and course.faculty_id == user.id
    )


def _audit_and_notify(item, user, action, details, message):
    db.session.add(AuditLog(
        user_id=user.id,
        action=action,
        entity_type="AttendanceRegularizationRequest",
        entity_id=item.id,
        details=details,
    ))
    db.session.add(Notification(
        student_id=item.student_id,
        message=message,
        notification_type="Attendance Regularization",
        delivery_status="Pending",
    ))


def _paginate_page():
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400, description="Page must be a positive integer.")
    if page < 1:
        abort(400, description="Page must be a positive integer.")
    return page


@regularization_bp.route("/request", methods=["GET", "POST"])
@login_required
@role_required("Student")
@csrf_protect
def request_attendance_correction():
    student = _student_for_user(session["user_id"])
    if student is None:
        flash("Student profile is not linked to your account.", "danger")
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        lecture_id = request.form.get("lecture_id", type=int)
        requested_status = request.form.get("requested_status", "").strip()
        reason = request.form.get("reason", "").strip()
        if not lecture_id:
            flash("Select a valid lecture.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))
        if requested_status not in ALLOWED_STATUSES:
            flash("Select a valid requested attendance status.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))
        if not 5 <= len(reason) <= 2000:
            flash("Reason must contain 5 to 2000 characters.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))

        lecture = db.session.get(Lecture, lecture_id)
        if lecture is None:
            flash("Select a valid lecture.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))
        enrollment = CourseEnrollment.query.filter_by(
            student_id=student.id,
            course_id=lecture.course_id,
        ).first()
        if (
            enrollment is None
            or _enrollment_date(enrollment)
            > lecture_datetime(lecture, lecture.start_time)
        ):
            flash("You are not enrolled in the selected lecture's course.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))
        if _lecture_end(lecture) > datetime.now(institution_timezone()):
            flash("Corrections can be requested only after the lecture ends.", "danger")
            return redirect(url_for("regularization.request_attendance_correction"))
        if AttendanceRegularizationRequest.query.filter_by(
            student_id=student.id,
            lecture_id=lecture.id,
            status="Submitted",
        ).first():
            flash("A correction request is already pending for this lecture.", "warning")
            return redirect(url_for("regularization.my_requests"))

        existing = Attendance.query.filter_by(
            student_id=student.id,
            lecture_id=lecture.id,
        ).first()
        if existing is not None and existing.status == requested_status:
            flash("The requested status already matches your attendance.", "warning")
            return redirect(url_for("regularization.request_attendance_correction"))
        item = AttendanceRegularizationRequest(
            student_id=student.id,
            lecture_id=lecture.id,
            original_status=existing.status if existing else None,
            requested_status=requested_status,
            reason=reason,
            status="Submitted",
        )
        db.session.add(item)
        try:
            db.session.flush()
            db.session.add(AuditLog(
                user_id=session["user_id"],
                action="Attendance regularization requested",
                entity_type="AttendanceRegularizationRequest",
                entity_id=item.id,
                details=(
                    f"Lecture {lecture.id}: "
                    f"{item.original_status or 'Not recorded'} "
                    f"to {requested_status}"
                ),
            ))
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("A correction request is already pending for this lecture.", "warning")
            return redirect(url_for("regularization.my_requests"))

        flash("Attendance correction request submitted.", "success")
        return redirect(url_for("regularization.my_requests"))

    return render_template(
        "regularization_request.html",
        eligible_lectures=_eligible_lectures(student),
        statuses=sorted(ALLOWED_STATUSES),
        selected_lecture_id=request.args.get("lecture_id", type=int),
    )


@regularization_bp.route("/my-requests")
@login_required
@role_required("Student")
def my_requests():
    student = _student_for_user(session["user_id"])
    if student is None:
        flash("Student profile is not linked to your account.", "danger")
        return redirect(url_for("auth.dashboard"))
    pagination = (
        AttendanceRegularizationRequest.query
        .filter_by(student_id=student.id)
        .order_by(AttendanceRegularizationRequest.created_at.desc())
        .paginate(page=_paginate_page(), per_page=PAGE_SIZE, error_out=False)
    )
    return render_template(
        "regularization_my_requests.html",
        pagination=pagination,
        requests=pagination.items,
    )


@regularization_bp.route("/pending")
@login_required
@role_required(*REVIEW_ROLES)
def pending_requests():
    user = db.session.get(User, session["user_id"])
    query = (
        db.session.query(
            AttendanceRegularizationRequest,
            Student,
            Lecture,
            Course,
        )
        .join(
            Student,
            AttendanceRegularizationRequest.student_id == Student.id,
        )
        .join(Lecture, AttendanceRegularizationRequest.lecture_id == Lecture.id)
        .join(Course, Lecture.course_id == Course.id)
        .filter(AttendanceRegularizationRequest.status == "Submitted")
    )
    if user.role == "Faculty":
        query = query.filter(Course.faculty_id == user.id)
    pagination = query.order_by(
        AttendanceRegularizationRequest.created_at.asc()
    ).paginate(page=_paginate_page(), per_page=PAGE_SIZE, error_out=False)
    return render_template(
        "regularization_pending.html",
        requests=pagination.items,
        pagination=pagination,
    )


@regularization_bp.route("/view/<int:request_id>")
@login_required
def view_request(request_id):
    item, lecture, course, student = _request_with_context(request_id)
    user = db.session.get(User, session["user_id"])
    if user.role == "Student":
        if student.user_id != user.id:
            abort(404)
    elif not _can_review(course, user, student):
        abort(403)
    return render_template(
        "regularization_detail.html",
        item=item,
        lecture=lecture,
        course=course,
        student=student,
        can_review=_can_review(course, user, student),
    )


def _process_decision(request_id, decision):
    user = db.session.get(User, session["user_id"])
    item, lecture, course, student = _request_with_context(request_id)
    if not _can_review(course, user, student):
        abort(403)
    if item.status != "Submitted":
        flash("This request has already been processed.", "warning")
        return redirect(url_for("regularization.view_request", request_id=item.id))

    comments = request.form.get("comments", "").strip()
    if len(comments) > 2000:
        flash("Comments cannot exceed 2000 characters.", "danger")
        return redirect(url_for("regularization.view_request", request_id=item.id))
    if decision == "Rejected" and not comments:
        flash("A rejection reason is required.", "danger")
        return redirect(url_for("regularization.view_request", request_id=item.id))

    attendance = (
        Attendance.query
        .filter_by(student_id=item.student_id, lecture_id=item.lecture_id)
        .with_for_update()
        .first()
    )
    current_status = attendance.status if attendance else None
    conflict = (
        decision == "Approved"
        and current_status != item.original_status
    )
    final_status = "Conflict" if conflict else decision
    final_comments = comments
    if conflict:
        conflict_message = (
            "Attendance changed after this request was submitted. "
            "The attendance record was not changed."
        )
        final_comments = (
            f"{comments}\n{conflict_message}".strip()
            if comments else conflict_message
        )

    now = datetime.now(timezone.utc)
    result = db.session.execute(
        update(AttendanceRegularizationRequest)
        .where(
            AttendanceRegularizationRequest.id == item.id,
            AttendanceRegularizationRequest.status == "Submitted",
        )
        .values(
            status=final_status,
            reviewed_by=user.id,
            reviewer_comments=final_comments or None,
            reviewed_at=now,
        )
    )
    if result.rowcount != 1:
        db.session.rollback()
        flash("This request was processed by another reviewer.", "warning")
        return redirect(url_for("regularization.pending_requests"))

    if final_status == "Approved":
        if attendance is None:
            attendance = Attendance(
                student_id=item.student_id,
                lecture_id=item.lecture_id,
                status=item.requested_status,
                method="Regularization",
                marked_at=now,
            )
            db.session.add(attendance)
        else:
            attendance.status = item.requested_status
            attendance.marked_at = now

    if final_status == "Conflict":
        action = "Attendance regularization conflicted"
        message = (
            f"Your attendance correction request for {course.course_code} "
            "could not be applied because attendance changed after submission."
        )
        audit_details = (
            f"Lecture {lecture.id}: expected "
            f"{item.original_status or 'Not recorded'}, found "
            f"{current_status or 'Not recorded'}."
        )
        flash("Attendance changed since submission; no correction was applied.", "warning")
    elif final_status == "Approved":
        action = "Attendance regularization approved"
        message = (
            f"Your attendance correction request for {course.course_code} "
            f"was approved as {item.requested_status}."
        )
        audit_details = (
            f"Lecture {lecture.id}: "
            f"{item.original_status or 'Not recorded'} "
            f"to {item.requested_status}."
        )
        flash("Attendance correction approved.", "success")
    else:
        action = "Attendance regularization rejected"
        message = (
            f"Your attendance correction request for {course.course_code} "
            f"was rejected. Reason: {comments}"
        )
        audit_details = f"Lecture {lecture.id}: rejected. {comments}"
        flash("Attendance correction rejected.", "success")

    _audit_and_notify(item, user, action, audit_details, message)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Attendance changed while processing; reload and review again.", "warning")
        return redirect(url_for("regularization.pending_requests"))
    return redirect(url_for("regularization.pending_requests"))


@regularization_bp.route("/approve/<int:request_id>", methods=["POST"])
@login_required
@role_required(*REVIEW_ROLES)
@csrf_protect
def approve_request(request_id):
    return _process_decision(request_id, "Approved")


@regularization_bp.route("/reject/<int:request_id>", methods=["POST"])
@login_required
@role_required(*REVIEW_ROLES)
@csrf_protect
def reject_request(request_id):
    return _process_decision(request_id, "Rejected")
