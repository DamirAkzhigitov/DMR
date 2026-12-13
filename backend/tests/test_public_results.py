from datetime import date, datetime, time, timedelta
from uuid import uuid4

import pytest
from accounts.models import User
from market.calendar import NEW_YORK
from market.models import MarketSession
from rest_framework.test import APIClient
from trading.engine import OrderRequest, finalize, submit_order
from trading.models import DailyAccount, DailyResult, TradingSession

BOARD = "/api/v1/leaderboard/"
PLAYERS = "/api/v1/players/"
pytestmark = pytest.mark.django_db


def make_session(day, *, first_price=None):
    day = date.fromisoformat(day)
    opens = datetime.combine(day, time(4), NEW_YORK)
    closes = datetime.combine(day, time(20), NEW_YORK)
    tape = MarketSession.objects.create(
        date=day,
        opens_at=opens,
        closes_at=closes,
    )
    if first_price is not None:
        tape.ticks.create(sequence=0, price_cents=first_price)
    MarketSession.objects.filter(pk=tape.pk).update(approved_at=opens - timedelta(seconds=1))
    return TradingSession.objects.create(market_session=tape)


def make_player(handle):
    return User.objects.create_user(f"secret-{handle}@example.test", handle, is_verified=True)


def store_result(session, player, pnl, player_fills=1, automatic_fills=0):
    account = DailyAccount.objects.create(
        session=session,
        player=player,
        closed_at=session.market_session.closes_at,
    )
    return DailyResult.objects.create(
        account=account,
        pnl_units=pnl,
        player_fills=player_fills,
        automatic_fills=automatic_fills,
    )


def finish(session, *, void=False):
    now = session.market_session.closes_at
    finalize(session.pk, now)
    if void:
        TradingSession.objects.filter(pk=session.pk).update(voided_at=now + timedelta(seconds=1))


def test_guest_board_uses_exact_competition_ranks_and_at_least_one_fill():
    client = APIClient()
    session = make_session("2026-12-07")  # Close falls on the 8th in UTC.
    store_result(session, make_player("Zeta"), 123_456, 1, 2)
    store_result(session, make_player("Alpha"), 123_456, 3)
    store_result(session, make_player("Beta"), 123_455, 2, 1)
    store_result(session, make_player("AutoOnly"), -100_000, 0, 1)
    store_result(session, make_player("NoFills"), 999_999, 0, 0)
    finish(session)

    response = client.get(BOARD)
    assert response.status_code == 200
    assert response.json() == {
        "date": "2026-12-07",
        "previousDate": None,
        "nextDate": None,
        "entries": [
            {
                "rank": 1,
                "handle": "Alpha",
                "netPnl": "1.23456",
                "playerFills": 3,
                "automaticFills": 0,
            },
            {
                "rank": 1,
                "handle": "Zeta",
                "netPnl": "1.23456",
                "playerFills": 1,
                "automaticFills": 2,
            },
            {
                "rank": 3,
                "handle": "Beta",
                "netPnl": "1.23455",
                "playerFills": 2,
                "automaticFills": 1,
            },
            {
                "rank": 4,
                "handle": "AutoOnly",
                "netPnl": "-1.00000",
                "playerFills": 0,
                "automaticFills": 1,
            },
        ],
    }


def test_date_navigation_skips_unpublished_sessions_and_distinguishes_empty_results():
    client = APIClient()
    player = make_player("player")
    oldest = make_session("2026-12-01")
    settling = make_session("2026-12-02")
    voided = make_session("2026-12-03")
    newest = make_session("2026-12-04")
    live = make_session("2026-12-07")
    store_result(settling, player, 10)
    store_result(voided, player, 20)
    DailyAccount.objects.create(session=live, player=player)
    finish(voided, void=True)

    assert client.get(BOARD).json() == {
        "date": None,
        "previousDate": None,
        "nextDate": None,
        "entries": [],
    }
    finish(oldest)
    finish(newest)
    assert client.get(BOARD).json() == {
        "date": "2026-12-04",
        "previousDate": "2026-12-01",
        "nextDate": None,
        "entries": [],
    }
    assert client.get(BOARD, {"date": "2026-12-01"}).json() == {
        "date": "2026-12-01",
        "previousDate": None,
        "nextDate": "2026-12-04",
        "entries": [],
    }
    for day in ("2026-12-02", "2026-12-03", "2026-12-05", "2026-12-07"):
        response = client.get(BOARD, {"date": day})
        assert response.status_code == 404
        assert response.json() == {"detail": "No finalized results are available for this date."}
    for day in ("", "20261201", "2026-12-1", "2026-02-30"):
        assert client.get(BOARD, {"date": day}).status_code == 400


