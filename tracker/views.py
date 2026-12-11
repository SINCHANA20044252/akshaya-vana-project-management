import csv
from collections import Counter
from datetime import date, timedelta
from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.http import Http404, FileResponse, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST
from .forms import LoginForm, ProjectForm, SignupForm, ReportForm, UpdateForm, check_photo
from .models import CATEGORIES, ActivityReport, AuditLog, Profile, ProgressUpdate, Project, ReportPhoto, Notification
from . import notify

# ---- permissions: checked on the server for every action ----
def role(u): return 'admin' if u.is_superuser else getattr(getattr(u, 'profile', None), 'role', 'viewer')
def can_edit(u, p): return role(u) == 'admin' or (role(u) == 'manager' and p.manager_id == u.id)
def can_log(u, p): return can_edit(u, p) or (role(u) == 'officer' and p.assignees.filter(pk=u.pk).exists())
def projects():
    return Project.objects.filter(is_archived=False).annotate(achieved_total=Coalesce(Sum('updates__quantity'), 0),
        verified_total=Coalesce(Sum('updates__quantity', filter=Q(updates__report__isnull=False)), 0))
def visible_projects(u):   # officers only see projects they are assigned to
    qs, r = projects(), role(u)   # admin and viewer: all; manager: projects they own; officer: projects they are assigned to
    return qs.filter(pk__in=u.assigned.values('pk')) if r == 'officer' else qs.filter(manager=u) if r == 'manager' else qs
def loggable_projects(u):
    qs = Project.objects.filter(is_archived=False); r = role(u)
    return qs if r == 'admin' else qs.filter(manager=u) if r == 'manager' else qs.filter(assignees=u) if r == 'officer' else qs.none()
def can_view_report(u, r):
    k = role(u)
    return k == 'admin' or (k == 'manager' and r.project.manager_id == u.id) or (k == 'officer' and (r.officer_id == u.id or r.project.assignees.filter(pk=u.pk).exists())) or (k == 'viewer' and r.status == 'approved')
def can_edit_report(u, r):   # evidence can be fixed by whoever submitted it (or an admin) until a manager approves it
    return r.status in ('pending', 'rejected') and not r.project.is_archived and (role(u) == 'admin' or (r.officer_id == u.id and can_log(u, r.project)))
def drop_files(photos):
    for ph in photos:
        try: ph.image.delete(save=False)
        except OSError: pass
def api_login_required(f):
    @wraps(f)
    def w(request, *a, **k):
        if not request.user.is_authenticated: return JsonResponse({'error': 'Authentication required.'}, status=401)
        return f(request, *a, **k)
    return w

