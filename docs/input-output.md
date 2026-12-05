# Input and output reference

[README](../README.md) · [Algorithm](algorithm.md) · [Data sources](data-sources.md) · [Input schema](../schemas/input.schema.json)

## Python API

```python
class MainlineInputError(ValueError):
    code: str
    path: str

def compute_mainline(data: Mapping[str, Any], *, eligible_codes: list[str] | None = None) -> dict[str, Any]: ...
def load_input(path: str | Path) -> dict[str, Any]: ...
def dump_result(result: Mapping[str, Any]) -> str: ...
```

Import these from `market_mainline`, together with `__version__`. `compute_mainline` performs no file/network/environment access, current-date lookup, or mutation of caller objects. Its returned lists and dictionaries share no mutable ownership with inputs. Every supplied bar is validated before any exclusion, including bars earlier than the final window or belonging to an otherwise excluded member.

`load_input` reads strict UTF-8 JSON and validates/normalizes it. JSON decoding rejects duplicate object keys at every depth and NaN/Infinity tokens. Python mappings cannot recover keys a caller already overwrote; that duplicate-key guarantee applies at JSON decoding, not to an already constructed dictionary. `dump_result` uses `ensure_ascii=False`, `sort_keys=True`, `indent=2`, `allow_nan=False`, with exactly one trailing newline. Mapping insertion order and member permutations do not affect serialized results. Histories must already be ordered.

Eligibility is a separate API argument, never a market input field. `None` includes all members. A list may be empty but must contain unique supported codes from the universe; output sorts it. Strings, tuples, non-string elements, duplicates, or outside codes raise `INVALID_ELIGIBLE_CODES`. Industry detection remains unchanged. An eligibility JSON **file** must contain a list; null is invalid in that file.

## Complete JSON input

The [complete executable sample](../examples/synthetic/input.json) contains 12 invented stocks and 312 invented bars. The root has exactly these fields.

| Key | Contract |
| --- | --- |
| `schema` | Exactly `market-mainline-input-v1` |
| `signal_date` | Final supplied session date |
| `universe` | Exactly `name`, `source`, `as_of`, `members` |
| `classification` | Exactly `name`, `source`, `as_of` |
| `amount_unit` | Exactly `CNY` or `thousand_CNY` |
| `sessions` | Nonempty, ascending, unique trading-session dates ending on signal date |
| `industries` | Map from member code to string or null; omissions mean unclassified |
| `histories` | Map from member code to ordered bar list; omissions mean empty history |

Reject unexpected keys at root, metadata objects and bars. Industry/history maps may contain only declared member keys. Metadata names and sources are nonempty strings after trimming. Output retains normalized caller declarations, not verified provenance. `universe.members` is a nonempty unique list matching `[0-9]{6}\.(SH|SZ|BJ)`; output and calculation sort members. Syntax does not establish listing existence or enforce 300 members.

Dates must be real Gregorian dates in canonical `YYYY-MM-DD` or `YYYYMMDD` form. Output always uses `YYYY-MM-DD`. Timestamps, padded whitespace, numeric dates, mixed widths and invalid leap days fail. Membership and classification `as_of` dates declare snapshot dates and cannot follow the signal date. They are not download timestamps; keep retrieval time separately in local provenance. Downloading data the next day does not prove it was known on the signal day. Earlier snapshots remain snapshots, without an inferred PIT guarantee. Normalize before checking uniqueness and ordering, so two spellings of one date are duplicates.

`sessions` is a caller-supplied exchange calendar. No weekday/calendar generation occurs. Earlier sessions may be supplied; only the final 26 are calculated. Fewer than 26 is a valid availability result. Missing the final signal session, future sessions, duplicate sessions, or unordered sessions is `INVALID_CALENDAR`.

Each bar has required `trade_date` and only these optional fields.

| Field | Contract |
| --- | --- |
| `ts_code` | If present, must exactly match its history key |
| `close` | Raw unadjusted close; finite int/float or null/missing |
| `adj_factor` | Same-date adjustment factor; finite int/float or null/missing |
| `amount` | Original turnover in the declared unit; finite int/float or null/missing |
| `suspended` | true, false, null, or omitted |

Bars must be strictly ascending and unique after date normalization. Future bars and bars outside the **complete** calendar fail even outside the calculation window. JSON histories are never silently sorted or filtered.

