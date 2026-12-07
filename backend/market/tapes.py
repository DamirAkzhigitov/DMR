import hmac
import secrets
from datetime import date
from hashlib import sha256
from struct import pack

from django.db import transaction
from django.utils import timezone

from .calendar import CalendarUnavailable, session_hours
from .models import MarketSession, Tick

GENERATOR_VERSION = "synthetic-v1"


class TapeError(ValueError):
    pass


def synthetic_prices(seed: str, count: int):
    key = bytes.fromhex(seed)
    price = 10_000
    target = price
    for sequence in range(count):
        yield price
        entropy = hmac.digest(key, pack(">I", sequence), "sha256")
        if sequence % 300 == 0:
            target = max(7_000, min(13_000, target + entropy[0] - 128))
        change = int.from_bytes(entropy[1:3]) % 41 - 20
        price = max(1, price + change + (target - price) // 120)


@transaction.atomic
def generate_tape(day: date) -> bool:
    hours = session_hours(day)
    if hours is None:
        return False
    seed = secrets.token_hex(32)
    session, created = MarketSession.objects.get_or_create(
        date=day,
        defaults={
            "opens_at": hours.opens_at,
            "closes_at": hours.closes_at,
            "seed": seed,
            "generator_version": GENERATOR_VERSION,
        },
    )
    if not created:
        return False

    digest = sha256()
    ticks = []
    for sequence, price in enumerate(synthetic_prices(seed, hours.tick_count)):
        digest.update(pack(">II", sequence, price))
        ticks.append(Tick(session=session, sequence=sequence, price_cents=price))
    Tick.objects.bulk_create(ticks, batch_size=2000)
    session.checksum = digest.hexdigest()
    session.save(update_fields=("checksum",))
    return True


@transaction.atomic
def approve_tape(session_id: int) -> MarketSession:
    session = MarketSession.objects.select_for_update().get(pk=session_id)
    if session.approved_at is not None:
        raise TapeError("Tape is already approved.")
    try:
        hours = session_hours(session.date)
    except CalendarUnavailable as error:
        raise TapeError(str(error)) from error
    if hours is None or (session.opens_at, session.closes_at) != (hours.opens_at, hours.closes_at):
        raise TapeError("Tape does not match the reviewed exchange schedule.")
    if timezone.now() >= session.opens_at:
        raise TapeError("The approval deadline has passed. The session must be skipped.")

    digest = sha256()
    count = 0
    ticks = session.ticks.order_by("sequence").values_list("sequence", "price_cents")
    for sequence, price in ticks.iterator(chunk_size=4000):
        if sequence != count or price <= 0:
            raise TapeError("Tape must contain consecutive, positive ticks starting at sequence 0.")
        digest.update(pack(">II", sequence, price))
        count += 1
    if count != hours.tick_count or digest.hexdigest() != session.checksum:
        raise TapeError("Tape length or checksum does not match the generated session.")

    session.approved_at = timezone.now()
    if session.approved_at >= session.opens_at:
        raise TapeError("The approval deadline passed during validation.")
    session.save(update_fields=("approved_at",))
    return session
