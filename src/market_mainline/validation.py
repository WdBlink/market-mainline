# Copyright (c) 2026 Vibe-Trading Contributors
# Copyright (c) 2026 Market Mainline Contributors
# SPDX-License-Identifier: MIT
"""Strict input boundary; calculation receives normalized, privately owned data."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date
import math
import re
from typing import Any


class MainlineInputError(ValueError):
    """A stable error code and JSON-pointer-like path for invalid caller data."""

    def __init__(self, code: str, path: str, message: str) -> None:
        self.code = code
        self.path = path
        super().__init__(message)


def fail(code: str, path: str, message: str) -> None:
    raise MainlineInputError(code, path, message)


def _object(value: Any, required: set[str], optional: set[str], path: str) -> Mapping:
    if not isinstance(value, Mapping) or set(value) - required - optional or required - set(value):
        fail("INVALID_INPUT", path, "Expected an object with the documented keys.")
    return value


def _text(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        fail("INVALID_INPUT", path, "Expected a nonempty string.")
    return value.strip()


def day(value: Any, path: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2})", value):
        fail("INVALID_DATE", path, "Expected a valid canonical date.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        fail("INVALID_DATE", path, "Expected a valid canonical date.")


def code(value: Any, path: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{6}\.(?:SH|SZ|BJ)", value):
        fail("INVALID_CODE", path, "Expected a supported security identifier.")
    return value


def number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        fail("INVALID_NUMBER", path, "Expected a finite number.")
    try:
        result = float(value)
    except (ValueError, OverflowError):
        fail("INVALID_NUMBER", path, "Expected a finite number.")
    if not math.isfinite(result):
        fail("INVALID_NUMBER", path, "Expected a finite number.")
    return result


def validate_eligible(value: Any, members: list[str]) -> list[str] | None:
    if value is None:
        return None
    if (not isinstance(value, list) or any(not isinstance(v, str) for v in value)
            or len(set(value)) != len(value) or not set(value) <= set(members)):
        fail("INVALID_ELIGIBLE_CODES", "/eligible_codes", "Expected unique identifiers from the declared universe.")
    return sorted(value)


def _metadata(value: Any, path: str, signal: str, *, universe: bool = False) -> dict:
    required = {"name", "source", "as_of"} | ({"members"} if universe else set())
    obj = _object(value, required, set(), path)
    result = {key: _text(obj[key], path + "/" + key) for key in ("name", "source")}
    result["as_of"] = day(obj["as_of"], path + "/as_of")
    if result["as_of"] > signal:
        fail("INVALID_DATE", path + "/as_of", "Snapshot date cannot follow the signal date.")
    if universe:
        members = obj["members"]
        if not isinstance(members, list) or not members:
            fail("INVALID_UNIVERSE", path + "/members", "Expected a nonempty list of unique identifiers.")
        parsed = [code(v, path + "/members/" + str(i)) for i, v in enumerate(members)]
        if len(set(parsed)) != len(parsed):
            fail("INVALID_UNIVERSE", path + "/members", "Expected a nonempty list of unique identifiers.")
        result["members"] = sorted(parsed)
    return result


def validate_input(data: Mapping[str, Any]) -> dict[str, Any]:
    obj = _object(data, {"schema", "signal_date", "universe", "classification", "amount_unit",
                         "sessions", "industries", "histories"}, set(), "/")
    if obj["schema"] != "market-mainline-input-v1":
        fail("INVALID_INPUT", "/schema", "Unsupported input schema.")
    signal = day(obj["signal_date"], "/signal_date")
    universe = _metadata(obj["universe"], "/universe", signal, universe=True)
    classification = _metadata(obj["classification"], "/classification", signal)
    if obj["amount_unit"] not in ("CNY", "thousand_CNY"):
        fail("INVALID_INPUT", "/amount_unit", "Expected CNY or thousand_CNY.")
    raw_sessions = obj["sessions"]
    if not isinstance(raw_sessions, list) or not raw_sessions:
        fail("INVALID_CALENDAR", "/sessions", "Expected a nonempty ascending calendar ending on the signal date.")
    sessions = [day(v, "/sessions/" + str(i)) for i, v in enumerate(raw_sessions)]
    if sessions != sorted(set(sessions)) or sessions[-1] != signal:
        fail("INVALID_CALENDAR", "/sessions", "Expected a nonempty ascending calendar ending on the signal date.")
    members = universe["members"]
    member_set = set(members)
    industries = obj["industries"]
    histories = obj["histories"]
    if not isinstance(industries, Mapping) or not set(industries) <= member_set:
        fail("INVALID_INPUT", "/industries", "Expected an industry map keyed only by declared members.")
    if not isinstance(histories, Mapping) or not set(histories) <= member_set:
        fail("INVALID_HISTORY", "/histories", "Expected histories keyed only by declared members.")
    normalized_industries = {}
    normalized_histories = {}
    calendar = set(sessions)
    for member in members:
        label = industries.get(member)
        if label is not None and not isinstance(label, str):
            fail("INVALID_INPUT", "/industries/" + member, "Expected a string or null industry.")
        normalized_industries[member] = (label.strip() or None) if isinstance(label, str) else None
        rows = histories.get(member, [])
        if not isinstance(rows, list):
            fail("INVALID_HISTORY", "/histories/" + member, "Expected a list of bars.")
        parsed_rows = []
        previous = ""
        for index, raw in enumerate(rows):
            path = "/histories/" + member + "/" + str(index)
            row = _object(raw, {"trade_date"}, {"ts_code", "close", "adj_factor", "amount", "suspended"}, path)
            if "ts_code" in row and row["ts_code"] != member:
                fail("WRONG_SECURITY", path + "/ts_code", "Bar identifier must match its history key.")
            trade_date = day(row["trade_date"], path + "/trade_date")
            if trade_date > signal:
                fail("FUTURE_BAR", path + "/trade_date", "Bar cannot follow the signal date.")
            if trade_date <= previous:
                fail("UNORDERED_OR_DUPLICATE_BAR", path + "/trade_date", "Bars must be strictly ascending and unique.")
            if trade_date not in calendar:
                fail("BAR_OUTSIDE_CALENDAR", path + "/trade_date", "Bar date must belong to the supplied calendar.")
            previous = trade_date
            parsed = {"trade_date": trade_date}
            if "ts_code" in row:
                parsed["ts_code"] = member
            for field in ("close", "adj_factor", "amount"):
                if field in row:
                    parsed[field] = None if row[field] is None else number(row[field], path + "/" + field)
            if "suspended" in row:
                if row["suspended"] is not None and type(row["suspended"]) is not bool:
                    fail("INVALID_INPUT", path + "/suspended", "Expected a boolean or null suspension flag.")
                parsed["suspended"] = row["suspended"]
            parsed_rows.append(parsed)
        normalized_histories[member] = parsed_rows
    return {"schema": obj["schema"], "signal_date": signal, "universe": universe,
            "classification": classification, "amount_unit": obj["amount_unit"], "sessions": sessions,
            "industries": normalized_industries, "histories": normalized_histories}