def dashboard_data(user):
    ps, today = list(visible_projects(user)), date.today(); ids = [p.pk for p in ps]; ups = ProgressUpdate.objects.filter(project_id__in=ids)
    attention, deadlines = [], []
    for p in ps:
        if p.status != 'active': continue
        elapsed = min(100, max(0, (today - p.start_date).days / max((p.end_date - p.start_date).days, 1) * 100))
        if (today > p.end_date and p.pct < 100) or p.pct < elapsed - 15:
            attention.append({'id': p.pk, 'name': p.name, 'pct': round(p.pct), 'elapsed': round(elapsed), 'overdue': today > p.end_date})
        if today <= p.end_date <= today + timedelta(30): deadlines.append({'id': p.pk, 'name': p.name, 'end': p.end_date.isoformat(), 'pct': round(p.pct)})
    count = lambda s: sum(p.status == s for p in ps)
    # Units are never mixed: totals are per unit (trees, kg, litres...), and "overall" is the average of per-project percentages.
    overall = round(sum(min(p.pct, 100) for p in ps) / len(ps)) if ps else 0
    monthly = ups.annotate(m=TruncMonth('date')).values('m').annotate(n=Count('id')).order_by('m')
    return {'kpi': {'projects': len(ps), 'active': count('active'), 'completed': count('completed'), 'planned': count('planned'), 'overall': overall, 'attention': len(attention)},
            'impact': [{'unit': i['project__unit'], 'total': i['t']} for i in ups.values('project__unit').annotate(t=Sum('quantity')).order_by('project__unit')],
            'status': dict(Counter(p.get_status_display() for p in ps)), 'by_type': dict(Counter(p.type for p in ps)), 'by_state': dict(Counter(p.state for p in ps)),
            'by_project': [{'name': p.name, 'pct': round(p.pct)} for p in ps], 'monthly': [{'month': m['m'].strftime('%b %Y'), 'n': m['n']} for m in monthly],
            'attention': attention, 'deadlines': sorted(deadlines, key=lambda d: d['end']),
            'top': [{'id': p.pk, 'name': p.name, 'pct': round(p.pct)} for p in sorted(ps, key=lambda p: -p.pct)[:5]],
            'recent_projects': [{'id': p.pk, 'name': p.name} for p in sorted(ps, key=lambda p: p.created, reverse=True)[:5]],
            'recent': [{'text': f'+{r.quantity} {r.project.unit} on {r.project.name}', 'by': r.by.username if r.by else '', 'date': r.date.isoformat()} for r in ups.select_related('project', 'by')[:6]]}

@login_required
def dashboard(request):
    if role(request.user) == 'manager': notify.deadline_notifications(request.user)
    return render(request, 'dashboard.html')
@api_login_required
def api_dashboard(request): return JsonResponse(dashboard_data(request.user))
@api_login_required
def api_projects(request):
    return JsonResponse([{'id': p.pk, 'name': p.name, 'status': p.status, 'target': p.target, 'achieved': p.achieved_total, 'verified': p.verified_total, 'pct': round(p.pct, 1)} for p in visible_projects(request.user)], safe=False)

def filter_projects(request):
    qs, g = visible_projects(request.user), request.GET
    for k, f in (('state', 'state__iexact'), ('district', 'district__icontains'), ('type', 'type'), ('status', 'status')):
        if g.get(k): qs = qs.filter(**{f: g[k]})
    return qs
@login_required
def map_page(request):
    base = visible_projects(request.user)
    return render(request, 'map.html', {'states': base.order_by('state').values_list('state', flat=True).distinct(), 'cats': CATEGORIES, 'statuses': Project.STATUS, 'g': request.GET})
@api_login_required
def api_map(request):
    ps = list(filter_projects(request)); ok = [p for p in ps if p.latitude is not None and p.longitude is not None]
    return JsonResponse({'projects': [{'id': p.pk, 'name': p.name, 'type': p.type, 'status': p.status, 'district': p.district, 'lat': p.latitude, 'lng': p.longitude, 'pct': round(p.pct)} for p in ok],
                         'missing': [{'id': p.pk, 'name': p.name} for p in ps if p not in ok]})

@login_required
def project_list(request):
    qs, q, st = visible_projects(request.user).order_by('-created'), request.GET.get('q', ''), request.GET.get('status', '')
    if q: qs = qs.filter(Q(name__icontains=q) | Q(district__icontains=q) | Q(state__icontains=q))
    if st: qs = qs.filter(status=st)
    page = Paginator(qs, 9).get_page(request.GET.get('page'))
    return render(request, 'project_list.html', {'page': page, 'q': q, 'st': st, 'statuses': Project.STATUS, 'can_create': role(request.user) in ('admin', 'manager')})

