import re
from datetime import date

from accounts.models import User
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Lower
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .accounting import fixed
from .models import DailyResult, TradingSession

SESSION_DATE = "market_session__date"
PUBLIC_HANDLE = re.compile(r"[A-Za-z0-9_]{3,24}")
ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(raw):
    try:
        if ISO_DAY.fullmatch(raw):
            return date.fromisoformat(raw)
    except ValueError:
        pass
    raise ValidationError({"detail": "Use a session date in YYYY-MM-DD format."})


def published_sessions():
    return TradingSession.objects.filter(finalized_at__isnull=False, voided_at__isnull=True)


def published_results():
    return DailyResult.objects.eligible().filter(account__session__in=published_sessions())


@method_decorator(never_cache, name="dispatch")
class PublicResultsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]


class Leaderboard(PublicResultsView):
    def get(self, request):
        raw = request.query_params.get("date")
        sessions = published_sessions()
        selected = sessions if raw is None else sessions.filter(market_session__date=parse_day(raw))

        previous = sessions.filter(market_session__date__lt=OuterRef(SESSION_DATE))
        following = sessions.filter(market_session__date__gt=OuterRef(SESSION_DATE))
        session = (
            selected.order_by(f"-{SESSION_DATE}")
            .values_list(SESSION_DATE)
            .annotate(
                previous=Subquery(previous.order_by(f"-{SESSION_DATE}").values(SESSION_DATE)[:1]),
                following=Subquery(following.order_by(SESSION_DATE).values(SESSION_DATE)[:1]),
            )
            .first()
        )
        if session is None:
            if raw is not None:
                raise NotFound("No finalized results are available for this date.")
            return Response({"date": None, "previousDate": None, "nextDate": None, "entries": []})

        day, previous_day, next_day = session
        results = (
            published_results()
            .filter(account__session__market_session__date=day, rank__isnull=False)
            .order_by("rank", "account__player__handle")
            .values_list(
                "rank", "account__player__handle", "pnl_units", "player_fills", "automatic_fills"
            )
        )
        return Response(
            {
                "date": day,
                "previousDate": previous_day,
                "nextDate": next_day,
                "entries": [
                    {
                        "rank": rank,
                        "handle": handle,
                        "netPnl": fixed(pnl, 5),
                        "playerFills": player_fills,
                        "automaticFills": automatic_fills,
                    }
                    for rank, handle, pnl, player_fills, automatic_fills in results
                ],
            }
        )


class PlayerProfile(PublicResultsView):
    def get(self, request, handle):
        player = None
        if PUBLIC_HANDLE.fullmatch(handle):
            player = (
                User.objects.alias(handle_key=Lower("handle"))
                .filter(handle_key=handle.lower())
                .values_list("pk", "handle")
                .first()
            )
        if player is None:
            raise NotFound("Player not found.")

        player_id, public_handle = player
        winning = Q(pnl_units__gt=0)
        losing = Q(pnl_units__lt=0)
        stats = (
            published_results()
            .filter(account__player_id=player_id)
            .aggregate(
                days=Count("pk"),
                wins=Count("pk", filter=winning),
                losses=Count("pk", filter=losing),
                flats=Count("pk", filter=Q(pnl_units=0)),
                trades=Sum("player_fills", default=0),
                gains=Sum("pnl_units", filter=winning, default=0),
                losses_total=Sum("pnl_units", filter=losing, default=0),
            )
        )
        gains, losses = int(stats["gains"]), abs(int(stats["losses_total"]))
        return Response(
            {
                "handle": public_handle,
                "daysPlayed": stats["days"],
                "winningDays": stats["wins"],
                "losingDays": stats["losses"],
                "flatDays": stats["flats"],
                "playerTrades": stats["trades"],
                "grossGains": fixed(gains, 5),
                "grossLosses": fixed(losses, 5),
                "netPnl": fixed(gains - losses, 5),
            }
        )
