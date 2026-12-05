from copy import deepcopy
import math

import pytest

from market_mainline import MainlineInputError, compute_mainline
from market_mainline.io import decode_json


def assert_error(data, expected):
    with pytest.raises(MainlineInputError) as caught:
        compute_mainline(data)
    assert caught.value.code == expected
    assert caught.value.path.startswith("/")
    assert "Traceback" not in str(caught.value)


@pytest.mark.parametrize("value", ["2026-11-24", "2026-02-30", "2026-2-03", " 2026-11-23", "2026-11-23T00:00:00", 20261123, "2026112", "20260229"])
def test_dates(sample, value):
    sample["classification"]["as_of"] = value
    assert_error(sample, "INVALID_DATE")


def test_normalized_dates_and_metadata(sample):
    expected = compute_mainline(sample)
    for key in ("signal_date",):
        sample[key] = sample[key].replace("-", "")
    for key in ("universe", "classification"):
        sample[key]["as_of"] = sample[key]["as_of"].replace("-", "")
        sample[key]["name"] = " " + sample[key]["name"] + " "
    sample["sessions"] = [d.replace("-", "") for d in sample["sessions"]]
    for code, rows in sample["histories"].items():
        sample["industries"][code] = " " + sample["industries"][code] + " "
        for row in rows:
            row["trade_date"] = row["trade_date"].replace("-", "")
    assert compute_mainline(sample) == expected


@pytest.mark.parametrize("location", ["root", "universe", "classification", "bar"])
def test_extra_and_missing_keys(sample, location):
    target = {"root": sample, "universe": sample["universe"], "classification": sample["classification"],
              "bar": sample["histories"]["990001.SZ"][0]}[location]
    target["unexpected"] = 1
    assert_error(sample, "INVALID_INPUT")
    del target["unexpected"]
    del target["schema" if location == "root" else "name" if location != "bar" else "trade_date"]
    assert_error(sample, "INVALID_INPUT")


@pytest.mark.parametrize("value", [None, [], "", 1])
def test_root_shape(value):
    assert_error(value, "INVALID_INPUT")


@pytest.mark.parametrize("value", [[], None, "990001.SZ", ["990001.SZ", "990001.SZ"]])
def test_universe_shape(sample, value):
    sample["universe"]["members"] = value
    assert_error(sample, "INVALID_UNIVERSE")


@pytest.mark.parametrize("value", ["990001", "990001.US", " 990001.SZ", "９９０００１.SZ", 990001, None])
def test_codes(sample, value):
    sample["universe"]["members"][0] = value
    assert_error(sample, "INVALID_CODE")


@pytest.mark.parametrize("value", ["", " ", None, 7])
def test_metadata(sample, value):
    sample["universe"]["source"] = value
    assert_error(sample, "INVALID_INPUT")


@pytest.mark.parametrize("kind", ["short_end", "future", "duplicate", "normalized_duplicate", "unordered", "empty", "type"])
def test_calendar_errors(sample, kind):
    calendar = sample["sessions"]
    if kind == "short_end":
        calendar.pop()
    elif kind == "future":
        calendar.append("2026-11-24")
    elif kind == "duplicate":
        calendar.insert(0, calendar[0])
    elif kind == "normalized_duplicate":
        calendar.insert(0, calendar[0].replace("-", ""))
    elif kind == "unordered":
        calendar[0], calendar[1] = calendar[1], calendar[0]
    else:
        sample["sessions"] = [] if kind == "empty" else "20261123"
    assert_error(sample, "INVALID_CALENDAR")


