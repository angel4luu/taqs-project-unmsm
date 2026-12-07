from django.db import transaction
from django.utils import timezone

from apps.catalog.models import AdmissionCycle


@transaction.atomic
def set_current_cycle(cycle: AdmissionCycle) -> AdmissionCycle:
    """Make `cycle` the only current admission cycle."""
    # Lock the rows so that two concurrent changes run one after the other.
    list(AdmissionCycle.objects.select_for_update().order_by("pk"))
    AdmissionCycle.objects.filter(is_current=True).exclude(pk=cycle.pk).update(
        is_current=False, updated_at=timezone.now()
    )
    cycle.is_current = True
    cycle.save(update_fields=["is_current", "updated_at"])
    return cycle
