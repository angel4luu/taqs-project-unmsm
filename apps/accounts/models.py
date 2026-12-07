from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TimeStampedModel


class UserManager(BaseUserManager):
    """Creates users identified by email. `username` is always set equal to the email."""

    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return (email or "").strip().lower()

    def get_by_natural_key(self, email):
        return self.get(email=self.normalize_email(email))

    def _create_user(self, email, password, **extra_fields):
        email = self.normalize_email(email)
        if not email:
            raise ValueError("El correo es obligatorio.")
        if not extra_fields.get("display_name"):
            raise ValueError("El nombre visible es obligatorio.")
        extra_fields["username"] = email
        user = self.model(email=email, **extra_fields)
        user.password = make_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True or extra_fields["is_superuser"] is not True:
            raise ValueError("Un superusuario debe tener is_staff e is_superuser activos.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser, TimeStampedModel):
    """Staff account. Signs in with the email address."""

    # Kept from AbstractUser but unused for login. Sized and unrestricted to hold any email.
    username = models.CharField("usuario", max_length=254, unique=True, editable=False)
    email = models.EmailField("correo", unique=True)
    display_name = models.CharField("nombre visible", max_length=100)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.CheckConstraint(
                condition=models.Q(email=Lower("email")),
                name="accounts_user_email_lowercase",
            ),
        ]

    def __str__(self):
        return self.display_name

    def clean(self):
        super().clean()
        self.email = UserManager.normalize_email(self.email)
        self.username = self.email
