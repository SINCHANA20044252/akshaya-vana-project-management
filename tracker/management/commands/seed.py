import os
from datetime import date, timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from tracker.models import ActivityReport, Profile, ProgressUpdate, Project

class Command(BaseCommand):
    help = 'Create demo users, projects and updates (demo data only). Set DEMO_PASSWORD in production.'
    def handle(self, *a, **k):
        pw = os.environ.get('DEMO_PASSWORD') or (None if settings.PRODUCTION else 'Password@123')
        if not pw: raise CommandError('Set DEMO_PASSWORD to seed in production.')
        Project.objects.all().delete(); users = {}
        for r, n in [('admin', 'Asha Rao'), ('manager', 'Ravi Kumar'), ('officer', 'Meena Iyer'), ('viewer', 'Vikram Shah')]:
            u, _ = User.objects.get_or_create(username=r, defaults={'first_name': n, 'is_staff': r == 'admin', 'is_superuser': r == 'admin'})
            u.set_password(pw); u.save(); Profile.objects.update_or_create(user=u, defaults={'role': r}); users[r] = u
        t = date.today()
        # Coordinates below are approximate city centres, used only for demo data.
        rows = [('Cubbon Park Tree Drive', 'Tree plantation', 'Karnataka', 'Bengaluru', 12.9716, 77.5946, -150, 90, 'active', 1000, 'trees', 600),
                ('Lake Cleanup - Ulsoor', 'Waste management', 'Karnataka', 'Bengaluru', 12.9830, 77.6200, -90, 60, 'active', 5000, 'kg', 4200),
                ('Mangrove Restoration', 'Biodiversity conservation', 'Tamil Nadu', 'Chennai', 13.0827, 80.2707, -200, -10, 'active', 3000, 'saplings', 900),
                ('Rainwater Harvesting Pits', 'Water conservation', 'Kerala', 'Kochi', 9.9312, 76.2673, -180, -20, 'completed', 120, 'pits', 120),
                ('Solar Street Lights', 'Renewable energy', 'Maharashtra', 'Pune', None, None, 20, 150, 'planned', 80, 'lights', 0),
                ('River Bank Afforestation', 'Tree plantation', 'Telangana', 'Hyderabad', 17.3850, 78.4867, -120, 100, 'on_hold', 2500, 'trees', 700)]
        for n, ty, s, d, la, lo, a, b, st, tg, un, done in rows:
            p = Project.objects.create(name=n, type=ty, state=s, district=d, latitude=la, longitude=lo, start_date=t + timedelta(a), end_date=t + timedelta(b), status=st, target=tg, unit=un, manager=users['manager'], description=f'{ty} initiative in {d}.')
            p.assignees.add(users['officer'])
            for i in range(4 if done else 0):
                ProgressUpdate.objects.create(project=p, quantity=done // 4, date=min(t, p.start_date + timedelta(15 * (i + 1))), note=f'Field batch {i + 1}', by=users['officer'])
        self.stdout.write('Seeded demo data.' + ('' if os.environ.get('DEMO_PASSWORD') else ' Local logins: admin / manager / officer / viewer, password Password@123'))
