from datetime import date
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from PIL import Image
from .models import ActivityReport, Profile, ProgressUpdate, Project

D = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')

class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ['name', 'description', 'type', 'state', 'district', 'latitude', 'longitude', 'start_date', 'end_date', 'status', 'target', 'unit', 'assignees']
        widgets = {'start_date': D, 'end_date': D, 'assignees': forms.CheckboxSelectMultiple, 'description': forms.Textarea(attrs={'rows': 3})}
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields['assignees'].queryset = User.objects.filter(profile__role='officer')
    def clean(self):
        d = super().clean()
        if d.get('start_date') and d.get('end_date') and d['end_date'] < d['start_date']:
            self.add_error('end_date', 'End date cannot be before the start date.')
        if (d.get('latitude') is None) != (d.get('longitude') is None):
            self.add_error('longitude', 'Enter both latitude and longitude, or leave both empty.')
        return d

class UpdateForm(forms.ModelForm):
    class Meta:
        model = ProgressUpdate
        fields = ['quantity', 'date', 'note']
        widgets = {'date': D}
    def __init__(self, *a, project=None, **k):
        super().__init__(*a, **k); self.project = project
    def clean_date(self):
        d = self.cleaned_data['date']
        if d > date.today(): raise ValidationError('Date cannot be in the future.')
        if d < self.project.start_date: raise ValidationError('Date is before the project start date.')
        return d

class ReportForm(forms.ModelForm):
    class Meta:
        model = ActivityReport
        fields = ['project', 'date', 'description', 'quantity', 'location', 'notes']
        widgets = {'date': D, 'description': forms.Textarea(attrs={'rows': 3}), 'notes': forms.Textarea(attrs={'rows': 2})}
    def __init__(self, *a, projects=None, **k):
        super().__init__(*a, **k); self.fields['project'].queryset = projects
    def clean(self):
        d = super().clean(); p, dt = d.get('project'), d.get('date')
        if dt and dt > date.today(): self.add_error('date', 'Date cannot be in the future.')
        elif p and dt and dt < p.start_date: self.add_error('date', 'Date is before the project start date.')
        return d

def check_photo(f):
    """Size limit, extension whitelist, and a real image check (Pillow decodes it)."""
    if f.size > 5 * 1024 * 1024: raise ValidationError(f'{f.name} is larger than 5 MB.')
    if f.name.lower().rsplit('.', 1)[-1] not in ('jpg', 'jpeg', 'png', 'webp'): raise ValidationError(f'{f.name}: only JPG, PNG or WebP images are allowed.')
    try: Image.open(f).verify()
    except Exception: raise ValidationError(f'{f.name} is not a valid image.')
    f.seek(0)

class LoginForm(AuthenticationForm):
    remember_me = forms.BooleanField(required=False, label='Keep me signed in')
    error_messages = {**AuthenticationForm.error_messages, 'inactive': 'Your account is waiting for administrator approval.'}
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.fields['username'].label = 'Username or email'
        self.fields['username'].widget.attrs.update(autocomplete='username'); self.fields['password'].widget.attrs.update(autocomplete='current-password')

class SignupForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, label='Full name')
    email = forms.EmailField(label='Email address')
    class Meta:
        model = User; fields = ('username', 'email')
    field_order = ['full_name', 'username', 'email', 'password1', 'password2']
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f, ac in (('full_name', 'name'), ('username', 'username'), ('email', 'email'), ('password1', 'new-password'), ('password2', 'new-password')): self.fields[f].widget.attrs.update(autocomplete=ac)
    def clean_username(self):
        u = self.cleaned_data['username']
        if User.objects.filter(username__iexact=u).exists(): raise ValidationError('That username is already taken.')
        return u
    def clean_email(self):
        e = self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=e).exists(): raise ValidationError('An account with this email already exists.')
        return e
    def save(self, commit=True):   # the role is never taken from the form: everyone starts as Viewer and inactive until an admin approves
        u = super().save(commit=False); u.first_name = self.cleaned_data['full_name'].strip(); u.is_active = False
        if commit: u.save(); Profile.objects.create(user=u, role='viewer')
        return u
