from django.apps import AppConfig


class MenuConfig(AppConfig):
    name = "menu"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.db.models.signals import post_migrate

        from . import security  # noqa: F401  (connects login signals)
        post_migrate.connect(create_waiter_group, sender=self)


def create_waiter_group(**kwargs):
    from django.contrib.auth.models import Group
    Group.objects.get_or_create(name="Waiter")
