import re
from decimal import Decimal
from typing import NamedTuple, Optional
from datetime import date
from .errors import InputError
from .rates import parse_date

HEADER = 'fill_id,trade_date,settle_date,side,kind,qty,price,stated_sec31,stated_taf'


class Fill(NamedTuple):
    line: int
    fill_id: str
    trade_date: date
    settle_date: Optional[date]
    side: str
    kind: str
    qty: int
    price: Decimal
    stated_sec31: Optional[Decimal]
    stated_taf: Optional[Decimal]


def decode_utf8(data, name):
    try:
        return data.removeprefix(b'\xef\xbb\xbf').decode('utf-8')
    except UnicodeDecodeError:
        raise InputError(name + ': invalid UTF-8')


def split_lines(text):
    lines = text.replace('\r\n', '\n').split('\n')
    if lines[-1] == '':
        lines.pop()
    return lines


def parse_fills_text(text):
    lines = split_lines(text)
    if not lines or lines[0] != HEADER:
        raise InputError('line 1: header must be ' + HEADER)
    fills = []
    seen = set()
    pattern = r'(0|[1-9][0-9]{0,8})(\.[0-9]{1,6})?'
    for number, line in enumerate(lines[1:], 2):
        try:
            parts = line.split(',')
            if len(parts) != 9:
                raise InputError('expected 9 fields')
            ident, trade, settle, side, kind, qty, price, sec, taf = parts
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,31}', ident) or ident in seen:
                raise InputError('invalid or duplicate fill_id')
            trade_date = parse_date(trade)
            settle_date = parse_date(settle) if settle else None
            if side not in ('buy', 'sell') or kind not in ('equity', 'option', 'index_option', 'bond', 'riskless'):
                raise InputError('invalid side or kind')
            if not re.fullmatch(r'[1-9][0-9]{0,11}', qty):
                raise InputError('invalid qty')
            if not re.fullmatch(pattern, price) or Decimal(price) <= 0:
                raise InputError('invalid price')
            if any(v and not re.fullmatch(pattern, v) for v in (sec, taf)):
                raise InputError('invalid stated fee')
            fills.append(Fill(number, ident, trade_date, settle_date, side, kind, int(qty), Decimal(price), Decimal(sec) if sec else None, Decimal(taf) if taf else None))
            seen.add(ident)
        except InputError as exc:
            raise InputError('line {}: {}'.format(number, exc))
    return fills
