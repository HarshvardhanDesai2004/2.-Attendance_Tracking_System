
from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from app import db
from app.models import User, Student
from app.auth import auth_bp


# --------------------------------------------------
# HELPER: CHECK ADMIN
# --------------------------------------------------

def is_admin():
    user_id = session.get("user_id")
    if user_id is None:
        return False

    user = db.session.get(User, user_id)
    if not user or not user.is_active:
        session.clear()
        return False

    session["user_role"] = user.role
    session["user_name"] = user.name
    return user.role == "Admin"


# --------------------------------------------------
# 1. LOGIN
# --------------------------------------------------

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if (
            user
            and user.is_active
            and user.approval_status == "Approved"
            and check_password_hash(
                user.password_hash, password
            )
        ):

            session.clear()

            session["user_id"] = user.id
            session["user_name"] = user.name
            session["user_role"] = user.role

            flash("Login successful.", "success")

            return redirect(url_for("auth.dashboard"))

        flash(
            "Invalid email or password, or account not approved.",
            "danger"
        )

    return render_template("login.html")


# --------------------------------------------------
# 2. REGISTRATION
# --------------------------------------------------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get(
            "email", ""
        ).strip().lower()

        role = request.form.get("role", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "danger")
            return redirect(url_for("auth.register"))

        if role not in ["Student", "Faculty"]:
            flash("Invalid registration role.", "danger")
            return redirect(url_for("auth.register"))

        if len(password) < 8:
            flash(
                "Password must contain at least 8 characters.",
                "danger"
            )
            return redirect(url_for("auth.register"))

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:
            flash("Email is already registered.", "danger")
            return redirect(url_for("auth.register"))

        new_user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password),
            role=role,
            is_active=False,
            approval_status="Pending"
        )

        try:
            db.session.add(new_user)
            db.session.commit()

            flash(
                "Registration submitted. Wait for Admin approval.",
                "success"
            )

        except Exception:
            db.session.rollback()
            flash("Registration failed. Please try again.", "danger")

        return redirect(url_for("auth.login"))

    return render_template("register.html")


# --------------------------------------------------
# 3. ADMIN: VIEW REGISTRATION REQUESTS
# --------------------------------------------------

@auth_bp.route("/admin/registrations")
def registration_requests():

    if not is_admin():
        flash("Admin access required.", "danger")
        return redirect(url_for("auth.login"))

    pending_users = User.query.filter_by(
        approval_status="Pending"
    ).order_by(User.created_at.desc()).all()

    return render_template(
        "admin/registration_requests.html",
        users=pending_users
    )


# --------------------------------------------------
# 4. ADMIN: APPROVE REGISTRATION
# --------------------------------------------------

@auth_bp.route(
    "/admin/registrations/approve/<int:user_id>",
    methods=["POST"]
)
def approve_registration(user_id):

    if not is_admin():
        flash("Admin access required.", "danger")
        return redirect(url_for("auth.login"))

    user = db.session.get(User, user_id)

    if not user or user.approval_status != "Pending":
        flash("Pending registration not found.", "warning")
        return redirect(url_for("auth.registration_requests"))

    try:
        user.approval_status = "Approved"
        user.is_active = True

        # Automatically create Student record
        if user.role == "Student":

            existing_student = Student.query.filter_by(
                user_id=user.id
            ).first()

            if not existing_student:

                student = Student(
                    roll_number=f"STU{user.id:05d}",
                    name=user.name,
                    email=user.email,
                    user_id=user.id
                )

                db.session.add(student)

        db.session.commit()

        flash(
            f"{user.name}'s registration approved.",
            "success"
        )

    except Exception:
        db.session.rollback()
        flash("Approval failed. Please try again.", "danger")

    return redirect(url_for("auth.registration_requests"))


# --------------------------------------------------
# 5. ADMIN: REJECT REGISTRATION
# --------------------------------------------------

@auth_bp.route(
    "/admin/registrations/reject/<int:user_id>",
    methods=["POST"]
)
def reject_registration(user_id):

    if not is_admin():
        flash("Admin access required.", "danger")
        return redirect(url_for("auth.login"))

    user = db.session.get(User, user_id)

    if not user or user.approval_status != "Pending":
        flash("Pending registration not found.", "warning")
        return redirect(url_for("auth.registration_requests"))

    user.approval_status = "Rejected"
    user.is_active = False

    db.session.commit()

    flash(
        f"{user.name}'s registration rejected.",
        "info"
    )

    return redirect(url_for("auth.registration_requests"))


# --------------------------------------------------
# 6. DASHBOARD
# --------------------------------------------------

@auth_bp.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        flash("Please log in first.", "warning")
        return redirect(url_for("auth.login"))

    return render_template(
        "dashboard.html",
        name=session["user_name"],
        role=session["user_role"]
    )


# --------------------------------------------------
# 7. LOGOUT
# --------------------------------------------------

@auth_bp.route("/logout", methods=["POST"])
def logout():

    session.clear()

    flash("You have been logged out.", "info")

    return redirect(url_for("auth.login"))