Boolean numeric fields, numeric strings, NaN, infinity, and integers overflowing float conversion fail. Finite nonpositive values cause window data exclusions, as do missing/null window values. Non-window valid nonpositive or null fields do not change calculations. Individually finite fields may still overflow or underflow during arithmetic; nonfinite metrics, nonpositive adjusted prices, or nonpositive arithmetic denominators raise `NONFINITE_METRIC`.

Confirmed suspension anywhere in the 26-bar window excludes the stock. Null/omitted flags mean unknown. Unknown alone does not exclude complete positive data. Output reports unknown evidence among valid stocks. Classifications are trimmed; empty strings become null. Industry labels remain case-sensitive with Unicode ordering.

## CSV assembly

`from-csv` requires four offline files. It validates and writes input JSON, without analyzing or fetching data.

- `metadata.json` contains exactly `schema`, `signal_date`, `universe` **without members**, `classification`, and `amount_unit`.
- `sessions.csv` has the exact header `trade_date` and ascending unique dates.
- `members.csv` has the exact header `ts_code,industry`. Each member occurs once; a blank industry means null.
- `bars.csv` has the exact header `ts_code,trade_date,close,adj_factor,amount,suspended`. Rows may interleave codes but must ascend within each code. Empty numeric cells become null. Other numbers use finite float conversion. Suspension accepts only lowercase `true`, lowercase `false`, or blank (unknown).

All CSVs use UTF-8, allow a BOM, and are opened with `newline=""`. Identifiers remain strings. Malformed row widths, duplicate headers/codes/bars, unexpected columns, unknown bar codes and other boolean spellings fail. Headers must match exactly, including order. Conversion preserves every supplied code/date record and never deduplicates, aggregates, fills dates, forward-fills factors, guesses suspension, or invents a universe.

Prepare provider exports separately: filter to the declared membership, join exactly by code/date, check duplicates and completeness, normalize dates, and sort before conversion. The [source guide](data-sources.md) covers authorized collection and `csv.DictWriter` export. The committed [metadata](../examples/synthetic/metadata.json), [sessions](../examples/synthetic/sessions.csv), [members](../examples/synthetic/members.csv), and [bars](../examples/synthetic/bars.csv) implement this exact contract.

## CLI

```text
market-mainline --help
market-mainline --version
market-mainline analyze --input PATH_OR_DASH [--eligible-codes JSON_PATH] [--output PATH_OR_DASH]
market-mainline from-csv --metadata JSON_PATH --sessions CSV_PATH --members CSV_PATH --bars CSV_PATH [--output PATH_OR_DASH]
python -m market_mainline analyze --input PATH_OR_DASH
```

`analyze --input -` reads stdin. `--output` defaults to stdout; `-` also means stdout. Eligibility reads a JSON list file. `from-csv` has no eligibility or provider mode. Console and module entry points use the same implementation. Help, version and argparse usage use normal argparse text.

Successful JSON appears only on stdout or in the requested file. It contains no runtime timestamps, paths, banners or progress output. Serialize and validate fully before opening an output. Named files use exclusive creation, refusing existing paths including input files, and never truncate them.

| Exit | Meaning |
| --- | --- |
| 0 | Successful analysis (all three statuses) or CSV conversion |
| 2 | Invalid input, JSON, CSV, eligibility, or argparse usage |
| 3 | Input/output filesystem failure |

Data and I/O errors produce one JSON object on stderr and no success JSON, without a traceback or arbitrary invalid values. Example error shape:

```json
{"error":{"code":"INVALID_NUMBER","message":"Expected a finite number.","path":"/histories/990001.SZ/0/close"}}
```

Paths are JSON-pointer-like locations; `/` denotes the whole document or file operation. Messages are fixed explanations rather than echoes of arbitrary invalid values.

| Error code | Trigger |
| --- | --- |
| `INVALID_JSON` | Invalid UTF-8/JSON, duplicate JSON object key, nonstandard numeric token |
| `INVALID_INPUT` | Incorrect object shape, unexpected/missing field, scalar or metadata type |
| `INVALID_DATE` | Invalid/noncanonical date or future metadata snapshot |
| `INVALID_CODE` | Unsupported member identifier syntax |
| `INVALID_UNIVERSE` | Empty, non-list, or duplicate membership |
| `INVALID_CALENDAR` | Empty, non-list, unordered/duplicate calendar or missing final signal session |
| `INVALID_ELIGIBLE_CODES` | Incorrect list shape, duplicates, or outside identifiers |
| `INVALID_HISTORY` | Incorrect history map/list shape or unknown history code |
| `WRONG_SECURITY` | Bar `ts_code` differs from history key |
| `FUTURE_BAR` | Bar later than the signal |
| `UNORDERED_OR_DUPLICATE_BAR` | Nonascending or duplicate normalized bar date |
| `BAR_OUTSIDE_CALENDAR` | Bar date absent from the full supplied calendar |
| `INVALID_NUMBER` | Invalid/nonfinite supplied numeric value |
| `NONFINITE_METRIC` | Arithmetic produces a nonfinite metric or invalid positive denominator/price |
| `INVALID_CSV` | CSV syntax/header/width/member/boolean error |
| `IO_ERROR` | Missing/unreadable input or inability to exclusively create output |

