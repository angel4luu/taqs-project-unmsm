"""Staff roles (data-model.md "Derived role", R3) and sign-in."""

from django.contrib.auth.models import update_last_login

DIRECTOR_GROUP = "Director"
PERSONAL_GROUP = "Personal UPG"


def role_for(user) -> str | None:
    """`"director"`, `"personal"`, or `None` for a user who may not use the API."""
    if user is None or not user.is_authenticated:
        return None
    if user.is_superuser:
        return "director"
    groups = set(user.groups.values_list("name", flat=True))
    if DIRECTOR_GROUP in groups:
        return "director"
    if PERSONAL_GROUP in groups:
        return "personal"
    return None


def record_login(user) -> None:
    """Stamps `last_login` after a successful API sign-in."""
    update_last_login(None, user)
