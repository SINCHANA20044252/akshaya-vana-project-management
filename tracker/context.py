from django.contrib.auth.models import User
from .models import Notification, Profile
from .views import role
TITLES = {'dashboard': 'Dashboard', 'projects': 'Projects', 'project': 'Project details', 'project_new': 'New project', 'project_edit': 'Edit project', 'map': 'Project locations',
          'activity': 'Field activities', 'activity_new': 'Submit field report', 'activity_detail': 'Field report', 'reports': 'Reports & exports', 'users': 'User management',
          'audit': 'Audit logs', 'settings': 'Settings', 'notifications': 'Notifications', 'activity_edit': 'Edit field report'}
def nav(request):
    u = request.user
    if not u.is_authenticated: return {}
    r, m, mine = role(u), request.resolver_match, Notification.objects.filter(user=u)
    return {'role': r, 'role_label': dict(Profile.ROLES)[r], 'page_title': TITLES.get(m.url_name if m else '', ''),
            'pending_users': User.objects.filter(is_active=False).count() if r == 'admin' else 0,
            'unread_count': mine.filter(read_at__isnull=True).count(), 'recent_notifications': list(mine[:5])}
