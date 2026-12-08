import os
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user

from models import (
    Booking,
    Course,
    Examination,
    ExaminationRubric,
    ExaminationSlot,
    ExaminerProfile,
    User,
    db,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "emp-development-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///emp.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_admin():
    admin = User.query.filter_by(role="Admin").first()

    if not admin:
        admin = User(
            name="Administrator",
            email="admin@emp.local",
            role="Admin",
            is_active=True,
            is_approved=True,
        )
        admin.set_password("admin123")
        db.session.add(admin)
        db.session.commit()


with app.app_context():
    db.create_all()
    create_admin()


# Helper to send a logged-in user to their own dashboard
def go_to_dashboard(role):
    if role == "Admin":
        return redirect(url_for("admin_dashboard"))
    elif role == "Examiner":
        return redirect(url_for("examiner_dashboard"))
    else:
        return redirect(url_for("student_dashboard"))


# Helper to convert HTML datetime-local input string into a Python datetime
def parse_datetime(text):
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%dT%H:%M")


# -------------------- AUTH ROUTES (MILESTONE 2) --------------------

@app.route("/")
def home():
    if current_user.is_authenticated:
        return go_to_dashboard(current_user.role)
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return go_to_dashboard(current_user.role)

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "").strip()
        department = request.form.get("department", "").strip()
        contact_details = request.form.get("contact_details", "").strip()

        if role != "Student" and role != "Examiner":
            flash("Please choose either Student or Examiner.")
            return redirect(url_for("register"))

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash("Email is already registered.")
            return redirect(url_for("register"))

        approved = True if role == "Student" else False

        new_user = User(
            name=name,
            email=email,
            role=role,
            department=department,
            contact_details=contact_details,
            is_active=True,
            is_approved=approved,
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        if role == "Examiner":
            profile = ExaminerProfile(
                examiner_id=new_user.id,
                name=name,
                contact_details=contact_details,
                department=department,
                status="Pending",
            )
            db.session.add(profile)
            db.session.commit()
            flash("Examiner registered! Wait for Admin approval before logging in.")
        else:
            flash("Student registered! You can log in now.")

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return go_to_dashboard(current_user.role)

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not user.check_password(password):
            flash("Wrong email or password.")
            return redirect(url_for("login"))

        if not user.is_active:
            flash("Your account is deactivated.")
            return redirect(url_for("login"))

        if user.role == "Examiner" and not user.is_approved:
            flash("Your examiner account is not approved by Admin yet.")
            return redirect(url_for("login"))

        login_user(user)
        return go_to_dashboard(user.role)

    return render_template("login.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated:
        return go_to_dashboard(current_user.role)

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        admin = User.query.filter_by(email=email, role="Admin").first()

        if not admin or not admin.check_password(password):
            flash("Invalid admin email or password.")
            return redirect(url_for("admin_login"))

        login_user(admin)
        return redirect(url_for("admin_dashboard"))

    return render_template("admin_login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.")
    return redirect(url_for("login"))


# -------------------- ADMIN ROUTES (MILESTONE 3) --------------------

@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    counts = {
        "courses": Course.query.count(),
        "examinations": Examination.query.count(),
        "examiners": User.query.filter_by(role="Examiner").count(),
        "students": User.query.filter_by(role="Student").count(),
        "slots": ExaminationSlot.query.count(),
        "bookings": Booking.query.count(),
    }
    return render_template("admin_dashboard.html", counts=counts)


# --- Courses ---
@app.route("/admin/courses", methods=["GET", "POST"])
@login_required
def admin_courses():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    if request.method == "POST":
        code = request.form.get("course_code", "").strip().upper()
        name = request.form.get("course_name", "").strip()
        description = request.form.get("description", "").strip()
        status = request.form.get("status", "Active")

        if Course.query.filter_by(course_code=code).first():
            flash("Course code already exists.")
            return redirect(url_for("admin_courses"))

        course = Course(
            course_code=code,
            course_name=name,
            description=description,
            status=status,
        )
        db.session.add(course)
        db.session.commit()
        flash("Course added.")
        return redirect(url_for("admin_courses"))

    courses = Course.query.order_by(Course.id.desc()).all()
    return render_template("admin_courses.html", courses=courses)


@app.route("/admin/courses/<int:course_id>/edit", methods=["GET", "POST"])
@login_required
def admin_edit_course(course_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    course = db.get_or_404(Course, course_id)

    if request.method == "POST":
        course.course_code = request.form.get("course_code", "").strip().upper()
        course.course_name = request.form.get("course_name", "").strip()
        course.description = request.form.get("description", "").strip()
        course.status = request.form.get("status", "Active")
        db.session.commit()
        flash("Course updated.")
        return redirect(url_for("admin_courses"))

    return render_template("admin_edit_course.html", course=course)


@app.route("/admin/courses/<int:course_id>/delete", methods=["POST"])
@login_required
def admin_delete_course(course_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    course = db.get_or_404(Course, course_id)
    db.session.delete(course)
    db.session.commit()
    flash("Course deleted.")
    return redirect(url_for("admin_courses"))


# --- Examinations ---
@app.route("/admin/examinations", methods=["GET", "POST"])
@login_required
def admin_examinations():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    if request.method == "POST":
        examiner_id = request.form.get("examiner_id")
        exam = Examination(
            course_id=int(request.form.get("course_id")),
            examiner_id=int(examiner_id) if examiner_id else None,
            name=request.form.get("name", "").strip(),
            examination_type=request.form.get("examination_type", "").strip(),
            duration=int(request.form.get("duration", 60)),
            maximum_marks=float(request.form.get("maximum_marks", 100)),
            slot_creation_start=parse_datetime(request.form.get("slot_creation_start")),
            slot_creation_end=parse_datetime(request.form.get("slot_creation_end")),
            slot_booking_start=parse_datetime(request.form.get("slot_booking_start")),
            slot_booking_end=parse_datetime(request.form.get("slot_booking_end")),
            status=request.form.get("status", "Draft"),
        )
        db.session.add(exam)
        db.session.commit()
        flash("Examination created.")
        return redirect(url_for("admin_examinations"))

    exams = Examination.query.order_by(Examination.id.desc()).all()
    courses = Course.query.all()
    examiners = User.query.filter_by(role="Examiner", is_approved=True, is_active=True).all()
    return render_template(
        "admin_examinations.html", exams=exams, courses=courses, examiners=examiners
    )


@app.route("/admin/examinations/<int:exam_id>/edit", methods=["GET", "POST"])
@login_required
def admin_edit_exam(exam_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    exam = db.get_or_404(Examination, exam_id)

    if request.method == "POST":
        examiner_id = request.form.get("examiner_id")
        exam.course_id = int(request.form.get("course_id"))
        exam.examiner_id = int(examiner_id) if examiner_id else None
        exam.name = request.form.get("name", "").strip()
        exam.examination_type = request.form.get("examination_type", "").strip()
        exam.duration = int(request.form.get("duration", 60))
        exam.maximum_marks = float(request.form.get("maximum_marks", 100))
        exam.slot_creation_start = parse_datetime(request.form.get("slot_creation_start"))
        exam.slot_creation_end = parse_datetime(request.form.get("slot_creation_end"))
        exam.slot_booking_start = parse_datetime(request.form.get("slot_booking_start"))
        exam.slot_booking_end = parse_datetime(request.form.get("slot_booking_end"))
        exam.status = request.form.get("status", "Draft")
        db.session.commit()
        flash("Examination updated.")
        return redirect(url_for("admin_examinations"))

    courses = Course.query.all()
    examiners = User.query.filter_by(role="Examiner", is_approved=True, is_active=True).all()
    return render_template(
        "admin_edit_exam.html", exam=exam, courses=courses, examiners=examiners
    )


@app.route("/admin/examinations/<int:exam_id>/set_status", methods=["POST"])
@login_required
def admin_set_exam_status(exam_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    exam = db.get_or_404(Examination, exam_id)
    new_status = request.form.get("status")
    allowed = ["Draft", "Slot Creation", "Booking Open", "Closed", "Completed"]

    if new_status in allowed:
        exam.status = new_status
        db.session.commit()
        flash(f"Examination status changed to {new_status}.")

    return redirect(url_for("admin_examinations"))


@app.route("/admin/examinations/<int:exam_id>/delete", methods=["POST"])
@login_required
def admin_delete_exam(exam_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    exam = db.get_or_404(Examination, exam_id)
    db.session.delete(exam)
    db.session.commit()
    flash("Examination deleted.")
    return redirect(url_for("admin_examinations"))


# --- Rubrics ---
@app.route("/admin/examinations/<int:exam_id>/rubrics", methods=["GET", "POST"])
@login_required
def admin_rubrics(exam_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    exam = db.get_or_404(Examination, exam_id)

    if request.method == "POST":
        weightage_text = request.form.get("weightage", "").strip()
        rubric = ExaminationRubric(
            examination_id=exam.id,
            criterion_name=request.form.get("criterion_name", "").strip(),
            maximum_marks=float(request.form.get("maximum_marks", 0)),
            weightage=float(weightage_text) if weightage_text else None,
            description=request.form.get("description", "").strip(),
        )
        db.session.add(rubric)
        db.session.commit()
        flash("Rubric criterion added.")
        return redirect(url_for("admin_rubrics", exam_id=exam.id))

    rubrics = ExaminationRubric.query.filter_by(examination_id=exam.id).all()
    return render_template("admin_rubrics.html", exam=exam, rubrics=rubrics)


@app.route("/admin/rubrics/<int:rubric_id>/edit", methods=["GET", "POST"])
@login_required
def admin_edit_rubric(rubric_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    rubric = db.get_or_404(ExaminationRubric, rubric_id)

    if request.method == "POST":
        weightage_text = request.form.get("weightage", "").strip()
        rubric.criterion_name = request.form.get("criterion_name", "").strip()
        rubric.maximum_marks = float(request.form.get("maximum_marks", 0))
        rubric.weightage = float(weightage_text) if weightage_text else None
        rubric.description = request.form.get("description", "").strip()
        db.session.commit()
        flash("Rubric updated.")
        return redirect(url_for("admin_rubrics", exam_id=rubric.examination_id))

    return render_template("admin_edit_rubric.html", rubric=rubric)


@app.route("/admin/rubrics/<int:rubric_id>/delete", methods=["POST"])
@login_required
def admin_delete_rubric(rubric_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    rubric = db.get_or_404(ExaminationRubric, rubric_id)
    exam_id = rubric.examination_id
    db.session.delete(rubric)
    db.session.commit()
    flash("Rubric deleted.")
    return redirect(url_for("admin_rubrics", exam_id=exam_id))


# --- Examiners & Students ---
@app.route("/admin/examiners", methods=["GET", "POST"])
@login_required
def admin_examiners():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        department = request.form.get("department", "").strip()
        contact_details = request.form.get("contact_details", "").strip()

        if User.query.filter_by(email=email).first():
            flash("Email already exists.")
            return redirect(url_for("admin_examiners"))

        examiner = User(
            name=name,
            email=email,
            role="Examiner",
            department=department,
            contact_details=contact_details,
            is_active=True,
            is_approved=True,
        )
        examiner.set_password(password)
        db.session.add(examiner)
        db.session.commit()

        profile = ExaminerProfile(
            examiner_id=examiner.id,
            name=name,
            contact_details=contact_details,
            department=department,
            status="Approved",
        )
        db.session.add(profile)
        db.session.commit()
        flash("Examiner added and approved.")
        return redirect(url_for("admin_examiners"))

    examiners = User.query.filter_by(role="Examiner").order_by(User.id.desc()).all()
    return render_template("admin_examiners.html", examiners=examiners)


@app.route("/admin/examiners/<int:user_id>/approve", methods=["POST"])
@login_required
def admin_approve_examiner(user_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    examiner = db.get_or_404(User, user_id)
    examiner.is_approved = True
    examiner.is_active = True
    if examiner.examiner_profile:
        examiner.examiner_profile.status = "Approved"
    db.session.commit()
    flash(f"{examiner.name} has been approved.")
    return redirect(url_for("admin_examiners"))


@app.route("/admin/examiners/<int:user_id>/toggle", methods=["POST"])
@login_required
def admin_toggle_examiner(user_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    examiner = db.get_or_404(User, user_id)
    examiner.is_active = not examiner.is_active
    if examiner.examiner_profile:
        if examiner.is_active:
            examiner.examiner_profile.status = "Approved" if examiner.is_approved else "Pending"
        else:
            examiner.examiner_profile.status = "Deactivated"
    db.session.commit()
    flash(f"{examiner.name} status updated.")
    return redirect(url_for("admin_examiners"))


@app.route("/admin/students")
@login_required
def admin_students():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    students = User.query.filter_by(role="Student").order_by(User.id.desc()).all()
    return render_template("admin_students.html", students=students)


# --- Slots & Bookings ---
@app.route("/admin/slots")
@login_required
def admin_slots():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    slots = ExaminationSlot.query.order_by(ExaminationSlot.date.desc()).all()
    examiners = User.query.filter_by(role="Examiner", is_approved=True, is_active=True).all()
    return render_template("admin_slots.html", slots=slots, examiners=examiners)


@app.route("/admin/slots/<int:slot_id>/change_examiner", methods=["POST"])
@login_required
def admin_change_slot_examiner(slot_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    slot = db.get_or_404(ExaminationSlot, slot_id)
    new_examiner_id = request.form.get("examiner_id")
    if new_examiner_id:
        slot.examiner_id = int(new_examiner_id)
        db.session.commit()
        flash("Assigned examiner updated for slot.")
    return redirect(url_for("admin_slots"))


@app.route("/admin/bookings")
@login_required
def admin_bookings():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    bookings = Booking.query.order_by(Booking.booking_date.desc()).all()
    return render_template("admin_bookings.html", bookings=bookings)


@app.route("/admin/bookings/<int:booking_id>/reschedule", methods=["GET", "POST"])
@login_required
def admin_reschedule_booking(booking_id):
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    booking = db.get_or_404(Booking, booking_id)
    old_slot = booking.slot

    if request.method == "POST":
        new_slot_id = int(request.form.get("new_slot_id"))
        new_slot = db.get_or_404(ExaminationSlot, new_slot_id)

        if new_slot.id == old_slot.id:
            flash("Please choose a different slot.")
            return redirect(url_for("admin_reschedule_booking", booking_id=booking.id))

        if new_slot.available_seats <= 0:
            flash("Selected slot has no available seats.")
            return redirect(url_for("admin_reschedule_booking", booking_id=booking.id))

        # Return seat to old slot
        old_slot.available_seats += 1
        if old_slot.available_seats > 0 and old_slot.status == "Full":
            old_slot.status = "Available"

        # Take seat from new slot
        new_slot.available_seats -= 1
        if new_slot.available_seats == 0:
            new_slot.status = "Full"

        booking.slot_id = new_slot.id
        db.session.commit()
        flash("Booking rescheduled successfully.")
        return redirect(url_for("admin_bookings"))

    available_slots = ExaminationSlot.query.filter(
        ExaminationSlot.examination_id == old_slot.examination_id,
        ExaminationSlot.available_seats > 0,
        ExaminationSlot.id != old_slot.id,
    ).all()
    return render_template(
        "admin_reschedule.html", booking=booking, available_slots=available_slots
    )


# --- History & Search ---
@app.route("/admin/history")
@login_required
def admin_history():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    examinations = Examination.query.order_by(Examination.id.desc()).all()
    bookings = Booking.query.order_by(Booking.booking_date.desc()).all()
    return render_template("admin_history.html", examinations=examinations, bookings=bookings)


@app.route("/admin/search")
@login_required
def admin_search():
    if current_user.role != "Admin":
        return render_template("403.html"), 403

    q = request.args.get("q", "").strip()
    students = []
    examiners = []
    examinations = []
    bookings = []

    if q:
        q_lower = q.lower()
        for s in User.query.filter_by(role="Student").all():
            if q_lower in s.name.lower() or str(s.id) == q:
                students.append(s)

        for ex in User.query.filter_by(role="Examiner").all():
            if q_lower in ex.name.lower() or str(ex.id) == q:
                examiners.append(ex)

        for exam in Examination.query.all():
            if q_lower in exam.name.lower() or str(exam.id) == q:
                examinations.append(exam)

        for b in Booking.query.all():
            if str(b.id) == q or q_lower in b.student.name.lower():
                bookings.append(b)

    return render_template(
        "admin_search.html",
        q=q,
        students=students,
        examiners=examiners,
        examinations=examinations,
        bookings=bookings,
    )


# -------------------- EXAMINER & STUDENT DASHBOARDS --------------------

@app.route("/examiner/dashboard")
@login_required
def examiner_dashboard():
    if current_user.role != "Examiner" or not current_user.is_approved:
        return render_template("403.html"), 403
    return render_template("examiner_dashboard.html")


@app.route("/student/dashboard")
@login_required
def student_dashboard():
    if current_user.role != "Student":
        return render_template("403.html"), 403
    return render_template("student_dashboard.html")


if __name__ == "__main__":
    app.run(debug=True)
