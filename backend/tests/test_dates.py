from datetime import date

import pytest
from pyluach import dates as hdates
from pyluach import hebrewcal

from app.dates import (
    DueReminder,
    EventDate,
    due_reminders,
    next_occurrence,
    validate_event_date,
    years_since,
)
from app.models import CalendarType, HebrewMonth

G = CalendarType.GREGORIAN
H = CalendarType.HEBREW


def hebrew_to_greg(year: int, pyluach_month: int, day: int) -> date:
    return hdates.HebrewDate(year, pyluach_month, day).to_pydate()


def month_length(year: int, pyluach_month: int) -> int:
    return sum(1 for _ in hebrewcal.Month(year, pyluach_month).iterdates())


# ---------------------------------------------------------------- Gregorian


class TestGregorian:
    def test_later_this_year(self):
        assert next_occurrence(EventDate(G, 10, 3), date(2027, 1, 1)) == date(2027, 3, 10)

    def test_already_passed_moves_to_next_year(self):
        assert next_occurrence(EventDate(G, 10, 3), date(2027, 6, 1)) == date(2028, 3, 10)

    def test_today_counts(self):
        assert next_occurrence(EventDate(G, 10, 3), date(2027, 3, 10)) == date(2027, 3, 10)

    def test_feb_29_in_non_leap_year_is_feb_28(self):
        assert next_occurrence(EventDate(G, 29, 2), date(2027, 1, 1)) == date(2027, 2, 28)

    def test_feb_29_in_leap_year(self):
        assert next_occurrence(EventDate(G, 29, 2), date(2028, 1, 1)) == date(2028, 2, 29)


# ---------------------------------------------------------------- Hebrew


class TestHebrew:
    def test_regular_month(self):
        # 1 Tishrei 5787 = Rosh Hashana, Sept 12, 2026
        event = EventDate(H, 1, HebrewMonth.TISHREI)
        assert next_occurrence(event, date(2026, 6, 1)) == date(2026, 9, 12)

    def test_already_passed_moves_to_next_hebrew_year(self):
        event = EventDate(H, 1, HebrewMonth.TISHREI)
        assert next_occurrence(event, date(2026, 9, 13)) == hebrew_to_greg(5788, 7, 1)

    def test_adar_in_regular_year(self):
        # 14 Adar 5785 = Purim, March 14, 2025
        event = EventDate(H, 14, HebrewMonth.ADAR)
        assert next_occurrence(event, date(2025, 1, 1)) == date(2025, 3, 14)

    def test_adar_in_leap_year_is_adar_ii(self):
        # 14 Adar II 5784 = Purim, March 24, 2024
        event = EventDate(H, 14, HebrewMonth.ADAR)
        assert next_occurrence(event, date(2024, 1, 1)) == date(2024, 3, 24)

    def test_adar_ii_in_leap_year(self):
        event = EventDate(H, 14, HebrewMonth.ADAR_II)
        assert next_occurrence(event, date(2024, 1, 1)) == date(2024, 3, 24)

    def test_adar_ii_in_regular_year_is_adar(self):
        event = EventDate(H, 14, HebrewMonth.ADAR_II)
        assert next_occurrence(event, date(2025, 1, 1)) == date(2025, 3, 14)

    def test_adar_i_in_leap_year(self):
        # 14 Adar I 5784 = Purim Katan, Feb 23, 2024
        event = EventDate(H, 14, HebrewMonth.ADAR_I)
        assert next_occurrence(event, date(2024, 1, 1)) == date(2024, 2, 23)

    def test_adar_i_in_regular_year_is_adar(self):
        event = EventDate(H, 14, HebrewMonth.ADAR_I)
        assert next_occurrence(event, date(2025, 1, 1)) == date(2025, 3, 14)

    def test_30_adar_i_in_regular_year_is_30_shevat(self):
        event = EventDate(H, 30, HebrewMonth.ADAR_I)
        assert next_occurrence(event, date(2025, 1, 1)) == hebrew_to_greg(5785, 11, 30)

    def test_30_cheshvan_when_cheshvan_is_short(self):
        # Cheshvan 5786 has 29 days -> 1 Kislev 5786
        assert month_length(5786, 8) == 29
        event = EventDate(H, 30, HebrewMonth.CHESHVAN)
        assert next_occurrence(event, date(2025, 9, 23)) == hebrew_to_greg(5786, 9, 1)

    def test_30_cheshvan_when_cheshvan_is_long(self):
        assert month_length(5787, 8) == 30
        event = EventDate(H, 30, HebrewMonth.CHESHVAN)
        assert next_occurrence(event, date(2026, 9, 12)) == hebrew_to_greg(5787, 8, 30)

    def test_30_kislev_when_kislev_is_short(self):
        year = next(y for y in range(5780, 5800) if month_length(y, 9) == 29)
        event = EventDate(H, 30, HebrewMonth.KISLEV)
        rosh_hashana = hebrew_to_greg(year, 7, 1)
        assert next_occurrence(event, rosh_hashana) == hebrew_to_greg(year, 10, 1)


