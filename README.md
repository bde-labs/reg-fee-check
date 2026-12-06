# reg-fee-check

Check the SEC Section 31 and FINRA TAF fees stated on made-up stock and option fills against dated rate tables.

[![Checks](https://github.com/bde-labs/reg-fee-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/reg-fee-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/reg-fee-check reg-fee-check fills.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/reg-fee-check
reg-fee-check fills.csv

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/reg-fee-check.git && cd reg-fee-check
python3 -B -m reg_fee_check samples/bad/fills.csv
python3 -B -m reg_fee_check samples/clean/fills.csv
bash check
```

Output of `python3 -B -m reg_fee_check samples/bad/fills.csv` (exit code 1):

```text
b1 sec31 stale-rate error: expected 0.00 vs stated 0.14; matches the $27.80 per million rate in force 2024-05-22 to 2025-05-13
b1 taf ok info: 0.02
b2 sec31 sec31-mismatch error: expected 20.60 vs stated 87.00
b2 sec31 section6b-rate warn: $87.00 per million is the fiscal 2027 Section 6(b) filing fee rate, not a Section 31 rate
b2 taf ok info: 9.79
b3 sec31 ok info: 20.60
b3 taf stale-rate error: expected 9.79 vs stated 8.30; matches the $0.000166 per share (max $8.30) rate in force 2024-01-01 to 2025-12-31
b4 sec31 ok info: 0.10
b4 taf stale-rate error: expected 0.00 vs stated 0.02; matches the $0.000166 per share (max $8.30) rate in force 2024-01-01 to 2025-12-31; the $0.000195 per share (max $9.79) rate in force 2026-01-01 to 2026-09-30; the $0.000195 per share (max $9.79) rate in force 2027-01-01 to 2028-12-31
b5 sec31 sec31-mismatch error: expected 0.10 vs stated 0.25
b5 taf taf-mismatch error: expected 0.02 vs stated 0.05
b6 sec31 fee-on-buy error: stated 0.10 on a buy
b6 taf fee-on-buy error: stated 0.02 on a buy
b7 sec31 exempt-charged error: expected 0.00 vs stated 0.21; bond sales are exempt (17 CFR 240.31(a)(11))
b7 taf not-modelled info: TAF for bond sales is not modelled
b8 fill settle-before-trade error: settle date 2026-04-02 is before trade date 2026-04-06
b8 sec31 expected info: 0.10
b8 sec31 charge-date-sensitive warn: trade date 2026-04-06 and settle date 2026-04-02 fall in different Section 31 eras
b8 taf expected info: 0.02
b9 sec31 before-table error: 2023-09-29 is before the first sec31 row (2023-10-01)
b9 taf before-table error: 2023-09-29 is before the first taf row (2024-01-01)
b10 sec31 expected info: 0.10
b10 sec31 beyond-table warn: 2029-01-03 is after 2026-12-01; rate may have changed
b10 taf expected info: 0.02
...
```

This offline tool checks made-up stock and option fills against dated SEC Section 31 and FINRA Trading Activity Fee (TAF) rates. It reports expected fees, mismatches, stale rates, charge-date risks and table limits using decimal arithmetic.

## Run

```sh
python3 -B -m reg_fee_check FILLS.csv [--charge-date trade|settle] [--rounding half-up|min-cent|none] [--as-of YYYY-MM-DD]
```

Run from this directory. Use `-` for standard input. The charge date defaults to trade; settlement applies only to Section 31. TAF always uses trade date. Rounding defaults to half-up; min-cent raises a positive fee that rounds to zero to one cent, and none keeps the exact fee. `--as-of` overrides the Section 31 warning limit. Exit codes are 0 for no errors, 1 for error findings and 2 for invalid input.

## Input

UTF-8 CSV has this exact header and unquoted fields:

```text
fill_id,trade_date,settle_date,side,kind,qty,price,stated_sec31,stated_taf
```

IDs are unique; dates use YYYY-MM-DD and settlement may be empty. Side is `buy` or `sell`; kind is `equity`, `option`, `index_option`, `bond` or `riskless`. Quantity is a positive integer, price a positive decimal, and stated fees nonnegative decimals or empty. Option prices use a 100-share multiplier. See `samples/` for examples.

## Output

Each line is `fill_id fee code severity: text`, in fill order with Section 31 before TAF. Severity is `info`, `warn` or `error`.

| Code | Meaning |
| --- | --- |
| expected | Calculated fee, with no stated fee. |
| ok | Stated fee matches within 0.005. |
| sec31-mismatch, taf-mismatch | Stated fee differs from the calculated fee. |
| stale-rate | Stated fee matches other rate eras. |
| fee-on-buy | Fee stated on a buy. |
| exempt, exempt-charged | Section 31 exemption, without or with a stated charge. |
| not-modelled | TAF is not calculated for this kind. |
| missing-settle-date | Settlement date is required. |
| before-table | Date precedes the first rate. |
| section6b-rate | Stated amount matches the Section 6(b) filing rate. |
| beyond-table | Date exceeds the rate limit. |
| charge-date-sensitive | Trade and settlement fall in different Section 31 eras. |
| settle-before-trade | Settlement precedes trade. |

## Rate table

Snapshot: 2026-12-01. Section 31 rates are per million of notional.

| Dates | Rate | Source |
| --- | --- | --- |
| 2023-10-01–2024-05-21 | $8.00 | https://www.sec.gov/rules-regulations/fee-rate-advisories/2024-2 |
| 2024-05-22–2025-05-13 | $27.80 | https://www.sec.gov/rules-regulations/fee-rate-advisories/2025-2 |
| 2025-05-14–2026-04-03 | $0.00 | https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2 |
| 2026-04-04 onward | $20.60 | https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2 |

TAF rates are per share with an equity maximum, or per option contract.

| Dates | Equity | Maximum | Option | Source |
| --- | --- | --- | --- | --- |
| 2024-01-01–2025-12-31 | $0.000166 | $8.30 | $0.00279 | https://www.finra.org/rules-guidance/rulebooks/corporate-organization/section-1-member-regulatory-fees |
| 2026-01-01–2026-09-30 | $0.000195 | $9.79 | $0.00329 | https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule |
| 2026-10-01–2026-12-31 | $0.00 | $0.00 | $0.00 | https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-021.pdf |
| 2027-01-01–2028-12-31 | $0.000195 | $9.79 | $0.00329 | https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-020.pdf |

Section 6(b): $87.00 per million, https://www.sec.gov/rules-regulations/fee-rate-advisories/2027-1.

## Caveats

The table is a snapshot as of December 1, 2026; re-read the SEC fee rate advisories and FINRA pages before use. The SEC says $20.60 stays until 60 days after the fiscal 2027 appropriation is enacted. Dates before 2023-10-01 are a table limit (`before-table`), not a wrong rate.

FINRA's schedule lists higher TAF rates for 2029 onward that a FINRA filing may postpone; after 2028-12-31 the tool reuses the last row and warns. The 2024 TAF start comes from FINRA's Section 1 text; broker pass-through of the fourth quarter 2026 pause is unknown.

$87.00 per million is the fiscal 2027 Section 6(b) filing fee rate, not a Section 31 rate. TAF for index options, bonds and riskless principal sales is not modelled. Exercise and assignment fees, security futures, commissions and live rates are out of scope. Made-up fills only. No investment or tax advice.

## Contributing

Bug reports and rule corrections are welcome. Open an issue at https://github.com/bde-labs/reg-fee-check/issues, or start a
thread at https://github.com/bde-labs/reg-fee-check/discussions. Run `bash check` before you send a change; it must exit 0.