@login_required
def project_detail(request, pk):
    p = get_object_or_404(visible_projects(request.user).select_related('manager'), pk=pk)
    updates, history, reports = list(p.updates.select_related('by')), list(p.history.select_related('by')), list(p.reports.select_related('officer', 'reviewed_by')[:10])
    tl = [(u.date, f'+{u.quantity} {p.unit} logged by {u.by.username if u.by else "?"}' + (' (verified)' if u.report_id else '')) for u in updates]
    tl += [(h.at.date(), f'{h.field}: {h.old} → {h.new or "removed"} ({h.by.username if h.by else "?"})') for h in history]
    tl += [(r.created.date(), f'Report #{r.pk} submitted by {r.officer.username}: {r.get_status_display()}') for r in reports]
    return render(request, 'project_detail.html', {'p': p, 'can_edit': can_edit(request.user, p), 'can_log': can_log(request.user, p), 'reports': reports,
        'form': UpdateForm(project=p, initial={'date': date.today()}), 'updates': updates, 'history': history, 'timeline': sorted(tl, key=lambda x: x[0], reverse=True)})

@login_required
def project_save(request, pk=None):
    p = get_object_or_404(Project.objects.filter(is_archived=False), pk=pk) if pk else None
    if p and not can_edit(request.user, p): raise PermissionDenied
    if not p and role(request.user) not in ('admin', 'manager'): raise PermissionDenied
    form = ProjectForm(request.POST or None, instance=p)
    if request.method == 'POST' and form.is_valid():
        changed = [f for f in ('target', 'status', 'end_date', 'unit') if f in form.changed_data] if p else []
        old = {f: form.initial.get(f) for f in changed}
        obj = form.save(commit=False)
        if not p: obj.manager = request.user
        before = set(obj.assignees.values_list('pk', flat=True)) if p else set()
        obj.save(); form.save_m2m(); after = set(obj.assignees.values_list('pk', flat=True))
        for f in changed: AuditLog.objects.create(project=obj, field=f, old=old[f], new=getattr(obj, f), by=request.user)
        if before != after:
            names = lambda ids: ', '.join(sorted(User.objects.filter(pk__in=ids).values_list('username', flat=True)))[:100]
            a = AuditLog.objects.create(project=obj, field='assignees', old=names(before), new=names(after), by=request.user)
            notify.on_assignment_changed(obj, after - before, before - after, a.pk)
        messages.success(request, 'Project saved.'); return redirect('project', pk=obj.pk)
    return render(request, 'project_form.html', {'form': form, 'p': p})

@require_POST
@login_required
def project_delete(request, pk):   # archive, never hard-delete: updates, reports and audit history stay in the database
    p = get_object_or_404(Project.objects.filter(is_archived=False), pk=pk)
    if not can_edit(request.user, p): raise PermissionDenied
    p.is_archived = True; p.save(update_fields=['is_archived'])
    AuditLog.objects.create(project=p, field='archived', old='no', new='yes', by=request.user)
    messages.success(request, 'Project archived.'); return redirect('projects')

@require_POST
@login_required
def update_add(request, pk):
    p = get_object_or_404(projects(), pk=pk)
    if not can_log(request.user, p): raise PermissionDenied
    form = UpdateForm(request.POST, project=p)
    if form.is_valid():
        u = form.save(commit=False); u.project, u.by = p, request.user; u.save(); messages.success(request, 'Update added.')
    else: messages.error(request, ' '.join(e for errs in form.errors.values() for e in errs))
    return redirect('project', pk=pk)

@require_POST
@login_required
def update_delete(request, pk):
    u = get_object_or_404(ProgressUpdate.objects.select_related('project'), pk=pk)
    if u.project.is_archived: raise Http404
    if not (can_edit(request.user, u.project) or (u.by_id == request.user.id and can_log(request.user, u.project))): raise PermissionDenied
    if u.report_id: messages.error(request, 'This entry comes from an approved report and cannot be removed.'); return redirect('project', pk=u.project_id)
    AuditLog.objects.create(project=u.project, field='update removed', old=str(u.quantity), new='', by=request.user)
    pid = u.project_id; u.delete(); messages.success(request, 'Update removed.'); return redirect('project', pk=pid)

