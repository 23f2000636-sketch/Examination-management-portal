from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if not current_user.is_active:
                flash("Your account has been deactivated.", "danger")
                return redirect(url_for("login"))

            if current_user.role == "Examiner" and not current_user.is_approved:
                flash("Your examiner account is awaiting Admin approval.", "warning")
                return redirect(url_for("login"))

            if current_user.role not in roles:
                abort(403)

            return f(*args, **kwargs)

        return decorated_function

    return decorator
