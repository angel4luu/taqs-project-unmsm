from django.http import Http404

from apps.catalog.models import AdmissionCycle, Program


def get_current_cycle() -> AdmissionCycle:
    """The cycle new leads go into. Raises `AdmissionCycle.DoesNotExist` if there is none."""
    return AdmissionCycle.objects.get(is_current=True)


def get_active_program(code: str) -> Program | None:
    """The program that accepts registrations under this code, if any."""
    return Program.objects.filter(code=code, active=True).first()


def get_cycle(code: str) -> AdmissionCycle:
    """The cycle with this code. Raises `Http404` (mapped to 404 `not_found`) if there is none."""
    cycle = AdmissionCycle.objects.filter(code=code).first()
    if cycle is None:
        raise Http404
    return cycle
