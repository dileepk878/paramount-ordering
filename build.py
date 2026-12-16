"""Runs on each Vercel build: database tables, menu, and the first admin login."""
import os

import django
from django.core.management import call_command

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
call_command("migrate", interactive=False)
call_command("seed")

from django.contrib.auth.models import User  # noqa: E402

name, password = os.getenv("DJANGO_SUPERUSER_USERNAME"), os.getenv("DJANGO_SUPERUSER_PASSWORD")
if name and password and not User.objects.filter(username=name).exists():
    User.objects.create_superuser(name, os.getenv("DJANGO_SUPERUSER_EMAIL", ""), password)
