"""Date engine: when does an event fall, how many years, and which reminders are due.

An event date is a day + month (+ optional year), in the Gregorian or the Hebrew
calendar. Hebrew month numbers follow app.models.HebrewMonth
(12 = Adar of a regular year, 13 = Adar II, 14 = Adar I).

Rules for dates that do not exist every year:
- Gregorian Feb 29, in a non-leap year -> Feb 28 (the reminder comes early rather than late).
- Hebrew Adar (from a regular year), in a leap year -> Adar II.
- Hebrew Adar II, in a regular year -> Adar.
- Hebrew Adar I, in a regular year -> Adar. Day 30 of Adar I -> 30 Shevat
  (both are the first day of Rosh Chodesh Adar).
- Hebrew 30 Cheshvan / 30 Kislev, in a year where that month has 29 days
  -> the 1st of the next month (1 Kislev / 1 Tevet).
"""

import calendar as gregorian_calendar
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from pyluach import dates as hdates
from pyluach import hebrewcal

from app.models import CalendarType, HebrewMonth

# pyluach numbering: 12 = Adar (regular year) or Adar I (leap year), 13 = Adar II
_PYLUACH_ADAR_OR_ADAR_I = 12
_PYLUACH_ADAR_II = 13

# Hebrew months that always have 29 days
_ALWAYS_29_DAYS = {
    HebrewMonth.IYAR,
    HebrewMonth.TAMMUZ,
    HebrewMonth.ELUL,
    HebrewMonth.TEVET,
    HebrewMonth.ADAR,
    HebrewMonth.ADAR_II,
}


@dataclass(frozen=True)
class EventDate:
    calendar: CalendarType
    day: int
    month: int
    year: int | None = None


@dataclass(frozen=True)
class DueReminder:
    days_before: int
    occurrence_date: date
    years: int | None


# ---------------------------------------------------------------- validation


def validate_event_date(event_date: EventDate) -> None:
    """Raise ValueError if the date is not a real date in its calendar."""
    if event_date.calendar == CalendarType.GREGORIAN:
        _validate_gregorian(event_date)
    else:
        _validate_hebrew(event_date)


def _validate_gregorian(event_date: EventDate) -> None:
    day, month, year = event_date.day, event_date.month, event_date.year
    if not 1 <= month <= 12:
        raise ValueError("Gregorian month must be between 1 and 12")
    # Without a year, allow Feb 29 (check against a leap year)
    check_year = year if year is not None else 2000
    if not 1 <= day <= gregorian_calendar.monthrange(check_year, month)[1]:
        raise ValueError(f"Day {day} does not exist in month {month}" + (f" of {year}" if year else ""))


def _validate_hebrew(event_date: EventDate) -> None:
    day, month, year = event_date.day, event_date.month, event_date.year
    if not 1 <= month <= 14:
        raise ValueError("Hebrew month must be between 1 and 14")
    if not 1 <= day <= 30:
        raise ValueError("Hebrew day must be between 1 and 30")
    if day == 30 and month in _ALWAYS_29_DAYS:
        raise ValueError("This Hebrew month has only 29 days")
    if year is None:
        return

    leap = _is_leap(year)
    if month == HebrewMonth.ADAR and leap:
        raise ValueError(f"{year} is a leap year: choose Adar I or Adar II")
    if month in (HebrewMonth.ADAR_I, HebrewMonth.ADAR_II) and not leap:
        raise ValueError(f"{year} is not a leap year: choose Adar")
    try:
        hdates.HebrewDate(year, _to_pyluach_month(month), day)
    except ValueError as error:
        raise ValueError(f"Day {day} does not exist in this month in {year}") from error


# ---------------------------------------------------------------- occurrences


def next_occurrence(event_date: EventDate, on_or_after: date) -> date:
    """The first Gregorian date, on or after the given date, on which the event falls."""
    if event_date.calendar == CalendarType.GREGORIAN:
        for year in (on_or_after.year, on_or_after.year + 1):
            occurrence = _gregorian_occurrence(event_date, year)
            if occurrence >= on_or_after:
                return occurrence
    else:
        hebrew_year = hdates.HebrewDate.from_pydate(on_or_after).year
        for year in (hebrew_year, hebrew_year + 1):
            occurrence = _hebrew_occurrence(event_date, year).to_pydate()
            if occurrence >= on_or_after:
                return occurrence
    raise AssertionError("unreachable: an event occurs at least once a year")


def years_since(event_date: EventDate, occurrence: date) -> int | None:
    """How many years the event marks on this occurrence (age, years married...).

    None when the year is unknown, or when the occurrence is not after the original date.
    """
    if event_date.year is None:
        return None
    if event_date.calendar == CalendarType.GREGORIAN:
        years = occurrence.year - event_date.year
    else:
        years = hdates.HebrewDate.from_pydate(occurrence).year - event_date.year
    return years if years >= 1 else None


def due_reminders(event_date: EventDate, days_before: list[int], today: date) -> list[DueReminder]:
    """The reminders that should be sent today, for each 'days before' rule."""
    due = []
    for days in sorted(set(days_before)):
        target = today + timedelta(days=days)
        if next_occurrence(event_date, target) == target:
            due.append(DueReminder(days, target, years_since(event_date, target)))
    return due


# ---------------------------------------------------------------- helpers


def _gregorian_occurrence(event_date: EventDate, year: int) -> date:
    if event_date.month == 2 and event_date.day == 29 and not gregorian_calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, event_date.month, event_date.day)


def _hebrew_occurrence(event_date: EventDate, year: int) -> hdates.HebrewDate:
    leap = _is_leap(year)
    month = _to_pyluach_month(_month_for_year(event_date.month, leap))
    day = event_date.day

    if day <= _month_length(year, month):
        return hdates.HebrewDate(year, month, day)

    # Day 30 in a month that has only 29 days this year
    if event_date.month == HebrewMonth.ADAR_I:
        return hdates.HebrewDate(year, HebrewMonth.SHEVAT, 30)
    return hdates.HebrewDate(year, month, 29) + 1


def _month_for_year(month: int, leap: bool) -> int:
    """Which of our month numbers the event falls in, in a leap or regular year."""
    if month == HebrewMonth.ADAR:
        return HebrewMonth.ADAR_II if leap else HebrewMonth.ADAR
    if month == HebrewMonth.ADAR_II:
        return HebrewMonth.ADAR_II if leap else HebrewMonth.ADAR
    if month == HebrewMonth.ADAR_I:
        return HebrewMonth.ADAR_I if leap else HebrewMonth.ADAR
    return month


def _to_pyluach_month(month: int) -> int:
    if month == HebrewMonth.ADAR_II:
        return _PYLUACH_ADAR_II
    if month in (HebrewMonth.ADAR, HebrewMonth.ADAR_I):
        return _PYLUACH_ADAR_OR_ADAR_I
    return month


@lru_cache(maxsize=512)
def _is_leap(year: int) -> bool:
    return hebrewcal.Year(year).leap


@lru_cache(maxsize=2048)
def _month_length(year: int, pyluach_month: int) -> int:
    return sum(1 for _ in hebrewcal.Month(year, pyluach_month).iterdates())
