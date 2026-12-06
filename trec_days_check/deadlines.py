"""Calendar-day calculations for paragraph 5."""
from datetime import timedelta
from .holidays import holidays, description


def reasons(day):
    result = []
    if day.weekday() >= 5:
        result.append(day.strftime('%A'))
    holiday = holidays(day.year).get(day)
    if holiday:
        result.append(description(holiday))
    return result


def money_day(effective, days):
    raw = effective + timedelta(days=days)
    final = raw
    skipped = []
    while reasons(final):
        skipped.append((final, reasons(final)))
        final += timedelta(days=1)
    return raw, final, skipped
