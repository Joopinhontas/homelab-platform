"""When a task runs next. Hours are those of your wall clock."""

import datetime
import re
import zoneinfo

EVERY = ("night", "week", "month")


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name or "Etc/UTC")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo("Etc/UTC")


def valid(every, at):
    return every in EVERY and bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(at)))


def following(every, at, after, tz):
    """The first moment after `after` (seconds), as seconds.

    Every night, on Sunday, or on the first of the month. When clocks change,
    an hour that does not exist moves to the next one, and an hour that exists
    twice counts once.
    """
    hour, minute = (int(part) for part in at.split(":"))
    day = datetime.datetime.fromtimestamp(after, tz).date()
    for _ in range(40):
        fits = every == "night" or (every == "week" and day.weekday() == 6) or (every == "month" and day.day == 1)
        if fits:
            moment = datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz, fold=0).timestamp()
            if moment > after:
                return int(moment)
        day += datetime.timedelta(days=1)
    raise ValueError(every)
