"""Citizen side: FR2 profile, FR3 report & track, FR5 notifications, FR6 feedback."""
import re

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)

from .auth import PHONE_RE, citizen_required, hash_password, login_required, password_problem, home_for
from .constants import CATEGORIES, STATUSES, SUGGESTION_TOPICS
from .db import get_db
from .helpers import issue_code, notify, notify_admins, now, save_photo
from werkzeug.security import check_password_hash

bp = Blueprint("main", __name__)


def latest_announcements(limit=3):
    return get_db().execute(
        "SELECT * FROM announcements ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()


@bp.route("/")
def index():
    if g.user:
        return redirect(home_for(g.user))
    stats = get_db().execute(
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END), 0) AS resolved FROM issues"
    ).fetchone()
    return render_template("index.html", stats=stats, announcements=latest_announcements())


# ---------------------------------------------------------------- dashboard
@bp.route("/dashboard")
@citizen_required
def dashboard():
    db = get_db()
    counts = {s: 0 for s in STATUSES}
    for row in db.execute(
        "SELECT status, COUNT(*) AS n FROM issues WHERE user_id = ? GROUP BY status", (g.user["id"],)
    ):
        counts[row["status"]] = row["n"]
    recent = db.execute(
        "SELECT * FROM issues WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 5", (g.user["id"],)
    ).fetchall()
    return render_template("dashboard.html", counts=counts, total=sum(counts.values()),
                           recent=recent, announcements=latest_announcements())


# ---------------------------------------------------------------- FR3 report
@bp.route("/report", methods=["GET", "POST"])
@citizen_required
def report():
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("category", "title", "description", "location")}
        error = None
        if form["category"] not in CATEGORIES:
            error = "Please choose a valid issue type."
        elif not 5 <= len(form["title"]) <= 100:
            error = "Title must be between 5 and 100 characters."
        elif not 10 <= len(form["description"]) <= 1000:
            error = "Description must be between 10 and 1000 characters."
        elif not 3 <= len(form["location"]) <= 200:
            error = "Please enter the location of the issue (3 to 200 characters)."

        photo = None
        if error is None:
            photo, error = save_photo(request.files.get("photo"))

        if error is None:
            db = get_db()
            ts = now()
            cur = db.execute(
                "INSERT INTO issues (user_id, category, title, description, location, photo, status, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'Reported', ?, ?)",
                (g.user["id"], form["category"], form["title"], form["description"],
                 form["location"], photo, ts, ts),
            )
            issue_id = cur.lastrowid
            db.execute(
                "INSERT INTO issue_updates (issue_id, status, remark, updated_by, created_at) "
                "VALUES (?, 'Reported', 'Issue submitted by citizen.', ?, ?)",
                (issue_id, g.user["id"], ts),
            )
            code = issue_code(issue_id)
            notify(db, g.user["id"], "Your report {} ('{}') was submitted successfully. "
                   "You can track its status here.".format(code, form["title"]), issue_id)
            notify_admins(db, "New issue {} reported: {} ({}).".format(code, form["title"], form["category"]),
                          issue_id)
            db.commit()
            flash("Issue reported successfully. Your reference number is {}.".format(code), "success")
            return redirect(url_for("main.issue_detail", issue_id=issue_id))
        flash(error, "error")
    return render_template("report.html", form=form)


@bp.route("/issues")
@citizen_required
def my_issues():
    status = request.args.get("status", "")
    sql = "SELECT * FROM issues WHERE user_id = ?"
    params = [g.user["id"]]
    if status in STATUSES:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC, id DESC"
    issues = get_db().execute(sql, params).fetchall()
    return render_template("issues.html", issues=issues, selected=status)


def _own_issue_or_404(issue_id):
    issue = get_db().execute(
        "SELECT * FROM issues WHERE id = ? AND user_id = ?", (issue_id, g.user["id"])
    ).fetchone()
    if issue is None:
        abort(404)
    return issue


@bp.route("/issues/<int:issue_id>")
@citizen_required
def issue_detail(issue_id):
    db = get_db()
    issue = _own_issue_or_404(issue_id)
    updates = db.execute(
        "SELECT * FROM issue_updates WHERE issue_id = ? ORDER BY created_at, id", (issue_id,)
    ).fetchall()
    feedback = db.execute(
        "SELECT * FROM feedback WHERE issue_id = ? AND user_id = ? AND kind = 'issue'",
        (issue_id, g.user["id"]),
    ).fetchone()
    return render_template("issue_detail.html", issue=issue, updates=updates, feedback=feedback)


@bp.route("/photos/<path:filename>")
@login_required
def photo(filename):
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)


