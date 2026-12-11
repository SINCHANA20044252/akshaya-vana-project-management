from django.contrib import admin
from .models import ActivityReport, AuditLog, Profile, ProgressUpdate, Project, ReportPhoto, Notification
admin.site.register([Profile, Project, ProgressUpdate, AuditLog, ActivityReport, ReportPhoto, Notification])
