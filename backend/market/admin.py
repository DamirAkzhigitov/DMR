from decimal import Decimal

from django.contrib import admin, messages
from django.db.models import Count, Max, Min, Q
from django.utils import timezone

from .calendar import NEW_YORK, SECOND
from .models import MarketSession
from .tapes import TapeError, approve_tape


@admin.register(MarketSession)
class MarketSessionAdmin(admin.ModelAdmin):
    list_display = ("date", "opens_at", "closes_at", "approved_at", "approval_deadline_passed")
    ordering = ("-date",)
    actions = ("approve",)
    fields = readonly_fields = (
        "date",
        "opens_at",
        "closes_at",
        "approved_at",
        "generator_version",
        "checksum",
        "tape_summary",
        "hourly_prices",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_approve_permission(self, request):
        return request.user.has_perm("market.approve_marketsession")

    @admin.display(boolean=True, description="Missed approval deadline")
    def approval_deadline_passed(self, obj):
        return obj.approved_at is None and timezone.now() >= obj.opens_at

    @admin.display(description="Tape summary")
    def tape_summary(self, obj):
        stats = obj.ticks.aggregate(
            count=Count("id"), low=Min("price_cents"), high=Max("price_cents")
        )
        if not stats["count"]:
            return "No ticks"
        low, high = (Decimal(stats[key]) / 100 for key in ("low", "high"))
        return f"{stats['count']:,} ticks · {low:.2f}–{high:.2f} credits"

    @admin.display(description="Tape preview (New York time)")
    def hourly_prices(self, obj):
        last = (obj.closes_at - obj.opens_at) // SECOND - 1
        prices = obj.ticks.filter(Q(sequence__in=range(0, last + 1, 3600)) | Q(sequence=last))
        return " · ".join(
            f"{(obj.opens_at + i * SECOND).astimezone(NEW_YORK):%H:%M:%S} — "
            f"{Decimal(price) / 100:.2f}"
            for i, price in prices.order_by("sequence").values_list("sequence", "price_cents")
        )

    @admin.action(permissions=["approve"], description="Approve selected tapes for publication")
    def approve(self, request, queryset):
        for session_id, day in queryset.values_list("pk", "date"):
            try:
                session = approve_tape(session_id)
            except TapeError as error:
                self.message_user(request, f"{day}: {error}", level=messages.ERROR)
            else:
                self.log_change(request, session, "Approved tape for publication.")
                self.message_user(request, f"{day}: tape approved.", level=messages.SUCCESS)
