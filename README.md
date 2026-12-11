# Akshaya Vana – Environmental Project Tracker

A web application to manage environmental projects (tree plantation, waste management, water conservation, etc.) across locations, record field activity with photo evidence, and track progress on a live dashboard.

Built for the **Akshaya Vana Climate Ventures Pvt. Ltd. – Technical Assistant Intern** assignment.

## Submission links

| Item | Link |
|---|---|
| Live website | https://akshaya-vana-project-management.onrender.com |
| GitHub repository | https://github.com/SINCHANA20044252/akshaya-vana-project-management |
| Demo video | https://drive.google.com/file/d/1LUwuqSCXLVHUdYNGEItz5U_rETrg8c5u/view?usp=drivesdk |

> The site runs on a free Render plan, so the **first load can take about a minute** while the server wakes up. Please wait and refresh once.

## Test login credentials

All four accounts use the same password: `Password@123`

| Username | Role | What it can do |
|---|---|---|
| `admin` | Admin | Everything, plus user management, audit log, Django admin (`/admin/`) |
| `manager` | Project manager | Create projects; edit/archive own projects; review field reports |
| `officer` | Field officer | Log progress and submit field reports on assigned projects |
| `viewer` | Viewer | Read-only |

New users can also register at `/signup/`. They start as *Viewer* and stay **inactive until an admin approves them**.

## Technologies

- **Backend:** Python, Django 5
- **Database:** PostgreSQL on Render (SQLite for local development)
- **Frontend:** Django templates, responsive CSS (desktop and mobile), Chart.js for charts, Leaflet + OpenStreetMap for the map
- **Other:** Gunicorn, WhiteNoise (static files), Pillow (image upload checks)
- **Deployment:** Render (web service + PostgreSQL)

## Features

- **Authentication and roles:** sign in with username or email, sign-up with admin approval, password reset, 4 roles enforced on the server (403/404 for anything not allowed).
- **Projects (full CRUD):** category, location, coordinates, dates, status, target and unit. Projects are **archived instead of deleted** so history is never lost.
- **Progress tracking:** each progress entry is a row in a ledger; entries can be added and removed.
- **Field activity reports:** officers submit reports with before/after photos. A manager approves or rejects them, and **only approved reports create "verified" progress**.
- **Dashboard:** totals per unit (units are never mixed), progress bars, deadlines, top projects, charts by category and state. All values come from the database and change when records change.
- **Map view** of projects with coordinates.
- **Notifications** (bell icon and history page) and an **audit log** of important changes.
- **CSV export** of projects and progress, with filters.
- **JSON API** (login required): `/api/dashboard/`, `/api/projects/`, `/api/map/`.
- **Validation:** positive numbers only, end date not before start date, update dates not in the future, uploads checked for size, type and real image content.
- **Automated tests:** 40+ tests covering permissions, validation, progress maths and reports.

## The "1,000 target / 600 planted / changed to 850" situation

Progress is **never stored as a number**. Each update is a row in `ProgressUpdate`, and `achieved = SUM(quantity)` is calculated by the database on every request. Because of this, the list, detail page, dashboard and API always agree.

- **Target changed from 1,000 to 850:** only the `target` field changes. Every percentage recalculates automatically (600/850 = 70.6%). The old and new values are saved in the `AuditLog` with who changed it and when.
- **Achieved changed from 600 to 850:** add a +250 update (or delete a wrong entry; deletions are audited).
- **Over target:** allowed and shown as "target exceeded"; the progress bar stops at 100%.
- **Wrong or unauthorised input:** forms reject invalid values with clear messages. Users who try to edit something they don't own get a 403/404, and managers and officers only see their own or assigned projects.

## Database structure

`Profile` (role) · `Project` · `ProgressUpdate` (ledger) · `ActivityReport` + `ReportPhoto` (evidence) · `AuditLog` (history) · `Notification`

## Run locally

```bash
git clone https://github.com/SINCHANA20044252/akshaya-vana-project-management.git
cd akshaya-vana-project-management
python -m venv venv
venv\Scripts\activate          # Windows  (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed          # demo users and sample projects
python manage.py runserver
```

Open http://127.0.0.1:8000 and log in with the credentials above. Run tests with `python manage.py test`.

## Deploy on Render

- **Build command:** `bash build.sh`
- **Start command:** `gunicorn akshaya.wsgi`
- **Environment variables:** `DJANGO_ENV=production`, `SECRET_KEY`, `DATABASE_URL` (Render PostgreSQL internal URL), `ALLOWED_HOSTS`, `CSRF_ORIGINS`.
- **Demo data (first deploy only):** `LOAD_DEMO=1` and `DEMO_PASSWORD`. Remove both afterwards, because seeding replaces all projects.
- Optional: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` for real password-reset emails.

## Features not completed and what I would improve

- **Photo storage:** uploaded photos are saved on the server disk, which the free Render plan does not keep after a redeploy. With more time I would use persistent storage such as S3 or Cloudinary, plus image resizing and thumbnails.
- **Password-reset emails** only work once an email provider is configured; otherwise they appear in the server logs.
- **Sign-up protection:** email verification and rate limiting/CAPTCHA are not built yet.
- **Analytics:** a dedicated impact-analytics page (for example tree survival rate), PDF reports, and a calendar with milestones.
- **Mobile polish** for field officers (offline use, camera-first report form).
- **Richer filters** in user management and the audit log.

## AI disclosure

This project was built with AI assistance (Claude). I reviewed the code and can explain the data model, the permission checks, and how progress is calculated.
