from decimal import Decimal, localcontext
from .money import fmt, round_fee, same
from .rates import sec31_row, taf_row


def evaluate(fills, table, rounding, charge_date, as_of):
    lines = []
    errors = False

    def emit(fill, fee, code, severity, message):
        nonlocal errors
        lines.append('{} {} {} {}: {}'.format(fill.fill_id, fee, code, severity, message))
        errors |= severity == 'error'

    def sec_fee(fill, rate):
        notional = fill.qty * fill.price * (100 if fill.kind == 'option' else 1)
        return round_fee(notional * rate / Decimal('1000000'), rounding)

    def taf_fee(fill, row):
        if fill.kind == 'option':
            exact = fill.qty * row.option_per_contract
        else:
            exact = min(fill.qty * row.equity_per_share, row.equity_max) if fill.price >= row.equity_per_share else Decimal(0)
        return round_fee(exact, rounding)

    def era(row, fee, kind):
        if fee == 'sec31':
            desc = '${} per million'.format(fmt(row.per_million))
        elif kind == 'option':
            desc = '${} per contract'.format(fmt(row.option_per_contract))
        else:
            desc = '${} per share (max ${})'.format(fmt(row.equity_per_share), fmt(row.equity_max))
        when = 'in force {} to {}'.format(row.start, row.end) if row.end else 'in force from {}'.format(row.start)
        return 'the {} rate {}'.format(desc, when)

    def primary(fill, fee, stated, expected, row, rows, calc):
        if stated is None:
            emit(fill, fee, 'expected', 'info', fmt(expected))
        elif same(stated, expected):
            emit(fill, fee, 'ok', 'info', fmt(expected))
        else:
            matches = [era(other, fee, fill.kind) for other in rows if other != row and same(stated, calc(other))]
            message = 'expected {} vs stated {}'.format(fmt(expected), fmt(stated))
            if matches:
                emit(fill, fee, 'stale-rate', 'error', message + '; matches ' + '; '.join(matches))
            else:
                emit(fill, fee, fee + '-mismatch', 'error', message)

    with localcontext() as ctx:
        ctx.prec = 60
        for fill in fills:
            if fill.settle_date and fill.settle_date < fill.trade_date:
                emit(fill, 'fill', 'settle-before-trade', 'error', 'settle date {} is before trade date {}'.format(fill.settle_date, fill.trade_date))
            for fee in ('sec31', 'taf'):
                stated = fill.stated_sec31 if fee == 'sec31' else fill.stated_taf
                if fill.side == 'buy':
                    if stated is not None and not same(stated, Decimal(0)):
                        emit(fill, fee, 'fee-on-buy', 'error', 'stated {} on a buy'.format(fmt(stated)))
                    continue
                if fill.kind in ('index_option', 'bond', 'riskless'):
                    if fee == 'taf':
                        emit(fill, fee, 'not-modelled', 'info', 'TAF for {} sales is not modelled'.format(fill.kind))
                    else:
                        charged = stated is not None and not same(stated, Decimal(0))
                        message = 'expected 0.00' + (' vs stated {}'.format(fmt(stated)) if charged else '') + '; {} sales are exempt (17 CFR 240.31(a)(11))'.format(fill.kind)
                        emit(fill, fee, 'exempt-charged' if charged else 'exempt', 'error' if charged else 'info', message)
                    continue
                if fee == 'sec31' and charge_date == 'settle' and fill.settle_date is None:
                    emit(fill, fee, 'missing-settle-date', 'error', '--charge-date settle needs settle_date')
                    continue
                day = fill.settle_date if fee == 'sec31' and charge_date == 'settle' else fill.trade_date
                rows = table.sec31 if fee == 'sec31' else table.taf
                row = sec31_row(table, day) if fee == 'sec31' else taf_row(table, day)
                if row is None:
                    emit(fill, fee, 'before-table', 'error', '{} is before the first {} row ({})'.format(day, fee, rows[0].start))
                    continue
                calc = (lambda r: sec_fee(fill, r.per_million)) if fee == 'sec31' else (lambda r: taf_fee(fill, r))
                expected = calc(row)
                primary(fill, fee, stated, expected, row, rows, calc)
                if fee == 'sec31' and stated is not None and not same(stated, expected) and same(stated, sec_fee(fill, table.section6b_per_million)):
                    emit(fill, fee, 'section6b-rate', 'warn', '$87.00 per million is the fiscal 2027 Section 6(b) filing fee rate, not a Section 31 rate')
                limit = (as_of or rows[-1].as_of) if fee == 'sec31' else rows[-1].end
                if day > limit:
                    emit(fill, fee, 'beyond-table', 'warn', '{} is after {}; rate may have changed'.format(day, limit))
                if fee == 'sec31' and charge_date == 'trade' and fill.settle_date and sec31_row(table, fill.trade_date) != sec31_row(table, fill.settle_date):
                    emit(fill, fee, 'charge-date-sensitive', 'warn', 'trade date {} and settle date {} fall in different Section 31 eras'.format(fill.trade_date, fill.settle_date))
    return lines, int(errors)
