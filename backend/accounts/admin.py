from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import RegistrationAllowlist, User


@admin.register(RegistrationAllowlist)
class RegistrationAllowlistAdmin(admin.ModelAdmin):
    list_display = ("email", "created_at")
    search_fields = ("email",)


@admin.register(User)
class PlayerAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "handle", "is_active", "is_staff")
    search_fields = ("email", "handle")
    fieldsets = (
        (None, {"fields": ("email", "handle", "password")}),
        (
            "Access",
            {
                "fields": (
                    "is_active",
                    "is_verified",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("History", {"fields": ("last_login", "date_joined")}),
    )

    def has_add_permission(self, request):
        return False
