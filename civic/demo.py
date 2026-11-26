"""Sample data for demos. Used by seed_demo.py and, when SEED_DEMO=1, at start-up."""
from datetime import datetime, timedelta

from .auth import hash_password
from .helpers import notify

CITIZENS = [("Asha Rao", "asha@example.com", "9876543210", "Ward 5"),
            ("Ravi Kumar", "ravi@example.com", "9123456780", "Ward 2")]

ISSUES = [  # citizen idx, category, title, description, location, status, dept, officer, remark
    (0, "Pothole", "Deep pothole near bus stop", "A deep pothole has formed near the main bus stop and two-wheelers are slipping.", "MG Road, Bus Stop 14", "Resolved", "Roads & Highways Department", "Mr. Nair", "Pothole filled and road levelled."),
    (0, "Garbage", "Garbage not collected for a week", "Garbage bins are overflowing and there is a bad smell around the park.", "Lake View Park gate", "In Progress", "Sanitation Department", "Ms. Fernandes", "Extra collection truck sent."),
    (1, "Streetlight Problem", "Streetlights not working", "Five streetlights on this lane have been off for three nights, making it unsafe.", "5th Cross, Ward 2", "Assigned", "Electricity Department", "", ""),
    (1, "Water Issue", "Leaking water pipe", "Main pipe is leaking and water is flooding the road every morning.", "Market Road junction", "Verified", None, None, "Verified by field team."),
    (0, "Damaged Road", "Road edge collapsed", "The edge of the road has collapsed after the rains near the culvert.", "Culvert Road", "Reported", None, None, ""),
]


def seed_demo(db):
    """Add sample citizens, issues and an announcement. Returns False if the database already has issues."""
    if db.execute("SELECT COUNT(*) FROM issues").fetchone()[0]:
        return False
    admin_id = db.execute("SELECT id FROM users WHERE role='admin'").fetchone()[0]
    ids = []
    for name, email, phone, area in CITIZENS:
        row = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            ids.append(row[0])
            continue
        cur = db.execute("INSERT INTO users (name,email,password_hash,role,phone,area,created_at) VALUES (?,?,?,?,?,?,?)",
                         (name, email, hash_password("Citizen@123"), "citizen", phone, area, "2026-11-01 09:00:00"))
        ids.append(cur.lastrowid)
    base = datetime(2026, 11, 10, 9, 30)
    path = ["Verified", "Assigned", "In Progress", "Resolved"]
    for n, (ci, cat, title, desc, loc, status, dept, officer, remark) in enumerate(ISSUES):
        t0 = (base + timedelta(days=n)).strftime("%Y-%m-%d %H:%M:%S")
        t1 = (base + timedelta(days=n, hours=5)).strftime("%Y-%m-%d %H:%M:%S")
        cur = db.execute("INSERT INTO issues (user_id,category,title,description,location,status,assigned_dept,assigned_officer,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (ids[ci], cat, title, desc, loc, status, dept, officer or None, t0, t1))
        iid = cur.lastrowid
        db.execute("INSERT INTO issue_updates (issue_id,status,remark,updated_by,created_at) VALUES (?,?,?,?,?)",
                   (iid, "Reported", "Issue submitted by citizen.", ids[ci], t0))
        if status in path:
            for st in path[: path.index(status) + 1]:
                db.execute("INSERT INTO issue_updates (issue_id,status,remark,updated_by,created_at) VALUES (?,?,?,?,?)",
                           (iid, st, remark if st == status else None, admin_id, t1))
        notify(db, ids[ci], "Your report CIV-{:04d} ('{}') is now {}.".format(iid, title, status), iid)
    db.execute("INSERT INTO announcements (title, body, created_by, created_at) VALUES (?,?,?,?)",
               ("Water supply maintenance", "Water supply will be paused on Sunday 9 AM - 12 PM for pipeline maintenance.", admin_id, "2026-11-20 10:00:00"))
    db.commit()
    return True
