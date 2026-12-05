from copy import deepcopy
import json

import pytest

from market_mainline import compute_mainline, dump_result
from conftest import ROOT, codes, industries, make_data


def test_synthetic_summary(sample):
    expected = json.loads((ROOT / "examples/synthetic/expected-summary.json").read_text())
    result = compute_mainline(sample)
    assert result["status"] == expected["status"]
    assert result["reason"] is None
    assert result["window_start"] == expected["window_start"]
    assert len(result["window_sessions"]) == expected["window_session_count"]
    assert result["coverage"]["price_ratio"] == result["coverage"]["classified_valid_ratio"] == 1
    assert result["leading_industries"] == expected["leading_industries"]
    assert codes(result) == expected["candidate_codes"]
    assert result["benchmark"] == pytest.approx(expected["benchmark"], abs=1e-12)
    for label, score in expected["industry_scores"].items():
        assert industries(result)[label]["score"] == pytest.approx(score, abs=1e-12)
    for key, value in expected["stock_990001"].items():
        assert result["candidates"][0][key] == pytest.approx(value, abs=1e-12)
    eligible = compute_mainline(sample, eligible_codes=["990004.SZ", "990001.SZ"])
    assert codes(eligible) == ["990001.SZ", "990004.SZ"]
    assert [row["score"] for row in eligible["candidates"]] == [1, 0]
    assert dump_result({"industries": result["industries"]}) == dump_result({"industries": eligible["industries"]})


@pytest.mark.parametrize("pool", [None, [], ["990001.SZ"], ["990004.SZ", "990001.SZ"]])
def test_eligibility_isolation(sample, pool):
    base = compute_mainline(sample)
    result = compute_mainline(sample, eligible_codes=pool)
    for key in base:
        if key not in ("eligibility", "candidates", "candidate_evaluations"):
            assert result[key] == base[key]
    if pool == []:
        assert result["candidates"] == [] and result["status"] == "ok"
    if pool == ["990001.SZ"]:
        assert result["candidates"][0]["score"] == 0.5
    assert result == compute_mainline(sample, eligible_codes=None if pool is None else list(reversed(pool)))


def test_determinism_and_ownership(sample):
    snapshot = deepcopy(sample)
    result = compute_mainline(sample)
    shuffled = deepcopy(sample)
    shuffled["universe"]["members"].reverse()
    shuffled["histories"] = dict(reversed(list(shuffled["histories"].items())))
    shuffled["industries"] = dict(reversed(list(shuffled["industries"].items())))
    assert dump_result(result) == dump_result(compute_mainline(dict(reversed(list(shuffled.items())))))
    assert sample == snapshot
    result["universe"]["members"].clear()
    result["classification"]["name"] = "Changed"
    result["window_sessions"].clear()
    result["candidate_evaluations"][0]["reasons"].append("changed")
    assert sample == snapshot


def test_adjustment_and_amount_invariance(sample):
    original = compute_mainline(sample)
    scaled = deepcopy(sample)
    for index, rows in enumerate(scaled["histories"].values()):
        for row in rows:
            row["adj_factor"] *= 2 ** index
    changed = compute_mainline(scaled)
    assert codes(original) == codes(changed)
    assert original["industries"] == changed["industries"]
    assert [r["score"] for r in original["candidates"]] == [r["score"] for r in changed["candidates"]]
    split = deepcopy(sample)
    for rows in split["histories"].values():
        for row in rows[13:]:
            row["close"] /= 2
            row["adj_factor"] *= 2
    assert compute_mainline(split) == original
    amount_scaled = deepcopy(sample)
    amount_scaled["amount_unit"] = "CNY"
    for rows in amount_scaled["histories"].values():
        for row in rows:
            row["amount"] *= 1000
    converted = compute_mainline(amount_scaled)
    assert converted["industries"] == original["industries"]
    for left, right in zip(original["candidate_evaluations"], converted["candidate_evaluations"]):
        assert right["amount5"] == left["amount5"] * 1000
        assert right["amount20"] == left["amount20"] * 1000
        assert right["amount_ratio"] == left["amount_ratio"]
        assert right.get("score") == left.get("score")


def test_window_and_oldest_validity_bar(sample):
    original = compute_mainline(sample)
    sample["histories"]["990001.SZ"][0].update(amount=999999, close=1234, adj_factor=7)
    assert compute_mainline(sample) == original
    sample["histories"]["990001.SZ"][0]["amount"] = 0
    result = compute_mainline(sample)
    assert result["excluded_members"] == [{"code": "990001.SZ", "reason": "suspended_or_nonpositive_amount"}]
    assert result["status"] == "ok"
    earlier = deepcopy(sample)
    earlier["sessions"].insert(0, "2026-10-16")
    for code, rows in earlier["histories"].items():
        rows.insert(0, {"trade_date": "2026-10-16", "close": None, "amount": -1})
    assert compute_mainline(earlier) == result
    sample["sessions"] = sample["sessions"][1:]
    for code in sample["histories"]:
        sample["histories"][code] = sample["histories"][code][1:]
    short = compute_mainline(sample)
    assert short["status"] == "unavailable" and short["reason"] == "insufficient_sessions"
    assert not short["candidates"] and not short["leading_industries"]
    assert {row["reason"] for row in short["excluded_members"]} == {"insufficient_sessions"}


