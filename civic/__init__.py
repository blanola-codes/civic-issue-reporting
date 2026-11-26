"""Civic Issue Reporting System - application factory."""
import os
import secrets
from datetime import datetime

from flask import Flask, abort, render_template, request, session, g
from werkzeug.exceptions import RequestEntityTooLarge

from . import db as database
from .constants import CATEGORIES, STATUSES
from .helpers import issue_code


def _load_secret_key(instance_path):
    """Use SECRET_KEY from the environment, else create one once and keep it in a file."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    path = os.path.join(instance_path, "secret_key.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


def create_app(test_config=None):
    # On Vercel the project folder is read-only, so data goes to the temporary /tmp folder instead.
    on_vercel = bool(os.environ.get("VERCEL"))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = Flask(__name__, instance_relative_config=True,
                instance_path="/tmp/civic-instance" if on_vercel else None,
                static_folder=os.path.join(root, "public", "static"),  # Vercel serves public/ from its CDN
                static_url_path="/static")
    os.makedirs(app.instance_path, exist_ok=True)

    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "civic.db"),
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,  # photos up to 4 MB (Vercel allows 4.5 MB per request)
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=on_vercel,  # HTTPS only when deployed
        ADMIN_EMAIL=os.environ.get("ADMIN_EMAIL", "admin@civic.local"),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", "Admin@123"),
        SEED_DEMO=os.environ.get("SEED_DEMO") == "1",  # fill an empty database with sample data
    )
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):  # Flask's default is None, so check for a real value
        app.config["SECRET_KEY"] = _load_secret_key(app.instance_path)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # in-memory counter used to slow down password guessing
    app.failed_logins = {}

    app.teardown_appcontext(database.close_db)
    with app.app_context():
        database.init_db()
        if app.config["SEED_DEMO"]:
            from .demo import seed_demo
            seed_demo(database.get_db())

    from . import auth, main, admin
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(admin.bp)

    # ---------- security: CSRF protection for every POST form ----------
    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            token = session.get("_csrf")
            if not token or token != request.form.get("_csrf"):
                abort(400)

    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return session["_csrf"]

    # ---------- template helpers ----------
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["issue_code"] = issue_code
    app.jinja_env.globals["current_year"] = lambda: datetime.now().year
    app.jinja_env.filters["slug"] = lambda s: str(s).lower().replace(" ", "-")

    def pretty_dt(value):
        try:
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %I:%M %p")
        except (TypeError, ValueError):
            return value or ""
    app.jinja_env.filters["dt"] = pretty_dt

    @app.context_processor
    def inject_globals():
        unread = 0
        if g.get("user") is not None:
            unread = database.get_db().execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (g.user["id"],),
            ).fetchone()[0]
        return {"unread_count": unread, "CATEGORIES": CATEGORIES, "STATUSES": STATUSES}

    # ---------- friendly error pages ----------
    def error_page(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    @app.errorhandler(400)
    def bad_request(e):
        return error_page(400, "Request could not be verified",
                          "Your session may have expired. Please go back, refresh the page and try again.")

    @app.errorhandler(403)
    def forbidden(e):
        return error_page(403, "Access denied", "You do not have permission to open this page.")

    @app.errorhandler(404)
    def not_found(e):
        return error_page(404, "Page not found", "The page you are looking for does not exist.")

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(e):
        return error_page(413, "File too large", "Photos must be smaller than 4 MB.")

    @app.errorhandler(500)
    def server_error(e):
        return error_page(500, "Something went wrong", "An unexpected error occurred. Please try again.")

    return app
