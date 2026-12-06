import os
import subprocess
import sys
import unittest
from datetime import date
from decimal import Decimal

from reg_fee_check.errors import InputError
from reg_fee_check.evaluate import evaluate
from reg_fee_check.fills import HEADER, parse_fills_text
from reg_fee_check.money import fmt, round_fee
from reg_fee_check import rates

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = rates.load_table()


def run(rows, rounding="half-up", charge_date="trade", as_of=None):
    text = HEADER + "\n" + "".join(r + "\n" for r in rows)
    return evaluate(parse_fills_text(text), TABLE, rounding, charge_date, as_of)


def cli(args, stdin=b""):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-B", "-m", "reg_fee_check"] + args, input=stdin,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT, env=env)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


class RegFeeTests(unittest.TestCase):
    def test_sec31_eras(self):
        lines, code = run(["a,2024-05-21,,sell,equity,1000,1000.00,,", "b,2024-05-22,,sell,equity,1000,1000.00,,",
                           "c,2025-05-13,,sell,equity,1000,1000.00,,", "d,2025-05-14,,sell,equity,1000,1000.00,,",
                           "e,2026-04-03,,sell,equity,1000,1000.00,,", "f,2026-04-04,,sell,equity,1000,1000.00,,"])
        sec = [l for l in lines if " sec31 " in l]
        self.assertEqual(sec, ["a sec31 expected info: 8.00", "b sec31 expected info: 27.80", "c sec31 expected info: 27.80",
                               "d sec31 expected info: 0.00", "e sec31 expected info: 0.00", "f sec31 expected info: 20.60"])
        self.assertEqual(code, 0)

    def test_taf_eras_and_pause(self):
        lines, _ = run(["a,2025-12-31,,sell,equity,100,50.00,,", "b,2026-01-01,,sell,equity,100,50.00,,",
                        "c,2026-09-30,,sell,option,10,1.50,,", "d,2026-10-01,,sell,equity,100,50.00,,",
                        "e,2026-12-31,,sell,option,10,1.50,,", "f,2027-01-01,,sell,option,10,1.50,,"])
        taf = [l for l in lines if " taf " in l]
        self.assertEqual(taf, ["a taf expected info: 0.02", "b taf expected info: 0.02", "c taf expected info: 0.03",
                               "d taf expected info: 0.00", "e taf expected info: 0.00", "f taf expected info: 0.03"])

    def test_taf_cap(self):
        lines, _ = run(["a,2024-06-03,,sell,equity,100000,10.00,,", "b,2026-04-06,,sell,equity,100000,10.00,,",
                        "c,2026-04-06,,sell,option,100000,1.00,,"])
        taf = [l for l in lines if " taf " in l]
        self.assertEqual(taf, ["a taf expected info: 8.30", "b taf expected info: 9.79", "c taf expected info: 329.00"])

    def test_price_below_rate(self):
        lines, _ = run(["a,2026-03-10,,sell,equity,1,0.0001,,", "b,2026-03-10,,sell,equity,1,0.000195,,"], rounding="none")
        taf = [l for l in lines if " taf " in l]
        self.assertEqual(taf, ["a taf expected info: 0.00", "b taf expected info: 0.000195"])

    def test_fee_on_buy(self):
        lines, code = run(["a,2026-04-06,,buy,equity,100,50.00,0.10,0.02", "b,2026-04-06,,buy,equity,100,50.00,0.00,0.005",
                           "c,2026-04-06,,buy,equity,100,50.00,0.006,"])
        self.assertEqual(lines, ["a sec31 fee-on-buy error: stated 0.10 on a buy", "a taf fee-on-buy error: stated 0.02 on a buy",
                                 "c sec31 fee-on-buy error: stated 0.006 on a buy"])
        self.assertEqual(code, 1)

    def test_exempt_kinds(self):
        lines, code = run(["a,2026-04-06,,sell,index_option,5,2.00,,", "b,2026-04-06,,sell,bond,10,1000.00,0.21,",
                           "c,2026-04-06,,sell,riskless,100,50.00,0.00,"])
        sec = [l for l in lines if " sec31 " in l]
        self.assertEqual(sec, ["a sec31 exempt info: expected 0.00; index_option sales are exempt (17 CFR 240.31(a)(11))",
                               "b sec31 exempt-charged error: expected 0.00 vs stated 0.21; bond sales are exempt (17 CFR 240.31(a)(11))",
                               "c sec31 exempt info: expected 0.00; riskless sales are exempt (17 CFR 240.31(a)(11))"])
        self.assertEqual(code, 1)

    def test_not_modelled_kinds(self):
        lines, code = run(["a,2026-04-06,,sell,index_option,5,2.00,,0.01", "b,2026-04-06,,sell,bond,10,1000.00,,",
                           "c,2026-04-06,,sell,riskless,100,50.00,,"])
        taf = [l for l in lines if " taf " in l]
        self.assertEqual(taf, ["a taf not-modelled info: TAF for index_option sales is not modelled",
                               "b taf not-modelled info: TAF for bond sales is not modelled",
                               "c taf not-modelled info: TAF for riskless sales is not modelled"])
        self.assertEqual(code, 0)

    def test_mismatch_and_ok_lines(self):
        lines, code = run(["a,2026-04-06,,sell,equity,100,50.00,0.105,0.0245", "b,2026-04-06,,sell,equity,100,50.00,0.106,0.0251",
                           "c,2026-04-06,,sell,equity,100,50.00,0.25,0.05"])
        self.assertEqual(lines, ["a sec31 ok info: 0.10", "a taf ok info: 0.02",
                                 "b sec31 sec31-mismatch error: expected 0.10 vs stated 0.106",
                                 "b taf taf-mismatch error: expected 0.02 vs stated 0.0251",
                                 "c sec31 sec31-mismatch error: expected 0.10 vs stated 0.25",
                                 "c taf taf-mismatch error: expected 0.02 vs stated 0.05"])
        self.assertEqual(code, 1)

    def test_stale_rate_names_era(self):
        lines, code = run(["a,2026-03-10,,sell,equity,100,50.00,0.14,", "b,2026-11-10,,sell,option,10,1.50,,0.03",
                           "c,2026-04-06,,sell,equity,100,50.00,0.00,"])
        self.assertEqual(lines, [
            "a sec31 stale-rate error: expected 0.00 vs stated 0.14; matches the $27.80 per million rate in force 2024-05-22 to 2025-05-13",
            "a taf expected info: 0.02",
            "b sec31 expected info: 0.03",
            "b taf stale-rate error: expected 0.00 vs stated 0.03; matches the $0.00279 per contract rate in force 2024-01-01 to 2025-12-31;"
            " the $0.00329 per contract rate in force 2026-01-01 to 2026-09-30; the $0.00329 per contract rate in force 2027-01-01 to 2028-12-31",
            "c sec31 stale-rate error: expected 0.10 vs stated 0.00; matches the $0.00 per million rate in force 2025-05-14 to 2026-04-03",
            "c taf expected info: 0.02"])
        self.assertEqual(code, 1)

    def test_section6b_rate_warning(self):
        lines, _ = run(["a,2026-04-06,,sell,equity,100000,10.00,87.00,", "b,2026-04-06,,sell,equity,100000,10.00,20.60,"])
        sec = [l for l in lines if " sec31 " in l]
        self.assertEqual(sec, ["a sec31 sec31-mismatch error: expected 20.60 vs stated 87.00",
                               "a sec31 section6b-rate warn: $87.00 per million is the fiscal 2027 Section 6(b) filing fee rate, not a Section 31 rate",
                               "b sec31 ok info: 20.60"])

    def test_charge_date_modes(self):
        rows = ["a,2026-04-02,2026-04-06,sell,equity,100,50.00,,", "b,2026-04-06,,sell,equity,100,50.00,,",
                "c,2026-04-06,2026-04-02,sell,equity,100,50.00,,"]
        trade, _ = run(rows)
        self.assertEqual([l for l in trade if " taf " not in l], [
            "a sec31 expected info: 0.00",
            "a sec31 charge-date-sensitive warn: trade date 2026-04-02 and settle date 2026-04-06 fall in different Section 31 eras",
            "b sec31 expected info: 0.10",
            "c fill settle-before-trade error: settle date 2026-04-02 is before trade date 2026-04-06",
            "c sec31 expected info: 0.10",
            "c sec31 charge-date-sensitive warn: trade date 2026-04-06 and settle date 2026-04-02 fall in different Section 31 eras"])
        settle, code = run(rows, charge_date="settle")
        self.assertEqual([l for l in settle if " taf " not in l], [
            "a sec31 expected info: 0.10",
            "b sec31 missing-settle-date error: --charge-date settle needs settle_date",
            "c fill settle-before-trade error: settle date 2026-04-02 is before trade date 2026-04-06",
            "c sec31 expected info: 0.00"])
        self.assertEqual(code, 1)

    def test_table_edges(self):
        rows = ["a,2023-09-30,,sell,equity,100,50.00,,", "b,2023-10-01,,sell,equity,100,50.00,,",
                "c,2026-12-01,,sell,equity,100,50.00,,", "d,2026-12-02,,sell,equity,100,50.00,,",
                "e,2028-12-31,,sell,equity,100,50.00,,", "f,2029-01-01,,sell,equity,100,50.00,,"]
        lines, code = run(rows)
        self.assertEqual(lines, [
            "a sec31 before-table error: 2023-09-30 is before the first sec31 row (2023-10-01)",
            "a taf before-table error: 2023-09-30 is before the first taf row (2024-01-01)",
            "b sec31 expected info: 0.04",
            "b taf before-table error: 2023-10-01 is before the first taf row (2024-01-01)",
            "c sec31 expected info: 0.10", "c taf expected info: 0.00",
            "d sec31 expected info: 0.10", "d sec31 beyond-table warn: 2026-12-02 is after 2026-12-01; rate may have changed",
            "d taf expected info: 0.00",
            "e sec31 expected info: 0.10", "e sec31 beyond-table warn: 2028-12-31 is after 2026-12-01; rate may have changed",
            "e taf expected info: 0.02",
            "f sec31 expected info: 0.10", "f sec31 beyond-table warn: 2029-01-01 is after 2026-12-01; rate may have changed",
            "f taf expected info: 0.02", "f taf beyond-table warn: 2029-01-01 is after 2028-12-31; rate may have changed"])
        self.assertEqual(code, 1)
        skipped, _ = run(["g,2027-03-01,,sell,bond,10,1000.00,,", "h,2027-03-01,,buy,equity,100,50.00,,",
                          "i,2023-10-02,2023-09-29,sell,equity,100,50.00,,"])
        self.assertEqual(skipped, [
            "g sec31 exempt info: expected 0.00; bond sales are exempt (17 CFR 240.31(a)(11))",
            "g taf not-modelled info: TAF for bond sales is not modelled",
            "i fill settle-before-trade error: settle date 2023-09-29 is before trade date 2023-10-02",
            "i sec31 expected info: 0.04",
            "i sec31 charge-date-sensitive warn: trade date 2023-10-02 and settle date 2023-09-29 fall in different Section 31 eras",
            "i taf before-table error: 2023-10-02 is before the first taf row (2024-01-01)"])
        later, _ = run(["d,2026-12-02,,sell,equity,100,50.00,,"], as_of=date(2027, 6, 30))
        self.assertEqual(later, ["d sec31 expected info: 0.10", "d taf expected info: 0.00"])

    def test_rounding_modes(self):
        rows = ["a,2026-04-06,,sell,equity,100,50.00,,", "b,2026-04-06,,sell,equity,10,20.00,,",
                "c,2026-04-06,,sell,equity,100,25.00,,"]
        out = {m: [l for l in run(rows, rounding=m)[0] if " sec31 " in l] for m in ("half-up", "min-cent", "none")}
        self.assertEqual(out["half-up"], ["a sec31 expected info: 0.10", "b sec31 expected info: 0.00", "c sec31 expected info: 0.05"])
        self.assertEqual(out["min-cent"], ["a sec31 expected info: 0.10", "b sec31 expected info: 0.01", "c sec31 expected info: 0.05"])
        self.assertEqual(out["none"], ["a sec31 expected info: 0.103", "b sec31 expected info: 0.00412", "c sec31 expected info: 0.0515"])
        self.assertEqual(round_fee(Decimal("0.005"), "half-up"), Decimal("0.01"))
        self.assertEqual(round_fee(Decimal("0"), "min-cent"), Decimal("0.00"))
        self.assertEqual(fmt(Decimal("87")), "87.00")

    def test_input_errors(self):
        bad = [
            b"", b"fill_id,trade_date\n", HEADER.upper().encode() + b"\n",
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,,\n").encode("utf-16"),
            (HEADER + "\n\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,,,\n").encode(),
            (HEADER + "\n\"a\",2026-04-06,,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,,\na,2026-04-07,,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\n-a,2026-04-06,,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-02-30,,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026/04/06,,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,2026-13-01,sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,Sell,equity,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,stock,100,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,0,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,1.5,50.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,0,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,-5.00,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,1e3,,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,0.1234567,\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,,-0.01\n").encode(),
            (HEADER + "\na,2026-04-06,,sell,equity,100,50.00, 0.10,\n").encode(),
        ]
        for data in bad:
            code, out, err = cli(["-"], data)
            self.assertEqual((code, out), (2, ""), data)
            self.assertTrue(err.startswith("reg-fee-check: input error: "), err)

    def test_rate_table_integrity(self):
        self.assertEqual(TABLE.snapshot, date(2026, 12, 1))
        self.assertEqual([(r.start, r.end, r.per_million) for r in TABLE.sec31], [
            (date(2023, 10, 1), date(2024, 5, 21), Decimal("8.00")), (date(2024, 5, 22), date(2025, 5, 13), Decimal("27.80")),
            (date(2025, 5, 14), date(2026, 4, 3), Decimal("0.00")), (date(2026, 4, 4), None, Decimal("20.60"))])
        self.assertEqual([(r.start, r.end, r.equity_per_share, r.equity_max, r.option_per_contract) for r in TABLE.taf], [
            (date(2024, 1, 1), date(2025, 12, 31), Decimal("0.000166"), Decimal("8.30"), Decimal("0.00279")),
            (date(2026, 1, 1), date(2026, 9, 30), Decimal("0.000195"), Decimal("9.79"), Decimal("0.00329")),
            (date(2026, 10, 1), date(2026, 12, 31), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
            (date(2027, 1, 1), date(2028, 12, 31), Decimal("0.000195"), Decimal("9.79"), Decimal("0.00329"))])
        self.assertEqual(TABLE.section6b_per_million, Decimal("87.00"))
        for row in list(TABLE.sec31) + list(TABLE.taf):
            self.assertTrue(row.source.startswith("https://"))
            self.assertEqual(row.as_of, date(2026, 12, 1))
        with self.assertRaises(InputError):
            rates.parse_table({"snapshot": "2026-12-01", "sec31": [], "taf": [], "section6b": {}})

    def test_samples_match_expected(self):
        for name, want in (("clean", 0), ("bad", 1)):
            folder = os.path.join(ROOT, "samples", name)
            with open(os.path.join(folder, "expected.txt"), "r", encoding="utf-8") as handle:
                expected = handle.read()
            code, out, err = cli([os.path.join("samples", name, "fills.csv")])
            self.assertEqual((code, out, err), (want, expected, ""))

    def test_cli_exit_codes(self):
        self.assertEqual(cli(["-"], (HEADER + "\n").encode())[:2], (0, ""))
        self.assertEqual(cli(["-"], (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,0.10,0.02\n").encode())[0], 0)
        self.assertEqual(cli(["-"], (HEADER + "\na,2026-04-06,,sell,equity,100,50.00,0.25,\n").encode())[0], 1)
        self.assertEqual(cli(["-"], ("﻿" + HEADER + "\r\na,2026-04-06,,sell,equity,100,50.00,0.10,\r\n").encode())[:2],
                         (0, "a sec31 ok info: 0.10\na taf expected info: 0.02\n"))
        for args in (["no-such-file.csv"], [], ["-h"], ["-", "--charge", "settle"], ["-", "--rounding", "up"], ["-", "--charge-date", "clear"],
                     ["-", "--as-of", "2026-02-30"], ["-", "--as-of", "20261201"], ["-", "extra"]):
            code, out, err = cli(args, (HEADER + "\n").encode())
            self.assertEqual((code, out), (2, ""), args)
            self.assertTrue(err.startswith("reg-fee-check: input error: "), (args, err))


if __name__ == "__main__":
    unittest.main()
