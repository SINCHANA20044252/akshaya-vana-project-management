import io, tempfile
from datetime import date, timedelta
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from .models import ActivityReport, AuditLog, Profile, ProgressUpdate, Project, ReportPhoto
from .views import dashboard_data

TMP = tempfile.mkdtemp(); PW = 'pw-Test-123'
def img(name='a.png'):
    b = io.BytesIO(); Image.new('RGB', (10, 10), 'green').save(b, 'PNG'); return SimpleUploadedFile(name, b.getvalue(), 'image/png')

@override_settings(MEDIA_ROOT=TMP)
class T(TestCase):
    def setUp(self):
        self.u = {}
        for r in ['admin', 'manager', 'officer', 'viewer', 'manager2', 'officer2']:
            u = User.objects.create_user(r, password=PW); Profile.objects.create(user=u, role=r.rstrip('2')); self.u[r] = u
        t = date.today()
        self.p = Project.objects.create(name='P', type='Tree plantation', state='KA', district='B', start_date=t - timedelta(30), end_date=t + timedelta(30), status='active', target=1000, unit='trees', manager=self.u['manager'])
        self.p.assignees.add(self.u['officer'])
    def login(self, r): self.assertTrue(self.client.login(username=r, password=PW))
    def pdata(self, **kw):
        t = date.today(); d = {'name': 'New', 'type': 'Other', 'state': 'KA', 'start_date': t, 'end_date': t + timedelta(5), 'status': 'planned', 'target': 100, 'unit': 'kg'}; d.update(kw); return d
    def report(self, files=None, **kw):
        d = {'project': self.p.pk, 'date': date.today().isoformat(), 'description': 'Planted', 'quantity': 250}; d.update(kw)
        d.update(files if files is not None else {'before': img('b.png'), 'after': img('a.png')}); return self.client.post('/activity/new/', d)
    def pending(self):
        self.login('officer'); self.report(); self.client.logout(); return ActivityReport.objects.get()
    def ach(self): return projects_get(self.p.pk)

    def test_login_and_auth_required(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.login('viewer'); self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/api/dashboard/').status_code, 200)
    def test_unauthorized_api(self):
        for u in ['/api/dashboard/', '/api/projects/', '/api/map/']: self.assertEqual(self.client.get(u).status_code, 401)
    def test_viewer_cannot_create_or_edit(self):
        self.login('viewer'); self.assertEqual(self.client.get('/projects/new/').status_code, 403); self.assertEqual(self.client.get(f'/projects/{self.p.pk}/edit/').status_code, 403)
    def test_manager_creates_and_validates(self):
        self.login('manager'); self.assertEqual(self.client.post('/projects/new/', self.pdata()).status_code, 302); self.assertTrue(Project.objects.filter(name='New').exists())
        t = date.today(); self.client.post('/projects/new/', self.pdata(name='Bad', end_date=t - timedelta(1))); self.client.post('/projects/new/', self.pdata(name='Zero', target=0)); self.client.post('/projects/new/', self.pdata(name='Half', latitude=12))
        self.assertFalse(Project.objects.filter(name__in=['Bad', 'Zero', 'Half']).exists())
    def test_only_owner_can_edit(self):
        for r in ['officer', 'manager2']:
            self.login(r); self.assertEqual(self.client.get(f'/projects/{self.p.pk}/edit/').status_code, 403); self.client.logout()
    def test_target_change_recalculates_and_audits(self):
        ProgressUpdate.objects.create(project=self.p, quantity=600, date=date.today(), by=self.u['officer'])
        self.login('manager'); self.client.post(f'/projects/{self.p.pk}/edit/', self.pdata(name='P', type='Tree plantation', target=850, unit='trees', status='active', start_date=self.p.start_date, end_date=self.p.end_date))
        self.assertTrue(AuditLog.objects.filter(project=self.p, field='target', old='1000', new='850').exists())
        k = {x['id']: x for x in self.client.get('/api/projects/').json()}[self.p.pk]; self.assertEqual((k['achieved'], k['pct']), (600, 70.6))
    def test_zero_target_safe(self):
        p = Project(target=0); p.achieved_total = 5; self.assertEqual(p.pct, 0)
    def test_archive_keeps_history(self):
        self.login('manager'); self.client.post(f'/projects/{self.p.pk}/delete/'); self.p.refresh_from_db()
        self.assertTrue(self.p.is_archived); self.assertTrue(AuditLog.objects.filter(project=self.p, field='archived').exists()); self.assertEqual(len(self.client.get('/api/projects/').json()), 0)
    def test_update_validation(self):
        self.login('officer'); d = date.today().isoformat()
        self.client.post(f'/projects/{self.p.pk}/updates/add/', {'quantity': 0, 'date': d}); self.client.post(f'/projects/{self.p.pk}/updates/add/', {'quantity': 5, 'date': (date.today() + timedelta(3)).isoformat()})
        self.assertEqual(ProgressUpdate.objects.count(), 0)
        self.client.post(f'/projects/{self.p.pk}/updates/add/', {'quantity': 5, 'date': d}); self.assertEqual(ProgressUpdate.objects.count(), 1)
    def test_report_submission_pending_not_counted(self):
        r = self.pending(); self.assertEqual((r.status, r.photos.count()), ('pending', 2)); self.assertEqual(ProgressUpdate.objects.count(), 0)
    def test_invalid_uploads_rejected(self):
        self.login('officer')
        for f in [SimpleUploadedFile('x.png', b'not an image', 'image/png'), SimpleUploadedFile('x.exe', b'MZ', 'application/octet-stream'), SimpleUploadedFile('big.png', b'0' * (5 * 1024 * 1024 + 1), 'image/png')]:
            self.report(files={'before': f})
        self.assertEqual(ActivityReport.objects.count(), 0); self.report(files={}); self.assertEqual(ActivityReport.objects.count(), 0)
    def test_unassigned_officer_cannot_report(self):
        self.login('officer2'); self.report(); self.assertEqual(ActivityReport.objects.count(), 0)
    def test_approve_counts_as_verified(self):
        r = self.pending(); self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'approve'}); r.refresh_from_db()
        self.assertEqual((r.status, r.reviewed_by), ('approved', self.u['manager']))
        k = self.client.get('/api/projects/').json()[0]; self.assertEqual((k['achieved'], k['verified']), (250, 250))
        self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject', 'note': 'x'}); r.refresh_from_db(); self.assertEqual(r.status, 'approved')
    def test_reject_requires_reason(self):
        r = self.pending(); self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject'}); r.refresh_from_db(); self.assertEqual(r.status, 'pending')
        self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject', 'note': 'blurry'}); r.refresh_from_db(); self.assertEqual((r.status, r.review_note), ('rejected', 'blurry')); self.assertEqual(ProgressUpdate.objects.count(), 0)
    def test_review_permissions(self):
        r = self.pending()
        for who in ['officer', 'viewer', 'manager2']: self.login(who); self.assertEqual(self.client.post(f'/activity/{r.pk}/review/', {'action': 'approve'}).status_code, 403); self.client.logout()
    def test_photo_access(self):
        r = self.pending(); ph = ReportPhoto.objects.filter(report=r).first(); url = f'/photos/{ph.pk}/'
        self.assertEqual(self.client.get(url).status_code, 302); self.login('viewer'); self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout(); self.login('manager'); self.assertEqual(self.client.get(url).status_code, 200)
    def test_dashboard_calculations(self):
        ProgressUpdate.objects.create(project=self.p, quantity=500, date=date.today(), by=self.u['officer'])
        Project.objects.create(name='Q', type='Other', state='TN', start_date=date.today(), end_date=date.today(), target=10, unit='kg', manager=self.u['manager'], status='planned')
        d = dashboard_data(self.u['admin']); self.assertEqual((d['kpi']['projects'], d['kpi']['planned'], d['kpi']['overall']), (2, 1, 25))
        self.assertEqual(d['impact'], [{'unit': 'trees', 'total': 500}])
    def test_csv_export_scope_and_escaping(self):
        Project.objects.create(name='=cmd()', type='Other', state='TN', start_date=date.today(), end_date=date.today(), target=10, unit='kg', manager=self.u['manager'])
        self.login('admin'); body = self.client.get('/reports/?download=projects').content.decode(); self.assertIn("'=cmd()", body); self.assertIn('P,', body)
        self.client.logout(); self.login('officer'); body = self.client.get('/reports/?download=projects').content.decode(); self.assertNotIn('cmd', body); self.assertIn('P,', body)
        self.assertNotIn('TN', self.client.get('/reports/?download=progress&state=TN').content.decode())

