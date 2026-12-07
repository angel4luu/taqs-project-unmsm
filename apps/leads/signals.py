"""Events emitted by lead services; receivers must not edit leads."""

from django.dispatch import Signal

lead_registered = Signal()