CSV numeric and semantic validation can report the corresponding more specific JSON-contract code. All errors are validation results, not availability statuses.

## Analysis output

Exact top-level keys are `schema`, `signal_date`, `window_start`, `window_sessions`, `universe`, `classification`, `amount_unit`, `method`, `status`, `reason`, `coverage`, `data_quality`, `benchmark`, `industries`, `leading_industries`, `eligibility`, `candidates`, `candidate_evaluations`, `excluded_members`, and `notice`.

`schema` is `market-mainline-result-v1`. All dates are ISO. The window has at most 26 sessions and its first date is `window_start`. Universe and classification preserve normalized declarations with sorted members. `amount_unit` is unchanged. `notice` states universe-relative scope, caller snapshots, no probability/net-inflow meaning, and no profitability validation.

`method` has fixed fields:

```text
id = industry-mainline; version = 1; required_sessions = 26
minimum_global_coverage = 0.8; minimum_industry_coverage = 0.8
minimum_industry_members = 3; maximum_industries = 3; maximum_candidates = 20
industry_score_weights = {relative20_percentile: 0.45, relative5_percentile: 0.20,
                          breadth20: 0.20, amount_share_ratio_percentile: 0.15}
stock_score_weights = {relative20_percentile: 0.50, relative5_percentile: 0.25,
                       amount_ratio_percentile: 0.25}
return_basis = raw_close_times_same_date_adj_factor
amount_basis = original_turnover_last5_vs_prior20
benchmark = median_of_all_valid_declared_members
percentile = average_tied_zero_based_rank_divided_by_n_minus_1_singleton_half
```

`status`/`reason` pairs, in precedence order, are `unavailable`/`insufficient_sessions`, `unavailable`/`insufficient_global_coverage`, `no_clear_mainline`/`no_industry_passes_gate`, and `ok`/null. All-undersized industries with passing global coverage use `no_clear_mainline`. Empty eligibility preserves industry status. Unavailable always has zero leaders and candidates. See [full status rules](algorithm.md#status-decisions).

`coverage` has exactly `member_count`, `valid_price_count`, `classified_member_count`, `classified_valid_count`, `price_ratio`, and `classified_valid_ratio`. Both ratios divide by `member_count`. `data_quality` has `valid_members_with_unknown_suspension_evidence`, a sorted code list. `benchmark` is null if none are valid, otherwise exactly `return5` and `return20`.

Each industry row has `industry`, `member_count`, `valid_count`, `coverage`, `leading`, and `reasons`. Sufficient-data rows additionally have `return5`, `return20`, `relative5`, `relative20`, `breadth20`, `amount_share5`, `amount_share20`, `amount_share_ratio`, and `score`. All rows sort alphabetically; `leading_industries` contains selected labels in rank order, at most three. With no valid stocks, industry arrays are empty. Gate reasons and their ordering are specified in the [algorithm](algorithm.md#industry-metrics-and-leadership).

`eligibility` is `{"mode":"all_declared_members","codes":null}` for None, or `{"mode":"explicit_codes","codes":[...]}` for a sorted list. Evaluations contain each member in code order with base keys `code`, `industry`, `eligible`, `selected`, `reasons`. Valid rows add `return5`, `return20`, `adjusted_close`, `adjusted_ma20`, `amount5`, `amount20`, `amount_ratio`, `relative5`, `relative20`. Invalid rows omit those metrics. Only rank-pool rows receive `score`; the top 20 receive `rank` and selection. Over-cap rows retain score and add `research_pool_capacity` without rank. `candidates` copies complete selected rows in ranking order.

`excluded_members` contains exactly `code` and one data `reason` per invalid stock, sorted by code. Exclusion precedence and candidate-reason ordering are in [candidate evaluation](algorithm.md#candidate-evaluation-and-ranking) and [validity](algorithm.md#alignment-and-validity). These diagnostics distinguish outside eligibility, invalid data, failed stock trend, unavailable mainline, missing classification, unselected industry, and capacity limits.
