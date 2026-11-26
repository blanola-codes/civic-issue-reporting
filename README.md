# CivicConnect - Civic Issue Reporting System

A full-stack web application (frontend + backend + database) where citizens report civic
problems (potholes, garbage, damaged roads, streetlight faults, water issues) and authorities
verify, assign and resolve them. Built for **Software Development Fundamentals**.

**Tech stack:** Python 3 + Flask (backend) - SQLite (database) - HTML/CSS/JavaScript (frontend).
Only one package to install (Flask). No internet needed after that.

---

## 1. How to run on Windows (step by step)

1. Copy the whole `civic-issue-reporting` folder to a simple place such as `C:\CivicIssueReporting`
   (avoid OneDrive folders - OneDrive can lock the database file).
2. Open **Command Prompt** and go to the folder:
   ```
   cd C:\CivicIssueReporting
   ```
3. Create a virtual environment and install Flask (one time only):
   ```
   C:\Python311\python.exe -m venv venv
   venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Start the website:
   ```
   venv\Scripts\python.exe run.py
   ```
5. Open your browser at **http://127.0.0.1:5000**
6. Stop the server with `CTRL + C`.

(Using `venv\Scripts\python.exe` directly means you do not need to "activate" anything.)

### Login accounts
| Role | Email | Password |
|---|---|---|
| Authority / Admin | `admin@civic.local` | `Admin@123` |
| Citizen | register a new account on the Register page | - |

### Optional: add sample data for the demo
Run this **once** before starting the server (it adds 2 citizens, 5 issues in different statuses
and an announcement):
```
venv\Scripts\python.exe seed_demo.py
```
Sample citizens: `asha@example.com` and `ravi@example.com`, password `Citizen@123`.

### Start fresh
Stop the server and delete the `instance` folder. A new empty database is created next start.

### Run the automated tests (33 tests)
```
venv\Scripts\python.exe -m unittest discover -s tests -t .
```

---

## 2. Suggested demo flow (5 minutes)
1. Register as a citizen -> log in -> edit your **Profile**.
2. **Report an issue** (with a photo) -> see it in **My Reports** with status *Reported*.
3. Log out, log in as **admin** -> open the issue -> **Verify**, then **Assign** to a department,
   then mark **In Progress** and **Resolved**.
4. Log back in as the citizen -> check **Notifications** and the **status timeline**.
5. Give a **star rating + comment** on the resolved issue, and send a **Suggestion**.
6. As admin -> **Feedback** page, **Dashboard** charts, **Announcements**.

---

## 3. Requirements traceability (from Lab 1 and Lab 2)

### Functional requirements
| ID | Requirement | Where it is implemented |
|---|---|---|
| FR1 | Registration & login | `civic/auth.py` - pages `/register`, `/login`, `/logout`; passwords hashed; roles citizen/admin |
| FR2 | Create & update profile | `civic/main.py` `profile()` - page `/profile` (name, phone, area, address, change password) |
| FR3 | Report civic issues & track status | `civic/main.py` `report()`, `my_issues()`, `issue_detail()` - types: Pothole, Garbage, Damaged Road, Streetlight Problem, Water Issue, Other; photo upload; status timeline |
| FR4 | Admin view, verify, assign, update | `civic/admin.py` `issues()`, `issue_manage()` - search/filter, status workflow Reported -> Verified -> Assigned -> In Progress -> Resolved (or Rejected), department + officer assignment |
| FR5 | Notifications on status, updates, resolution | `civic/helpers.py` `notify()` - created on submit, verify, assign, progress, resolve, reject, remarks; bell counter in the navbar; `/notifications` |
| FR6 | Feedback & suggestions | `civic/main.py` `issue_feedback()` (1-5 stars + comment on resolved issues) and `suggestions()` (general service suggestions); admin view at `/admin/feedback` |

### Non-functional requirements
| ID | Requirement | How it is met |
|---|---|---|
| NFR1 | Fast | Lightweight server-rendered pages, no heavy libraries, indexed database queries, tiny CSS/JS |
| NFR2 | Secure data & passwords | PBKDF2-SHA256 salted password hashing, CSRF token on every form, parameterised SQL (no SQL injection), auto-escaped output (no XSS), login lock-out after 5 failures, role-based access (citizens cannot open admin pages, cannot see others' reports), image-type checking on uploads, HttpOnly session cookie |
| NFR3 | Consistent, few failures | Server-side validation of every input, friendly error pages (400/403/404/413/500), 33 automated tests |
| NFR4 | Simple, easy interface | Clean layout, clear labels, status badges, timeline, responsive on phone/tablet/desktop, live character counter, photo preview |
| NFR5 | Available when needed | Runs on any machine with Python; no external services; works offline; data kept in a single SQLite file |
| NFR6 | Easy to update & maintain | Modular code (blueprints per role), all lists in `constants.py`, SQL schema in `schema.sql`, shared helpers, tests |

---

## 4. Project structure
```
civic-issue-reporting/
|-- app.py                 entry point used by Vercel (exposes the Flask object "app")
|-- run.py                 start the server on your own computer
|-- seed_demo.py           optional sample data
|-- requirements.txt       Flask
|-- .gitignore             files Git must not upload (database, venv, caches)
|-- civic/
|   |-- __init__.py        app factory: config, security (CSRF), error pages
|   |-- auth.py            FR1 register / login / logout + access control
|   |-- main.py            citizen features: FR2, FR3, FR5, FR6
|   |-- admin.py           authority features: FR4 (+ feedback, announcements)
|   |-- db.py, schema.sql  database connection and tables
|   |-- helpers.py         notifications, photo upload, formatting
|   |-- demo.py            sample data used by seed_demo.py
|   |-- constants.py       categories, statuses, allowed transitions, departments
|   `-- templates/         HTML pages (Jinja2)
|-- public/static/         css/style.css, js/app.js (served by Vercel's CDN)
|-- tests/test_app.py      automated tests
`-- instance/              created on first run: civic.db (database), uploads/, secret_key.txt
```

## 5. Database tables
`users` - `issues` - `issue_updates` (status timeline) - `notifications` - `feedback` - `announcements`

Relationships: one user has many issues; one issue has many timeline updates; one user has many
notifications; feedback belongs to a user (and optionally to a resolved issue).

## 6. Issue status workflow (state chart)
```
Reported --> Verified --> Assigned --> In Progress --> Resolved
    |            |            \_____________________/^
    v            v
 Rejected     Rejected
