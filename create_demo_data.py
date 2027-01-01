from datetime import date, time
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User, Student, Course, CourseEnrollment, Lecture


def main():
    app = create_app()
    with app.app_context():
        faculty = User.query.filter_by(email="faculty@attendance.com").first()
        if faculty is None:
            faculty = User(
                name="Demo Faculty",
                email="faculty@attendance.com",
                password_hash=generate_password_hash("Faculty@123"),
                role="Faculty",
                is_active=True,
                approval_status="Approved",
            )
            db.session.add(faculty)
            db.session.flush()

        course = Course.query.filter_by(course_code="SE501").first()
        if course is None:
            course = Course(
                course_code="SE501",
                course_name="Advanced Software Engineering",
                faculty_id=faculty.id,
            )
            db.session.add(course)
            db.session.flush()

        for index in range(1, 6):
            roll = f"STU{index:03d}"
            student = Student.query.filter_by(roll_number=roll).first()
            if student is None:
                student = Student(
                    roll_number=roll,
                    name=f"Student {index}",
                    email=f"student{index}@attendance.com",
                )
                db.session.add(student)
                db.session.flush()
            if not CourseEnrollment.query.filter_by(
                student_id=student.id, course_id=course.id
            ).first():
                db.session.add(CourseEnrollment(
                    student_id=student.id, course_id=course.id
                ))

        if not Lecture.query.filter_by(
            course_id=course.id, lecture_date=date.today()
        ).first():
            db.session.add(Lecture(
                course_id=course.id,
                lecture_date=date.today(),
                start_time=time(9, 0),
                end_time=time(10, 0),
                venue="Room 101",
            ))

        db.session.commit()
        print("Demo data ready.")
        print("Faculty login: faculty@attendance.com / Faculty@123")
        print("Note: create linked student login accounts separately.")


if __name__ == "__main__":
    main()
