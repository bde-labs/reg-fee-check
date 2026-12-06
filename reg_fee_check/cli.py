import argparse
import sys
from .errors import InputError
from .evaluate import evaluate
from .fills import decode_utf8, parse_fills_text
from .money import MODES
from .rates import load_table, parse_date


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def main(argv):
    parser = Parser(prog='reg_fee_check', add_help=False, allow_abbrev=False)
    parser.add_argument('fills')
    parser.add_argument('--charge-date', choices=('trade', 'settle'), default='trade')
    parser.add_argument('--rounding', choices=MODES, default='half-up')
    parser.add_argument('--as-of')
    try:
        args = parser.parse_args(argv)
        as_of = parse_date(args.as_of) if args.as_of is not None else None
        try:
            if args.fills == '-':
                data = sys.stdin.buffer.read()
            else:
                with open(args.fills, 'rb') as handle:
                    data = handle.read()
        except OSError as exc:
            raise InputError(str(exc))
        fills = parse_fills_text(decode_utf8(data, args.fills))
        lines, code = evaluate(fills, load_table(), args.rounding, args.charge_date, as_of)
        for line in lines:
            print(line)
        return code
    except InputError as exc:
        print('reg-fee-check: input error: {}'.format(exc), file=sys.stderr)
        return 2


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
