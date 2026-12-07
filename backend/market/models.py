from django.db import models
from django.db.models import F, Q


class MarketSession(models.Model):
    date = models.DateField(unique=True)
    opens_at = models.DateTimeField()
    closes_at = models.DateTimeField()
    seed = models.CharField(max_length=64)
    generator_version = models.CharField(max_length=32)
    checksum = models.CharField(max_length=64)
    approved_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        permissions = [("approve_marketsession", "Can approve a DMR tape for publication")]
        constraints = [
            models.CheckConstraint(condition=Q(closes_at__gt=F("opens_at")), name="market_hours"),
            models.CheckConstraint(
                condition=Q(approved_at__isnull=True) | Q(approved_at__lt=F("opens_at")),
                name="market_approved_before_open",
            ),
        ]

    def __str__(self):
        return f"DMR · {self.date.isoformat()}"


class Tick(models.Model):
    session = models.ForeignKey(MarketSession, on_delete=models.CASCADE, related_name="ticks")
    sequence = models.PositiveIntegerField()
    price_cents = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("session", "sequence"), name="market_tick_sequence"),
            models.CheckConstraint(condition=Q(price_cents__gt=0), name="market_positive_price"),
        ]
