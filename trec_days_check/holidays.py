"""Statutory dates, without weekday observation shifts."""
import calendar
import json
from datetime import date, timedelta
from pathlib import Path

RULES = json.loads(Path(__file__).with_name('holiday_rules.json').read_text(encoding='utf-8'))


def holidays(year, included=True):
    result = {}
    for rule in RULES:
        if rule['included_in_trec_20_19'] != included:
            continue
        month = rule['month']
        kind = rule['rule']
        if kind == 'fixed':
            day = date(year, month, rule['day'])
        elif kind == 'last_weekday':
            day = date(year, month, calendar.monthrange(year, month)[1])
            day -= timedelta(days=(day.weekday() - rule['weekday']) % 7)
        else:
            first = date(year, month, 1)
            day = first + timedelta(days=(rule['weekday'] - first.weekday()) % 7 + 7 * (rule['nth'] - 1))
            if kind == 'day_after_nth_weekday':
                day += timedelta(days=1)
        result[day] = rule
    return result


def description(rule):
    return "{} (Tex. Gov't Code 662.003{})".format(rule['name'], rule['section'])
