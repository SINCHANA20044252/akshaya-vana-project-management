import os
from pathlib import Path
from urllib.parse import urlparse
BASE_DIR = Path(__file__).resolve().parent.parent
PRODUCTION = os.environ.get('DJANGO_ENV') == 'production'   # set DJANGO_ENV=production on the server
DEBUG = not PRODUCTION
SECRET_KEY = os.environ['SECRET_KEY'] if PRODUCTION else os.environ.get('SECRET_KEY', 'dev-only-insecure-key')
ALLOWED_HOSTS = [h for h in os.environ.get('ALLOWED_HOSTS', '').split(',') if h] or ([] if PRODUCTION else ['localhost', '127.0.0.1', 'testserver'])
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get('CSRF_ORIGINS', '').split(',') if o]
if PRODUCTION:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https'); SECURE_HSTS_SECONDS = 3600
SESSION_COOKIE_AGE = 60 * 60 * 12
INSTALLED_APPS = ['django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions',
                  'django.contrib.messages', 'django.contrib.staticfiles', 'tracker']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware', 'whitenoise.middleware.WhiteNoiseMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware', 'django.middleware.common.CommonMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware',
              'django.contrib.messages.middleware.MessageMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'akshaya.urls'
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [BASE_DIR / 'templates'], 'APP_DIRS': True,
              'OPTIONS': {'context_processors': ['django.template.context_processors.request', 'django.contrib.auth.context_processors.auth',
                                                 'django.contrib.messages.context_processors.messages', 'tracker.context.nav']}}]
WSGI_APPLICATION = 'akshaya.wsgi.application'
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}
if os.environ.get('DATABASE_URL'):   # e.g. postgres://user:pass@host:5432/dbname
    u = urlparse(os.environ['DATABASE_URL'])
    DATABASES['default'] = {'ENGINE': 'django.db.backends.postgresql', 'NAME': u.path[1:], 'USER': u.username, 'PASSWORD': u.password, 'HOST': u.hostname, 'PORT': u.port or 5432}
AUTH_PASSWORD_VALIDATORS = [{'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'}, {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},{'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
                            {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'}]
STATIC_URL = 'static/'; STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', BASE_DIR / 'media'))   # photos are served only through a permission-checked view
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LOGIN_URL = 'login'; LOGIN_REDIRECT_URL = 'dashboard'; LOGOUT_REDIRECT_URL = 'login'
LOGGING = {'version': 1, 'disable_existing_loggers': False, 'handlers': {'console': {'class': 'logging.StreamHandler'}}, 'root': {'handlers': ['console'], 'level': 'WARNING'}}
AUTHENTICATION_BACKENDS = ['tracker.backends.EmailOrUsernameBackend', 'django.contrib.auth.backends.ModelBackend']
# Email: prints to the terminal in development; set EMAIL_HOST (+ user/password) to send real mail in production.
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Akshaya Vana <no-reply@akshayavana.local>')
if os.environ.get('EMAIL_HOST'):
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'; EMAIL_HOST = os.environ['EMAIL_HOST']; EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', ''); EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', ''); EMAIL_USE_TLS = True
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
# OpenStreetMap tile servers require a Referer header; Django's default ('same-origin') hides it from other sites.
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
