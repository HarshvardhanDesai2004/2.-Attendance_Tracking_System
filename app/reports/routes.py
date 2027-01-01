from datetime import date, datetime, timedelta, timezone

from flask import (
    abort,
    render_template,
    request,
    session,
)

from app import db
from app.authorization import login_required, role_required
from app.models import (
    Attendance,
    Course,
    CourseEnrollment,
    Lecture,
    Student,
)
from app.reports import reports_bp
from app.time_utils import as_institution_time, institution_timezone, lecture_datetime


REPORT_ROLES = ("Faculty", "Admin")
PAGE_SIZE = 20
DETAIL_PAGE_SIZE = 50
ATTENDANCE_STATUSES = ("Present", "Late", "Absent", "Unmarked")


def _enrollment_date(enrollment):
    enrolled_at = enrollment.enrolled_at
    if enrolled_at is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return as_institution_time(enrolled_at)


def _parse_date_range():
    start_text = request.args.get("start_date", "").strip()
    end_text = request.args.get("end_date", "").strip()
    if not start_text and not end_text:
        end_date = datetime.now(institution_timezone()).date()
        return end_date - timedelta(days=29), end_date
    if not start_text or not end_text:
        abort(400, description="Both start and end dates are required.")

    try:
        start_date = date.fromisoformat(start_text)
        end_date = date.fromisoformat(end_text)
    except ValueError:
        abort(400, description="Dates must use YYYY-MM-DD format.")

    if start_date > end_date:
        abort(400, description="Start date cannot be after end date.")
    if (end_date - start_date).days + 1 > 366:
        abort(400, description="Report ranges cannot exceed 366 days.")
    return start_date, end_date


def _authorized_courses():
    query = Course.query
    if session["user_role"] == "Faculty":
        query = query.filter_by(faculty_id=session["user_id"])
    return query.order_by(Course.course_code).all()


def _load_course_data(courses, start_date, end_date, student_id=None):
    course_ids = [course.id for course in courses]
    if not course_ids:
        return {}, {}, {}, {}

    enrollment_query = CourseEnrollment.query.filter(
        CourseEnrollment.course_id.in_(course_ids)
    )
    if student_id is not None:
        enrollment_query = enrollment_query.filter_by(student_id=student_id)
    enrollments = enrollment_query.all()

    lecture_rows = (
        Lecture.query
        .filter(
            Lecture.course_id.in_(course_ids),
            Lecture.lecture_date >= start_date,
            Lecture.lecture_date <= end_date,
        )
        .order_by(Lecture.lecture_date, Lecture.start_time)
        .all()
    )
    enrollments_by_course = {}
    for enrollment in enrollments:
        enrollments_by_course.setdefault(enrollment.course_id, []).append(enrollment)

    lectures_by_course = {}
    for lecture in lecture_rows:
        lectures_by_course.setdefault(lecture.course_id, []).append(lecture)

    student_ids = {enrollment.student_id for enrollment in enrollments}
    lecture_ids = {lecture.id for lecture in lecture_rows}
    attendance_by_pair = {}
    if student_ids and lecture_ids:
        records = Attendance.query.filter(
            Attendance.student_id.in_(student_ids),
            Attendance.lecture_id.in_(lecture_ids),
        ).all()
        attendance_by_pair = {
            (record.student_id, record.lecture_id): record
            for record in records
        }

    students = {}
    if student_ids:
        students = {
            student.id: student
            for student in Student.query.filter(Student.id.in_(student_ids)).all()
        }

    return (
        enrollments_by_course,
        lectures_by_course,
        attendance_by_pair,
        students,
    )


def _course_report(
    course,
    enrollments,
    lectures,
    attendance_by_pair,
    students,
    include_students=True,
):
    summary = {
        "course": course,
        "lecture_count": len(lectures),
        "student_count": len(enrollments),
        "eligible_sessions": 0,
        "attended": 0,
        "Present": 0,
        "Late": 0,
        "Absent": 0,
        "Unmarked": 0,
        "Other": 0,
        "attendance_rate": 0.0,
    }
    student_rows = []
    for enrollment in enrollments:
        student = students.get(enrollment.student_id)
        if student is None:
            continue

        eligible_lectures = [
            lecture
            for lecture in lectures
            if lecture_datetime(lecture, lecture.start_time)
            >= _enrollment_date(enrollment)
        ]
        row = {
            "student": student,
            "eligible_sessions": len(eligible_lectures),
            "attended": 0,
            "Present": 0,
            "Late": 0,
            "Absent": 0,
            "Unmarked": 0,
            "Other": 0,
            "attendance_rate": 0.0,
        }
        for lecture in eligible_lectures:
            record = attendance_by_pair.get((student.id, lecture.id))
            status = record.status if record else "Unmarked"
            if status not in ATTENDANCE_STATUSES:
                status = "Other"
            row[status] += 1
            if status in ("Present", "Late"):
                row["attended"] += 1

        if row["eligible_sessions"]:
            row["attendance_rate"] = round(
                row["attended"] * 100 / row["eligible_sessions"], 2
            )
        for key in ("eligible_sessions", "attended", "Present", "Late",
                    "Absent", "Unmarked", "Other"):
            summary[key] += row[key]
        if include_students:
            student_rows.append(row)

    if summary["eligible_sessions"]:
        summary["attendance_rate"] = round(
            summary["attended"] * 100 / summary["eligible_sessions"], 2
        )
    student_rows.sort(key=lambda row: row["student"].roll_number)
    return summary, student_rows


