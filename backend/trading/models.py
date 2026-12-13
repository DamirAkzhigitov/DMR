from django.conf import settings
from django.db import models
from django.db.models import F, Q

STARTING_UNITS = 1_000_000_000
FEE_UNITS = 100_000
MAX_QUANTITY = 2**63 - 1
MAX_PRICE = 2**31 - 1
RULESET = "dmr-v1"


class TradingSession(models.Model):
    market_session = models.OneToOneField(
        "market.MarketSession", on_delete=models.PROTECT, related_name="trading"
    )
    ruleset = models.CharField(max_length=32, default=RULESET)
    finalized_at = models.DateTimeField(null=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    last_trade_price_cents = models.PositiveIntegerField(null=True, blank=True)


class DailyAccount(models.Model):
    session = models.ForeignKey(TradingSession, on_delete=models.PROTECT, related_name="accounts")
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    cash_units = models.DecimalField(max_digits=50, decimal_places=0, default=STARTING_UNITS)
    short_proceeds_units = models.DecimalField(max_digits=50, decimal_places=0, default=0)
    position_millis = models.BigIntegerField(default=0)
    processed_sequence = models.IntegerField(default=-1)
    closed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("session", "player"), name="trading_daily_account"),
            models.CheckConstraint(
                condition=Q(position_millis__lt=0, short_proceeds_units__gt=0)
                | Q(position_millis__gte=0, short_proceeds_units=0),
                name="trading_short_proceeds_match_position",
            ),
        ]


class Order(models.Model):
    class Side(models.TextChoices):
        BUY = "buy", "Buy"
        SELL = "sell", "Sell"

    class Kind(models.TextChoices):
        MARKET = "market", "Market"
        LIMIT = "limit", "Limit"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        FILLED = "filled", "Filled"
        CANCELED = "canceled", "Canceled"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    account = models.ForeignKey(DailyAccount, on_delete=models.CASCADE, related_name="orders")
    request_id = models.UUIDField()
    side = models.CharField(max_length=4, choices=Side.choices)
    kind = models.CharField(max_length=6, choices=Kind.choices)
    quantity_millis = models.PositiveBigIntegerField()
    remaining_millis = models.PositiveBigIntegerField(default=0)
    limit_price_cents = models.PositiveIntegerField(null=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    accepted_at = models.DateTimeField()
    accepted_sequence = models.PositiveIntegerField()
    reserved_units = models.DecimalField(max_digits=50, decimal_places=0, default=0)
    reserved_close_millis = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("account", "request_id"), name="trading_request_key"),
            models.CheckConstraint(
                condition=Q(quantity_millis__gt=0), name="trading_order_quantity"
            ),
            models.CheckConstraint(
                condition=Q(remaining_millis__lte=F("quantity_millis")),
                name="trading_order_remaining",
            ),
            models.CheckConstraint(
                condition=Q(kind="market", limit_price_cents__isnull=True)
                | Q(kind="limit", limit_price_cents__isnull=False, limit_price_cents__gt=0),
                name="trading_order_kind_price",
            ),
        ]
        indexes = [
            models.Index(
                fields=("account", "id"), condition=Q(status="open"), name="trading_open_orders"
            )
        ]


class Fill(models.Model):
    class Reason(models.TextChoices):
        PLAYER = "player", "Player order"
        MARGIN = "margin", "Short buyback"
        CLOSE = "close", "Session close"

    account = models.ForeignKey(DailyAccount, on_delete=models.CASCADE, related_name="fills")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, null=True, related_name="fills")
    tick = models.ForeignKey("market.Tick", on_delete=models.PROTECT, null=True, blank=True)
    price_cents = models.PositiveIntegerField()
    quantity_millis = models.PositiveBigIntegerField()
    side = models.CharField(max_length=4, choices=Order.Side.choices)
    fee_units = models.PositiveIntegerField(default=FEE_UNITS)
    executed_at = models.DateTimeField()
    reason = models.CharField(max_length=6, choices=Reason.choices)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(reason="player", order__isnull=False)
                | Q(reason__in=("margin", "close"), order__isnull=True),
                name="trading_fill_order_matches_reason",
            ),
            models.UniqueConstraint(
                fields=("account",),
                condition=Q(reason="close"),
                name="trading_session_close_once",
            ),
        ]


class DailyResultQuerySet(models.QuerySet):
    def eligible(self):
        return self.filter(Q(player_fills__gt=0) | Q(automatic_fills__gt=0))


class DailyResult(models.Model):
    account = models.OneToOneField(DailyAccount, on_delete=models.CASCADE, related_name="result")
    pnl_units = models.DecimalField(max_digits=50, decimal_places=0)
    player_fills = models.PositiveBigIntegerField()
    automatic_fills = models.PositiveBigIntegerField()
    rank = models.PositiveBigIntegerField(null=True)

    objects = DailyResultQuerySet.as_manager()


class TradingWorkerHeartbeat(models.Model):
    last_success_at = models.DateTimeField()
