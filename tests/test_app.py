"""Automated tests: run with  python -m unittest discover -s tests -t .  (from the project folder)."""
import io
import os
import shutil
import tempfile
import unittest

from civic import create_app
from civic.db import get_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.app = create_app({
            "TESTING": True, "SECRET_KEY": "test",
            "DATABASE": os.path.join(self.tmp, "t.db"),
            "UPLOAD_FOLDER": os.path.join(self.tmp, "up"),
        })
        os.makedirs(self.app.config["UPLOAD_FOLDER"], exist_ok=True)
        self.c = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers
    def post(self, url, data=None, client=None, **kw):
        client = client or self.c
        with client.session_transaction() as s:
            s["_csrf"] = "tok"
        data = dict(data or {})
        data["_csrf"] = "tok"
        return client.post(url, data=data, follow_redirects=True, **kw)

    def register(self, name="Asha Rao", email="asha@example.com", pw="Passw0rd1", client=None):
        return self.post("/register", {"name": name, "email": email, "phone": "9876543210",
                                       "password": pw, "confirm": pw}, client=client)

    def login(self, email="asha@example.com", pw="Passw0rd1", client=None):
        return self.post("/login", {"email": email, "password": pw}, client=client)

    def citizen(self):
        self.register()
        self.login()

    def admin_client(self):
        c = self.app.test_client()
        self.login("admin@civic.local", "Admin@123", client=c)
        return c

    def report(self, **over):
        data = {"category": "Pothole", "title": "Big pothole on main road",
                "description": "A deep pothole near the bus stop causing accidents.",
                "location": "MG Road, near bus stop"}
        data.update(over)
        return self.post("/report", data)


class TestAuth(Base):  # FR1
    def test_register_and_login(self):
        r = self.register()
        self.assertIn(b"Account created", r.data)
        r = self.login()
        self.assertIn(b"Hello, Asha", r.data)

    def test_password_is_hashed(self):
        self.register()
        with self.app.app_context():
            row = get_db().execute("SELECT password_hash FROM users WHERE email='asha@example.com'").fetchone()
        self.assertNotIn("Passw0rd1", row[0])
        self.assertTrue(row[0].startswith("pbkdf2:"))

    def test_duplicate_and_weak_password(self):
        self.register()
        self.assertIn(b"already exists", self.register().data)
        self.assertIn(b"at least 8", self.register(email="b@example.com", pw="abc").data)
        self.assertIn(b"letter and one number", self.register(email="b@example.com", pw="abcdefgh").data)

    def test_bad_login_and_lockout(self):
        self.register()
        r = self.login(pw="wrong")
        self.assertIn(b"Invalid email or password", r.data)
        for _ in range(5):
            self.login(pw="wrong")
        r = self.login()  # correct password but locked out
        self.assertIn(b"Too many failed attempts", r.data)

    def test_protected_pages_need_login(self):
        r = self.c.get("/report")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_logout(self):
        self.citizen()
        r = self.post("/logout")
        self.assertIn(b"logged out", r.data)
        self.assertEqual(self.c.get("/dashboard").status_code, 302)

    def test_csrf_blocks_post_without_token(self):
        r = self.c.post("/login", data={"email": "a@b.com", "password": "x"})
        self.assertEqual(r.status_code, 400)

    def test_citizen_cannot_open_admin(self):
        self.citizen()
        self.assertEqual(self.c.get("/admin/").status_code, 403)
        self.assertEqual(self.c.get("/admin/issues").status_code, 403)


class TestProfile(Base):  # FR2
    def test_update_profile(self):
        self.citizen()
        r = self.post("/profile", {"name": "Asha R", "phone": "9123456780", "area": "Ward 5", "address": "12 Lake View"})
        self.assertIn(b"Profile updated", r.data)
        self.assertIn(b"Ward 5", r.data)
        self.assertIn(b"12 Lake View", r.data)

    def test_profile_validation(self):
        self.citizen()
        self.assertIn(b"valid phone", self.post("/profile", {"name": "Asha", "phone": "abc"}).data)

    def test_change_password(self):
        self.citizen()
        self.assertIn(b"incorrect", self.post("/profile/password", {"current": "bad", "new": "Newpass123", "confirm": "Newpass123"}).data)
        self.assertIn(b"changed successfully", self.post("/profile/password", {"current": "Passw0rd1", "new": "Newpass123", "confirm": "Newpass123"}).data)
        self.post("/logout")
        self.assertIn(b"Hello, Asha", self.login(pw="Newpass123").data)


