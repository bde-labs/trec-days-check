# trec-days-check

Verify synthetic Texas TREC form 20-19 paragraph 5 earnest money, option period, and statutory legal-holiday deadlines offline.

[![Checks](https://github.com/bde-labs/trec-days-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/trec-days-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx`, install with `pipx`, or run the module from a clone (Python 3.9+, standard library only):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/trec-days-check trec-days-check path/to/contracts.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/trec-days-check
trec-days-check --json path/to/contracts.json

# Or clone and run on bundled synthetic samples
git clone https://github.com/bde-labs/trec-days-check.git && cd trec-days-check
python3 -B -m trec_days_check samples/valid.json
python3 -B -m trec_days_check --json samples/valid.json
python3 -B -m trec_days_check - < samples/valid.json
bash check
```

Example summary lines from `samples/valid.json`:

```text
SUMMARY samples/valid.json:weekend form=20-19 effective_date=2026-07-01 (Wednesday) time_zone=CT earnest_money_last_day=2026-07-06 (Monday) moved_from=2026-07-04 option_last_day=2026-07-04 (Saturday)
SUMMARY samples/valid.json:thanksgiving form=20-19 effective_date=2026-11-23 (Monday) time_zone=CT earnest_money_last_day=2026-11-30 (Monday) moved_from=2026-11-26 option_last_day=2026-11-30 (Monday)
```

## Input and rules

The input is a JSON object with a `contracts` array; see `samples/valid.json` and `samples/bad.json` for fields. Use `-` to read JSON from standard input.

- Calendar days start on the day after the effective date.
- Paragraph 5.A(2) money deadlines move past weekends and the defined legal holidays.
- Option and other deadlines do not move.
- Times are local to the stated `CT` or `MT` zone.
- Rules encode TREC One to Four Family Residential Contract (Resale), form 20-19, paragraph 5, and Texas Government Code § 662.003. The bundled `holiday_rules.json` table distinguishes the form's legal holidays from other state holidays in that statute and applies no observed-day shifts.

## Exit codes

- `0`: no errors (informational notes may still be printed)
- `1`: one or more error findings
- `2`: invalid CLI arguments or input

## Scope and non-goals

This is an offline Python 3 engineering demo for made-up dates. It does not read real contracts. It is not legal advice and does not decide whether a deadline was met under the law. A contract's own text, written amendments, and addenda control. Findings are computed comparisons, not legal conclusions.

## Contributing

Bug reports, edge-case fixtures, and questions are welcome via [GitHub Issues](https://github.com/bde-labs/trec-days-check/issues) and [GitHub Discussions](https://github.com/bde-labs/trec-days-check/discussions). Run `bash check` before opening a pull request.