def projects_get(pk):
    from .views import projects; return projects().get(pk=pk)

import re
from django.core import mail

class AuthTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('boss', password=PW, email='boss@x.org'); Profile.objects.create(user=self.admin, role='admin')
    def signup(self, **kw):
        d = {'full_name': 'Nila Devi', 'username': 'nila', 'email': 'nila@x.org', 'password1': 'Green-Leaf-2026', 'password2': 'Green-Leaf-2026'}; d.update(kw); return self.client.post('/signup/', d)
    def test_signup_creates_inactive_viewer_and_ignores_role(self):
        r = self.signup(role='admin', is_superuser='on'); self.assertRedirects(r, '/login/')
        u = User.objects.get(username='nila'); self.assertEqual((u.profile.role, u.is_active, u.is_superuser, u.first_name), ('viewer', False, False, 'Nila Devi'))
    def test_signup_validation(self):
        self.signup(); n = User.objects.count()
        for kw in [{'username': 'NILA', 'email': 'b@x.org'}, {'username': 'other', 'email': 'NILA@x.org'}, {'username': 'o2', 'email': 'o2@x.org', 'password2': 'different-One-1'},
                   {'username': 'o3', 'email': 'o3@x.org', 'password1': '12345678', 'password2': '12345678'}, {'username': 'o4', 'email': 'not-an-email'}, {'username': 'o5', 'email': 'o5@x.org', 'password1': 'abc', 'password2': 'abc'}]:
            self.assertEqual(self.signup(**kw).status_code, 200)
        self.assertEqual(User.objects.count(), n)
    def test_pending_user_cannot_sign_in_until_approved(self):
        self.signup(); r = self.client.post('/login/', {'username': 'nila', 'password': 'Green-Leaf-2026'}); self.assertContains(r, 'waiting for administrator approval'); self.assertEqual(self.client.get('/').status_code, 302)
        self.client.login(username='boss', password=PW); u = User.objects.get(username='nila')
        self.assertEqual(self.client.post(f'/users/{u.pk}/', {'role': 'officer', 'active': 'on'}).status_code, 302); self.client.logout()
        u.refresh_from_db(); self.assertEqual((u.is_active, u.profile.role), (True, 'officer'))
        r = self.client.post('/login/', {'username': 'nila@x.org', 'password': 'Green-Leaf-2026'}); self.assertRedirects(r, '/', fetch_redirect_response=False)   # email sign-in works
    def test_remember_me_controls_session_length(self):
        self.client.post('/login/', {'username': 'boss', 'password': PW}); self.assertTrue(self.client.session.get_expire_at_browser_close()); self.client.logout()
        self.client.post('/login/', {'username': 'boss', 'password': PW, 'remember_me': 'on'}); self.assertFalse(self.client.session.get_expire_at_browser_close())
    def test_wrong_password_and_logout(self):
        self.assertContains(self.client.post('/login/', {'username': 'boss', 'password': 'nope'}), 'enter a correct')
        self.client.login(username='boss', password=PW); self.assertEqual(self.client.post('/logout/').status_code, 302); self.assertEqual(self.client.get('/').status_code, 302)
    def test_user_management_is_admin_only_and_safe(self):
        v = User.objects.create_user('v', password=PW); Profile.objects.create(user=v, role='manager'); self.client.login(username='v', password=PW)
        for u in ['/users/', '/audit/']: self.assertEqual(self.client.get(u).status_code, 403)
        self.assertEqual(self.client.post(f'/users/{self.admin.pk}/', {'role': 'viewer'}).status_code, 403); self.client.logout(); self.client.login(username='boss', password=PW)
        self.assertEqual(self.client.get('/users/').status_code, 200); self.assertEqual(self.client.get('/audit/').status_code, 200)
        self.client.post(f'/users/{self.admin.pk}/', {'role': 'viewer'}); self.admin.profile.refresh_from_db(); self.assertEqual(self.admin.profile.role, 'admin')   # cannot demote yourself
        self.assertEqual(self.client.post(f'/users/{v.pk}/', {'role': 'superhero'}).status_code, 400)
    def test_password_reset_flow(self):
        self.client.post('/password-reset/', {'email': 'nobody@x.org'}); self.assertEqual(len(mail.outbox), 0)
        self.assertRedirects(self.client.post('/password-reset/', {'email': 'boss@x.org'}), '/password-reset/sent/'); self.assertEqual(len(mail.outbox), 1)
        link = re.search(r'http://testserver(/reset/\S+)', mail.outbox[0].body).group(1); r = self.client.get(link, follow=True); url = r.redirect_chain[-1][0]
        self.assertRedirects(self.client.post(url, {'new_password1': 'Brand-New-Pass-9', 'new_password2': 'Brand-New-Pass-9'}), '/reset/done/')
        self.assertTrue(self.client.login(username='boss', password='Brand-New-Pass-9'))
    def test_pages_render_and_no_demo_credentials(self):
        for u in ['/login/', '/signup/', '/password-reset/']:
            r = self.client.get(u); self.assertEqual(r.status_code, 200); self.assertNotContains(r, 'Password@123')
        self.client.login(username='boss', password=PW); self.assertContains(self.client.get('/'), 'User management'); self.assertEqual(self.client.get('/settings/').status_code, 200)
        v = User.objects.create_user('vw', password=PW); Profile.objects.create(user=v, role='viewer'); self.client.login(username='vw', password=PW); self.assertNotContains(self.client.get('/'), 'User management')

