# Assemble authorized market data

[README](../README.md) · [Input/output](input-output.md) · [Algorithm](algorithm.md)

The package works offline on caller-supplied files. The recipes below use official documentation verified on 2026-12-05. They are reference calls for users with their own authorized exports, not offline examples, connected accounts, free-access promises, or an included fetcher. Check current endpoint access, completeness and terms with the provider. No provider SDK is required to run the package.

## Official sources and field recipes

[China Securities Index](https://www.csindex.com.cn/) publishes CSI300 methodology and constituent announcements. The [Shanghai exchange](https://www.sse.com.cn/) and [Shenzhen exchange](https://www.szse.cn/) publish exchange calendars and suspension notices. Use [Tushare](https://tushare.pro/) for its current service terms and access requirements; the exact documented field recipes are below.

| Needed data | Official documentation | Reference recipe and meaning |
| --- | --- | --- |
| Exchange sessions | [trade_cal](https://tushare.pro/document/2?doc_id=26) | `trade_cal(exchange="SSE", start_date=START, end_date=SIGNAL, is_open="1", fields="exchange,cal_date,is_open,pretrade_date")`. Sort `cal_date` ascending and verify at least 26 sessions through signal. Use the matching exchange calendar for another scope. |
| Raw price and turnover | [daily](https://tushare.pro/document/2?doc_id=27) | `daily(trade_date=DAY, fields="ts_code,trade_date,close,amount")` for every required session, filtered to declared members. `close` is unadjusted; `amount` is original turnover in thousand CNY, excluding after-hours turnover according to the page. |
| Adjustment factors | [adj_factor](https://tushare.pro/document/2?doc_id=28) | `adj_factor(trade_date=DAY, fields="ts_code,trade_date,adj_factor")`. Join by identical code and date; multiply raw close by its same-date factor exactly once. |
| Dated CSI300 membership | [index_weight](https://tushare.pro/document/2?doc_id=96) | `index_weight(index_code="399300.SZ", start_date=START, end_date=SIGNAL, fields="index_code,con_code,trade_date,weight")`. Inspect distinct returned dates and choose one complete returned snapshot no later than signal. Record that exact date in `universe.as_of`. |
| Current industry map | [stock_basic](https://tushare.pro/document/2?doc_id=25) | `stock_basic(exchange="", list_status="L", fields="ts_code,industry,list_status,list_date,delist_date")`. Join members only. If a member is absent, query its supported status explicitly or retain it unclassified. Do not drop it from the universe. |
| Positive suspension evidence | [suspend_d](https://tushare.pro/document/2?doc_id=214) | `suspend_d(trade_date=DAY, suspend_type="S", fields="ts_code,trade_date,suspend_type,suspend_timing")`. A same-day S event, even partial-day, maps conservatively to `suspended=true`. |

`index_weight` documents monthly snapshots. Do not assume daily membership, union several dates, assume one request returns one snapshot, or label a latest snapshot historical reconstruction. Weights are not algorithm inputs. If the intended snapshot is missing or incomplete, stop assembly or declare the actual custom universe. Do not fabricate a complete CSI300 claim.

`stock_basic.industry` is current basic information. There is no historical classification date argument in this endpoint. `classification.as_of` declares the snapshot date; it is not the download clock. Record the observation/download timestamp separately in local provenance. A next-day download does not establish that the data was known on the previous signal day. Without evidence supporting an earlier snapshot date, do not backdate the current map to evade validation; obtain an appropriate dated source or keep that analysis unsupported. Current industry applied to old prices is not historical PIT classification.

An R resumption row is not an S event. Set false only when a successful complete source query supports no S event for that code/date. Failed, denied, truncated or unqueried suspension coverage stays unknown (blank/null). The detector conservatively excludes every confirmed suspension within its 26-session window, including partial-day events. Missing daily rows during suspension are not known zero returns, zero amounts, or permission to forward-fill.

## Collection and assembly process

1. Choose the signal date and a dated member list. `universe.as_of` and `classification.as_of` declare their respective snapshot dates, not retrieval timestamps. Record the exact dates, their meaning, the source and the separate observation/download time. A download after the signal date cannot by itself prove prior availability. Keep retrieval provenance in your local records without request secrets. Output metadata declares snapshot facts but the tool does not verify them.
2. Request a sufficiently broad range of exchange open sessions. Inspect the response and verify the returned count through signal. The required history is 26 trading sessions, not 26 calendar days or generated weekdays. The committed weekday calendar is purely synthetic.
3. Collect raw daily rows, same-date factors and suspension evidence on matching dates. Check request success, truncation, pagination/completeness and duplicate code/date keys before joining. A failed retrieval differs from a successful response with zero rows. Do not represent both as known absence.
4. Filter to the declared members, join raw close and factors exactly by code/date, retain unclassified members, normalize dates and sort within each code. Reject duplicate joins instead of aggregating. Omit an absent bar or leave genuinely missing cells blank; never invent prices, factors, turnover or suspension state. Keep unknown suspension flags blank.
5. Export the exact `metadata.json`, `sessions.csv`, `members.csv`, and `bars.csv` shapes from the [CSV contract](input-output.md#csv-assembly). Run `from-csv`, then `analyze`. Local `inputs/` and `outputs/` are ignored; retain provider data there only when permitted.

This export sketch operates on rows **already acquired and checked by the caller**. It is a preparation recipe rather than a runnable offline quickstart: `metadata`, `session_rows`, `member_rows`, and `bar_rows` are your own objects. They must have exactly the documented fields. Convert suspension values to lowercase strings or blank before export; preserve codes as strings.

```python
import csv
import json
from pathlib import Path

folder = Path("inputs")
folder.mkdir(exist_ok=True)
with (folder / "metadata.json").open("x", encoding="utf-8") as stream:
    json.dump(metadata, stream, ensure_ascii=False, indent=2, allow_nan=False)
    stream.write("\n")
for filename, fields, rows in (
    ("sessions.csv", ["trade_date"], session_rows),
    ("members.csv", ["ts_code", "industry"], member_rows),
    ("bars.csv", ["ts_code", "trade_date", "close", "adj_factor", "amount", "suspended"], bar_rows),
):
    with (folder / filename).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
```

No hidden data preparation is required to run the committed demo. This exact ingestion route is immediately runnable offline after package installation from the clone.

<!-- offline: csv-guide -->
```sh
demo_dir=$(mktemp -d)
trap 'rm -rf "$demo_dir"' EXIT
market-mainline from-csv --metadata examples/synthetic/metadata.json --sessions examples/synthetic/sessions.csv --members examples/synthetic/members.csv --bars examples/synthetic/bars.csv --output "$demo_dir/input.json"
market-mainline analyze --input "$demo_dir/input.json" --output "$demo_dir/result.json"
python -m json.tool "$demo_dir/result.json"
```

The converter accepts a UTF-8 BOM and interleaved codes, but validates ascending bars within each code. It does not filter a provider export, infer membership, repair dates, remove duplicates, aggregate, or fill missing records. Correct those acquisition problems explicitly before conversion.

## Units, interpretation and rights

Every raw amount uses one unit declared as `CNY` or `thousand_CNY`. Tushare daily's documented amount unit is thousand CNY. If exporting CNY instead, convert **all** amounts consistently outside the algorithm and declare CNY. Uniform positive scaling changes raw amount sums but preserves turnover shares, amount ratios and scores up to float precision. Never adjust turnover by factors, infer it from adjusted close, or substitute `close*volume` for the original amount field.

A rising turnover share describes relative activity in the chosen universe. It is not buyer-minus-seller flow, institutional flow, net capital inflow or a probability. Different universe or classification snapshots can change medians, denominators and rankings.

Dated snapshots plus prices and factors do not reconstruct historical point-in-time membership or classification. Current membership on older prices introduces selection bias; current industry can introduce classification bias. The tool detects neither and describes only its declared scope, not full-market or thematic leadership. Stale or missing inputs are the caller's responsibility; available coverage diagnostics are not a freshness or provenance audit.

MIT covers this code and invented fixtures. It grants no third-party market-data redistribution rights. Obtain and retain only data your providers permit, and consult current terms for storage, use and redistribution. Public fixtures contain no provider output. No entitlement threshold, rate limit, historical PIT product or guaranteed access is asserted here.