# ---------------------------------------------------------------- FR6 feedback
@bp.route("/issues/<int:issue_id>/feedback", methods=["POST"])
@citizen_required
def issue_feedback(issue_id):
    db = get_db()
    issue = _own_issue_or_404(issue_id)
    if issue["status"] != "Resolved":
        flash("You can give feedback once the issue has been resolved.", "warning")
        return redirect(url_for("main.issue_detail", issue_id=issue_id))
    if db.execute("SELECT 1 FROM feedback WHERE issue_id = ? AND user_id = ? AND kind = 'issue'",
                  (issue_id, g.user["id"])).fetchone():
        flash("You have already given feedback for this issue.", "warning")
        return redirect(url_for("main.issue_detail", issue_id=issue_id))

    rating = request.form.get("rating", "")
    message = request.form.get("message", "").strip()
    if rating not in ("1", "2", "3", "4", "5"):
        flash("Please choose a rating from 1 to 5.", "error")
    elif len(message) > 500:
        flash("Comments can be at most 500 characters.", "error")
    else:
        db.execute(
            "INSERT INTO feedback (user_id, issue_id, kind, rating, message, created_at) "
            "VALUES (?, ?, 'issue', ?, ?, ?)",
            (g.user["id"], issue_id, int(rating), message or None, now()),
        )
        notify_admins(db, "{} rated the resolution of {} ({}/5).".format(
            g.user["name"], issue_code(issue_id), rating), issue_id)
        db.commit()
        flash("Thank you! Your feedback has been recorded.", "success")
    return redirect(url_for("main.issue_detail", issue_id=issue_id))


@bp.route("/suggestions", methods=["GET", "POST"])
@citizen_required
def suggestions():
    db = get_db()
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("topic", "message")}
        if form["topic"] not in SUGGESTION_TOPICS:
            flash("Please choose a topic.", "error")
        elif not 10 <= len(form["message"]) <= 1000:
            flash("Your suggestion must be between 10 and 1000 characters.", "error")
        else:
            db.execute(
                "INSERT INTO feedback (user_id, kind, topic, message, created_at) "
                "VALUES (?, 'suggestion', ?, ?, ?)",
                (g.user["id"], form["topic"], form["message"], now()),
            )
            notify_admins(db, "New suggestion from {} about {}.".format(g.user["name"], form["topic"]))
            db.commit()
            flash("Thank you! Your suggestion has been sent to the authorities.", "success")
            return redirect(url_for("main.suggestions"))
    mine = db.execute(
        "SELECT * FROM feedback WHERE user_id = ? AND kind = 'suggestion' ORDER BY created_at DESC, id DESC",
        (g.user["id"],),
    ).fetchall()
    return render_template("suggestions.html", form=form, mine=mine, topics=SUGGESTION_TOPICS)


# ---------------------------------------------------------------- FR2 profile
@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        area = request.form.get("area", "").strip()
        if not 2 <= len(name) <= 60:
            flash("Please enter your full name (2 to 60 characters).", "error")
        elif phone and not PHONE_RE.match(phone):
            flash("Please enter a valid phone number or leave it blank.", "error")
        elif len(address) > 200 or len(area) > 60:
            flash("Address or area is too long.", "error")
        else:
            db = get_db()
            db.execute("UPDATE users SET name = ?, phone = ?, address = ?, area = ? WHERE id = ?",
                       (name, phone or None, address or None, area or None, g.user["id"]))
            db.commit()
            flash("Profile updated successfully.", "success")
            return redirect(url_for("main.profile"))
    return render_template("profile.html")


@bp.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    current = request.form.get("current", "")
    new = request.form.get("new", "")
    confirm = request.form.get("confirm", "")
    if not check_password_hash(g.user["password_hash"], current):
        flash("Your current password is incorrect.", "error")
    elif password_problem(new):
        flash(password_problem(new), "error")
    elif new != confirm:
        flash("The new passwords do not match.", "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new), g.user["id"]))
        db.commit()
        flash("Password changed successfully.", "success")
    return redirect(url_for("main.profile"))


# ---------------------------------------------------------------- FR5 notifications
@bp.route("/notifications")
@login_required
def notifications():
    items = get_db().execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 100",
        (g.user["id"],),
    ).fetchall()
    return render_template("notifications.html", items=items)


@bp.route("/notifications/<int:nid>/open")
@login_required
def open_notification(nid):
    db = get_db()
    n = db.execute("SELECT * FROM notifications WHERE id = ? AND user_id = ?", (nid, g.user["id"])).fetchone()
    if n is None:
        abort(404)
    db.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (nid,))
    db.commit()
    if n["issue_id"]:
        if g.user["role"] == "admin":
            return redirect(url_for("admin.issue_manage", issue_id=n["issue_id"]))
        return redirect(url_for("main.issue_detail", issue_id=n["issue_id"]))
    return redirect(url_for("main.notifications"))


@bp.route("/notifications/read-all", methods=["POST"])
@login_required
def read_all_notifications():
    db = get_db()
    db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (g.user["id"],))
    db.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("main.notifications"))
