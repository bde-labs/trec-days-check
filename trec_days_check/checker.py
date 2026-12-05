"""Validate inputs and calculate findings."""
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from .deadlines import money_day, reasons
from .holidays import holidays, description


class InputError(ValueError):
    pass


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InputError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def load(text):
    try:
        data = json.loads(text, object_pairs_hook=pairs, parse_constant=lambda x: (_ for _ in ()).throw(InputError('invalid JSON constant: ' + x)))
    except (ValueError, RecursionError) as exc:
        raise InputError(str(exc)) from exc
    validate(data)
    return data


def require(condition, message):
    if not condition:
        raise InputError(message)


def parse_date(value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value) is not None, 'invalid date')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise InputError('invalid date: ' + value) from exc


def days(value):
    require(type(value) is int and 0 <= value <= 36500, 'invalid day count')


def single_line(value):
    return (isinstance(value, str) and bool(value.strip()) and value == value.strip()
            and '\n' not in value and '\r' not in value
            and not any('\ud800' <= char <= '\udfff' for char in value))


def validate(data):
    require(isinstance(data, dict) and set(data) == {'contracts'} and isinstance(data['contracts'], list), 'expected object with contracts list')
    ids = set()
    allowed = {'id', 'form', 'effective_date', 'time_zone', 'earnest_money_days', 'additional_earnest_money_days', 'option_days', 'option_fee_amount', 'other_deadlines', 'events', 'stated'}
    for c in data['contracts']:
        require(isinstance(c, dict) and set(c) <= allowed, 'invalid contract keys')
        ident = c.get('id')
        require(isinstance(ident, str) and re.fullmatch(r'[A-Za-z0-9._-]+', ident) is not None and ident not in ids, 'invalid or duplicate id')
        ids.add(ident)
        effective = parse_date(c.get('effective_date'))
        require(1900 <= effective.year <= 9800, 'effective date year out of range')
        if 'form' in c:
            require(single_line(c['form']), 'invalid form')
        if 'time_zone' in c:
            require(c['time_zone'] in ('CT', 'MT'), 'invalid time zone')
        for key in ('earnest_money_days', 'additional_earnest_money_days', 'option_days'):
            if key in c and not (key == 'option_days' and c[key] is None):
                days(c[key])
        if 'option_fee_amount' in c:
            val = c['option_fee_amount']
            require(isinstance(val, str) and re.fullmatch(r'\$?[0-9]+(?:\.[0-9]{1,2})?', val) is not None, 'invalid option fee amount')
        others = c.get('other_deadlines', [])
        require(isinstance(others, list), 'invalid other deadlines')
        for item in others:
            require(isinstance(item, dict) and set(item) == {'name', 'days'} and single_line(item['name']), 'invalid other deadline')
            days(item['days'])
        events = c.get('events', [])
        require(isinstance(events, list), 'invalid events')
        for event in events:
            require(isinstance(event, dict) and set(event) <= {'type', 'on', 'at'} and event.get('type') in ('earnest_money_delivered', 'option_fee_delivered', 'additional_earnest_money_delivered', 'termination_notice') and 'on' in event, 'invalid event')
            parse_date(event['on'])
            if event['type'] == 'termination_notice':
                require('at' in event, 'termination notice requires time')
            if 'at' in event:
                at = event['at']
                require(isinstance(at, str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', at) is not None, 'invalid event time')
        stated = c.get('stated', {})
        require(isinstance(stated, dict) and set(stated) <= {'earnest_money_last_day', 'option_last_day'}, 'invalid stated dates')
        for value in stated.values():
            parse_date(value)


def fmt(day):
    return day.isoformat() + ' (' + day.strftime('%A') + ')'


def evaluate(c, filename):
    effective = parse_date(c['effective_date'])
    raw, final, skipped = money_day(effective, c.get('earnest_money_days', 3))
    additional = money_day(effective, c['additional_earnest_money_days']) if 'additional_earnest_money_days' in c else None
    option = effective + timedelta(days=c['option_days']) if c.get('option_days') else None
    others = [(item['name'], effective + timedelta(days=item['days'])) for item in c.get('other_deadlines', [])]
    all_dates = [raw, final] + ([additional[0], additional[1]] if additional else []) + ([option] if option else []) + [d for _, d in others]
    years = sorted({effective.year, *(d.year for d in all_dates)})
    by_year = {str(y): [d.isoformat() for d in sorted(holidays(y))] for y in years}
    findings = []
    def emit(check, severity, message):
        findings.append({'file': filename, 'contract_id': c['id'], 'check': check, 'severity': severity, 'message': message})
    form = c.get('form', '20-19')
    if form != '20-19':
        emit('form', 'info', 'Only TREC form 20-19 (effective 07/01/2026) is encoded; computed using that rule.')
    for year in years:
        emit('holidays', 'info', 'Computed {} Legal Holidays: {}'.format(year, ', '.join(by_year[str(year)])))
    for day in sorted(set(all_dates)):
        excluded = holidays(day.year, False).get(day)
        if excluded and day not in holidays(day.year):
            emit('holidays', 'info', '{}: {} is not a TREC 20-19 Legal Holiday.'.format(day, description(excluded)))
    def moved(label, result):
        start, end, skips = result
        if skips:
            emit('money-day', 'info', '{} computed from {} to {}; skipped {}.'.format(label, start, end, ', '.join('{} ({})'.format(d, ', '.join(why)) for d, why in skips)))
    moved('Earnest money', (raw, final, skipped))
    if additional:
        moved('Additional earnest money', additional)
    stated = c.get('stated', {})
    if 'earnest_money_last_day' in stated and parse_date(stated['earnest_money_last_day']) != final:
        emit('money-day', 'error', 'Stated earnest money day {} differs from computed {}; not legal advice.'.format(fmt(parse_date(stated['earnest_money_last_day'])), fmt(final)))
    events = c.get('events', [])
    for event in events:
        kind = event['type']
        on = parse_date(event['on'])
        if kind == 'additional_earnest_money_delivered' and additional is None:
            emit('money-day', 'warning', 'Additional earnest money delivery has no computed deadline; not legal advice.')
        elif kind in ('earnest_money_delivered', 'additional_earnest_money_delivered') and on > (additional[1] if kind.startswith('additional') else final):
            emit('money-day', 'error', '{} on {} is after the computed deadline. Paragraph 5.C: Seller may terminate or exercise paragraph 15 remedies by notice before Buyer delivers earnest money; computed from rule; not legal advice.'.format(kind, on))
        elif kind == 'option_fee_delivered' and on > final:
            emit('money-day', 'error', 'Option fee delivered on {} after the computed deadline; paragraph 5.D: no unrestricted right to terminate under paragraph 5; computed from rule; not legal advice.'.format(on))
    if option is None:
        if 'option_last_day' in stated:
            emit('option-day', 'error', 'Stated option day exists but no option period is computed; not legal advice.')
        for event in events:
            if event['type'] == 'termination_notice':
                emit('option-day', 'error', 'Termination notice has no computed option period; not legal advice.')
    else:
        why = reasons(option)
        if why:
            message = 'Option deadline {} ({}).'.format(option, ', '.join(([option.strftime('%A')] if option.weekday() < 5 else []) + why))
            if final != option:
                message += ' Money deadline {}; the option deadline did not move'.format(fmt(final))
                if raw != final:
                    message += '; the money deadline did'
                message += '.'
            emit('option-day', 'info', message)
        if 'option_last_day' in stated and parse_date(stated['option_last_day']) != option:
            emit('option-day', 'error', 'Stated option day {} differs from computed {}; not legal advice.'.format(fmt(parse_date(stated['option_last_day'])), fmt(option)))
        triggers = []
        if 'option_fee_amount' not in c or Decimal(c['option_fee_amount'].lstrip('$')) == 0:
            triggers.append('option_fee_amount missing or zero')
        fees = [e for e in events if e['type'] == 'option_fee_delivered']
        if not fees:
            triggers.append('option_fee_delivered absent')
        elif not any(parse_date(e['on']) <= final for e in fees):
            triggers.append('option_fee_delivered late')
        if triggers:
            emit('option-day', 'warning', '{}; paragraph 5.D: no unrestricted right to terminate under paragraph 5; computed from rule; not legal advice.'.format(', '.join(triggers)))
        for event in events:
            if event['type'] == 'termination_notice':
                on = parse_date(event['on'])
                if on > option or (on == option and event['at'] > '17:00'):
                    emit('option-day', 'error', 'Termination notice {} {} is after computed option deadline {} at 17:00; not legal advice.'.format(on, event['at'], fmt(option)))
    for name, day in others:
        emit('other-days', 'info', '{}: {}; the contract text has no roll-forward for this item (the Texas REALTORS FAQ says the rest of the contract deadlines do not change).'.format(name, fmt(day)))
    summary = {'file': filename, 'contract_id': c['id'], 'form': form, 'effective_date': effective.isoformat(), 'time_zone': c.get('time_zone', 'CT'), 'earnest_money_last_day': final.isoformat(), 'earnest_money_raw_day': raw.isoformat(), 'option_last_day': option.isoformat() if option else None, 'other_deadlines': [{'name': name, 'date': day.isoformat()} for name, day in others], 'legal_holidays_by_year': by_year}
    if additional:
        summary['additional_earnest_money_last_day'] = additional[1].isoformat()
        summary['additional_earnest_money_raw_day'] = additional[0].isoformat()
    return findings, summary