# ---- field activity reports with photo evidence and approval ----
@login_required
def activity_list(request):
    qs, k, st = ActivityReport.objects.select_related('project', 'officer'), role(request.user), request.GET.get('status', '')
    if k == 'officer': qs = qs.filter(Q(officer=request.user) | Q(project__assignees=request.user)).distinct()
    elif k == 'manager': qs = qs.filter(project__manager=request.user)
    elif k == 'viewer': qs = qs.filter(status='approved')
    if st: qs = qs.filter(status=st)
    return render(request, 'activity_list.html', {'page': Paginator(qs, 10).get_page(request.GET.get('page')), 'st': st, 'statuses': ActivityReport.STATUS, 'can_submit': k in ('admin', 'manager', 'officer')})

@login_required
def activity_new(request):
    if role(request.user) not in ('admin', 'manager', 'officer'): raise PermissionDenied
    form = ReportForm(request.POST or None, projects=loggable_projects(request.user), initial={'date': date.today(), 'project': request.GET.get('project')})
    errors = []
    if request.method == 'POST':
        photos = [(k, f) for k in ('before', 'after', 'other') for f in request.FILES.getlist(k)]
        if not photos: errors.append('Attach at least one photo.')
        if len(photos) > 8: errors.append('At most 8 photos per report.')
        for k, f in photos:
            try: check_photo(f)
            except ValidationError as e: errors += e.messages
        if form.is_valid() and not errors:
            with transaction.atomic():
                r = form.save(commit=False); r.officer = request.user; r.save()
                for k, f in photos: ReportPhoto.objects.create(report=r, image=f, kind=k)
            notify.on_report_submitted(r); messages.success(request, 'Report submitted for review.'); return redirect('activity_detail', pk=r.pk)
    return render(request, 'activity_form.html', {'form': form, 'errors': errors})

@login_required
def activity_detail(request, pk):
    r = get_object_or_404(ActivityReport.objects.select_related('project', 'officer', 'reviewed_by').prefetch_related('photos'), pk=pk)
    if not can_view_report(request.user, r): raise PermissionDenied
    return render(request, 'activity_detail.html', {'r': r, 'can_review': can_edit(request.user, r.project) and r.status == 'pending', 'can_change': can_edit_report(request.user, r)})

@login_required
def activity_edit(request, pk):
    r = get_object_or_404(ActivityReport.objects.select_related('project', 'officer').prefetch_related('photos'), pk=pk)
    if not can_edit_report(request.user, r): raise PermissionDenied
    form = ReportForm(request.POST or None, instance=r, projects=Project.objects.filter(pk=r.project_id)); errors = []
    if request.method == 'POST':
        photos = list(r.photos.all()); remove = set(request.POST.getlist('remove'))   # ids are matched against THIS report's photos only
        gone = [p for p in photos if str(p.pk) in remove]; keep = len(photos) - len(gone)
        new = [(k, f) for k in ('before', 'after', 'other') for f in request.FILES.getlist(k)]
        if keep + len(new) == 0: errors.append('A report needs at least one photo. Add a new photo before removing the last one.')
        if keep + len(new) > 8: errors.append('At most 8 photos per report.')
        for k, f in new:
            try: check_photo(f)
            except ValidationError as e: errors += e.messages
        if form.is_valid() and not errors:
            was = r.status
            with transaction.atomic():
                r = form.save(commit=False)
                if was == 'rejected': r.status, r.reviewed_by, r.reviewed_at, r.review_note = 'pending', None, None, ''
                r.save()
                for p in gone: p.delete()
                for k, f in new: ReportPhoto.objects.create(report=r, image=f, kind=k)
                a = AuditLog.objects.create(project=r.project, field=f'report #{r.pk}', old=was, new='resubmitted' if was == 'rejected' else 'edited', by=request.user)
            drop_files(gone)
            if was == 'rejected': notify.on_report_resubmitted(r, a.pk)
            messages.success(request, 'Report resubmitted for review.' if was == 'rejected' else 'Report updated.'); return redirect('activity_detail', pk=r.pk)
    return render(request, 'activity_form.html', {'form': form, 'errors': errors, 'r': r})