```
Resolved and Rejected are final. Feedback can be given once an issue is Resolved.

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| `python` is not recognised | Use the full path: `C:\Python311\python.exe` |
| `Address already in use` / port 5000 busy | Close the other copy of the server, or edit the port in `run.py` |
| Page says "Your session may have expired" | Go back, refresh the page, try again |
| Want to reset everything | Stop the server, delete the `instance` folder |

---

## 8. Put the project on GitHub and deploy it on Vercel

### Part A - push to GitHub (one time)
1. Install Git for Windows from https://git-scm.com/download/win (accept the defaults).
2. Create a free account at https://github.com, then click **New repository**. Name it `civic-issue-reporting`,
   keep it **empty** (do not tick "Add a README"), and click **Create repository**.
3. Open Command Prompt in the project folder and run these lines one by one
   (replace `YOUR-USERNAME` with your GitHub user name):
   ```
   git init
   git add .
   git commit -m "Civic Issue Reporting System"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/civic-issue-reporting.git
   git push -u origin main
   ```
   If Git asks who you are, run `git config --global user.name "Your Name"` and
   `git config --global user.email "you@example.com"` first. A browser window may ask you to sign in to GitHub - allow it.
4. Refresh the repository page on GitHub: you should see all your files. The `instance` folder is NOT uploaded (that is correct).

### Part B - deploy on Vercel
1. Go to https://vercel.com and choose **Sign Up -> Continue with GitHub**.
2. Click **Add New... -> Project**, find `civic-issue-reporting` and click **Import**.
3. Vercel should detect **Flask** automatically. Leave the build settings as they are.
4. Open **Environment Variables** and add:

   | Name | Value | Why |
   |---|---|---|
   | `SECRET_KEY` | a long random text (see below) | keeps login sessions secure and stable |
   | `SEED_DEMO` | `1` | fills the site with sample data so it is not empty |
   | `ADMIN_PASSWORD` | your own strong password (optional) | replaces the default `Admin@123` on the public site |

   To make a random secret key, run: `python -c "import secrets; print(secrets.token_hex(32))"`
5. Click **Deploy**. After about a minute you get a link like `https://civic-issue-reporting.vercel.app`.
6. Open the link and log in as admin (`admin@civic.local` and your `ADMIN_PASSWORD`, or `Admin@123` if you did not set one).
7. Every time you change the code: `git add .`, `git commit -m "message"`, `git push` - Vercel redeploys by itself.

### Important: data on Vercel is temporary
Vercel runs the app as short-lived serverless functions, so the project folder is read-only and only a temporary
folder is writable. The app therefore keeps its database and photos in that temporary folder. This is fine for a demo,
but **accounts, reports and photos can disappear** when Vercel restarts the function, and the sample data is added again
on restart (because of `SEED_DEMO=1`). For a permanent public site, move the database to an external service
(for example Neon Postgres) - this needs code changes to the database layer.