class TestReporting(Base):  # FR3
    def test_report_and_track(self):
        self.citizen()
        r = self.report()
        self.assertIn(b"CIV-0001", r.data)
        self.assertIn(b"Big pothole", r.data)
        self.assertIn(b"Reported", r.data)
        r = self.c.get("/issues")
        self.assertIn(b"Big pothole", r.data)
        self.assertIn(b"Big pothole", self.c.get("/issues?status=Reported").data)
        self.assertNotIn(b"Big pothole", self.c.get("/issues?status=Resolved").data)

    def test_validation(self):
        self.citizen()
        self.assertIn(b"valid issue type", self.report(category="Nope").data)
        self.assertIn(b"Title must be", self.report(title="abc").data)
        self.assertIn(b"Description must be", self.report(description="short").data)
        self.assertIn(b"location", self.report(location="").data)

    def test_photo_upload(self):
        self.citizen()
        with self.c.session_transaction() as s:
            s["_csrf"] = "tok"
        r = self.c.post("/report", data={
            "_csrf": "tok", "category": "Garbage", "title": "Garbage heap here",
            "description": "Garbage has not been collected for a week.", "location": "Park Street",
            "photo": (io.BytesIO(PNG), "pic.png")}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"CIV-0001", r.data)
        self.assertIn(b"Photo of the reported issue", r.data)
        with self.app.app_context():
            name = get_db().execute("SELECT photo FROM issues").fetchone()[0]
        resp = self.c.get("/photos/" + name)
        self.assertEqual(resp.status_code, 200)
        resp.close()

    def test_fake_image_rejected(self):
        self.citizen()
        with self.c.session_transaction() as s:
            s["_csrf"] = "tok"
        r = self.c.post("/report", data={
            "_csrf": "tok", "category": "Garbage", "title": "Garbage heap here",
            "description": "Garbage has not been collected for a week.", "location": "Park Street",
            "photo": (io.BytesIO(b"<?php evil ?>"), "pic.png")}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"does not look like a real image", r.data)
        r = self.c.post("/report", data={
            "_csrf": "tok", "category": "Garbage", "title": "Garbage heap here",
            "description": "Garbage has not been collected for a week.", "location": "Park Street",
            "photo": (io.BytesIO(b"hello"), "run.exe")}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"JPG, PNG", r.data)

    def test_cannot_see_others_issue(self):
        self.citizen()
        self.report()
        other = self.app.test_client()
        self.register("Ben", "ben@example.com", client=other)
        self.login("ben@example.com", client=other)
        self.assertEqual(other.get("/issues/1").status_code, 404)

    def test_xss_is_escaped(self):
        self.citizen()
        r = self.report(title="<script>alert(1)</script> bad")
        self.assertNotIn(b"<script>alert(1)</script>", r.data)
        self.assertIn(b"&lt;script&gt;", r.data)


