from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower


def canonical_email(value):
    return value.strip().lower()


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, handle, password=None, **extra):
        if not email:
            raise ValueError("An email address is required")
        user = self.model(email=canonical_email(email), handle=handle, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, handle, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_verified", True)
        if not all(extra[key] for key in ("is_staff", "is_superuser", "is_verified")):
            raise ValueError("Superusers must be verified staff with superuser permissions")
        return self.create_user(email, handle, password, **extra)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    handle = models.CharField(
        max_length=24,
        validators=[
            RegexValidator(r"\A[A-Za-z0-9_]{3,24}\Z", "Use 3–24 letters, numbers, or underscores."),
        ],
    )
    is_verified = models.BooleanField(default=False)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["handle"]
    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(Lower("handle"), name="unique_public_handle_ci")]

    def save(self, *args, **kwargs):
        self.email = canonical_email(self.email)
        super().save(*args, **kwargs)


class RegistrationAllowlist(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.email = canonical_email(self.email)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email
