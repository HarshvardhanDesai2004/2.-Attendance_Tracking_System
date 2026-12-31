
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
    Notification,
    AuditLog
)

from app.notifications import notifications_bp

from app.authorization import (
    login_required,
    role_required
)


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def get_logged_in_user():
    """Get the currently logged-in user."""

    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.session.get(User, user_id)


def get_student_profile(user):
    """Get student profile linked to the logged-in user."""

    if not user:
        return None

    return Student.query.filter_by(
        user_id=user.id
    ).first()


def create_audit_log(user, action, notification, details):
    """Create an audit log entry."""

    audit = AuditLog(
        user_id=user.id if user else None,
        action=action,
        entity_type="Notification",
        entity_id=notification.id,
        details=details
    )

    db.session.add(audit)


# --------------------------------------------------
# 1. STUDENT: VIEW NOTIFICATIONS
# --------------------------------------------------

@notifications_bp.route("/")
@login_required
@role_required("Student")
def my_notifications():

    user = get_logged_in_user()
    student = get_student_profile(user)

    if not student:
        flash(
            "Student profile is not linked to your account.",
            "danger"
        )
        return redirect(url_for("auth.dashboard"))

    notifications = (
        Notification.query
        .filter_by(student_id=student.id)
        .order_by(Notification.created_at.desc())
        .all()
    )

    unread_count = sum(
        1 for notification in notifications
        if notification.delivery_status != "Read"
    )

    return render_template(
        "notifications.html",
        notifications=notifications,
        unread_count=unread_count
    )


# --------------------------------------------------
# 2. STUDENT: MARK NOTIFICATION AS READ
# --------------------------------------------------

@notifications_bp.route(
    "/read/<int:notification_id>",
    methods=["POST"]
)
@login_required
@role_required("Student")
def mark_as_read(notification_id):

    user = get_logged_in_user()
    student = get_student_profile(user)

    if not student:
        flash("Student profile not found.", "danger")
        return redirect(url_for("auth.dashboard"))

    notification = db.session.get(
        Notification,
        notification_id
    )

    if not notification:
        flash("Notification not found.", "danger")
        return redirect(
            url_for("notifications.my_notifications")
        )

    # A student can only update their own notifications.
    if notification.student_id != student.id:
        flash(
            "You are not authorized to access this notification.",
            "danger"
        )
        return redirect(
            url_for("notifications.my_notifications")
        )

    if notification.delivery_status != "Read":

        notification.delivery_status = "Read"

        create_audit_log(
            user,
            "Notification Marked as Read",
            notification,
            "Student viewed and marked notification as read."
        )

        db.session.commit()

        flash("Notification marked as read.", "success")

    else:
        flash("Notification is already marked as read.", "info")

    return redirect(
        url_for("notifications.my_notifications")
    )


# --------------------------------------------------
# 3. STUDENT: MARK ALL NOTIFICATIONS AS READ
# --------------------------------------------------

@notifications_bp.route(
    "/read-all",
    methods=["POST"]
)
@login_required
@role_required("Student")
def mark_all_as_read():

    user = get_logged_in_user()
    student = get_student_profile(user)

    if not student:
        flash("Student profile not found.", "danger")
        return redirect(url_for("auth.dashboard"))

    notifications = Notification.query.filter(
        Notification.student_id == student.id,
        Notification.delivery_status != "Read"
    ).all()

    for notification in notifications:

        notification.delivery_status = "Read"

        create_audit_log(
            user,
            "Notification Marked as Read",
            notification,
            "Student marked notification as read."
        )

    db.session.commit()

    flash(
        f"{len(notifications)} notification(s) marked as read.",
        "success"
    )

    return redirect(
        url_for("notifications.my_notifications")
    )


# --------------------------------------------------
# 4. FACULTY / HOD / DEAN / ADMIN:
#    VIEW NOTIFICATIONS
# --------------------------------------------------

@notifications_bp.route("/all")
@login_required
@role_required("Faculty", "HoD", "Dean", "Admin")
def all_notifications():

    notifications = (
        Notification.query
        .order_by(Notification.created_at.desc())
        .all()
    )

    return render_template(
        "notifications.html",
        notifications=notifications,
        unread_count=0,
        staff_view=True
    )


# --------------------------------------------------
# 5. ADMIN: SEND NOTIFICATION TO A STUDENT
# --------------------------------------------------

@notifications_bp.route(
    "/send",
    methods=["GET", "POST"]
)
@login_required
@role_required("Admin")
def send_notification():

    user = get_logged_in_user()

    students = Student.query.order_by(
        Student.roll_number
    ).all()

    if request.method == "POST":

        student_id = request.form.get(
            "student_id",
            type=int
        )

        message = request.form.get(
            "message",
            ""
        ).strip()

        notification_type = request.form.get(
            "notification_type",
            "General"
        ).strip()

        # Validate student selection.
        student = db.session.get(
            Student,
            student_id
        ) if student_id else None

        if not student:
            flash("Please select a valid student.", "danger")

            return render_template(
                "notifications.html",
                students=students,
                send_mode=True
            )

        # Validate message.
        if not message:
            flash("Notification message cannot be empty.", "danger")

            return render_template(
                "notifications.html",
                students=students,
                send_mode=True
            )

        if len(message) > 2000:
            flash(
                "Notification message cannot exceed 2000 characters.",
                "danger"
            )

            return render_template(
                "notifications.html",
                students=students,
                send_mode=True
            )

        # Create notification.
        notification = Notification(
            student_id=student.id,
            message=message,
            notification_type=notification_type or "General",
            delivery_status="Pending"
        )

        db.session.add(notification)
        db.session.flush()

        create_audit_log(
            user,
            "Notification Created",
            notification,
            f"Notification sent to {student.name} "
            f"({student.roll_number})."
        )

        db.session.commit()

        flash(
            f"Notification created successfully for {student.name}.",
            "success"
        )

        return redirect(
            url_for("notifications.all_notifications")
        )

    return render_template(
        "notifications.html",
        students=students,
        send_mode=True
    )


# --------------------------------------------------
# 6. ADMIN: SEND NOTIFICATION TO ALL STUDENTS
# --------------------------------------------------

@notifications_bp.route(
    "/broadcast",
    methods=["POST"]
)
@login_required
@role_required("Admin")
def broadcast_notification():

    user = get_logged_in_user()

    message = request.form.get(
        "message",
        ""
    ).strip()

    notification_type = request.form.get(
        "notification_type",
        "Announcement"
    ).strip()

    if not message:
        flash("Notification message cannot be empty.", "danger")

        return redirect(
            url_for("notifications.send_notification")
        )

    if len(message) > 2000:
        flash(
            "Notification message cannot exceed 2000 characters.",
            "danger"
        )

        return redirect(
            url_for("notifications.send_notification")
        )

    students = Student.query.all()

    if not students:
        flash("No students are available.", "warning")

        return redirect(
            url_for("notifications.send_notification")
        )

    created_notifications = []

    for student in students:

        notification = Notification(
            student_id=student.id,
            message=message,
            notification_type=notification_type or "Announcement",
            delivery_status="Pending"
        )

        db.session.add(notification)
        created_notifications.append(notification)

    db.session.flush()

    for notification in created_notifications:

        create_audit_log(
            user,
            "Broadcast Notification Created",
            notification,
            "Admin created a notification for all students."
        )

    db.session.commit()

    flash(
        f"Notification created for {len(created_notifications)} students.",
        "success"
    )

    return redirect(
        url_for("notifications.all_notifications")
    )