@require_POST
@login_required
def activity_delete(request, pk):
    r = get_object_or_404(ActivityReport.objects.select_related('project').prefetch_related('photos'), pk=pk)
    if not can_edit_report(request.user, r): raise PermissionDenied
    photos, n = list(r.photos.all()), r.pk
    with transaction.atomic():
        AuditLog.objects.create(project=r.project, field=f'report #{n}', old=r.status, new='deleted', by=request.user)
        Notification.objects.filter(url=f'/activity/{n}/').delete(); r.delete()
    drop_files(photos); messages.success(request, 'Report deleted.'); return redirect('activity')

@require_POST
@login_required
def activity_review(request, pk):
    r = get_object_or_404(ActivityReport.objects.select_related('project').filter(project__is_archived=False), pk=pk)
    if not can_edit(request.user, r.project): raise PermissionDenied
    action, note = request.POST.get('action'), request.POST.get('note', '').strip()[:300]
    if action not in ('approve', 'reject'): return HttpResponseBadRequest('Invalid action')
    if r.status != 'pending': messages.error(request, 'This report was already reviewed.'); return redirect('activity_detail', pk=pk)
    if action == 'approve' and not r.photos.exists(): messages.error(request, 'This report has no photos, so it cannot be approved. Reject it and ask for evidence.'); return redirect('activity_detail', pk=pk)
    if action == 'reject' and not note: messages.error(request, 'Please give a reason for rejecting.'); return redirect('activity_detail', pk=pk)
    with transaction.atomic():
        r.status = 'approved' if action == 'approve' else 'rejected'; r.reviewed_by, r.reviewed_at, r.review_note = request.user, timezone.now(), note; r.save()
        if action == 'approve': ProgressUpdate.objects.create(project=r.project, quantity=r.quantity, date=r.date, note=f'Verified report #{r.pk}', by=r.officer, report=r)
        AuditLog.objects.create(project=r.project, field=f'report #{r.pk}', old='pending', new=r.status, by=request.user)
    notify.on_report_reviewed(r); messages.success(request, f'Report {r.status}.'); return redirect('activity_detail', pk=pk)

@login_required
def photo(request, pk):   # evidence is only served to people allowed to see the report
    ph = get_object_or_404(ReportPhoto.objects.select_related('report__project'), pk=pk)
    if not can_view_report(request.user, ph.report): raise PermissionDenied
    return FileResponse(ph.image.open('rb'))

# ---- reports and CSV export (respects the same visibility rules and filters) ----
def safe(v):   # neutralise spreadsheet formula injection
    s = '' if v is None else str(v); return "'" + s if s[:1] in ('=', '+', '-', '@') else s
def csv_response(name, header, rows):
    r = HttpResponse(content_type='text/csv'); r['Content-Disposition'] = f'attachment; filename="{name}"'
    w = csv.writer(r); w.writerow(header); [w.writerow([safe(c) for c in row]) for row in rows]; return r

