import re

from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .engine import (
    OrderRequest,
    TradingError,
    approved_tape,
    cancel_order,
    open_orders,
    submit_order,
)
from .models import MAX_PRICE, MAX_QUANTITY, STARTING_UNITS, DailyAccount, Order

FILL_PAGE_SIZE = 25
MAX_ID = 2**63 - 1
ERRORS = {
    "market_closed": (409, "The session is not open for trading."),
    "request_conflict": (409, "This request ID already belongs to a different order."),
    "not_eligible": (403, "Only verified players can trade."),
    "order_not_found": (404, "Order not found."),
    "missing_tick": (503, "The current quote is unavailable. Try again."),
    "invalid_order": (400, "Invalid order."),
}


def fixed(value, places):
    whole, fraction = divmod(abs(int(value)), 10**places)
    return f"{'-' if value < 0 else ''}{whole}.{fraction:0{places}d}"


class FixedInput(serializers.Field):
    def __init__(self, places, maximum, **kwargs):
        self.places = places
        self.maximum = maximum
        self.pattern = re.compile(rf"([0-9]{{1,19}})(?:\.([0-9]{{1,{places}}}))?")
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        match = self.pattern.fullmatch(data) if isinstance(data, str) else None
        if match:
            value = int(match[1]) * 10**self.places + int((match[2] or "").ljust(self.places, "0"))
            if 0 < value <= self.maximum:
                return value
        raise serializers.ValidationError(
            _("Enter a positive decimal with at most %(places)s decimal places and within range.")
            % {"places": self.places}
        )


class OrderInput(serializers.Serializer):
    requestId = serializers.UUIDField(source="request_id")
    side = serializers.ChoiceField(choices=Order.Side.values)
    kind = serializers.ChoiceField(choices=Order.Kind.values)
    quantity = FixedInput(3, MAX_QUANTITY, source="quantity_millis")
    limitPrice = FixedInput(2, MAX_PRICE, source="limit_price_cents", required=False)

    def validate(self, attrs):
        if (attrs["kind"] == Order.Kind.LIMIT) != ("limit_price_cents" in attrs):
            raise serializers.ValidationError(
                {"limitPrice": _("Provide a price only for limit orders.")}
            )
        return attrs


class FillPageInput(serializers.Serializer):
    before = serializers.IntegerField(min_value=1, max_value=MAX_ID, required=False)


def order_payload(order):
    return {
        "id": str(order.pk),
        "side": order.side,
        "kind": order.kind,
        "status": order.status,
        "quantity": fixed(order.quantity_millis, 3),
        "limitPriceCents": order.limit_price_cents,
    }


def fill_page(account, before=None):
    fills = []
    if account is not None:
        rows = account.fills.select_related("tick").order_by("-pk")
        if before is not None:
            rows = rows.filter(pk__lt=before)
        fills = list(rows[: FILL_PAGE_SIZE + 1])
    return {
        "fills": [
            {
                "id": str(fill.pk),
                "side": fill.side,
                "quantity": fixed(fill.quantity_millis, 3),
                "priceCents": fill.price_cents,
                "fee": fixed(fill.fee_units, 5),
                "reason": fill.reason,
                "tickSequence": fill.tick.sequence,
                "executedAt": fill.executed_at,
            }
            for fill in fills[:FILL_PAGE_SIZE]
        ],
        "nextBefore": str(fills[FILL_PAGE_SIZE - 1].pk) if len(fills) > FILL_PAGE_SIZE else None,
    }


class VerifiedPlayer(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.is_active and user.is_verified


@method_decorator(never_cache, name="dispatch")
class PrivateTradingView(APIView):
    permission_classes = [VerifiedPlayer]
    parser_classes = [JSONParser]

    def handle_exception(self, exc):
        if isinstance(exc, TradingError):
            status, detail = ERRORS[exc.code]
            return Response({"code": exc.code, "detail": _(detail)}, status=status)
        return super().handle_exception(exc)

    def get_tape(self, day):
        try:
            return approved_tape(serializers.DateField().run_validation(day))
        except TradingError as exc:
            if exc.code != "market_closed":
                raise
            raise NotFound(_("Session not found.")) from exc


class TradingSnapshot(PrivateTradingView):
    @transaction.atomic
    def get(self, request, day):
        tape = self.get_tape(day)
        # The balance, open orders and fills must describe the same committed account state.
        account = (
            DailyAccount.objects.select_for_update(of=("self",), no_key=True)
            .filter(
                session__market_session=tape,
                player=request.user,
            )
            .first()
        )
        now = timezone.now()
        market_status = (
            "scheduled" if now < tape.opens_at else "live" if now < tape.closes_at else "closed"
        )
        result = None
        if account and account.closed_at:
            settled = account.result
            result = {
                "pnl": fixed(settled.pnl_units, 5),
                "playerFills": settled.player_fills,
                "automaticFills": settled.automatic_fills,
            }
        return Response(
            {
                "date": tape.date,
                "status": market_status,
                "cash": fixed(account.cash_units if account else STARTING_UNITS, 5),
                "lockedShortProceeds": fixed(account.short_proceeds_units if account else 0, 5),
                "position": fixed(account.position_millis if account else 0, 3),
                "openOrders": [order_payload(order) for order in open_orders(account)]
                if account
                else [],
                "settling": bool(account and market_status == "closed" and not account.closed_at),
                "result": result,
                **fill_page(account),
            }
        )


class TradingFills(PrivateTradingView):
    def get(self, request, day):
        tape = self.get_tape(day)
        page = FillPageInput(data=request.query_params)
        page.is_valid(raise_exception=True)
        account = DailyAccount.objects.filter(
            session__market_session=tape, player=request.user
        ).first()
        return Response(fill_page(account, **page.validated_data))


class TradingWrite(PrivateTradingView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "trading"


class SubmitOrder(TradingWrite):
    def post(self, request, day):
        day = serializers.DateField().run_validation(day)
        data = OrderInput(data=request.data)
        data.is_valid(raise_exception=True)
        order, created = submit_order(request.user.pk, day, OrderRequest(**data.validated_data))
        return Response(order_payload(order), status=201 if created else 200)


class CancelOrder(TradingWrite):
    def post(self, request, day, order_id):
        day = serializers.DateField().run_validation(day)
        if not 0 < order_id <= MAX_ID:
            raise TradingError("order_not_found")
        return Response(order_payload(cancel_order(request.user.pk, day, order_id)))
