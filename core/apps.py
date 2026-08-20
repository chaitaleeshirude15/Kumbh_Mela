from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Kumbh Mela Travel Assistant"

    def ready(self):
        # Registers the UserProfile signal.
        from core import signals  # noqa: F401
