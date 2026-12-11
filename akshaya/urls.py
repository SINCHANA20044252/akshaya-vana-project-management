from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path
from tracker.views import Login, signup
urlpatterns = [path('admin/', admin.site.urls), path('login/', Login.as_view(), name='login'), path('logout/', auth.LogoutView.as_view(), name='logout'), path('signup/', signup, name='signup'),
    path('password-reset/', auth.PasswordResetView.as_view(), name='password_reset'), path('password-reset/sent/', auth.PasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth.PasswordResetConfirmView.as_view(), name='password_reset_confirm'), path('reset/done/', auth.PasswordResetCompleteView.as_view(), name='password_reset_complete'),
    path('', include('tracker.urls'))]
