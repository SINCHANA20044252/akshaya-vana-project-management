from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

CATEGORIES = [(c, c) for c in ['Tree plantation', 'Waste management', 'Water conservation', 'Renewable energy', 'Lake restoration', 'Biodiversity conservation', 'Other']]

class Profile(models.Model):
    ROLES = [('admin', 'Admin'), ('manager', 'Project manager'), ('officer', 'Field officer'), ('viewer', 'Viewer')]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLES, default='viewer')
    def __str__(self): return f'{self.user.username} ({self.role})'

class Project(models.Model):
    STATUS = [('planned', 'Planned'), ('active', 'Active'), ('completed', 'Completed'), ('on_hold', 'On hold')]
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default='')
    type = models.CharField('category', max_length=60, choices=CATEGORIES)
    state = models.CharField(max_length=60)
    district = models.CharField(max_length=60, blank=True)
    latitude = models.FloatField(null=True, blank=True, validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.FloatField(null=True, blank=True, validators=[MinValueValidator(-180), MaxValueValidator(180)])
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS, default='planned')
    target = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit = models.CharField(max_length=30, help_text='e.g. trees, kg, litres, kWh')
    manager = models.ForeignKey(User, on_delete=models.PROTECT, related_name='managed')
    assignees = models.ManyToManyField(User, blank=True, related_name='assigned')
    is_archived = models.BooleanField(default=False)   # soft delete: history is never lost
    created = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['status']), models.Index(fields=['state', 'district']), models.Index(fields=['type'])]
        constraints = [models.CheckConstraint(condition=Q(target__gt=0), name='target_positive')]
    def __str__(self): return self.name
    # achieved_total / verified_total are never stored: views annotate them as SUMs over progress rows.
    @property
    def pct(self): return self.achieved_total * 100 / self.target if self.target else 0
    @property
    def pct_bar(self): return min(100, round(self.pct))

class ActivityReport(models.Model):
    STATUS = [('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected')]
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name='reports')
    officer = models.ForeignKey(User, on_delete=models.PROTECT, related_name='reports')
    date = models.DateField('activity date')
    description = models.TextField(max_length=1000)
    quantity = models.PositiveIntegerField('quantity achieved', validators=[MinValueValidator(1)], help_text="In the project's unit")
    location = models.CharField(max_length=150, blank=True)
    notes = models.TextField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default='pending')
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviewed')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created']; indexes = [models.Index(fields=['status'])]

class ReportPhoto(models.Model):
    KINDS = [('before', 'Before'), ('after', 'After'), ('other', 'Supporting evidence')]
    report = models.ForeignKey(ActivityReport, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='evidence/%Y/%m/')
    kind = models.CharField(max_length=6, choices=KINDS)

class ProgressUpdate(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='updates')
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    date = models.DateField()
    note = models.CharField(max_length=300, blank=True)
    by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    report = models.OneToOneField(ActivityReport, null=True, blank=True, on_delete=models.SET_NULL, related_name='progress_entry')  # set only for verified progress
    class Meta: ordering = ['-date', '-id']

class AuditLog(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='history')
    field = models.CharField(max_length=40)
    old = models.CharField(max_length=100, blank=True)
    new = models.CharField(max_length=100, blank=True)
    by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ['-at']

class Notification(models.Model):
    """Persisted in-app notification. (user, key) is unique, so processing the same event twice never creates a second row."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=30)
    message = models.CharField(max_length=200)
    url = models.CharField(max_length=200, blank=True)   # internal path only
    key = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ['-created', '-id']; indexes = [models.Index(fields=['user', 'read_at'])]
        constraints = [models.UniqueConstraint(fields=['user', 'key'], name='uniq_notification_per_user_event')]
