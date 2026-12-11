# Interview cheat sheet (Akshaya Vana)
**Flow of a request:** browser -> `urls.py` picks a view -> view reads/writes the database through models -> template builds the page.
**Database (models.py):** Project, ProgressUpdate (the ledger), ActivityReport + ReportPhoto (evidence), AuditLog (history), Notification, Profile (role).
**Key decision:** progress is never stored. `achieved = SUM(updates)` is calculated by the database on every request (`projects()` in views.py), so every page agrees.
**1,000 / 600 / 850:** changing the target edits one field and every percentage updates; the change is saved in AuditLog. Changing achieved means adding a +250 update. Over target is allowed ("exceeded", bar capped at 100%).
**Verified progress:** only an approved field report creates an update linked to the report; manual entries are not "verified".
**Permissions (views.py):** `role()`, `can_edit()`, `can_log()`, `visible_projects()`. Checked on the server, returning 403/404. Admin all; manager own projects; officer assigned projects; viewer read-only.
**Security you can mention:** CSRF on every form, password hashing, uploads checked for size, type and real image content, photos served only through a permission-checked view, templates auto-escape (no stored XSS), projects archived not deleted, new accounts need admin approval.
**AI disclosure:** built with AI assistance; be ready to say which parts you understand best and what you would improve (PDF reports, calendar, email verification, rate limiting, image resizing).
