"""Notification service functions. Views call these explicitly; templates contain no notification logic."""
import time
from datetime import date, timedelta
from django.contrib.auth.models import User
from django.db.models import Q
from .models import Notification, Project

def notify(users, kind, message, url='', key=''):
    """Create one notification per active user. Returns how many were newly created (duplicates by key are ignored)."""
    assert key and (not url or url.startswith('/'))
    made = 0
    for u in {u for u in users if u is not None and u.is_active}:
        _, created = Notification.objects.get_or_create(user=u, key=key, defaults={'kind': kind, 'message': message[:200], 'url': url})
        made += created
    return made

def admins(): return User.objects.filter(is_active=True).filter(Q(is_superuser=True) | Q(profile__role='admin'))
def name(u): return u.get_full_name() or u.username

def on_signup(user):
    return notify(admins(), 'signup', f'New account awaiting approval: {name(user)} (@{user.username})', '/users/', f'signup-{user.pk}')
def on_report_submitted(r):
    return notify([r.project.manager] if r.project.manager_id != r.officer_id else [], 'report', f'Report #{r.pk} on {r.project.name} from {name(r.officer)} is awaiting review', f'/activity/{r.pk}/', f'report-submitted-{r.pk}')
def on_report_reviewed(r):
    note = f' Feedback: {r.review_note}' if r.review_note else ''
    return notify([r.officer], 'review', f'Your report #{r.pk} on {r.project.name} was {r.status}.{note}', f'/activity/{r.pk}/', f'report-{r.status}-{r.pk}')
def on_assignment_changed(project, added, removed, audit_id):
    n = notify(User.objects.filter(pk__in=added), 'assignment', f'You were assigned to {project.name}', f'/projects/{project.pk}/', f'assigned-{audit_id}')
    return n + notify(User.objects.filter(pk__in=removed), 'assignment', f'You were removed from {project.name}', '', f'unassigned-{audit_id}')
def on_role_change(user, role):
    return notify([user], 'account', f'Your account is {"active" if user.is_active else "inactive"} with the role {role}.', '/', f'account-{user.pk}-{role}-{int(user.is_active)}-{int(time.time())}')
def deadline_notifications(user, days=7):
    """Called when a manager opens the dashboard: one reminder per project and end date."""
    today, n = date.today(), 0
    for p in Project.objects.filter(manager=user, is_archived=False, status='active', end_date__gte=today, end_date__lte=today + timedelta(days)):
        n += notify([user], 'deadline', f'{p.name} ends on {p.end_date:%d %b %Y}', f'/projects/{p.pk}/', f'deadline-{p.pk}-{p.end_date.isoformat()}')
    return n
def on_report_resubmitted(r, audit_id):
    return notify([r.project.manager] if r.project.manager_id != r.officer_id else [], 'report', f'Report #{r.pk} on {r.project.name} was corrected and resubmitted by {name(r.officer)}', f'/activity/{r.pk}/', f'report-resubmitted-{audit_id}')
