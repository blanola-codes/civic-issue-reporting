"""FR1 - Registration and login (plus logout and access-control decorators)."""
import re
import time
from functools import wraps

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   request, session, url_for, abort)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .helpers import now

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,15}$")
MAX_ATTEMPTS = 5
LOCK_SECONDS = 300


def password_problem(password):
    """Return a message if the password is too weak, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return "Password must contain at least one letter and one number."
    return None


def hash_password(password):
    return generate_password_hash(password, method="pbkdf2:sha256")


# ---------- access control ----------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def citizen_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        if g.user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@bp.before_app_request
def load_logged_in_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if g.user is None:
            session.clear()


def home_for(user):
    return url_for("admin.dashboard") if user["role"] == "admin" else url_for("main.dashboard")


# ---------- routes ----------
@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(home_for(g.user))
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("name", "email", "phone")}
        form["email"] = form["email"].lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        error = None
        if len(form["name"]) < 2 or len(form["name"]) > 60:
            error = "Please enter your full name (2 to 60 characters)."
        elif not EMAIL_RE.match(form["email"]) or len(form["email"]) > 120:
            error = "Please enter a valid email address."
        elif form["phone"] and not PHONE_RE.match(form["phone"]):
            error = "Please enter a valid phone number or leave it blank."
        elif password_problem(password):
            error = password_problem(password)
        elif password != confirm:
            error = "The two passwords do not match."

        if error is None:
            db = get_db()
            if db.execute("SELECT 1 FROM users WHERE email = ?", (form["email"],)).fetchone():
                error = "An account with this email already exists. Please log in."
            else:
                db.execute(
                    "INSERT INTO users (name, email, password_hash, role, phone, created_at) "
                    "VALUES (?, ?, ?, 'citizen', ?, ?)",
                    (form["name"], form["email"], hash_password(password), form["phone"] or None, now()),
                )
                db.commit()
                flash("Account created successfully. Please log in.", "success")
                return redirect(url_for("auth.login"))
        flash(error, "error")
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(home_for(g.user))
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        attempts = current_app.failed_logins.get(email, {"count": 0, "since": 0})

        if attempts["count"] >= MAX_ATTEMPTS and time.time() - attempts["since"] < LOCK_SECONDS:
            flash("Too many failed attempts. Please wait 5 minutes and try again.", "error")
            return render_template("auth/login.html", email=email)

        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            if time.time() - attempts["since"] >= LOCK_SECONDS:
                attempts = {"count": 0, "since": time.time()}
            attempts["count"] += 1
            current_app.failed_logins[email] = attempts
            flash("Invalid email or password.", "error")
        else:
            current_app.failed_logins.pop(email, None)
            session.clear()  # start a fresh session on login
            session["user_id"] = user["id"]
            flash("Welcome back, {}!".format(user["name"]), "success")
            return redirect(home_for(user))
    return render_template("auth/login.html", email=email)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.index"))
