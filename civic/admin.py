"""Authority / admin side: FR4 view, verify, assign and update issues (+ FR6 feedback view)."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import admin_required
from .constants import CATEGORIES, CATEGORY_DEPT, DEPARTMENTS, STATUSES, TRANSITIONS
from .db import get_db
from .helpers import issue_code, notify, now

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/")
@admin_required
def dashboard():
    db = get_db()
    by_status = {s: 0 for s in STATUSES}
    for r in db.execute("SELECT status, COUNT(*) AS n FROM issues GROUP BY status"):
        by_status[r["status"]] = r["n"]
    by_category = {c: 0 for c in CATEGORIES}
    for r in db.execute("SELECT category, COUNT(*) AS n FROM issues GROUP BY category"):
        by_category[r["category"]] = r["n"]
    total = sum(by_status.values())
    rating = db.execute("SELECT AVG(rating) FROM feedback WHERE kind = 'issue'").fetchone()[0]
    recent = db.execute(
        "SELECT issues.*, users.name AS reporter FROM issues JOIN users ON users.id = issues.user_id "
        "ORDER BY issues.created_at DESC, issues.id DESC LIMIT 6"
    ).fetchall()
    citizens = db.execute("SELECT COUNT(*) FROM users WHERE role = 'citizen'").fetchone()[0]
    return render_template("admin/dashboard.html", by_status=by_status, by_category=by_category,
                           total=total, rating=rating, recent=recent, citizens=citizens)


@bp.route("/issues")
@admin_required
def issues():
    status = request.args.get("status", "")
    category = request.args.get("category", "")
    q = request.args.get("q", "").strip()
    sql = ("SELECT issues.*, users.name AS reporter FROM issues "
           "JOIN users ON users.id = issues.user_id WHERE 1 = 1")
    params = []
    if status in STATUSES:
        sql += " AND issues.status = ?"
        params.append(status)
    if category in CATEGORIES:
        sql += " AND issues.category = ?"
        params.append(category)
    if q:
        like = "%{}%".format(q)
        sql += " AND (issues.title LIKE ? OR issues.location LIKE ? OR users.name LIKE ?"
        params += [like, like, like]
        digits = "".join(ch for ch in q if ch.isdigit())
        if digits:
            sql += " OR issues.id = ?"
            params.append(int(digits))
        sql += ")"
    sql += " ORDER BY issues.created_at DESC, issues.id DESC LIMIT 300"
    rows = get_db().execute(sql, params).fetchall()
    return render_template("admin/issues.html", issues=rows, status=status, category=category, q=q)


def _load_issue(issue_id):
    issue = get_db().execute(
        "SELECT issues.*, users.name AS reporter, users.email AS reporter_email, "
        "users.phone AS reporter_phone FROM issues JOIN users ON users.id = issues.user_id "
        "WHERE issues.id = ?", (issue_id,)
    ).fetchone()
    if issue is None:
        abort(404)
    return issue


@bp.route("/issues/<int:issue_id>", methods=["GET", "POST"])
@admin_required
def issue_manage(issue_id):
    db = get_db()
    issue = _load_issue(issue_id)
    current = issue["status"]
    allowed = TRANSITIONS[current]

    if request.method == "POST":
        if not allowed:
            flash("This issue is closed and can no longer be changed.", "warning")
            return redirect(url_for("admin.issue_manage", issue_id=issue_id))

        status = request.form.get("status", current)
        dept = request.form.get("dept", "").strip()
        officer = request.form.get("officer", "").strip()
        remark = request.form.get("remark", "").strip()

        new_dept = dept or issue["assigned_dept"]
        new_officer = officer if dept or officer else issue["assigned_officer"]
        error = None
        if status != current and status not in allowed:
            error = "That status change is not allowed from '{}'.".format(current)
        elif dept and dept not in DEPARTMENTS:
            error = "Please choose a valid department."
        elif len(officer) > 80 or len(remark) > 500:
            error = "Officer name (80) or remark (500) is too long."
        elif status == "Assigned" and not new_dept:
            error = "Please choose a department to assign this issue to."
        elif status == "Rejected" and not remark:
            error = "Please give a reason (remark) for rejecting the issue."
        elif (status == current and not remark and new_dept == issue["assigned_dept"]
              and new_officer == issue["assigned_officer"]):
            error = "Nothing to update. Change the status, assignment or add a remark."
        elif status == current and current in ("Reported", "Verified") and not remark:
            error = "Add a remark, or choose a new status."

        if error:
            flash(error, "error")
        else:
            code = issue_code(issue_id)
            title = issue["title"]
            note = " Note: {}".format(remark) if remark else ""
            reassigned = (new_dept != issue["assigned_dept"]) or (new_officer != issue["assigned_officer"])
            target = ", ".join(x for x in (new_dept, new_officer) if x)

            if status == "Verified":
                msg = "Your report {} ('{}') has been verified by the authorities.{}".format(code, title, note)
            elif status == "Rejected":
                msg = "Your report {} ('{}') could not be accepted.{}".format(code, title, note)
            elif status == "Assigned":
                msg = "Your report {} ('{}') has been assigned to {}.{}".format(code, title, target, note)
            elif status == "In Progress":
                msg = "Work has started on your report {} ('{}').{}".format(code, title, note)
            elif status == "Resolved":
                msg = ("Good news! Your report {} ('{}') has been resolved.{} "
                       "Please share your feedback.").format(code, title, note)
            elif reassigned:
                msg = "Your report {} ('{}') was reassigned to {}.{}".format(code, title, target, note)
            else:
                msg = "There is an update on your report {} ('{}').{}".format(code, title, note)

            ts = now()
            history = remark
            if reassigned and status == current:
                history = (remark + " " if remark else "") + "(Assigned to {})".format(target)
            db.execute(
                "UPDATE issues SET status = ?, assigned_dept = ?, assigned_officer = ?, updated_at = ? "
                "WHERE id = ?", (status, new_dept, new_officer or None, ts, issue_id))
            db.execute(
                "INSERT INTO issue_updates (issue_id, status, remark, updated_by, created_at) "
                "VALUES (?, ?, ?, ?, ?)", (issue_id, status, history or None, g.user["id"], ts))
            notify(db, issue["user_id"], msg, issue_id)
            db.commit()
            flash("Issue {} updated and the citizen has been notified.".format(code), "success")
        return redirect(url_for("admin.issue_manage", issue_id=issue_id))

    updates = db.execute(
        "SELECT issue_updates.*, users.name AS by_name FROM issue_updates "
        "LEFT JOIN users ON users.id = issue_updates.updated_by "
        "WHERE issue_id = ? ORDER BY issue_updates.created_at, issue_updates.id", (issue_id,)
    ).fetchall()
    feedback = db.execute("SELECT * FROM feedback WHERE issue_id = ? AND kind = 'issue'", (issue_id,)).fetchone()
    suggested = issue["assigned_dept"] or CATEGORY_DEPT.get(issue["category"])
    return render_template("admin/issue.html", issue=issue, updates=updates, feedback=feedback,
                           allowed=allowed, departments=DEPARTMENTS, suggested=suggested)


@bp.route("/feedback")
@admin_required
def feedback():
    db = get_db()
    issue_fb = db.execute(
        "SELECT feedback.*, users.name AS who, issues.title AS issue_title FROM feedback "
        "JOIN users ON users.id = feedback.user_id JOIN issues ON issues.id = feedback.issue_id "
        "WHERE feedback.kind = 'issue' ORDER BY feedback.created_at DESC, feedback.id DESC"
    ).fetchall()
    suggestions = db.execute(
        "SELECT feedback.*, users.name AS who FROM feedback JOIN users ON users.id = feedback.user_id "
        "WHERE feedback.kind = 'suggestion' ORDER BY feedback.created_at DESC, feedback.id DESC"
    ).fetchall()
    return render_template("admin/feedback.html", issue_fb=issue_fb, suggestions=suggestions)


@bp.route("/announcements", methods=["GET", "POST"])
@admin_required
def announcements():
    db = get_db()
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("title", "body")}
        if not 3 <= len(form["title"]) <= 100:
            flash("Title must be between 3 and 100 characters.", "error")
        elif not 10 <= len(form["body"]) <= 1000:
            flash("Announcement text must be between 10 and 1000 characters.", "error")
        else:
            db.execute("INSERT INTO announcements (title, body, created_by, created_at) VALUES (?, ?, ?, ?)",
                       (form["title"], form["body"], g.user["id"], now()))
            db.commit()
            flash("Announcement published.", "success")
            return redirect(url_for("admin.announcements"))
    items = db.execute("SELECT * FROM announcements ORDER BY created_at DESC, id DESC").fetchall()
    return render_template("admin/announcements.html", items=items, form=form)


@bp.route("/announcements/<int:aid>/delete", methods=["POST"])
@admin_required
def delete_announcement(aid):
    db = get_db()
    db.execute("DELETE FROM announcements WHERE id = ?", (aid,))
    db.commit()
    flash("Announcement deleted.", "success")
    return redirect(url_for("admin.announcements"))


@bp.route("/users")
@admin_required
def users():
    rows = get_db().execute(
        "SELECT users.*, (SELECT COUNT(*) FROM issues WHERE issues.user_id = users.id) AS issue_count "
        "FROM users WHERE role = 'citizen' ORDER BY created_at DESC, id DESC"
    ).fetchall()
    return render_template("admin/users.html", users=rows)