class TestAdminWorkflow(Base):  # FR4 + FR5
    def setUp(self):
        super().setUp()
        self.citizen()
        self.report()
        self.admin = self.admin_client()

    def upd(self, **data):
        return self.post("/admin/issues/1", data, client=self.admin)

    def test_admin_sees_issue_and_filters(self):
        self.assertIn(b"Big pothole", self.admin.get("/admin/issues").data)
        self.assertIn(b"Big pothole", self.admin.get("/admin/issues?q=CIV-0001").data)
        self.assertIn(b"Big pothole", self.admin.get("/admin/issues?q=asha").data)
        self.assertNotIn(b"Big pothole", self.admin.get("/admin/issues?status=Resolved").data)
        self.assertIn(b"Authority dashboard", self.admin.get("/admin/").data)

    def test_full_lifecycle_and_notifications(self):
        # admin was notified about the new report
        self.assertIn(b"New issue CIV-0001", self.admin.get("/notifications").data)

        r = self.upd(status="Verified", remark="Checked on site")
        self.assertIn(b"updated and the citizen has been notified", r.data)
        r = self.upd(status="Assigned", dept="Roads & Highways Department", officer="Mr Rao")
        self.assertIn(b"Roads &amp; Highways Department", r.data)
        self.upd(status="In Progress")
        r = self.upd(status="Resolved", remark="Filled and levelled")
        self.assertIn(b"closed", r.data)

        # citizen sees the whole timeline and the notifications
        page = self.c.get("/issues/1").data
        for word in (b"Verified", b"Assigned", b"In Progress", b"Resolved", b"Filled and levelled"):
            self.assertIn(word, page)
        notes = self.c.get("/notifications").data
        self.assertIn(b"has been verified", notes)
        self.assertIn(b"has been assigned to Roads", notes)
        self.assertIn(b"has been resolved", notes)
        self.assertIn(b"Hello, Asha", self.c.get("/dashboard").data)  # unread badge shown in nav
        self.assertIn(b'class="count"', self.c.get("/dashboard").data)

    def test_invalid_transitions(self):
        self.assertIn(b"not allowed", self.upd(status="Resolved").data)
        self.assertIn(b"reason", self.upd(status="Rejected", remark="").data)
        self.assertIn(b"Nothing to update", self.upd(status="Reported").data)
        self.upd(status="Verified")
        self.assertIn(b"choose a department", self.upd(status="Assigned", dept="").data)
        self.assertIn(b"valid department", self.upd(status="Assigned", dept="Hacker Dept").data)

    def test_reject(self):
        self.upd(status="Rejected", remark="Duplicate report")
        self.assertIn(b"could not be accepted", self.c.get("/notifications").data)
        self.assertIn(b"closed", self.admin.get("/admin/issues/1").data)

    def test_notification_open_marks_read(self):
        self.upd(status="Verified")
        r = self.c.get("/notifications/3/open", follow_redirects=True)  # 1 = submitted, 2 = admin alert, 3 = verified
        self.assertIn(b"Big pothole", r.data)
        with self.app.app_context():
            self.assertEqual(get_db().execute("SELECT is_read FROM notifications WHERE id=3").fetchone()[0], 1)
        self.post("/notifications/read-all")
        with self.app.app_context():
            self.assertEqual(get_db().execute("SELECT COUNT(*) FROM notifications WHERE user_id=2 AND is_read=0").fetchone()[0], 0)

    def test_cannot_open_other_users_notification(self):
        other = self.app.test_client()
        self.register("Ben", "ben@example.com", client=other)
        self.login("ben@example.com", client=other)
        self.assertEqual(other.get("/notifications/1/open").status_code, 404)


class TestFeedback(Base):  # FR6
    def setUp(self):
        super().setUp()
        self.citizen()
        self.report()
        self.admin = self.admin_client()

    def resolve(self):
        for d in ({"status": "Verified"}, {"status": "Assigned", "dept": "Roads & Highways Department"},
                  {"status": "Resolved", "remark": "Done"}):
            self.post("/admin/issues/1", d, client=self.admin)

    def test_feedback_only_after_resolved(self):
        r = self.post("/issues/1/feedback", {"rating": "5"})
        self.assertIn(b"once the issue has been resolved", r.data)

    def test_issue_feedback_flow(self):
        self.resolve()
        self.assertIn(b"Your feedback", self.c.get("/issues/1").data)
        self.assertIn(b"choose a rating", self.post("/issues/1/feedback", {"rating": "9"}).data)
        r = self.post("/issues/1/feedback", {"rating": "4", "message": "Quick work, thanks"})
        self.assertIn(b"feedback has been recorded", r.data)
        self.assertIn(b"already given", self.post("/issues/1/feedback", {"rating": "5"}).data)
        self.assertIn(b"Quick work, thanks", self.admin.get("/admin/feedback").data)
        self.assertIn(b"4.0/5", self.admin.get("/admin/").data)

    def test_suggestions(self):
        r = self.post("/suggestions", {"topic": "Roads", "message": "Please add speed breakers near schools."})
        self.assertIn(b"suggestion has been sent", r.data)
        self.assertIn(b"speed breakers", self.admin.get("/admin/feedback").data)
        self.assertIn(b"Topic", self.post("/suggestions", {"topic": "", "message": "x" * 20}).data)
        self.assertIn(b"between 10", self.post("/suggestions", {"topic": "Roads", "message": "short"}).data)


