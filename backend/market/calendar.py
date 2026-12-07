from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
SECOND = timedelta(seconds=1)

# Reviewed from https://www.nyse.com/markets/hours-calendars on 2026-12-07.
# Do not extrapolate beyond the published calendar.
HOLIDAYS = {
    2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
    2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
    2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
}
EARLY_CLOSES = {
    2026: "11-27 12-24",
    2027: "11-26",
    2028: "07-03 11-24",
}


class CalendarUnavailable(ValueError):
    pass


@dataclass(frozen=True)
class Hours:
    opens_at: datetime
    closes_at: datetime

    @property
    def tick_count(self) -> int:
        return (self.closes_at - self.opens_at) // SECOND


def session_hours(day: date) -> Hours | None:
    if day.year not in HOLIDAYS:
        raise CalendarUnavailable(f"No reviewed NYSE Arca calendar for {day.year}.")
    month_day = day.strftime("%m-%d")
    if day.weekday() >= 5 or month_day in HOLIDAYS[day.year].split():
        return None
    close_hour = 17 if month_day in EARLY_CLOSES[day.year].split() else 20
    return Hours(
        datetime.combine(day, time(4), NEW_YORK).astimezone(UTC),
        datetime.combine(day, time(close_hour), NEW_YORK).astimezone(UTC),
    )
