"""Small reusable helpers: time, issue codes, notifications, photo upload."""
import os
import secrets
from datetime import datetime

from flask import current_app

from .constants import ALLOWED_IMAGE_TYPES


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def issue_code(issue_id):
    return "CIV-{:04d}".format(int(issue_id))


def notify(db, user_id, message, issue_id=None):
    """Add one notification for one user (FR5)."""
    db.execute(
        "INSERT INTO notifications (user_id, issue_id, message, created_at) VALUES (?, ?, ?, ?)",
        (user_id, issue_id, message, now()),
    )


def notify_admins(db, message, issue_id=None):
    for row in db.execute("SELECT id FROM users WHERE role = 'admin'").fetchall():
        notify(db, row["id"], message, issue_id)


def save_photo(file_storage):
    """Validate and save an uploaded image. Returns (filename, error)."""
    if file_storage is None or file_storage.filename == "":
        return None, None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_IMAGE_TYPES:
        return None, "Photo must be a JPG, PNG, GIF or WEBP image."
    head = file_storage.stream.read(12)
    file_storage.stream.seek(0)
    if not any(head.startswith(sig) for sig in ALLOWED_IMAGE_TYPES[ext]):
        return None, "That file does not look like a real image."
    if ext == "webp" and head[8:12] != b"WEBP":
        return None, "That file does not look like a real image."
    name = "{}.{}".format(secrets.token_hex(12), ext)
    file_storage.save(os.path.join(current_app.config["UPLOAD_FOLDER"], name))
    return name, None
