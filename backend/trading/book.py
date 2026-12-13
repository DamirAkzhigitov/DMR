"""Price-time planning for one incoming order. Callers apply the result."""

from dataclasses import dataclass, replace
from datetime import datetime

from .accounting import FEE_UNITS, Balance, can_execute

BUY = "buy"
SELL = "sell"


@dataclass
class RestingOrder:
    pk: int
    account_id: int
    side: str
    limit_price_cents: int
    remaining_millis: int
    accepted_at: datetime
    reserved_units: int
    reserved_close_millis: int


@dataclass(frozen=True)
class PlannedPrint:
    maker_order_id: int
    maker_account_id: int
    quantity_millis: int
    price_cents: int


def consume_resting(order, quantity: int, closing: int) -> None:
    """Shrink a maker after a print. Fully consumed orders keep zero reserves."""
    order.remaining_millis -= quantity
    if order.remaining_millis <= 0:
        order.remaining_millis = 0
        order.reserved_close_millis = 0
        order.reserved_units = 0
        return
    order.reserved_close_millis = min(
        order.remaining_millis, max(0, order.reserved_close_millis - closing)
    )
    opening_left = order.remaining_millis - order.reserved_close_millis
    order.reserved_units = opening_left * order.limit_price_cents + FEE_UNITS if opening_left else 0


def _execute(balance: Balance, side: str, quantity: int, price: int, pending: list[RestingOrder]):
    updated, closing, opening = balance.quote(side, quantity, price)
    if not can_execute(updated, price, opening, pending):
        return None
    return updated, closing


def plan_match(
    taker_account_id: int,
    taker_side: str,
    taker_quantity: int,
    taker_limit: int | None,
    taker_balance: Balance,
    taker_orders: list[RestingOrder],
    book: list[RestingOrder],
    balances: dict[int, Balance],
) -> tuple[PlannedPrint, ...]:
    """Return prints that cover the aggressor, or nothing when they cannot.

    A maker who cannot trade the slice is left untouched. The aggressor is never
    partially planned: a shortfall discards every print.
    """
    copies = [replace(order) for order in book if order.remaining_millis > 0]
    if taker_side == BUY:
        ordered = sorted(
            copies, key=lambda order: (order.limit_price_cents, order.accepted_at, order.pk)
        )
        opposite = SELL
    else:
        ordered = sorted(
            copies, key=lambda order: (-order.limit_price_cents, order.accepted_at, order.pk)
        )
        opposite = BUY
    by_account: dict[int, list[RestingOrder]] = {}
    for order in ordered:
        by_account.setdefault(order.account_id, []).append(order)
    balances = dict(balances)
    taker_pending = [order for order in taker_orders if order.remaining_millis > 0]
    prints: list[PlannedPrint] = []
    need = taker_quantity
    balance = taker_balance
    for maker in ordered:
        if need == 0:
            break
        if maker.account_id == taker_account_id or maker.side != opposite:
            continue
        if maker.remaining_millis <= 0:
            continue
        price = maker.limit_price_cents
        if taker_limit is not None and (
            (taker_side == BUY and price > taker_limit)
            or (taker_side == SELL and price < taker_limit)
        ):
            break
        desired = min(need, maker.remaining_millis)
        maker_balance = balances.get(maker.account_id)
        if maker_balance is None:
            continue
        others = [
            order
            for order in by_account[maker.account_id]
            if order.pk != maker.pk and order.remaining_millis > 0
        ]
        maker_result = _execute(maker_balance, maker.side, desired, price, others)
        if maker_result is None:
            continue
        taker_result = _execute(balance, taker_side, desired, price, taker_pending)
        if taker_result is None:
            continue
        maker_next, closing = maker_result
        balance = taker_result[0]
        balances[maker.account_id] = maker_next
        consume_resting(maker, desired, closing)
        prints.append(PlannedPrint(maker.pk, maker.account_id, desired, price))
        need -= desired
    if need != 0:
        return ()
    return tuple(prints)
