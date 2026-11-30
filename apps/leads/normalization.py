"""Canonical forms of contact data, so different spellings of one contact match (R6)."""

import phonenumbers

REGION = "PE"


def normalize_email(value: str | None) -> str | None:
    """Trimmed and lowercase, or None when blank. Format validation is the caller's job."""
    return (value or "").strip().lower() or None


def normalize_phone(value: str | None) -> str | None:
    """A valid Peruvian mobile number in E.164 (`+519XXXXXXXX`), or None."""
    try:
        number = phonenumbers.parse(value or "", REGION)
    except phonenumbers.NumberParseException:
        return None
    is_mobile = (
        phonenumbers.is_valid_number_for_region(number, REGION)
        and phonenumbers.number_type(number) == phonenumbers.PhoneNumberType.MOBILE
    )
    if not is_mobile:
        return None
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
