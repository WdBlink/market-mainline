"""Strict JSON and lossless offline CSV assembly."""
from __future__ import annotations

from collections.abc import Mapping
import csv
import json
from pathlib import Path
from typing import Any

from .validation import MainlineInputError, fail, number, validate_input


def _pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            fail("INVALID_JSON", "/", "Duplicate JSON object keys are not allowed.")
        result[key] = value
    return result


def _constant(value: str) -> None:
    fail("INVALID_JSON", "/", "Nonstandard JSON numeric constants are not allowed.")


def decode_json(text: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, MainlineInputError):
            raise
        fail("INVALID_JSON", "/", "Expected valid JSON without duplicate keys or nonstandard numbers.")


def read_json(path: str | Path) -> Any:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeError:
        fail("INVALID_JSON", "/", "Expected UTF-8 JSON.")
    return decode_json(text)


def load_input(path: str | Path) -> dict[str, Any]:
    """Read strict UTF-8 JSON and return normalized, validated input."""
    return validate_input(read_json(path))


def dump_result(result: Mapping[str, Any]) -> str:
    """Serialize deterministically with exactly one trailing newline."""
    return json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def write_output(text: str, path: str | None) -> None:
    text.encode("utf-8")
    if path is None or path == "-":
        import sys
        sys.stdout.write(text)
    else:
        with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)


def _csv_rows(path: str | Path, fields: list[str], label: str) -> list[dict]:
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            if next(reader, None) != fields:
                fail("INVALID_CSV", "/" + label, "CSV header must exactly match the documented columns.")
            rows = []
            for index, values in enumerate(reader, 2):
                if len(values) != len(fields):
                    fail("INVALID_CSV", "/" + label + "/" + str(index), "CSV row has an incorrect field count.")
                rows.append(dict(zip(fields, values)))
            return rows
    except (csv.Error, UnicodeError):
        fail("INVALID_CSV", "/" + label, "Expected well-formed UTF-8 CSV.")


def from_csv(metadata: str | Path, sessions: str | Path, members: str | Path, bars: str | Path) -> dict:
    """Assemble input without sorting, deduplicating, filling, or provider access."""
    data = read_json(metadata)
    if (not isinstance(data, dict) or set(data) != {"schema", "signal_date", "universe", "classification", "amount_unit"}
            or not isinstance(data.get("universe"), dict) or set(data["universe"]) != {"name", "source", "as_of"}):
        fail("INVALID_INPUT", "/", "Expected metadata without histories, industries, sessions, or members.")
    session_rows = _csv_rows(sessions, ["trade_date"], "sessions")
    member_rows = _csv_rows(members, ["ts_code", "industry"], "members")
    member_codes = [row["ts_code"] for row in member_rows]
    if len(set(member_codes)) != len(member_codes):
        fail("INVALID_CSV", "/members", "CSV members must be unique.")
    data["universe"]["members"] = member_codes
    data["sessions"] = [row["trade_date"] for row in session_rows]
    data["industries"] = {row["ts_code"]: row["industry"] or None for row in member_rows}
    histories = {code: [] for code in member_codes}
    rows = _csv_rows(bars, ["ts_code", "trade_date", "close", "adj_factor", "amount", "suspended"], "bars")
    for index, row in enumerate(rows, 2):
        path = "/bars/" + str(index)
        code = row["ts_code"]
        if code not in histories:
            fail("INVALID_CSV", path + "/ts_code", "CSV bar must identify a declared member.")
        for field in ("close", "adj_factor", "amount"):
            value = row[field]
            if value == "":
                row[field] = None
            else:
                try:
                    parsed = float(value)
                except (ValueError, OverflowError):
                    fail("INVALID_NUMBER", path + "/" + field, "Expected a finite number.")
                row[field] = number(parsed, path + "/" + field)
        if row["suspended"] not in ("true", "false", ""):
            fail("INVALID_CSV", path + "/suspended", "Expected true, false, or an empty suspension cell.")
        row["suspended"] = {"true": True, "false": False, "": None}[row["suspended"]]
        histories[code].append(row)
    data["histories"] = histories
    return validate_input(data)
