from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')
TOLERANCE = Decimal('0.005')
MODES = ('half-up', 'min-cent', 'none')


def round_fee(exact, mode):
    if mode == 'none':
        return exact
    result = exact.quantize(CENT, rounding=ROUND_HALF_UP)
    return CENT if mode == 'min-cent' and exact > 0 and result == 0 else result


def fmt(value):
    if value == value.quantize(CENT):
        return str(value.quantize(CENT))
    return format(value.normalize(), 'f')


def same(a, b):
    return abs(a - b) <= TOLERANCE
