import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db import transaction
from django.dispatch import receiver
from django.http import HttpResponse
from django.utils import timezone

from .models import Bill, Throttle

WINDOW = timedelta(minutes=15)


def client_ip(request):
    if settings.ON_VERCEL:
        return request.META.get("HTTP_X_REAL_IP", "")
    return request.META.get("REMOTE_ADDR", "")


def blocked(key, limit):
    return Throttle.objects.filter(key=key[:200], count__gte=limit, since__gt=timezone.now() - WINDOW).exists()


def fail(key):
    now = timezone.now()
    with transaction.atomic():
        t, _ = Throttle.objects.select_for_update().get_or_create(key=key[:200], defaults={"since": now})
        if t.since <= now - WINDOW:
            t.count, t.since = 0, now
        t.count += 1
        t.save()


def table_pin(table):
    """Changes every day, and again each time a bill for this table is closed."""
    today = timezone.localdate()
    round_ = Bill.objects.filter(table=table, closed__date=today).count()
    digest = hmac.new(settings.SECRET_KEY.encode(), f"{table.token}:{today}:{round_}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(digest[:4], 'big') % 10000:04d}"


def login_keys(request, username):
    return [(f"login:{username.lower()}:{client_ip(request)}", 5), (f"login-user:{username.lower()}", 30),
            (f"login-ip:{client_ip(request)}", 20)]


class LoginLimit:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and request.path in ("/admin/login/", "/staff/login/"):
            if any(blocked(k, n) for k, n in login_keys(request, request.POST.get("username", ""))):
                return HttpResponse("Too many wrong attempts. Try again in 15 minutes.", status=429)
        return self.get_response(request)


@receiver(user_login_failed)
def count_failure(sender, credentials, request=None, **kwargs):
    if request:
        for key, _ in login_keys(request, credentials.get("username", "")):
            fail(key)


@receiver(user_logged_in)
def clear_failures(sender, request, user, **kwargs):
    if request:
        Throttle.objects.filter(key=login_keys(request, user.get_username())[0][0][:200]).delete()
