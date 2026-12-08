import os

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user

from models import ExaminerProfile, User, db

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


# Helper function to send a logged-in user to their own dashboard
def go_to_dashboard(role):
    if role == "Admin":
        return redirect(url_for("admin_dashboard"))
    elif role == "Examiner":
        return redirect(url_for("examiner_dashboard"))
    else:
        return redirect(url_for("student_dashboard"))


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

        # Only Student and Examiner can register (never Admin)
        if role != "Student" and role != "Examiner":
            flash("Please choose either Student or Examiner.")
            return redirect(url_for("register"))

        # Check if email is already taken
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash("Email is already registered.")
            return redirect(url_for("register"))

        # Students are approved right away; Examiners need Admin approval
        if role == "Student":
            approved = True
        else:
            approved = False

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

        # If the user is an Examiner, also create their ExaminerProfile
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


@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    if current_user.role != "Admin":
        return render_template("403.html"), 403
    return render_template("admin_dashboard.html")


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