import os
from . import notify
from .models import Notification
FAST = dict(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], MEDIA_ROOT=TMP)

class Shared(TestCase):   # reuse the fixtures and helpers from class T without re-running its tests
    setUp = T.setUp; login = T.login; pdata = T.pdata; report = T.report; pending = T.pending
    def n(self, who, **kw): return Notification.objects.filter(user=self.u[who], **kw)
    def edit(self, r, **kw):
        d = {'project': self.p.pk, 'date': date.today().isoformat(), 'description': 'Planted', 'quantity': 250}; d.update(kw); return self.client.post(f'/activity/{r.pk}/edit/', d)

@override_settings(**FAST)
class NotifyTests(Shared):
    def test_signup_notifies_admins_once(self):
        self.client.post('/signup/', {'full_name': 'Nila D', 'username': 'nila', 'email': 'n@x.org', 'password1': 'Green-Leaf-2026', 'password2': 'Green-Leaf-2026'})
        u = User.objects.get(username='nila'); self.assertEqual(self.n('admin', kind='signup').count(), 1)
        notify.on_signup(u); self.assertEqual(self.n('admin', kind='signup').count(), 1); self.assertEqual(self.n('manager', kind='signup').count(), 0)
    def test_report_and_review_notifications(self):
        r = self.pending(); self.assertEqual(self.n('manager', kind='report').count(), 1)
        for who in ['manager2', 'officer', 'viewer']: self.assertEqual(self.n(who, kind='report').count(), 0)
        notify.on_report_submitted(r); self.assertEqual(self.n('manager', kind='report').count(), 1)
        self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject', 'note': 'blurry photo'})
        m = self.n('officer', kind='review').get(); self.assertIn('blurry photo', m.message); self.assertIn('rejected', m.message)
    def test_approval_notifies_officer(self):
        r = self.pending(); self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'approve'}); self.assertIn('approved', self.n('officer', kind='review').get().message)
    def test_read_state_and_visibility(self):
        r = self.pending(); n = self.n('manager').get(); self.login('manager2')
        self.assertEqual(self.client.get(f'/notifications/{n.pk}/go/').status_code, 404); self.assertEqual(self.client.post(f'/notifications/{n.pk}/read/').status_code, 404)
        n.refresh_from_db(); self.assertIsNone(n.read_at); self.client.logout(); self.login('manager')
        self.assertContains(self.client.get('/notifications/'), 'awaiting review'); self.assertRedirects(self.client.get(f'/notifications/{n.pk}/go/'), f'/activity/{r.pk}/')
        n.refresh_from_db(); self.assertIsNotNone(n.read_at)
    def test_mark_all_read_and_bell_count(self):
        m = self.u['manager']; notify.notify([m], 'x', 'a', '', 'k1'); notify.notify([m], 'x', 'b', '', 'k2'); self.login('manager')
        self.assertEqual(self.client.get('/projects/').context['unread_count'], 2); self.client.post('/notifications/read-all/')
        self.assertEqual(self.client.get('/projects/').context['unread_count'], 0); self.assertEqual(self.client.get('/notifications/').status_code, 200)
    def test_assignment_notification_and_audit(self):
        d = self.pdata(name='P', type='Tree plantation', target=1000, unit='trees', status='active', start_date=self.p.start_date, end_date=self.p.end_date, assignees=[self.u['officer'].pk, self.u['officer2'].pk])
        self.login('manager'); self.client.post(f'/projects/{self.p.pk}/edit/', d)
        self.assertEqual(self.n('officer2', kind='assignment').count(), 1); self.assertTrue(AuditLog.objects.filter(project=self.p, field='assignees').exists())
        self.client.post(f'/projects/{self.p.pk}/edit/', d); self.assertEqual(self.n('officer2', kind='assignment').count(), 1)
    def test_deadline_reminder_once(self):
        self.p.end_date = date.today() + timedelta(3); self.p.save(); self.login('manager'); self.client.get('/'); self.client.get('/')
        self.assertEqual(self.n('manager', kind='deadline').count(), 1)

