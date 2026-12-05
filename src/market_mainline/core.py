# Copyright (c) 2026 Vibe-Trading Contributors
# Copyright (c) 2026 Market Mainline Contributors
# SPDX-License-Identifier: MIT
"""Fixed descriptive industry leadership over a caller-declared universe."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from copy import deepcopy
import math
from statistics import median
from typing import Any

from .validation import fail, validate_eligible, validate_input

_METHOD = {
    "id": "industry-mainline", "version": 1, "required_sessions": 26,
    "minimum_global_coverage": 0.8, "minimum_industry_coverage": 0.8,
    "minimum_industry_members": 3, "maximum_industries": 3, "maximum_candidates": 20,
    "industry_score_weights": {"relative20_percentile": 0.45, "relative5_percentile": 0.2,
                               "breadth20": 0.2, "amount_share_ratio_percentile": 0.15},
    "stock_score_weights": {"relative20_percentile": 0.5, "relative5_percentile": 0.25,
                            "amount_ratio_percentile": 0.25},
    "return_basis": "raw_close_times_same_date_adj_factor",
    "amount_basis": "original_turnover_last5_vs_prior20",
    "benchmark": "median_of_all_valid_declared_members",
    "percentile": "average_tied_zero_based_rank_divided_by_n_minus_1_singleton_half",
}
_NOTICE = ("Describes industry leadership only inside the declared universe using caller-supplied "
           "membership and classification snapshots. Scores are not probabilities or net inflow measures. "
           "This method has no profitability validation.")


def _finite(value: float, path: str, *, positive: bool = False) -> float:
    if not math.isfinite(value) or (positive and value <= 0):
        fail("NONFINITE_METRIC", path, "Calculation requires finite metrics and positive denominators.")
    return value


def _percentiles(values: dict) -> dict:
    ordered = sorted(values.values())
    n = len(ordered)
    return {key: (0.5 if n == 1 else (ordered.index(value) + (ordered.count(value) - 1) / 2) / (n - 1))
            for key, value in values.items()}


def _stock_metrics(rows: list[dict], window: list[str], path: str) -> tuple[dict | None, str | None, bool]:
    by_day = {row["trade_date"]: row for row in rows}
    if len(window) < 26:
        return None, "insufficient_sessions", False
    if not set(window) <= set(by_day):
        return None, "missing_aligned_bar", False
    aligned = [by_day[day] for day in window]
    if any(row.get("suspended") is True for row in aligned):
        return None, "confirmed_suspension", False
    if any(row.get(field) is None for row in aligned for field in ("close", "adj_factor", "amount")):
        return None, "missing_price_factor_or_amount", False
    closes = [row["close"] for row in aligned]
    factors = [row["adj_factor"] for row in aligned]
    amounts = [row["amount"] for row in aligned]
    if any(value <= 0 for value in closes + factors):
        return None, "nonpositive_price_or_factor", False
    if any(value <= 0 for value in amounts):
        return None, "suspended_or_nonpositive_amount", False
    prices = [_finite(close * factor, path, positive=True) for close, factor in zip(closes, factors)]
    amount5 = _finite(sum(amounts[-5:]), path, positive=True)
    amount20 = _finite(sum(amounts[-25:-5]), path, positive=True)
    denominator = _finite(amount20 / 20, path, positive=True)
    metrics = {"return5": prices[-1] / prices[-6] - 1,
               "return20": prices[-1] / prices[-21] - 1,
               "adjusted_close": prices[-1], "adjusted_ma20": sum(prices[-20:]) / 20,
               "amount5": amount5, "amount20": amount20,
               "amount_ratio": (amount5 / 5) / denominator}
    for key, value in metrics.items():
        _finite(value, path + "/" + key)
    return metrics, None, any(row.get("suspended") is None for row in aligned)


def _industry_leadership(valid: dict, groups: dict, global_ok: bool) -> dict:
    result = {"benchmark": None, "industries": [], "leading_industries": []}
    if not valid:
        return result
    benchmark = {key: _finite(median(row[key] for row in valid.values()), "/benchmark/" + key)
                 for key in ("return5", "return20")}
    result["benchmark"] = benchmark
    for row in valid.values():
        row.update(relative5=_finite(row["return5"] - benchmark["return5"], "/benchmark/relative5"),
                   relative20=_finite(row["return20"] - benchmark["return20"], "/benchmark/relative20"))
    total5 = _finite(sum(row["amount5"] for row in valid.values()), "/industries/amount5", positive=True)
    total20 = _finite(sum(row["amount20"] for row in valid.values()), "/industries/amount20", positive=True)
    for industry, codes in sorted(groups.items()):
        sample = [valid[code] for code in codes if code in valid]
        row = {"industry": industry, "member_count": len(codes), "valid_count": len(sample),
               "coverage": len(sample) / len(codes), "leading": False, "reasons": []}
        if len(sample) < 3:
            row["reasons"].append("insufficient_industry_members")
        if row["coverage"] < 0.8:
            row["reasons"].append("insufficient_industry_coverage")
        if not row["reasons"]:
            r5, r20 = (median(v[key] for v in sample) for key in ("return5", "return20"))
            share5 = sum(v["amount5"] for v in sample) / total5
            share20 = _finite(sum(v["amount20"] for v in sample) / total20, "/industries/amount_share20", positive=True)
            ratio = share5 / share20
            row.update(return5=r5, return20=r20, relative5=r5 - benchmark["return5"],
                       relative20=r20 - benchmark["return20"],
                       breadth20=sum(v["return20"] > 0 for v in sample) / len(sample),
                       amount_share5=share5, amount_share20=share20, amount_share_ratio=ratio)
            for key, value in row.items():
                if isinstance(value, float):
                    _finite(value, "/industries/" + key)
        result["industries"].append(row)
    eligible = {row["industry"]: row for row in result["industries"] if not row["reasons"]}
    percentiles = {key: _percentiles({name: row[key] for name, row in eligible.items()})
                   for key in ("relative20", "relative5", "amount_share_ratio")}
    for name, row in eligible.items():
        row["score"] = (0.45 * percentiles["relative20"][name] + 0.2 * percentiles["relative5"][name]
                        + 0.2 * row["breadth20"] + 0.15 * percentiles["amount_share_ratio"][name])
        for key, threshold, inclusive in (("return20", 0, False), ("relative20", 0, False),
                                          ("relative5", 0, False), ("breadth20", 0.5, True),
                                          ("amount_share_ratio", 1, True)):
            if row[key] < threshold or (not inclusive and row[key] == threshold):
                row["reasons"].append(key + "_below_gate")
    leaders = sorted((row for row in eligible.values() if not row["reasons"]),
                     key=lambda row: (-row["score"], row["industry"]))[:3] if global_ok else []
    for row in leaders:
        row["leading"] = True
    result["leading_industries"] = [row["industry"] for row in leaders]
    return result


def _rank_candidates(evaluations: list) -> list:
    pool = {row["code"]: row for row in evaluations if not row["reasons"]}
    ranks = {key: _percentiles({code: row[key] for code, row in pool.items()})
             for key in ("relative20", "relative5", "amount_ratio")}
    for code, row in pool.items():
        row["score"] = (0.5 * ranks["relative20"][code] + 0.25 * ranks["relative5"][code]
                        + 0.25 * ranks["amount_ratio"][code])
    ordered = sorted(pool.values(), key=lambda row: (-row["score"], row["code"]))
    candidates = []
    for index, row in enumerate(ordered):
        if index < 20:
            row.update(rank=index + 1, selected=True)
            candidates.append(deepcopy(row))
        else:
            row["reasons"].append("research_pool_capacity")
    return candidates


def compute_mainline(data: Mapping[str, Any], *, eligible_codes: list[str] | None = None) -> dict[str, Any]:
    """Validate and calculate without I/O, ambient state, or mutation of input."""
    data = validate_input(data)
    members = data["universe"]["members"]
    eligible_codes = validate_eligible(eligible_codes, members)
    eligible_set = set(members if eligible_codes is None else eligible_codes)
    window = data["sessions"][-26:]
    result = {"schema": "market-mainline-result-v1", "signal_date": data["signal_date"],
              "window_start": window[0], "window_sessions": window, "universe": data["universe"],
              "classification": data["classification"], "amount_unit": data["amount_unit"],
              "method": deepcopy(_METHOD), "notice": _NOTICE, "status": "unavailable",
              "reason": "insufficient_sessions", "industries": [], "leading_industries": [],
              "benchmark": None, "candidates": [], "candidate_evaluations": [], "excluded_members": [],
              "data_quality": {"valid_members_with_unknown_suspension_evidence": []},
              "eligibility": {"mode": "all_declared_members" if eligible_codes is None else "explicit_codes",
                              "codes": eligible_codes}}
    valid = {}
    groups = defaultdict(list)
    for code in members:
        industry = data["industries"][code]
        if industry:
            groups[industry].append(code)
        metrics, reason, unknown = _stock_metrics(data["histories"][code], window, "/histories/" + code)
        if reason:
            result["excluded_members"].append({"code": code, "reason": reason})
        else:
            valid[code] = metrics
            if unknown:
                result["data_quality"]["valid_members_with_unknown_suspension_evidence"].append(code)
    classified_valid = sum(code in valid for codes in groups.values() for code in codes)
    coverage = {"member_count": len(members), "valid_price_count": len(valid),
                "classified_member_count": sum(map(len, groups.values())), "classified_valid_count": classified_valid,
                "price_ratio": len(valid) / len(members), "classified_valid_ratio": classified_valid / len(members)}
    result["coverage"] = coverage
    global_ok = len(window) == 26 and min(coverage["price_ratio"], coverage["classified_valid_ratio"]) >= 0.8
    if len(window) == 26 and not global_ok:
        result["reason"] = "insufficient_global_coverage"
    result.update(_industry_leadership(valid, groups, global_ok))
    if global_ok:
        leaders = result["leading_industries"]
        result.update(status="ok" if leaders else "no_clear_mainline", reason=None if leaders else "no_industry_passes_gate")
    exclusions = {row["code"]: row["reason"] for row in result["excluded_members"]}
    for code in members:
        industry = data["industries"][code]
        row = {"code": code, "industry": industry, "eligible": code in eligible_set, "selected": False, "reasons": []}
        if code not in eligible_set:
            row["reasons"].append("outside_eligible_pool")
        if code not in valid:
            row["reasons"].append(exclusions[code])
        else:
            row.update(valid[code])
            if row["return20"] <= 0:
                row["reasons"].append("nonpositive_return20")
            if row["adjusted_close"] <= row["adjusted_ma20"]:
                row["reasons"].append("not_above_adjusted_ma20")
        if not global_ok:
            row["reasons"].append("mainline_unavailable")
        if not industry:
            row["reasons"].append("missing_industry_classification")
        if not industry or industry not in result["leading_industries"]:
            row["reasons"].append("not_in_leading_industry")
        result["candidate_evaluations"].append(row)
    result["candidates"] = _rank_candidates(result["candidate_evaluations"])
    return result
