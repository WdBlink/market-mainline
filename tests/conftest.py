from copy import deepcopy
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sample():
    return json.loads((ROOT / "examples/synthetic/input.json").read_text())


def make_data(sample, groups):
    """groups is a sequence of (label, member count, price slope, last5 amount)."""
    data = deepcopy(sample)
    data["universe"]["members"] = []
    data["industries"] = {}
    data["histories"] = {}
    for label, count, slope, amount in groups:
        for _ in range(count):
            code = f"99{len(data['histories']) + 1:04d}.SZ"
            data["universe"]["members"].append(code)
            data["industries"][code] = label
            data["histories"][code] = [
                {"ts_code": code, "trade_date": day, "close": 100 + slope * index,
                 "adj_factor": 1.0, "amount": 1000.0 if index <= 20 else amount, "suspended": False}
                for index, day in enumerate(data["sessions"])]
    return data


def codes(result):
    return [row["code"] for row in result["candidates"]]


def industries(result):
    return {row["industry"]: row for row in result["industries"]}
