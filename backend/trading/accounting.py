from dataclasses import dataclass

from .models import FEE_UNITS, MAX_QUANTITY, DailyAccount, Order


def fixed(value, places):
    whole, fraction = divmod(abs(int(value)), 10**places)
    return f"{'-' if value < 0 else ''}{whole}.{fraction:0{places}d}"


@dataclass(frozen=True)
class Balance:
    cash: int
    locked: int
    position: int

    @classmethod
    def from_account(cls, account: DailyAccount):
        return cls(
            int(account.cash_units), int(account.short_proceeds_units), account.position_millis
        )

    def buying_power(self, price: int) -> int:
        liability = max(0, -self.position) * price
        return min(self.cash, self.cash + self.locked - 2 * liability)

    def margin_breached(self, price: int) -> bool:
        return self.position < 0 and self.cash + self.locked < -2 * self.position * price

    def quote(self, side: str, quantity: int, price: int):
        """Price is in cents, size in millishares; their product is 1/100,000 credit."""
        signed = quantity if side == Order.Side.BUY else -quantity
        closing = min(abs(self.position), quantity) if self.position * signed < 0 else 0
        opening = quantity - closing
        cash, locked = self.cash - FEE_UNITS, self.locked
        if signed > 0:
            if closing:
                # Round released proceeds down on partial covers; release the remainder on exit.
                released = locked * closing // -self.position
                locked -= released
                cash += released
            cash -= quantity * price
        else:
            cash += closing * price
            locked += opening * price
        return Balance(cash, locked, self.position + signed), closing, opening


def preserves_reservations(balance: Balance, pending: list[Order]) -> bool:
    reserved_long = sum(o.reserved_close_millis for o in pending if o.side == Order.Side.SELL)
    reserved_short = sum(o.reserved_close_millis for o in pending if o.side == Order.Side.BUY)
    return max(balance.position, 0) >= reserved_long and max(-balance.position, 0) >= reserved_short


def reserved_cash(pending: list[Order]) -> int:
    return sum(int(o.reserved_units) for o in pending)


def can_execute(balance: Balance, price: int, opening: int, pending: list[Order]) -> bool:
    return (
        abs(balance.position) <= MAX_QUANTITY
        and preserves_reservations(balance, pending)
        and (not opening or balance.buying_power(price) >= reserved_cash(pending))
    )