class TestAnnouncementsAndPages(Base):
    def test_announcements(self):
        a = self.admin_client()
        self.assertIn(b"Announcement published", self.post("/admin/announcements", {"title": "Water cut", "body": "No water on Monday 9-12."}, client=a).data)
        self.assertIn(b"Water cut", self.c.get("/").data)
        self.assertIn(b"Announcement deleted", self.post("/admin/announcements/1/delete", client=a).data)
        self.assertNotIn(b"Water cut", self.c.get("/").data)

    def test_public_pages_and_errors(self):
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.get("/login").status_code, 200)
        self.assertEqual(self.c.get("/register").status_code, 200)
        self.assertEqual(self.c.get("/nope").status_code, 404)
        self.assertIn(b"admin", self.admin_client().get("/admin/users").data.lower())

    def test_all_logged_in_pages_render(self):
        self.citizen()
        self.report()
        for url in ("/dashboard", "/report", "/issues", "/issues/1", "/suggestions", "/profile", "/notifications"):
            self.assertEqual(self.c.get(url).status_code, 200, url)
        a = self.admin_client()
        for url in ("/admin/", "/admin/issues", "/admin/issues/1", "/admin/feedback", "/admin/announcements", "/admin/users", "/profile", "/notifications"):
            self.assertEqual(a.get(url).status_code, 200, url)


class TestBranding(Base):
    def test_footer_has_no_subject_name_and_profile_details_are_collapsed(self):
        page = self.c.get("/").data
        self.assertNotIn(b"Software Development Fundamentals", page)
        self.assertIn(b"All rights reserved", page)
        self.citizen()
        html = self.c.get("/profile").data.decode()
        self.assertIn("<details", html)                       # account info sits inside a collapsed section
        self.assertNotIn("Member since", html.split("<details")[0])  # nothing visible before it


class TestDeployment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._saved = {k: os.environ.get(k) for k in ("VERCEL", "ADMIN_PASSWORD", "SEED_DEMO", "SECRET_KEY")}

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_static_files_are_served_from_public_folder(self):
        app = create_app({"TESTING": True, "SECRET_KEY": "x", "DATABASE": os.path.join(self.tmp, "t.db"),
                          "UPLOAD_FOLDER": os.path.join(self.tmp, "up")})
        for url in ("/static/css/style.css", "/static/js/app.js"):
            r = app.test_client().get(url)
            self.assertEqual(r.status_code, 200, url)
            r.close()

    def test_vercel_mode_keeps_data_in_tmp_and_uses_env_settings(self):
        os.environ["VERCEL"] = "1"
        os.environ["SECRET_KEY"] = "env-secret"
        os.environ["ADMIN_PASSWORD"] = "Better#Pass9"
        os.environ["SEED_DEMO"] = "1"
        app = create_app()
        self.assertTrue(app.config["DATABASE"].startswith("/tmp/"))
        self.assertTrue(app.config["UPLOAD_FOLDER"].startswith("/tmp/"))
        self.assertEqual(app.config["SECRET_KEY"], "env-secret")
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        c = app.test_client()
        with c.session_transaction() as s:
            s["_csrf"] = "tok"
        r = c.post("/login", data={"_csrf": "tok", "email": "admin@civic.local", "password": "Better#Pass9"}, follow_redirects=True)
        self.assertIn(b"Authority dashboard", r.data)
        self.assertIn(b"Road edge collapsed", c.get("/admin/issues").data)   # demo data was seeded
        shutil.rmtree("/tmp/civic-instance", ignore_errors=True)


class TestStartup(unittest.TestCase):
    def test_app_generates_its_own_secret_key(self):
        """Regression: the app must start with NO test config and still be able to use sessions."""
        tmp = tempfile.mkdtemp()
        try:
            app = create_app({"TESTING": True, "DATABASE": os.path.join(tmp, "t.db"),
                              "UPLOAD_FOLDER": os.path.join(tmp, "up")})
            self.assertTrue(app.config["SECRET_KEY"])
            self.assertEqual(app.test_client().get("/register").status_code, 200)
            self.assertEqual(app.test_client().get("/login").status_code, 200)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
