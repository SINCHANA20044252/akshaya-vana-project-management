from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.db.models import Q

class EmailOrUsernameBackend(ModelBackend):
    """Sign in with username or email. Inactive (pending approval) users are returned so the login form can explain why they are blocked;
    ModelBackend.get_user still refuses them, so they never get a working session."""
    def authenticate(self, request, username=None, password=None, **kw):
        if not username or not password: return None
        qs = User.objects.filter(Q(username__iexact=username) | Q(email__iexact=username))
        if qs.count() != 1: return None
        u = qs.first(); return u if u.check_password(password) else None