def _page_args():
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400, description="Page must be a positive integer.")
    if page < 1:
        abort(400, description="Page must be a positive integer.")
    return page


@reports_bp.route("/")
@login_required
@role_required(*REPORT_ROLES)
def dashboard():
    start_date, end_date = _parse_date_range()
    courses = _authorized_courses()
    course_filter = request.args.get("course_id")
    if course_filter:
        try:
            course_id = int(course_filter)
        except ValueError:
            abort(400, description="Course ID must be an integer.")
        course = next((item for item in courses if item.id == course_id), None)
        if course is None:
            abort(404)
        courses = [course]

    (
        enrollments_by_course,
        lectures_by_course,
        attendance_by_pair,
        students,
    ) = _load_course_data(courses, start_date, end_date)

    reports = []
    for course in courses:
        summary, _ = _course_report(
            course,
            enrollments_by_course.get(course.id, []),
            lectures_by_course.get(course.id, []),
            attendance_by_pair,
            students,
            include_students=False,
        )
        reports.append(summary)

    totals = {
        "eligible_sessions": sum(row["eligible_sessions"] for row in reports),
        "attended": sum(row["attended"] for row in reports),
        "Present": sum(row["Present"] for row in reports),
        "Late": sum(row["Late"] for row in reports),
        "Absent": sum(row["Absent"] for row in reports),
        "Unmarked": sum(row["Unmarked"] for row in reports),
    }
    totals["attendance_rate"] = round(
        totals["attended"] * 100 / totals["eligible_sessions"], 2
    ) if totals["eligible_sessions"] else 0.0

    page = _page_args()
    start = (page - 1) * PAGE_SIZE
    paginated_reports = reports[start:start + PAGE_SIZE]
    return render_template(
        "reports_dashboard.html",
        reports=paginated_reports,
        totals=totals,
        page=page,
        page_count=max(1, (len(reports) + PAGE_SIZE - 1) // PAGE_SIZE),
        courses=_authorized_courses(),
        selected_course_id=course_filter or "",
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )


@reports_bp.route("/course/<int:course_id>")
@login_required
@role_required(*REPORT_ROLES)
def course_report(course_id):
    start_date, end_date = _parse_date_range()
    course = next(
        (item for item in _authorized_courses() if item.id == course_id),
        None,
    )
    if course is None:
        abort(404)

    data = _load_course_data([course], start_date, end_date)
    summary, students = _course_report(
        course,
        data[0].get(course.id, []),
        data[1].get(course.id, []),
        data[2],
        data[3],
    )
    page = _page_args()
    start = (page - 1) * DETAIL_PAGE_SIZE
    page_students = students[start:start + DETAIL_PAGE_SIZE]
    return render_template(
        "course_report.html",
        report=summary,
        students=page_students,
        page=page,
        page_count=max(
            1,
            (len(students) + DETAIL_PAGE_SIZE - 1) // DETAIL_PAGE_SIZE
        ),
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )


@reports_bp.route("/student")
@login_required
@role_required("Student")
def student_report():
    start_date, end_date = _parse_date_range()
    student = Student.query.filter_by(user_id=session["user_id"]).first()
    if student is None:
        abort(403, description="Student profile is not linked to this account.")

    enrollments = CourseEnrollment.query.filter_by(student_id=student.id).all()
    course_ids = [enrollment.course_id for enrollment in enrollments]
    courses = (
        Course.query.filter(Course.id.in_(course_ids))
        .order_by(Course.course_code)
        .all()
        if course_ids else []
    )
    data = _load_course_data(courses, start_date, end_date, student.id)
    reports = []
    lecture_rows = []
    for course in courses:
        course_enrollments = data[0].get(course.id, [])
        summary, _ = _course_report(
            course,
            course_enrollments,
            data[1].get(course.id, []),
            data[2],
            data[3],
            include_students=False,
        )
        reports.append(summary)
        enrolled_at = _enrollment_date(course_enrollments[0])
        for lecture in data[1].get(course.id, []):
            if lecture_datetime(lecture, lecture.start_time) < enrolled_at:
                continue
            record = data[2].get((student.id, lecture.id))
            lecture_rows.append({
                "course": course,
                "lecture": lecture,
                "status": record.status if record else "Unmarked",
                "method": record.method if record else None,
            })

    lecture_rows.sort(
        key=lambda row: (row["lecture"].lecture_date, row["lecture"].start_time),
        reverse=True,
    )
    page = _page_args()
    start = (page - 1) * DETAIL_PAGE_SIZE
    page_rows = lecture_rows[start:start + DETAIL_PAGE_SIZE]
    return render_template(
        "student_report.html",
        reports=reports,
        lectures=page_rows,
        page=page,
        page_count=max(
            1,
            (len(lecture_rows) + DETAIL_PAGE_SIZE - 1) // DETAIL_PAGE_SIZE
        ),
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )
