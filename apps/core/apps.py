from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        from apps.core import checks, schema  # noqa: F401  (registers deploy checks and schema extensions)
