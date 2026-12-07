"""Contact normalization used for deduplication (R6)."""

import pytest

from apps.leads.normalization import normalize_email, normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Ana@X.com ", "ana@x.com"),
        ("ana@x.com", "ana@x.com"),
        ("", None),
        ("   ", None),
        (None, None),
    ],
)
def test_normalize_email(raw, expected):
    assert normalize_email(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["987654321", "+51 987 654 321", "51987654321", "987-654-321", " +51987654321 "],
)
def test_normalize_phone_accepts_peruvian_mobiles(raw):
    assert normalize_phone(raw) == "+51987654321"


@pytest.mark.parametrize(
    "raw",
    [
        "12345",
        "014567890",  # Lima landline
        "+51 1 456 7890",  # Lima landline, international format
        "+1 650 253 0000",  # not Peruvian
        "+34 612 345 678",  # not Peruvian
        "no es un número",
        "",
        "   ",
        None,
    ],
)
def test_normalize_phone_rejects_anything_else(raw):
    assert normalize_phone(raw) is None