# ---------------------------------------------------------------- years


class TestYearsSince:
    def test_gregorian_age(self):
        event = EventDate(G, 10, 3, 1997)
        assert years_since(event, date(2027, 3, 10)) == 30

    def test_hebrew_age(self):
        event = EventDate(H, 14, HebrewMonth.ADAR, 5757)
        occurrence = next_occurrence(event, date(2027, 1, 1))  # in 5787
        assert years_since(event, occurrence) == 30

    def test_no_year(self):
        assert years_since(EventDate(G, 10, 3), date(2027, 3, 10)) is None

    def test_not_after_original_date(self):
        assert years_since(EventDate(G, 10, 3, 2027), date(2027, 3, 10)) is None


# ---------------------------------------------------------------- reminders


class TestDueReminders:
    event = EventDate(G, 10, 1, 1997)

    @pytest.mark.parametrize(
        ("today", "expected_days"),
        [
            (date(2027, 1, 3), [7]),
            (date(2027, 1, 9), [1]),
            (date(2027, 1, 10), [0]),
            (date(2027, 1, 5), []),
        ],
    )
    def test_which_rule_is_due(self, today, expected_days):
        due = due_reminders(self.event, [0, 1, 7], today)
        assert [reminder.days_before for reminder in due] == expected_days

    def test_includes_occurrence_and_age(self):
        due = due_reminders(self.event, [7], date(2027, 1, 3))
        assert due == [DueReminder(days_before=7, occurrence_date=date(2027, 1, 10), years=30)]

    def test_across_new_year(self):
        event = EventDate(G, 2, 1)
        due = due_reminders(event, [7], date(2026, 12, 26))
        assert due == [DueReminder(days_before=7, occurrence_date=date(2027, 1, 2), years=None)]

    def test_hebrew_event(self):
        event = EventDate(H, 14, HebrewMonth.ADAR)
        due = due_reminders(event, [1], date(2025, 3, 13))
        assert [reminder.occurrence_date for reminder in due] == [date(2025, 3, 14)]


# ---------------------------------------------------------------- validation


class TestValidation:
    @pytest.mark.parametrize(
        "event",
        [
            EventDate(G, 29, 2),
            EventDate(G, 29, 2, 2024),
            EventDate(G, 31, 12, 1990),
            EventDate(H, 30, HebrewMonth.CHESHVAN),
            EventDate(H, 14, HebrewMonth.ADAR, 5785),
            EventDate(H, 14, HebrewMonth.ADAR_II, 5784),
            EventDate(H, 30, HebrewMonth.ADAR_I, 5784),
        ],
    )
    def test_valid(self, event):
        validate_event_date(event)

    @pytest.mark.parametrize(
        "event",
        [
            EventDate(G, 30, 2),
            EventDate(G, 29, 2, 2023),
            EventDate(G, 1, 13),
            EventDate(H, 30, HebrewMonth.IYAR),
            EventDate(H, 30, HebrewMonth.ADAR),
            EventDate(H, 1, 15),
            EventDate(H, 14, HebrewMonth.ADAR, 5784),  # leap year: must pick Adar I or II
            EventDate(H, 14, HebrewMonth.ADAR_II, 5785),  # regular year: no Adar II
            EventDate(H, 30, HebrewMonth.CHESHVAN, 5786),  # Cheshvan 5786 has 29 days
        ],
    )
    def test_invalid(self, event):
        with pytest.raises(ValueError):
            validate_event_date(event)