@pytest.mark.parametrize("mutation,reason", [
    ("missing_history", "missing_aligned_bar"), ("missing_bar", "missing_aligned_bar"),
    ("suspended", "confirmed_suspension"), ("missing_close", "missing_price_factor_or_amount"),
    ("null_factor", "missing_price_factor_or_amount"), ("negative_close", "nonpositive_price_or_factor"),
    ("zero_factor", "nonpositive_price_or_factor"), ("zero_amount", "suspended_or_nonpositive_amount"),
])
def test_exclusions(sample, mutation, reason):
    rows = sample["histories"]["990001.SZ"]
    if mutation == "missing_history":
        del sample["histories"]["990001.SZ"]
    elif mutation == "missing_bar":
        rows.pop(0)
    elif mutation == "suspended":
        rows[0].update(suspended=True, close=None, amount=-1)
    elif mutation == "missing_close":
        del rows[0]["close"]
    elif mutation == "null_factor":
        rows[0]["adj_factor"] = None
    elif mutation == "negative_close":
        rows[0].update(close=-1, amount=0)
    elif mutation == "zero_factor":
        rows[0]["adj_factor"] = 0
    else:
        rows[0]["amount"] = 0
    assert compute_mainline(sample)["excluded_members"][0] == {"code": "990001.SZ", "reason": reason}


def test_unknown_suspension(sample):
    result = compute_mainline(sample)
    del sample["histories"]["990001.SZ"][0]["suspended"]
    sample["histories"]["990004.SZ"][5]["suspended"] = None
    unknown = compute_mainline(sample)
    assert unknown["data_quality"]["valid_members_with_unknown_suspension_evidence"] == ["990001.SZ", "990004.SZ"]
    assert unknown["industries"] == result["industries"]
    assert unknown["candidates"] == result["candidates"]


@pytest.mark.parametrize("count,expected", [(8, 0.8), (7, 0.7)])
def test_global_price_coverage(sample, count, expected):
    data = make_data(sample, [("A", 5, 2, 2000), ("B", 5, 0, 500)])
    for code in data["universe"]["members"][count:]:
        del data["histories"][code]
    result = compute_mainline(data)
    assert result["coverage"]["price_ratio"] == expected
    assert (result["status"] == "unavailable") == (count < 8)
    if count < 8:
        assert result["reason"] == "insufficient_global_coverage"
        assert not result["leading_industries"] and not result["candidates"]


@pytest.mark.parametrize("count", [8, 7])
def test_classification_coverage_full_denominator(sample, count):
    data = make_data(sample, [("A", 5, 2, 2000), ("B", 5, 0, 500)])
    for code in data["universe"]["members"][count:]:
        data["industries"][code] = None
    result = compute_mainline(data)
    assert result["coverage"]["price_ratio"] == 1
    assert result["coverage"]["classified_valid_ratio"] == count / 10
    assert result["coverage"]["classified_member_count"] == count
    assert (result["status"] == "unavailable") == (count < 8)
    assert result["benchmark"]["return20"] == pytest.approx((150 / 110 - 1) / 2)
    row = industries(result)["A"]
    assert row["amount_share20"] == 0.5
    assert row["amount_share5"] == 0.8


@pytest.mark.parametrize("invalid,expected_reasons", [(1, []), (2, ["insufficient_industry_coverage"])])
def test_industry_coverage(sample, invalid, expected_reasons):
    data = make_data(sample, [("A", 5, 2, 2000), ("B", 15, 0, 500)])
    for code in data["universe"]["members"][:invalid]:
        data["histories"][code] = []
    row = industries(compute_mainline(data))["A"]
    assert row["coverage"] == (5 - invalid) / 5
    assert row["reasons"] == expected_reasons


