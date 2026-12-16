import os
from urllib.parse import parse_qsl, unquote, urlparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DEBUG", "0") == "1"
SECRET_KEY = os.getenv("SECRET_KEY") or ("dev-only-key" if DEBUG else None)
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o]

ON_VERCEL = bool(os.getenv("VERCEL"))
if ON_VERCEL:
    ALLOWED_HOSTS.append(".vercel.app")

# Payments and QR codes
SITE_URL = os.getenv("SITE_URL", "http://127.0.0.1:8000").rstrip("/")
UPI_ID = os.getenv("UPI_ID", "")          # the restaurant's merchant UPI ID
UPI_NAME = os.getenv("UPI_NAME", "Paramount Bakes and Restaurant")

INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
                  "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "menu"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
              "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
              "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
              "django.contrib.messages.middleware.MessageMiddleware",
              "menu.security.LoginLimit"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                          "django.contrib.auth.context_processors.auth",
                          "django.contrib.messages.context_processors.messages"]}}]
DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL:
    db = urlparse(DATABASE_URL)
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": db.path.lstrip("/"),
                             "USER": unquote(db.username or ""), "PASSWORD": unquote(db.password or ""),
                             "HOST": db.hostname, "PORT": db.port or 5432,
                             "OPTIONS": dict(parse_qsl(db.query)), "DISABLE_SERVER_SIDE_CURSORS": True}}
elif os.getenv("VERCEL"):
    raise RuntimeError("Set DATABASE_URL: Vercel cannot keep a SQLite file.")
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/staff/login/"
LOGIN_REDIRECT_URL = "/staff/"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SITE_URL.startswith("https")
