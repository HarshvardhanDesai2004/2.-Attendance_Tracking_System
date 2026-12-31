
from datetime import date

from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from app import db

from app.models import (
    User,
    Student,
    LeaveApplication,
    Notification,
    AuditLog
)

from app.leave import leave_bp
from app.authorization import login_required, role_required


# --------------------------------------------------
# APPROVAL WORKFLOW CONFIGURATION
# --------------------------------------------------

APPROVAL_SEQUENCE = ["Faculty", "HoD", "Dean"]

LEAVE_TYPES = [
    "Medical Leave",
    "Personal Leave",
    "Emergency Leave",
    "Other"
]


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def get_logged_in_user():
    """Return the currently logged-in user."""

    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.session.get(User, user_id)


def get_student_profile(user):
    """Return the student profile linked to a user."""

    if not user:
        return None

    return Student.query.filter_by(
        user_id=user.id
    ).first()


def create_notification(student_id, message, notification_type):
    """Create an in-app notification for a student."""

    notification = Notification(
        student_id=student_id,
        message=message,
        notification_type=notification_type,
        delivery_status="Pending"
    )

    db.session.add(notification)


def create_audit_log(user, action, application, details):
    """Record leave-related activity."""

    log = AuditLog(
        user_id=user.id if user else None,
        action=action,
        entity_type="LeaveApplication",
        entity_id=application.id,
        details=details
    )

    db.session.add(log)


def render_apply_leave():
    """Render the student leave application form."""

    return render_template(
        "apply_leave.html",
        leave_types=LEAVE_TYPES,
        today=date.today().isoformat()
    )


# --------------------------------------------------
# 1. STUDENT: APPLY FOR LEAVE
# --------------------------------------------------

@leave_bp.route("/apply", methods=["GET", "POST"])
@login_required
@role_required("Student")
def apply_leave():

    user = get_logged_in_user()
    student = get_student_profile(user)

    if not student:
        flash(
            "Student profile is not linked to your account.",
            "danger"
        )
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        leave_type = request.form.get(
            "leave_type", ""
        ).strip()

        from_date_text = request.form.get(
            "from_date", ""
        ).strip()

        to_date_text = request.form.get(
            "to_date", ""
        ).strip()

        reason = request.form.get(
            "reason", ""
        ).strip()

        # Validate leave type.
        if leave_type not in LEAVE_TYPES:

            flash("Please select a valid leave type.", "danger")
            return render_apply_leave()

        # Validate required fields.
        if not from_date_text or not to_date_text or not reason:

            flash("All fields are required.", "danger")
            return render_apply_leave()

        # Validate date format.
        try:
            from_date = date.fromisoformat(from_date_text)
            to_date = date.fromisoformat(to_date_text)

        except ValueError:

            flash("Invalid date format.", "danger")
            return render_apply_leave()

        # Validate date range.
        if from_date > to_date:

            flash(
                "From date cannot be after the to date.",
                "danger"
            )
            return render_apply_leave()

        # Prevent past leave applications.
        if from_date < date.today():

            flash(
                "Leave cannot start on a past date.",
                "danger"
            )
            return render_apply_leave()

        # Validate reason.
        if len(reason) < 5:

            flash(
                "Please provide a more detailed reason.",
                "danger"
            )
            return render_apply_leave()

        # Create leave application.
        application = LeaveApplication(
            student_id=student.id,
            leave_type=leave_type,
            from_date=from_date,
            to_date=to_date,
            reason=reason,
            status="Submitted",
            current_approver_role=APPROVAL_SEQUENCE[0]
        )

        db.session.add(application)
        db.session.flush()

        create_audit_log(
            user,
            "Leave Application Submitted",
            application,
            f"{leave_type}: {from_date} to {to_date}"
        )

        db.session.commit()

        flash(
            "Leave application submitted successfully.",
            "success"
        )

        return redirect(url_for("leave.my_leaves"))

    return render_apply_leave()


# --------------------------------------------------
# 2. STUDENT: VIEW OWN LEAVE APPLICATIONS
# --------------------------------------------------

@leave_bp.route("/my-leaves")
@login_required
@role_required("Student")
def my_leaves():

    user = get_logged_in_user()
    student = get_student_profile(user)

    if not student:

        flash("Student profile not found.", "danger")
        return redirect(url_for("auth.dashboard"))

    applications = (
        LeaveApplication.query
        .filter_by(student_id=student.id)
        .order_by(LeaveApplication.created_at.desc())
        .all()
    )

    return render_template(
        "leave_list.html",
        applications=applications
    )


# --------------------------------------------------
# 3. FACULTY / HOD / DEAN / ADMIN:
#    VIEW PENDING APPLICATIONS
# --------------------------------------------------

@leave_bp.route("/pending")
@login_required
@role_required("Faculty", "HoD", "Dean", "Admin")
def pending_leaves():

    user = get_logged_in_user()

    query = LeaveApplication.query.filter_by(
        status="Submitted"
    )

    # Admin can view applications pending at any stage.
    if user.role != "Admin":

        query = query.filter_by(
            current_approver_role=user.role
        )

    applications = (
        query
        .order_by(LeaveApplication.created_at.asc())
        .all()
    )

    return render_template(
        "leave_list.html",
        applications=applications
    )


# --------------------------------------------------
# 4. VIEW LEAVE APPLICATION DETAILS
# --------------------------------------------------