@pytest.mark.parametrize("kind,expected", [
    ("future", "FUTURE_BAR"), ("duplicate", "UNORDERED_OR_DUPLICATE_BAR"),
    ("normalized_duplicate", "UNORDERED_OR_DUPLICATE_BAR"), ("unordered", "UNORDERED_OR_DUPLICATE_BAR"),
    ("outside", "BAR_OUTSIDE_CALENDAR"), ("wrong", "WRONG_SECURITY"), ("shape", "INVALID_INPUT"),
    ("rows", "INVALID_HISTORY"), ("unknown", "INVALID_HISTORY"),
])
def test_history_errors(sample, kind, expected):
    rows = sample["histories"]["990001.SZ"]
    if kind == "future":
        rows.append({"trade_date": "2026-11-24"})
    elif kind in ("duplicate", "normalized_duplicate"):
        row = deepcopy(rows[0])
        if kind == "normalized_duplicate":
            row["trade_date"] = row["trade_date"].replace("-", "")
        rows.insert(1, row)
    elif kind == "unordered":
        rows.reverse()
    elif kind == "outside":
        rows.insert(0, {"trade_date": "2026-10-16"})
    elif kind == "wrong":
        rows[0]["ts_code"] = "990002.SZ"
    elif kind == "shape":
        rows[0] = None
    elif kind == "rows":
        sample["histories"]["990001.SZ"] = {}
    else:
        sample["histories"]["999999.SZ"] = []
    assert_error(sample, expected)


@pytest.mark.parametrize("value", ["1", True, False, math.nan, math.inf, -math.inf, 10**400, {}, []])
@pytest.mark.parametrize("context", ["ordinary", "suspended", "short", "missing_bar", "old"])
def test_invalid_numbers_cannot_hide(sample, value, context):
    rows = sample["histories"]["990001.SZ"]
    if context == "suspended":
        rows[0]["suspended"] = True
    elif context == "short":
        sample["sessions"] = sample["sessions"][1:]
        for code in sample["histories"]:
            sample["histories"][code] = sample["histories"][code][1:]
        rows = sample["histories"]["990001.SZ"]
    elif context == "missing_bar":
        rows.pop(0)
    elif context == "old":
        sample["sessions"].insert(0, "2026-10-16")
        rows.insert(0, {"trade_date": "2026-10-16", "close": 1})
    rows[0]["close"] = value
    assert_error(sample, "INVALID_NUMBER")


@pytest.mark.parametrize("kind", ["price_product", "price_sum", "return", "amount_sum", "total_amount", "adjusted_underflow"])
def test_finite_arithmetic_failures(sample, kind):
    rows = sample["histories"]["990001.SZ"]
    if kind == "price_product":
        rows[0].update(close=1e308, adj_factor=1e308)
    elif kind == "price_sum":
        for row in rows:
            row["close"] = 1e308
    elif kind == "return":
        rows[5]["close"] = 1e-300
        rows[-1]["close"] = 1e100
    elif kind == "amount_sum":
        for row in rows:
            row["amount"] = 1e308
    elif kind == "total_amount":
        for stock in sample["histories"].values():
            for row in stock:
                row["amount"] = 1e306
    else:
        rows[0].update(close=5e-324, adj_factor=5e-324)
    assert_error(sample, "NONFINITE_METRIC")


@pytest.mark.parametrize("value", ["990001.SZ", ("990001.SZ",), [None], [1], ["999999.SZ"], ["990001.SZ", "990001.SZ"]])
def test_eligible_rejections(sample, value):
    with pytest.raises(MainlineInputError, match="declared universe") as caught:
        compute_mainline(sample, eligible_codes=value)
    assert caught.value.code == "INVALID_ELIGIBLE_CODES"


@pytest.mark.parametrize("value", [1, "false", [], {}])
def test_suspension_types(sample, value):
    sample["histories"]["990001.SZ"][0]["suspended"] = value
    assert_error(sample, "INVALID_INPUT")


@pytest.mark.parametrize("kind", ["industry_type", "industry_unknown", "industry_value", "amount_unit", "schema"])
def test_other_fields(sample, kind):
    if kind == "industry_type":
        sample["industries"] = []
    elif kind == "industry_unknown":
        sample["industries"]["999999.SZ"] = "A"
    elif kind == "industry_value":
        sample["industries"]["990001.SZ"] = 1
    elif kind == "amount_unit":
        sample["amount_unit"] = "USD"
    else:
        sample["schema"] = "wrong"
    assert_error(sample, "INVALID_INPUT")


@pytest.mark.parametrize("text", ['{"x":1,"x":2}', '{"x":{"a":1,"a":2}}', '{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}', '{', '1' * 5000])
def test_strict_json(text):
    with pytest.raises(MainlineInputError) as caught:
        decode_json(text)
    assert caught.value.code == "INVALID_JSON"