@login_required
def reports(request):
    g, ps = request.GET, list(filter_projects(request)); ids = [p.pk for p in ps]
    d1, d2 = parse_date(g.get('date_from', '')), parse_date(g.get('date_to', ''))
    ups = ProgressUpdate.objects.filter(project_id__in=ids).select_related('project', 'by')
    if d1: ups = ups.filter(date__gte=d1)
    if d2: ups = ups.filter(date__lte=d2)
    dl = g.get('download')
    if dl == 'projects':
        return csv_response('projects.csv', ['Name', 'Category', 'State', 'District', 'Status', 'Start', 'End', 'Target', 'Unit', 'Achieved', 'Verified', 'Progress %'],
            [[p.name, p.type, p.state, p.district, p.status, p.start_date, p.end_date, p.target, p.unit, p.achieved_total, p.verified_total, round(p.pct, 1)] for p in ps])
    if dl == 'progress':
        return csv_response('progress.csv', ['Project', 'Date', 'Quantity', 'Unit', 'Verified', 'Logged by', 'Note'],
            [[u.project.name, u.date, u.quantity, u.project.unit, 'yes' if u.report_id else 'no', u.by.username if u.by else '', u.note] for u in ups])
    q = g.copy(); q.pop('download', None)
    return render(request, 'reports.html', {'g': g, 'query': q.urlencode(), 'count': len(ps), 'cats': CATEGORIES, 'statuses': Project.STATUS,
        'impact': ups.values('project__unit').annotate(t=Sum('quantity')).order_by('project__unit'), 'entries': ups.count()})

# ---- accounts: sign in, sign up (viewer + pending approval), user management, audit log, settings ----
class Login(LoginView):
    form_class = LoginForm; redirect_authenticated_user = True
    def form_valid(self, form):
        r = super().form_valid(form)
        if not form.cleaned_data.get('remember_me'): self.request.session.set_expiry(0)   # session ends when the browser closes
        return r

def signup(request):
    if request.user.is_authenticated: return redirect('dashboard')
    form = SignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        notify.on_signup(form.save()); messages.success(request, 'Account created. An administrator must approve it before you can sign in.'); return redirect('login')
    return render(request, 'registration/signup.html', {'form': form})

class Settings(SuccessMessageMixin, PasswordChangeView):
    template_name = 'settings.html'; success_url = reverse_lazy('settings'); success_message = 'Password updated.'

def admin_only(u):
    if role(u) != 'admin': raise PermissionDenied

@login_required
def users(request):
    admin_only(request.user)
    page = Paginator(User.objects.select_related('profile').order_by('is_active', '-date_joined'), 25).get_page(request.GET.get('page'))
    return render(request, 'users.html', {'page': page, 'rows': [{'u': u, 'role': role(u)} for u in page], 'roles': Profile.ROLES})

@require_POST
@login_required
def user_update(request, pk):
    admin_only(request.user); u = get_object_or_404(User, pk=pk)
    if u == request.user or u.is_superuser: messages.error(request, 'This account cannot be changed here.'); return redirect('users')
    r = request.POST.get('role')
    if r not in dict(Profile.ROLES): return HttpResponseBadRequest('Invalid role')
    Profile.objects.update_or_create(user=u, defaults={'role': r}); u.is_active = 'active' in request.POST; u.save(update_fields=['is_active'])
    notify.on_role_change(u, r); messages.success(request, f'Saved {u.username}: {dict(Profile.ROLES)[r]}, {"active" if u.is_active else "inactive"}.'); return redirect('users')

@login_required
def audit(request):
    admin_only(request.user)
    return render(request, 'audit.html', {'page': Paginator(AuditLog.objects.select_related('project', 'by'), 25).get_page(request.GET.get('page'))})

# ---- notification centre ----
@login_required
def notifications(request):
    return render(request, 'notifications.html', {'page': Paginator(Notification.objects.filter(user=request.user), 20).get_page(request.GET.get('page'))})
@login_required
def notification_go(request, pk):   # only the owner can open it; marks it read, then goes to the linked page
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if not n.read_at: n.read_at = timezone.now(); n.save(update_fields=['read_at'])
    return redirect(n.url if n.url.startswith('/') and not n.url.startswith('//') else 'notifications')
@require_POST
@login_required
def notification_read(request, pk):
    get_object_or_404(Notification, pk=pk, user=request.user); Notification.objects.filter(pk=pk, user=request.user, read_at__isnull=True).update(read_at=timezone.now()); return redirect('notifications')
@require_POST
@login_required
def notification_read_all(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now()); return redirect('notifications')
