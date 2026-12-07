"""Monthly Gemini budget (T031): one shared row per UTC month, never over the cap."""

import datetime
import threading
from decimal import Decimal
from unittest import mock

import pytest
from django.db import IntegrityError, close_old_connections, transaction

from apps.ia.models import AssistantUsage
from apps.ia.providers import ProviderResult
from apps.ia.services import (
    estimate_cost,
    record_outcome,
    reserve_budget,
    settle_budget,
    usage_month,
)

pytestmark = pytest.mark.django_db

NOW = "apps.ia.services.timezone.now"


@pytest.fixture(autouse=True)
def prices(settings):
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("5.00")
    settings.ASSISTANT_INPUT_USD_PER_MTOK = Decimal("0.50")
    settings.ASSISTANT_OUTPUT_USD_PER_MTOK = Decimal("2.00")
    settings.ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS = 400


def row():
    return AssistantUsage.objects.get(month=usage_month(), provider="gemini")


def test_cost_estimate_uses_the_configured_prices():
    assert estimate_cost(1_000_000, 0) == Decimal("0.500000")
    assert estimate_cost(0, 1_000_000) == Decimal("2.000000")
    # Rounded up to the micro-dollar, never down.
    assert estimate_cost(1, 0) == Decimal("0.000001")


def test_reservation_covers_the_prompt_and_the_maximum_output():
    reservation = reserve_budget(prompt_chars=4000)

    assert reservation.amount >= estimate_cost(1000, 400)
    assert row().reserved_usd == reservation.amount


def test_settlement_moves_the_measured_cost_to_spent():
    reservation = reserve_budget(prompt_chars=4000)

    settle_budget(reservation, ProviderResult("ok", input_tokens=900, output_tokens=100))

    usage = row()
    assert usage.reserved_usd == Decimal("0")
    assert usage.spent_usd == estimate_cost(900, 100)


@pytest.mark.parametrize(
    "result", [None, ProviderResult("ok", None, None), ProviderResult("ok", 900, None)]
)
def test_unknown_usage_keeps_the_full_reservation(result):
    reservation = reserve_budget(prompt_chars=4000)

    settle_budget(reservation, result)

    usage = row()
    assert usage.reserved_usd == reservation.amount
    assert usage.spent_usd == Decimal("0")


def test_cap_refuses_new_reservations_and_is_visible(settings):
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("0.001")

    assert reserve_budget(prompt_chars=4000) is None

    usage = row()
    assert usage.cap_reached_at is not None
    assert usage.reserved_usd == Decimal("0")


def test_cap_is_shared_across_model_changes(settings):
    # One reservation (200 input + 400 output tokens) costs 0.0009: room for one, not two.
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("0.0015")
    settings.ASSISTANT_GEMINI_MODEL = "gemini-a"
    first = reserve_budget(prompt_chars=400)
    settings.ASSISTANT_GEMINI_MODEL = "gemini-b"

    second = reserve_budget(prompt_chars=400)

    assert first is not None and second is None
    assert AssistantUsage.objects.count() == 1


def test_a_new_utc_month_uses_a_new_row(settings):
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("0.001")
    december = datetime.datetime(2026, 12, 31, 23, 59, tzinfo=datetime.UTC)
    january = datetime.datetime(2027, 1, 1, 0, 1, tzinfo=datetime.UTC)
    with mock.patch(NOW, return_value=december):
        assert reserve_budget(prompt_chars=4000) is None
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("5")

    with mock.patch(NOW, return_value=january):
        assert reserve_budget(prompt_chars=4000) is not None

    months = set(AssistantUsage.objects.values_list("month", flat=True))
    assert months == {datetime.date(2026, 12, 1), datetime.date(2027, 1, 1)}


def test_month_is_the_utc_month_not_lima():
    # 20:00 in Lima on 31 December is already January in UTC.
    moment = datetime.datetime(2027, 1, 1, 1, 0, tzinfo=datetime.UTC)
    with mock.patch(NOW, return_value=moment):
        assert usage_month() == datetime.date(2027, 1, 1)


def test_one_row_per_month_and_provider():
    record_outcome("faq")
    with pytest.raises(IntegrityError), transaction.atomic():
        AssistantUsage.objects.create(month=usage_month(), provider="gemini")


def test_counters_cannot_go_negative():
    record_outcome("faq")
    with pytest.raises(IntegrityError), transaction.atomic():
        AssistantUsage.objects.update(reserved_usd=Decimal("-1"))


def test_outcomes_are_counted_by_source_and_category():
    record_outcome("faq")
    record_outcome("faq", error="timeout")
    record_outcome("faq", error="error")
    record_outcome("llm")

    usage = row()
    assert (usage.llm_count, usage.faq_count) == (1, 3)
    assert (usage.timeout_count, usage.error_count) == (1, 1)


def test_usage_has_no_visitor_fields():
    names = {field.name for field in AssistantUsage._meta.get_fields()}

    assert names == {
        "id",
        "month",
        "provider",
        "reserved_usd",
        "spent_usd",
        "llm_count",
        "faq_count",
        "error_count",
        "timeout_count",
        "cap_reached_at",
        "updated_at",
    }


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_reservations_never_exceed_the_cap(settings):
    one = estimate_cost(2000, 400)  # prompt_chars=4000 → 2000 tokens at 2 chars per token
    settings.ASSISTANT_MONTHLY_CAP_USD = one * 5
    results, start = [], threading.Barrier(12)

    def worker():
        start.wait()
        try:
            results.append(reserve_budget(prompt_chars=4000))
        finally:
            close_old_connections()

    threads = [threading.Thread(target=worker) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    granted = [r for r in results if r is not None]
    usage = row()
    assert len(granted) == 5
    assert usage.reserved_usd + usage.spent_usd <= settings.ASSISTANT_MONTHLY_CAP_USD


# Back-office status (T037)


@pytest.fixture(params=["director", "is_superuser"])
def manager_client(request, client):
    from apps.accounts.tests.factories import UserFactory

    client.force_login(UserFactory(is_staff=True, **{request.param: True}))
    return client


def test_manager_sees_monthly_usage_read_only(manager_client, settings):
    from django.urls import reverse

    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("0")
    reserve_budget(prompt_chars=10)
    usage = row()

    listing = manager_client.get(reverse("admin:ia_assistantusage_changelist"))
    detail = manager_client.get(reverse("admin:ia_assistantusage_change", args=[usage.pk]))

    assert listing.status_code == 200
    assert detail.status_code == 200
    assert b'name="spent_usd"' not in detail.content  # no editable inputs
    assert manager_client.get(reverse("admin:ia_assistantusage_add")).status_code == 403
    assert (
        manager_client.post(
            reverse("admin:ia_assistantusage_delete", args=[usage.pk]), {"post": "yes"}
        ).status_code
        == 403
    )
    assert AssistantUsage.objects.filter(pk=usage.pk).exists()


def test_personal_staff_cannot_see_usage(client):
    from django.urls import reverse

    from apps.accounts.tests.factories import UserFactory

    client.force_login(UserFactory(is_staff=True, personal=True))

    assert client.get(reverse("admin:ia_assistantusage_changelist")).status_code == 403