def test_profile_totals_use_eligible_days_and_retract_a_voided_result():
    client = APIClient()
    player = make_player("Example_Player")
    another = make_player("Other")
    large = 10**40
    winning = make_session("2026-12-01")
    losing = make_session("2026-12-02")
    flat = make_session("2026-12-03")
    no_fills = make_session("2026-12-04")
    settling = make_session("2026-12-07")
    store_result(winning, player, large + 1, 2, 1)
    store_result(winning, another, 500_000, 7)
    store_result(losing, player, -large, 3, 2)
    store_result(flat, player, 0, 4)
    store_result(no_fills, player, 0, 0)
    store_result(settling, player, 90_000, 5)
    for session in (winning, losing, flat, no_fills):
        finish(session)
    url = f"{PLAYERS}example_player/"
    assert client.get(url).json() == {
        "handle": "Example_Player",
        "daysPlayed": 3,
        "winningDays": 1,
        "losingDays": 1,
        "flatDays": 1,
        "playerTrades": 9,
        "grossGains": f"{10**35}.00001",
        "grossLosses": f"{10**35}.00000",
        "netPnl": "0.00001",
    }

    TradingSession.objects.filter(pk=winning.pk).update(voided_at=settling.market_session.opens_at)
    assert client.get(BOARD, {"date": "2026-12-01"}).status_code == 404
    assert client.get(url).json() == {
        "handle": "Example_Player",
        "daysPlayed": 2,
        "winningDays": 0,
        "losingDays": 1,
        "flatDays": 1,
        "playerTrades": 7,
        "grossGains": "0.00000",
        "grossLosses": f"{10**35}.00000",
        "netPnl": f"-{10**35}.00000",
    }
    assert client.get(f"{PLAYERS}Other/").json() == {
        "handle": "Other",
        "daysPlayed": 0,
        "winningDays": 0,
        "losingDays": 0,
        "flatDays": 0,
        "playerTrades": 0,
        "grossGains": "0.00000",
        "grossLosses": "0.00000",
        "netPnl": "0.00000",
    }
    assert client.get(f"{PLAYERS}unknown/").status_code == 404
    assert client.get(f"{PLAYERS}{player.email}/").status_code == 404


def test_public_endpoints_return_only_allowlisted_fields_even_with_real_private_activity(
    monkeypatch,
):
    guest = APIClient()
    owner = APIClient()
    player = make_player("PrivacyTrader")
    owner.force_login(player)
    completed = make_session("2026-12-04")
    store_result(completed, player, 100_000)
    finish(completed)
    live = make_session("2026-12-07", first_price=10_011).market_session
    monkeypatch.setattr("trading.engine.timezone.now", lambda: live.opens_at)
    seller = make_player("Liquidity")
    submit_order(seller.pk, live.date, OrderRequest(uuid4(), "sell", "limit", 1001, 10_011))
    submit_order(player.pk, live.date, OrderRequest(uuid4(), "buy", "market", 1001))
    submit_order(player.pk, live.date, OrderRequest(uuid4(), "buy", "limit", 777, 9000))

    private_url = f"/api/v1/trading/{live.date}/"
    private = owner.get(private_url).json()
    assert private["fills"][0]["quantity"] == "1.001"
    assert private["openOrders"][0]["quantity"] == "0.777"
    assert private["position"] == "1.001"
    assert private["cash"] != "10000.00000"
    assert guest.get(private_url).status_code == 403
    assert guest.get(f"{private_url}fills/").status_code == 403

    profile_url = f"{PLAYERS}{player.handle}/"
    for client in (guest, owner):
        leaderboard = client.get(BOARD)
        profile = client.get(profile_url)
        assert leaderboard.status_code == profile.status_code == 200
        assert set(leaderboard.json()) == {"date", "previousDate", "nextDate", "entries"}
        assert [set(entry) for entry in leaderboard.json()["entries"]] == [
            {"rank", "handle", "netPnl", "playerFills", "automaticFills"},
        ]
        assert set(profile.json()) == {
            "handle",
            "daysPlayed",
            "winningDays",
            "losingDays",
            "flatDays",
            "playerTrades",
            "grossGains",
            "grossLosses",
            "netPnl",
        }
        for response in (leaderboard, profile):
            assert "no-store" in response["Cache-Control"]
            for secret in (player.email, private["cash"], private["position"], "0.777"):
                assert secret.encode() not in response.content
        assert client.post(BOARD, {}, format="json").status_code == 405
        assert client.post(profile_url, {}, format="json").status_code == 405
