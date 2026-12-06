import json
import os
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import List, NamedTuple, Optional
from .errors import InputError


class Sec31Row(NamedTuple):
    start: date
    end: Optional[date]
    per_million: Decimal
    source: str
    as_of: date


class TafRow(NamedTuple):
    start: date
    end: date
    equity_per_share: Decimal
    equity_max: Decimal
    option_per_contract: Decimal
    source: str
    as_of: date


class Table(NamedTuple):
    snapshot: date
    sec31: List[Sec31Row]
    taf: List[TafRow]
    section6b_per_million: Decimal


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        raise InputError('invalid date')
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError('invalid date')


def parse_table(data):
    def keys(obj, expected):
        if not isinstance(obj, dict) or set(obj) != set(expected.split()):
            raise InputError('invalid rate table keys')
    def rate(value):
        if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9][0-9]{0,3})\.[0-9]{2,6}', value):
            raise InputError('invalid rate')
        return Decimal(value)
    def source(value):
        if not isinstance(value, str) or not value.startswith('https://'):
            raise InputError('invalid source')
        return value
    def rows(name, fields, cls):
        entries = data[name]
        if not isinstance(entries, list) or not entries:
            raise InputError('invalid rate rows')
        result = []
        for i, item in enumerate(entries):
            keys(item, 'start end ' + ' '.join(fields) + ' source as_of')
            start = parse_date(item['start'])
            end = None if item['end'] is None else parse_date(item['end'])
            if end is None and (name != 'sec31' or i != len(entries) - 1):
                raise InputError('invalid end date')
            if end is not None and end < start:
                raise InputError('invalid date range')
            if result and (result[-1].end is None or result[-1].end == date.max or start != result[-1].end + timedelta(days=1)):
                raise InputError('noncontiguous rate rows')
            result.append(cls(start, end, *(rate(item[f]) for f in fields), source(item['source']), parse_date(item['as_of'])))
        return result
    keys(data, 'snapshot sec31 taf section6b')
    snapshot = parse_date(data['snapshot'])
    sec = rows('sec31', ['per_million'], Sec31Row)
    taf = rows('taf', ['equity_per_share', 'equity_max', 'option_per_contract'], TafRow)
    six = data['section6b']
    keys(six, 'per_million source as_of')
    source(six['source'])
    parse_date(six['as_of'])
    return Table(snapshot, sec, taf, rate(six['per_million']))


def load_table():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rates.json'), encoding='utf-8') as handle:
            return parse_table(json.load(handle))
    except (OSError, ValueError) as exc:
        raise InputError('invalid rate table: ' + str(exc))


def sec31_row(table, day):
    return next ( (r for r in table.sec31 if r.start <= day and (r.end is None or day <= r.end)), None)


def taf_row(table, day):
    if day < table.taf[0].start:
        return None
    return next((r for r in table.taf if r.start <= day <= r.end), table.taf[-1])
