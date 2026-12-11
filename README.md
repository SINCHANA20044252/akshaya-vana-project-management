# Akshaya Vana - Environmental Project Tracker
Python **Django** + SQLite (swap to PostgreSQL by changing DATABASES) + Chart.js. Server-rendered pages plus a small JSON API (`/api/dashboard/`, `/api/projects/`).

## Run locally
```
pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python manage.py runserver
```
Open http://127.0.0.1:8000. Logins (password `Password@123`): admin, manager, officer, viewer.

## Design: the 1,000 target / 600 achieved / 850 case
Progress is a ledger of `ProgressUpdate` rows. `achieved = SUM(quantity)` is computed by the database on every request (`projects()` in views.py), never stored, so lists, detail pages and the dashboard always agree.
- Target 1,000 -> 850: only `target` changes; every percentage recalculates. The change is saved in `AuditLog`.
- Achieved 600 -> 850: add a +250 update (or remove a wrong one; removal is audited).
- Over-target is allowed and shown as "target exceeded"; the bar caps at 100%.

## Validation and permissions
Django forms validate everything (positive numbers, end date >= start date, update date not in the future or before the project start) and show messages. Permissions are checked in the views (`can_edit`, `can_log`) and return 403:
admin = everything + user management (Django admin) · manager = create projects, edit/delete own · officer = log updates on assigned projects · viewer = read-only.

## Deploy (Render)
Build: `pip install -r requirements.txt && python manage.py migrate && python manage.py seed` · Start: `gunicorn akshaya.wsgi` · Env: `SECRET_KEY`, `DEBUG=0`, `CSRF_ORIGINS=https://your-app.onrender.com`. Free-tier SQLite resets on redeploy; use Render PostgreSQL for persistence.

## Not done / next
Map view, photo uploads, automated tests, CSV export, a friendlier user-management page (currently Django admin), PostgreSQL by default, static file hosting via WhiteNoise.

## AI disclosure
Generated with AI assistance (Claude). Understand every part before submitting.

---
## Upgrade notes (v2)
**New:** sidebar UI; dashboard with per-unit impact totals (units are never mixed), deadlines, top projects, category/state charts; Leaflet + OpenStreetMap project map (coordinates entered by managers, never guessed); field activity reports with before/after photos and Pending/Approved/Rejected review (only approved reports create *verified* progress); CSV exports with filters; project categories and descriptions; projects are archived, not deleted, so audit history survives; photos are served only through a permission-checked view; 18 automated tests.
**Run tests:** `python manage.py test` · **Upgrade an existing DB:** `python manage.py migrate` (existing rows are kept).
**Production:** set `DJANGO_ENV=production`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_ORIGINS`, optional `DATABASE_URL` (PostgreSQL; `pip install -r requirements-prod.txt`) and `MEDIA_ROOT` (persistent disk). Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`. Seed demo data only if wanted, with `DEMO_PASSWORD` set.
**Not built yet:** dedicated per-category analytics page (survival rate, recycled kg), user-management and audit-log pages (use Django admin at /admin/), settings page, image resizing, impact estimates (deliberately none: no unverified conversion factors).

---
## Upgrade notes (v3): accounts and redesign
**Sign-up:** `/signup/` (full name, username, email, password + confirmation, Django password validators, case-insensitive unique username and email). New users are always **Viewer** and **inactive until an admin approves them** at *User management* (`/users/`), where the admin also sets the role. The role is never read from the sign-up form. Sign in with username or email; "Keep me signed in" controls session length.
**Password reset:** Django's built-in views at `/password-reset/`. Development: the email is printed in the terminal running `runserver` (copy the link from there). Production: set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` (e.g. any SMTP provider); the reset link uses the site's own host name.
**Run:** `pip install -r requirements.txt` · `python manage.py migrate` (no new tables in this step) · `python manage.py runserver` · tests: `python manage.py test` · production also needs `python manage.py collectstatic --noinput`.
**Photo:** the sign-in art is an inline SVG landscape. To use a licensed photograph, add it as `tracker/static/tracker/hero.jpg` and give `.art` a `background:url(...) center/cover` rule in `auth.css`; keep the dark overlay so the white text stays readable.
**Not built:** notifications, a dedicated impact-analytics page, email verification and CAPTCHA/rate limiting on sign-up (recommended before a public launch), bulk user actions.

---
## Upgrade notes (v4): security review, notifications, fixing wrong evidence
**Security fixes:** managers now only see projects they own (list, detail, dashboard, API, exports, reports, photos); officers only assigned projects; an officer who was unassigned can no longer delete old entries; reviews of archived projects are blocked.
**Notification centre:** bell in the top bar (unread count, last 5, mark all read), full history at `/notifications/`. Events: new sign-up (admins), report submitted/resubmitted (project manager), report approved/rejected with feedback (officer), assignment changes (officer, also written to the audit log), account approved/role changed (user), deadline within 7 days (manager, shown when they open the dashboard). Each event has a unique key per user, so repeats never create duplicates.
**Fixing a wrong photo:** the person who submitted a report (or an admin) can edit it while it is Pending or Rejected: remove photos (files are deleted), add new ones, change details, or delete the report. A rejected report becomes Pending again when saved and the manager is notified. Approved reports are locked. Every edit or deletion is recorded in the audit log.
**Migration:** `python manage.py migrate` (adds the Notification table; existing data is kept). **Tests:** 42.
**Not yet done from the v4 plan:** impact analytics page, mobile field-officer polish, calendar and milestones, PDF reports, email verification and sign-up rate limiting, image resizing and thumbnails, richer user-management and audit filters.