@override_settings(**FAST)
class SecurityScope(Shared):
    def test_other_manager_is_locked_out(self):
        r = self.pending(); ph = r.photos.first(); self.login('manager2')
        self.assertEqual(self.client.get(f'/projects/{self.p.pk}/').status_code, 404)
        for u in [f'/activity/{r.pk}/', f'/photos/{ph.pk}/', f'/activity/{r.pk}/edit/']: self.assertEqual(self.client.get(u).status_code, 403)
        self.assertEqual(self.client.get('/api/projects/').json(), []); self.assertNotIn(b'P,', self.client.get('/reports/?download=projects').content)
        self.assertNotContains(self.client.get('/activity/'), f'#{r.pk}')
    def test_unassigned_officer_cannot_delete_old_update(self):
        u = ProgressUpdate.objects.create(project=self.p, quantity=5, date=date.today(), by=self.u['officer']); self.p.assignees.remove(self.u['officer'])
        self.login('officer'); self.assertEqual(self.client.post(f'/updates/{u.pk}/delete/').status_code, 403)

@override_settings(**FAST)
class EvidenceFixTests(Shared):
    def test_replace_wrong_photo(self):
        r = self.pending(); old = r.photos.get(kind='before'); path = old.image.path; self.assertTrue(os.path.exists(path)); self.login('officer')
        self.assertEqual(self.edit(r, remove=[old.pk], before=img('new.png')).status_code, 302)
        self.assertFalse(os.path.exists(path)); self.assertEqual((r.photos.count(), r.photos.filter(kind='before').count()), (2, 1)); self.assertFalse(r.photos.filter(pk=old.pk).exists())
    def test_cannot_remove_last_photo(self):
        r = self.pending(); self.login('officer'); self.edit(r, remove=[p.pk for p in r.photos.all()]); self.assertEqual(r.photos.count(), 2)
    def test_forged_photo_id_is_ignored(self):
        r = self.pending(); self.login('officer'); other = ReportPhoto.objects.create(report=ActivityReport.objects.create(project=self.p, officer=self.u['officer2'], date=date.today(), description='x', quantity=1), image=img('z.png'), kind='other')
        self.edit(r, remove=[other.pk], before=img('n.png')); self.assertTrue(ReportPhoto.objects.filter(pk=other.pk).exists())
    def test_only_author_can_change(self):
        r = self.pending()
        for who in ['officer2', 'manager', 'manager2', 'viewer']:
            self.login(who); self.assertEqual(self.client.get(f'/activity/{r.pk}/edit/').status_code, 403); self.assertEqual(self.client.post(f'/activity/{r.pk}/delete/').status_code, 403); self.client.logout()
        self.assertTrue(ActivityReport.objects.filter(pk=r.pk).exists())
    def test_approved_report_is_locked(self):
        r = self.pending(); self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'approve'}); self.client.logout(); self.login('officer')
        self.assertEqual(self.client.get(f'/activity/{r.pk}/edit/').status_code, 403); self.assertEqual(self.client.post(f'/activity/{r.pk}/delete/').status_code, 403)
    def test_rejected_report_fixed_and_resubmitted(self):
        r = self.pending(); self.login('manager'); self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject', 'note': 'wrong photo'}); self.client.logout(); self.login('officer')
        self.edit(r, description='fixed', remove=[r.photos.get(kind='before').pk], before=img('n.png')); r.refresh_from_db()
        self.assertEqual((r.status, r.review_note, r.description, r.reviewed_by), ('pending', '', 'fixed', None)); self.assertEqual(self.n('manager', kind='report').count(), 2)
        self.assertTrue(AuditLog.objects.filter(project=self.p, new='resubmitted').exists())
    def test_delete_pending_report(self):
        r = self.pending(); paths = [p.image.path for p in r.photos.all()]; self.login('officer'); self.assertEqual(self.client.post(f'/activity/{r.pk}/delete/').status_code, 302)
        self.assertFalse(ActivityReport.objects.exists()); self.assertFalse(any(os.path.exists(x) for x in paths)); self.assertTrue(AuditLog.objects.filter(project=self.p, new='deleted').exists()); self.assertEqual(self.n('manager').count(), 0)

@override_settings(**FAST)
class NoPhotoApproval(Shared):
    def test_cannot_approve_report_without_photos(self):
        r = ActivityReport.objects.create(project=self.p, officer=self.u['officer'], date=date.today(), description='x', quantity=5); self.login('manager')
        self.client.post(f'/activity/{r.pk}/review/', {'action': 'approve'}); r.refresh_from_db()
        self.assertEqual(r.status, 'pending'); self.assertFalse(ProgressUpdate.objects.filter(report=r).exists())
        self.client.post(f'/activity/{r.pk}/review/', {'action': 'reject', 'note': 'no evidence'}); r.refresh_from_db(); self.assertEqual(r.status, 'rejected')
