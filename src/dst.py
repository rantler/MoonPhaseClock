# Daylight saving time rules for the Moon Clock.
#
# Given the standard (winter) UTC offset and a rule name, works out the offset in effect at any
# moment, so the clock switches between standard and daylight time on its own.
#
# Supported rules:
#   'US' -- 2nd Sunday of March 02:00 local standard time to 1st Sunday of November 02:00 local
#           daylight time (US and Canada)
#   'EU' -- last Sunday of March 01:00 UTC to last Sunday of October 01:00 UTC (EU and UK)
#   None -- no daylight saving time

from ephemeris import _days_from_civil

_DAY = 86400
_HOUR = 3600


def _sunday(year, month, nth):
    """Day of month of the nth Sunday (nth=-1 means the last Sunday of a 31-day month)."""
    if nth < 0:
        weekday = (_days_from_civil(year, month, 31) + 4) % 7  # 0 = Sunday (1970-01-01 was a Thursday)
        return 31 - weekday
    weekday = (_days_from_civil(year, month, 1) + 4) % 7
    return 1 + (7 - weekday) % 7 + 7 * (nth - 1)


def _transitions(year, std_hours, rule):
    """(start, end) of daylight time in UTC epoch seconds, or None when there is no DST."""
    if rule == 'US':
        start = _days_from_civil(year, 3, _sunday(year, 3, 2)) * _DAY + int((2 - std_hours) * _HOUR)
        end = _days_from_civil(year, 11, _sunday(year, 11, 1)) * _DAY + int((1 - std_hours) * _HOUR)
    elif rule == 'EU':
        start = _days_from_civil(year, 3, _sunday(year, 3, -1)) * _DAY + _HOUR
        end = _days_from_civil(year, 10, _sunday(year, 10, -1)) * _DAY + _HOUR
    else:
        return None
    return start, end


def _year(utc_seconds):
    """Calendar year (UTC) of an epoch time, using integer math only."""
    year = 1970 + utc_seconds // (365 * _DAY + _DAY // 4)
    while _days_from_civil(year, 1, 1) * _DAY > utc_seconds:
        year -= 1
    while _days_from_civil(year + 1, 1, 1) * _DAY <= utc_seconds:
        year += 1
    return year


def offset_hours(utc_seconds, std_hours, rule):
    """UTC offset in hours (e.g. -8.0 or -7.0) in effect at the given UTC epoch time."""
    span = _transitions(_year(utc_seconds), std_hours, rule)
    if span and span[0] <= utc_seconds < span[1]:
        return std_hours + 1
    return std_hours


def offset_hours_for_date(year, month, day, std_hours, rule):
    """UTC offset in effect at local noon on the given date."""
    return offset_hours(_days_from_civil(year, month, day) * _DAY + int((12 - std_hours) * _HOUR), std_hours, rule)
