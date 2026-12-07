from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    label = "notifications"
    verbose_name = "Notificaciones"

    def ready(self):
        from apps.leads.signals import lead_registered
        from apps.notifications.receivers import on_lead_registered

        lead_registered.connect(on_lead_registered, dispatch_uid="notifications.on_lead_registered")
