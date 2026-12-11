from django.urls import path
from . import views as v
urlpatterns = [
    path('', v.dashboard, name='dashboard'),
    path('api/dashboard/', v.api_dashboard), path('api/projects/', v.api_projects), path('api/map/', v.api_map),
    path('projects/', v.project_list, name='projects'), path('projects/new/', v.project_save, name='project_new'),
    path('projects/<int:pk>/', v.project_detail, name='project'), path('projects/<int:pk>/edit/', v.project_save, name='project_edit'),
    path('projects/<int:pk>/delete/', v.project_delete, name='project_delete'),
    path('projects/<int:pk>/updates/add/', v.update_add, name='update_add'), path('updates/<int:pk>/delete/', v.update_delete, name='update_delete'),
    path('map/', v.map_page, name='map'), path('reports/', v.reports, name='reports'),
    path('activity/', v.activity_list, name='activity'), path('activity/new/', v.activity_new, name='activity_new'),
    path('activity/<int:pk>/', v.activity_detail, name='activity_detail'), path('activity/<int:pk>/review/', v.activity_review, name='activity_review'),
    path('users/', v.users, name='users'), path('users/<int:pk>/', v.user_update, name='user_update'), path('audit/', v.audit, name='audit'), path('settings/', v.Settings.as_view(), name='settings'),
    path('notifications/', v.notifications, name='notifications'), path('notifications/<int:pk>/go/', v.notification_go, name='notification_go'),
    path('notifications/<int:pk>/read/', v.notification_read, name='notification_read'), path('notifications/read-all/', v.notification_read_all, name='notification_read_all'),
    path('activity/<int:pk>/edit/', v.activity_edit, name='activity_edit'), path('activity/<int:pk>/delete/', v.activity_delete, name='activity_delete'),
    path('photos/<int:pk>/', v.photo, name='photo'),
]
