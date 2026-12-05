<p align="center">
  <img src="docs/images/cover.png" alt="Market Mainline Cover" width="100%">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-mainline-dark.svg">
    <img src="assets/logo-mainline.svg" width="32" height="32" alt="Market Mainline logo" align="top">
  </picture>
  Market Mainline
</h1>

<p align="center">
  <strong>Explainable industry leadership detection inside a declared A-share universe</strong><br>
  <sub>Python 3.11–3.14 · Library + CLI · Linux / macOS · Zero runtime dependencies</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/WdBlink/market-mainline?label=license" alt="MIT License"></a>
  <a href="https://github.com/WdBlink/market-mainline/actions/workflows/ci.yml"><img src="https://github.com/WdBlink/market-mainline/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB" alt="Python 3.11–3.14">
</p>

[简体中文](README.zh-CN.md) · [Features](#features) · [Offline demo](#offline-demo) · [CLI](#cli-reference) · [Your data](#assemble-your-data) · [Algorithm](docs/algorithm.md) · [Input/output](docs/input-output.md) · [Limits](#limits) · [License](#development-and-license)

Market Mainline ranks industry leadership and eligible research candidates inside a caller-declared A-share universe.

It is a Python 3.11+ library and CLI with zero runtime dependencies and one fixed method. It compares adjusted-price returns, breadth, and original turnover shares. Its original research scope was a current CSI300 snapshot; it accepts any nonempty declared universe with supported identifiers. It does not verify membership or listing existence, and arbitrary or historical universes have no profitability validation.

## Features

- **Fixed, auditable method.** Four weighted signals — relative 20- and 5-session returns, positive-return breadth, and turnover-share ratio — plus hard gates. There are no tuning flags.
- **Universe first, pool second.** Industry leadership is computed over the entire declared universe, then intersected with your optional eligibility list. That list can only narrow candidates.
- **It can say "no clear mainline".** Three explicit statuses (`ok`, `no_clear_mainline`, `unavailable`) with per-industry and per-stock reasons, instead of forcing a result.
- **Data-quality gates.** 26 sessions, at least 80% global and per-industry coverage, suspension and missing-bar exclusions, and coded errors with paths. Named output files are never overwritten.
- **Deterministic and dependency-free.** Standard library only; identical input produces identical bytes. JSON input, CSV converter, Python API, and CLI.
- **Honest scope.** Scores are ranks inside your declared universe. They are not probabilities, net capital inflows, or validated trading performance.

## Offline demo

Install from the public source repository. Use a Python 3.11 or newer interpreter for `python3`.

```sh
git clone https://github.com/WdBlink/market-mainline.git
cd market-mainline
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

Alternatively, install directly from source with `python -m pip install "git+https://github.com/WdBlink/market-mainline.git"`. Keep a clone for the examples. These are source installations, not a claimed PyPI release. Installation may download build requirements; every example below runs offline after installation, without provider tokens or accounts.

From the clone, analyze the committed invented data.

<!-- offline: analyze -->
```sh
market-mainline analyze --input examples/synthetic/input.json
python -m market_mainline analyze --input examples/synthetic/input.json
```

The full output contains diagnostics. This is a short projection of the observed synthetic result, not market evidence.

```json
{
  "status": "ok",
  "leading_industries": ["Synthetic Solar", "Synthetic Industrials"],
  "candidate_codes": ["990001.SZ", "990002.SZ", "990003.SZ", "990004.SZ", "990005.SZ", "990006.SZ"],
  "coverage": {"price_ratio": 1.0, "classified_valid_ratio": 1.0}
}
```

The sample has 12 invented stocks and 26 invented weekday sessions. Its Solar group has faster adjusted-price growth and a rising turnover share. Industrials also passes the fixed gates. Scores order the research pool; they are neither probabilities nor net capital inflows.

`ok` means at least one industry passed the data and market gates. `no_clear_mainline` means global coverage passed but no industry was selected, including when every industry's data is insufficient. `unavailable` means the calendar is short or global coverage is below 80%. Candidate ranks start at 1. Both coverage ratios use the entire declared member count as denominator.

## CLI reference

`-` means stdin for `analyze --input` and stdout for any `--output`. Named output files are created exclusively and never overwritten.

| Command | Flag | Meaning |
| --- | --- | --- |
| `analyze` | `--input` | Input JSON path, or `-` for stdin. Required. |
| `analyze` | `--eligible-codes` | JSON file with a unique subset of declared identifiers. Optional. |
| `analyze` | `--output` | New output path, or `-` for stdout (default). |
| `from-csv` | `--metadata` | Metadata file path. Required. |
| `from-csv` | `--sessions` | Sessions file path. Required. |
| `from-csv` | `--members` | Members file path. Required. |
| `from-csv` | `--bars` | Bars file path. Required. |
| `from-csv` | `--output` | New output path, or `-` for stdout (default). |

Complete shapes, errors and statuses are in the [input/output reference](docs/input-output.md).

## Restrict the research pool

Optional eligibility is a list of identifiers within the declared universe. It changes only candidate filtering and candidate score percentiles, before the top-20 cap. Industry detection stays identical. `None` includes all declared members; an empty list includes none. A caller can pass identifiers produced by their own strategy without embedding that strategy here. Eligibility grants no trading authorization.

<!-- offline: eligible -->
```sh
market-mainline analyze --input examples/synthetic/input.json --eligible-codes examples/synthetic/eligible.json
market-mainline analyze --input examples/synthetic/input.json --eligible-codes examples/synthetic/eligible-empty.json
```

The first command selects `990001.SZ` and `990004.SZ`, with scores 1.0 and 0.0. The second keeps status `ok` and both leading industries, with zero candidates.

## Assemble your data

Obtain a dated membership snapshot, a separately dated classification map, an exchange session calendar, raw close, same-date adjustment factor, original turnover amount, and suspension evidence. The [complete data-source guide](docs/data-sources.md) gives official Tushare field recipes and offline export steps. Provider recipes require your own authorized data access; no provider client is included.

Start with the committed CSVs to exercise the same ingestion route offline. `from-csv` writes validated input JSON; it does not run analysis. A fresh temporary directory prevents collisions. Named output files are created exclusively and never overwritten.

<!-- offline: csv -->
```sh
demo_dir=$(mktemp -d)
trap 'rm -rf "$demo_dir"' EXIT
market-mainline from-csv --metadata examples/synthetic/metadata.json --sessions examples/synthetic/sessions.csv --members examples/synthetic/members.csv --bars examples/synthetic/bars.csv --output "$demo_dir/input.json"
market-mainline analyze --input "$demo_dir/input.json" --output "$demo_dir/result.json"
python -m json.tool "$demo_dir/result.json"
```

Use `inputs/` and `outputs/` for local data; both are ignored. Do not commit provider exports or credentials. Each input declares `amount_unit` as `CNY` or `thousand_CNY`, consistently for all bars. Turnover is never adjusted or inferred from price times volume.

## Algorithm and Python API

The method requires the final 26 sessions, checking every bar for validity. It uses 5- and 20-session adjusted-price returns, median returns of all valid declared members as benchmarks, industry medians, positive-return breadth, and last-5 versus prior-20 original turnover shares. The oldest validity bar is outside every numerical window.

Industry scores weight relative 20-day return, relative 5-day return, breadth, and turnover-share-ratio percentiles at 45%, 20%, 20%, and 15%. Positive absolute and relative returns plus breadth and turnover gates select at most three industries. Candidate scores weight relative 20-day, relative 5-day, and turnover-ratio percentiles at 50%, 25%, and 25%, selecting at most 20 stocks after trend and eligibility gates. All thresholds and tie rules are fixed in the [algorithm specification](docs/algorithm.md).

This Python example runs offline from the clone after installation.

<!-- offline: python -->
```python
from market_mainline import compute_mainline, load_input, dump_result

data = load_input("examples/synthetic/input.json")
result = compute_mainline(data)
empty = compute_mainline(data, eligible_codes=[])
assert empty["industries"] == result["industries"]
assert empty["leading_industries"] == result["leading_industries"]
assert empty["candidates"] == []
print(dump_result({
    "status": result["status"],
    "leading_industries": result["leading_industries"],
    "candidate_codes": [row["code"] for row in result["candidates"]],
    "coverage": {key: result["coverage"][key]
                 for key in ("price_ratio", "classified_valid_ratio")},
}), end="")
```

`compute_mainline` validates all supplied bars and leaves input objects unchanged. Invalid input raises `MainlineInputError` with `code` and `path`. The [input/output reference](docs/input-output.md) covers complete shapes, CLI flags, errors, and statuses. The [JSON Schema](schemas/input.schema.json) supports editors; Python validation also checks date validity, ordering, cross-field constraints, and finite arithmetic.

## Limits

Leadership is relative to the declared universe, not all-market or thematic leadership. A dated snapshot is not historical point-in-time reconstruction. `as_of` declares a snapshot date, not the download time; a next-day download does not prove prior availability. Applying current classification or membership to old prices can bias interpretation. The tool reports caller declarations and cannot verify their provenance or freshness.

Missing or stale fields can reduce coverage. Confirmed suspension anywhere in the window excludes a member conservatively, including partial-day events. Unknown suspension evidence is reported separately and does not certify trading eligibility. Identifier syntax does not establish listing validity. Ordinary finite float arithmetic has finite precision; arithmetic overflow fails explicitly. This method has no profitability validation and no broker integration.

## Tech stack

- **Runtime:** Python 3.11–3.14, standard library only.
- **Packaging:** setuptools build backend; install from this repository or a locally built wheel.
- **Development:** pytest, wheel build, and a clean-install offline smoke script.
- **CI:** GitHub Actions runs tests, wheel build, and offline smoke on Python 3.11, 3.12, 3.13, and 3.14.
- **Data:** JSON input and CSV files; no provider SDK, database, or network client.

## Development and license

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m pip wheel --no-deps --wheel-dir dist .
python scripts/smoke_install.py --wheel dist/market_mainline-0.1.0-py3-none-any.whl
```

CI runs unit tests, wheel building, and clean-install offline smoke on Python 3.11, 3.12, 3.13, and 3.14. Test/build tooling preparation can use the network; analysis does not.

Code and invented examples use the [MIT license](LICENSE). Extracted calculation and validation retain attribution to Vibe-Trading Contributors, with contributions by Market Mainline Contributors. Third-party market-data rights remain with their respective providers; the code license grants no redistribution rights over their data.
