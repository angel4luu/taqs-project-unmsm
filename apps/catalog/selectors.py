from apps.catalog.models import AdmissionCycle, Program


def get_current_cycle() -> AdmissionCycle:
    """The cycle new leads go into. Raises `AdmissionCycle.DoesNotExist` if there is none."""
    return AdmissionCycle.objects.get(is_current=True)


def get_active_program(code: str) -> Program | None:
    """The program that accepts registrations under this code, if any."""
    return Program.objects.filter(code=code, active=True).first()
