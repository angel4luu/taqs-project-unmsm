from apps.catalog.models import AdmissionCycle


def get_current_cycle() -> AdmissionCycle:
    """The cycle new leads go into. Raises `AdmissionCycle.DoesNotExist` if there is none."""
    return AdmissionCycle.objects.get(is_current=True)