def test_no_clear_status_includes_industry_data_failures(sample):
    flat = make_data(sample, [("A", 3, 0, 1000), ("B", 3, 0, 1000)])
    assert compute_mainline(flat)["status"] == "no_clear_mainline"
    data = make_data(sample, [(f"Group {i}", 2, i, 1000) for i in range(5)])
    result = compute_mainline(data)
    assert result["coverage"]["classified_valid_ratio"] == 1
    assert result["status"] == "no_clear_mainline" and result["reason"] == "no_industry_passes_gate"
    assert all(r["reasons"] == ["insufficient_industry_members"] for r in result["industries"])
    mixed = make_data(sample, [("A", 7, 2, 1000)] + [(f"Small {i}", 2, 0, 1000) for i in range(4)])
    for code in mixed["universe"]["members"][:2]:
        mixed["histories"][code] = []
    result = compute_mainline(mixed)
    assert result["coverage"]["price_ratio"] > .8
    assert result["status"] == "no_clear_mainline"
    assert industries(result)["A"]["reasons"] == ["insufficient_industry_coverage"]
    few = make_data(sample, [("A", 4, 1, 1000), ("B", 20, 0, 1000)])
    for code in few["universe"]["members"][:2]:
        few["histories"][code] = []
    assert industries(compute_mainline(few))["A"]["reasons"] == ["insufficient_industry_members", "insufficient_industry_coverage"]


def test_no_valid_members(sample):
    sample["histories"] = {}
    result = compute_mainline(sample)
    assert result["status"] == "unavailable"
    assert result["benchmark"] is None
    assert result["industries"] == []
    assert len(result["excluded_members"]) == 12


def test_ties_and_caps(sample):
    data = make_data(sample, [(label, 3, 2, 2000) for label in ("D", "C", "B", "A")] + [("Z", 15, 0, 500)])
    result = compute_mainline(data)
    assert result["leading_industries"] == ["A", "B", "C"]
    assert industries(result)["D"]["reasons"] == []
    assert industries(result)["D"]["leading"] is False
    # [0, high, high, high, high] has average high rank 2.5 / 4.
    assert industries(result)["A"]["score"] == pytest.approx(.45 * .625 + .2 * .625 + .2 + .15 * .625)
    data = make_data(sample, [("A", 21, 2, 2000), ("B", 24, 0, 500)])
    result = compute_mainline(data)
    assert len(result["candidates"]) == 20
    assert codes(result) == data["universe"]["members"][:20]
    over = result["candidate_evaluations"][20]
    assert over["score"] == .5 and not over["selected"] and "rank" not in over
    assert over["reasons"] == ["research_pool_capacity"]
    restricted = compute_mainline(data, eligible_codes=data["universe"]["members"][1:21])
    assert codes(restricted) == data["universe"]["members"][1:21]
    assert all(row["score"] == .5 for row in restricted["candidates"])


def test_exact_gate_boundaries(sample):
    data = make_data(sample, [("A", 4, 2, 1000), ("B", 8, 0, 1000)])
    for code in data["universe"]["members"][:2]:
        for row in data["histories"][code]:
            row["close"] = 100
    result = compute_mainline(data)
    row = industries(result)["A"]
    assert row["breadth20"] == .5 and row["amount_share_ratio"] == 1
    assert row["reasons"] == []
    assert result["candidate_evaluations"][0]["reasons"] == ["nonpositive_return20", "not_above_adjusted_ma20"]
    uniform = make_data(sample, [("A", 3, 2, 1000), ("B", 3, 2, 1000)])
    for row in compute_mainline(uniform)["industries"]:
        assert row["reasons"] == ["relative20_below_gate", "relative5_below_gate"]
    flat = make_data(sample, [("A", 3, 0, 1000), ("B", 3, 0, 1000)])
    assert industries(compute_mainline(flat))["A"]["reasons"] == [
        "return20_below_gate", "relative20_below_gate", "relative5_below_gate", "breadth20_below_gate"]
    # A positive 20-session return can still finish exactly at MA20.
    data = make_data(sample, [("A", 3, 2, 2000), ("B", 6, 0, 500)])
    rows = data["histories"]["990001.SZ"]
    for index, bar in enumerate(rows):
        bar["close"] = 100 if index <= 5 else 120
    evaluation = compute_mainline(data)["candidate_evaluations"][0]
    assert evaluation["return20"] > 0 and evaluation["adjusted_close"] == evaluation["adjusted_ma20"]
    assert "not_above_adjusted_ma20" in evaluation["reasons"]


def test_average_tied_stock_percentiles(sample):
    data = make_data(sample, [("A", 3, 1, 2000), ("B", 6, 0, 500)])
    for i, row in enumerate(data["histories"]["990003.SZ"]):
        row["close"] = 100 + 3 * i
    result = compute_mainline(data)
    assert codes(result) == ["990003.SZ", "990001.SZ", "990002.SZ"]
    assert [row["score"] for row in result["candidates"]] == [.875, .3125, .3125]


def test_industry_percentiles_precede_market_gates(sample):
    result = compute_mainline(sample)
    # Four sufficiently sized industries participate, including two failed market gates.
    assert industries(result)["Synthetic Solar"]["score"] == pytest.approx(1)
    assert industries(result)["Synthetic Industrials"]["score"] == pytest.approx(.45 * 2/3 + .2 * 2/3 + .2 + .15 * 2/3)