@leave_bp.route("/view/<int:application_id>")
@login_required
def view_leave(application_id):

    user = get_logged_in_user()

    application = db.session.get(
        LeaveApplication,
        application_id
    )

    if not application:

        flash("Leave application not found.", "danger")
        return redirect(url_for("auth.dashboard"))

    student = db.session.get(
        Student,
        application.student_id
    )

    # Student can view only their own application.
    if user.role == "Student":

        if not student or student.user_id != user.id:

            flash(
                "You are not authorized to view this application.",
                "danger"
            )

            return redirect(url_for("leave.my_leaves"))

    # Authorized approvers can view applications.
    elif user.role in APPROVAL_SEQUENCE or user.role == "Admin":

        if (
            application.status == "Submitted"
            and user.role != "Admin"
            and application.current_approver_role != user.role
        ):

            flash(
                "This application is not assigned to your approval role.",
                "danger"
            )

            return redirect(url_for("leave.pending_leaves"))

    else:

        flash(
            "You are not authorized to view this application.",
            "danger"
        )

        return redirect(url_for("auth.dashboard"))

    return render_template(
        "leave_details.html",
        application=application,
        student=student
    )


# --------------------------------------------------
# 5. APPROVE / FORWARD LEAVE APPLICATION
# --------------------------------------------------

@leave_bp.route(
    "/approve/<int:application_id>",
    methods=["POST"]
)
@login_required
@role_required("Faculty", "HoD", "Dean", "Admin")
def approve_leave(application_id):

    user = get_logged_in_user()

    application = db.session.get(
        LeaveApplication,
        application_id
    )

    if not application:

        flash("Leave application not found.", "danger")
        return redirect(url_for("leave.pending_leaves"))

    if application.status != "Submitted":

        flash(
            "This application has already been processed.",
            "warning"
        )

        return redirect(url_for("leave.pending_leaves"))

    # Verify approver authorization.
    if (
        user.role != "Admin"
        and application.current_approver_role != user.role
    ):

        flash(
            "You are not authorized to approve this application.",
            "danger"
        )

        return redirect(url_for("leave.pending_leaves"))

    comments = request.form.get(
        "comments", ""
    ).strip()

    current_role = application.current_approver_role

    # Admin can directly approve the application.
    if user.role == "Admin":

        application.status = "Approved"
        application.current_approver_role = None

        action = "Leave Application Approved by Admin"

    else:

        # Identify the current approval stage.
        if current_role not in APPROVAL_SEQUENCE:

            flash(
                "Invalid approval workflow stage.",
                "danger"
            )

            return redirect(url_for("leave.pending_leaves"))

        current_index = APPROVAL_SEQUENCE.index(current_role)

        # Forward to the next approval stage.
        if current_index + 1 < len(APPROVAL_SEQUENCE):

            next_role = APPROVAL_SEQUENCE[current_index + 1]

            application.current_approver_role = next_role
            application.status = "Submitted"

            action = f"Leave Forwarded to {next_role}"

        else:

            # Final approval stage completed.
            application.status = "Approved"
            application.current_approver_role = None

            action = "Leave Application Approved"

    application.comments = comments or application.comments

    # Notify the student.
    create_notification(
        application.student_id,
        (
            f"Your leave application #{application.id} "
            f"has been updated. "
            f"Current status: {application.status}. "
            f"Current approver: "
            f"{application.current_approver_role or 'None'}."
        ),
        "Leave Update"
    )

    # Record audit activity.
    create_audit_log(
        user,
        action,
        application,
        comments or "No comments provided."
    )

    db.session.commit()

    flash(
        "Leave application approval action completed.",
        "success"
    )

    return redirect(url_for("leave.pending_leaves"))


# --------------------------------------------------
# 6. REJECT LEAVE APPLICATION
# --------------------------------------------------

@leave_bp.route(
    "/reject/<int:application_id>",
    methods=["POST"]
)
@login_required
@role_required("Faculty", "HoD", "Dean", "Admin")
def reject_leave(application_id):

    user = get_logged_in_user()

    application = db.session.get(
        LeaveApplication,
        application_id
    )

    if not application:

        flash("Leave application not found.", "danger")
        return redirect(url_for("leave.pending_leaves"))

    if application.status != "Submitted":

        flash(
            "This application has already been processed.",
            "warning"
        )

        return redirect(url_for("leave.pending_leaves"))

    # Verify approver authorization.
    if (
        user.role != "Admin"
        and application.current_approver_role != user.role
    ):

        flash(
            "You are not authorized to reject this application.",
            "danger"
        )

        return redirect(url_for("leave.pending_leaves"))

    comments = request.form.get(
        "comments", ""
    ).strip()

    if not comments:

        flash(
            "Please provide a reason for rejection.",
            "danger"
        )

        return redirect(
            url_for(
                "leave.view_leave",
                application_id=application.id
            )
        )

    # Update application status.
    application.status = "Rejected"
    application.current_approver_role = None
    application.comments = comments

    # Notify the student.
    create_notification(
        application.student_id,
        (
            f"Your leave application #{application.id} "
            f"has been rejected. Reason: {comments}"
        ),
        "Leave Rejection"
    )

    # Record audit activity.
    create_audit_log(
        user,
        "Leave Application Rejected",
        application,
        comments
    )

    db.session.commit()

    flash(
        "Leave application rejected.",
        "success"
    )

    return redirect(url_for("leave.pending_leaves"))
