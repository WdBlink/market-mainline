import csv
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

from market_mainline import MainlineInputError, compute_mainline, dump_result, load_input
from market_mainline.io import from_csv
from conftest import ROOT, make_data

SAMPLE = ROOT / "examples/synthetic"


def run_cli(*args, input=None):
    return subprocess.run([sys.executable, "-m", "market_mainline", *map(str, args)], input=input,
                          capture_output=True, text=True)


def test_roundtrip_json_and_csv(sample):
    assembled = from_csv(*(SAMPLE / name for name in ("metadata.json", "sessions.csv", "members.csv", "bars.csv")))
    loaded = load_input(SAMPLE / "input.json")
    assert assembled == loaded
    assert compute_mainline(assembled) == compute_mainline(sample)
    text = dump_result(compute_mainline(sample))
    assert text.endswith("\n") and not text.endswith("\n\n")
    assert dump_result(json.loads(text)) == text
    with pytest.raises(ValueError):
        dump_result({"value": float("nan")})


def test_cli_paths_stdin_and_module(sample):
    command = run_cli("analyze", "--input", SAMPLE / "input.json")
    assert command.returncode == 0 and command.stderr == ""
    expected = dump_result(compute_mainline(sample))
    assert command.stdout == expected
    assert run_cli("analyze", "--input", "-", "--output", "-", input=json.dumps(sample)).stdout == expected
    executable = Path(sys.executable).parent / "market-mainline"
    console = subprocess.run([str(executable), "analyze", "--input", str(SAMPLE / "input.json")], capture_output=True, text=True)
    assert console.returncode == 0 and console.stdout == expected and console.stderr == ""
    for args in (("--help",), ("--version",), ("analyze", "--help"), ("from-csv", "--help")):
        assert run_cli(*args).returncode == 0
    assert "0.1.0" in run_cli("--version").stdout


def test_cli_eligibility_and_usage(tmp_path):
    subset = run_cli("analyze", "--input", SAMPLE / "input.json", "--eligible-codes", SAMPLE / "eligible.json")
    assert subset.returncode == 0
    assert [r["code"] for r in json.loads(subset.stdout)["candidates"]] == ["990001.SZ", "990004.SZ"]
    empty = run_cli("analyze", "--input", SAMPLE / "input.json", "--eligible-codes", SAMPLE / "eligible-empty.json")
    assert empty.returncode == 0 and json.loads(empty.stdout)["candidates"] == []
    invalid = tmp_path / "pool.json"
    for value in (None, "990001.SZ", ["999999.SZ"], ["990001.SZ", "990001.SZ"]):
        invalid.write_text(json.dumps(value))
        command = run_cli("analyze", "--input", SAMPLE / "input.json", "--eligible-codes", invalid)
        assert command.returncode == 2 and command.stdout == ""
        assert json.loads(command.stderr)["error"]["code"] == "INVALID_ELIGIBLE_CODES"
    assert run_cli("analyze").returncode == 2
    assert run_cli("from-csv", "--provider", "anything").returncode == 2


def test_output_exclusive_and_validation_first(sample, tmp_path):
    target = tmp_path / "result.json"
    args = ("analyze", "--input", SAMPLE / "input.json", "--output", target)
    assert run_cli(*args).returncode == 0
    content = target.read_bytes()
    refused = run_cli(*args)
    assert refused.returncode == 3 and refused.stdout == ""
    assert json.loads(refused.stderr)["error"]["code"] == "IO_ERROR"
    assert target.read_bytes() == content
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{}')
    missing_output = tmp_path / "new.json"
    command = run_cli("analyze", "--input", invalid, "--output", missing_output)
    assert command.returncode == 2 and not missing_output.exists()
    command = run_cli("analyze", "--input", tmp_path / "absent")
    assert command.returncode == 3 and command.stdout == ""
    assert "Traceback" not in command.stderr
    command = run_cli("analyze", "--input", "-", input='{"a":1,"a":2}')
    assert command.returncode == 2 and json.loads(command.stderr)["error"]["code"] == "INVALID_JSON"


def test_unencodable_text_fails_before_output_creation(sample, tmp_path):
    sample["universe"]["name"] = chr(0xD800)
    target = tmp_path / "result.json"
    result = run_cli("analyze", "--input", "-", "--output", target, input=json.dumps(sample))
    assert result.returncode == 2 and not target.exists() and not result.stdout
    assert json.loads(result.stderr)["error"]["code"] == "INVALID_INPUT"


@pytest.mark.parametrize("kind", ["flat", "short"])
def test_available_input_statuses_exit_zero(sample, kind):
    data = make_data(sample, [("A", 3, 0, 1000), ("B", 3, 0, 1000)])
    if kind == "short":
        data["sessions"] = data["sessions"][1:]
        for code in data["histories"]:
            data["histories"][code] = data["histories"][code][1:]
    command = run_cli("analyze", "--input", "-", input=json.dumps(data))
    assert command.returncode == 0 and not command.stderr
    assert json.loads(command.stdout)["status"] == ("unavailable" if kind == "short" else "no_clear_mainline")


@pytest.fixture
def csv_files(tmp_path):
    for path in SAMPLE.glob("*"):
        if path.suffix in (".csv", ".json"):
            (tmp_path / path.name).write_bytes(path.read_bytes())
    return tmp_path


def convert(folder):
    return from_csv(*(folder / name for name in ("metadata.json", "sessions.csv", "members.csv", "bars.csv")))


def test_csv_bom_blanks_and_interleaving(csv_files):
    for name in ("sessions.csv", "members.csv", "bars.csv"):
        path = csv_files / name
        path.write_text("﻿" + path.read_text())
    path = csv_files / "bars.csv"
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    rows[0].update(close="", suspended="")
    rows.sort(key=lambda row: (row["trade_date"], row["ts_code"]))
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    parsed = convert(csv_files)
    assert parsed["histories"]["990001.SZ"][0]["close"] is None
    assert parsed["histories"]["990001.SZ"][0]["suspended"] is None


@pytest.mark.parametrize("kind", ["header", "duplicate_header", "width", "duplicate_code", "duplicate_bar", "unordered", "unknown", "boolean", "infinity", "number", "missing_identifier", "metadata", "malformed"])
def test_csv_errors(csv_files, kind):
    name = "members.csv" if kind == "duplicate_code" else "bars.csv"
    path = csv_files / name
    lines = path.read_text().splitlines()
    if kind == "header":
        lines[0] += ",extra"
    elif kind == "duplicate_header":
        lines[0] = "ts_code,trade_date,close,close,amount,suspended"
    elif kind == "width":
        lines[1] += ",extra"
    elif kind in ("duplicate_code", "duplicate_bar"):
        lines.insert(2, lines[1])
    elif kind == "unordered":
        lines[1], lines[2] = lines[2], lines[1]
    elif kind == "unknown":
        lines[1] = lines[1].replace("990001.SZ", "999999.SZ")
    elif kind == "boolean":
        lines[1] = lines[1].replace("false", "False")
    elif kind == "infinity":
        parts = lines[1].split(","); parts[2] = "inf"; lines[1] = ",".join(parts)
    elif kind == "number":
        parts = lines[1].split(","); parts[2] = "bad"; lines[1] = ",".join(parts)
    elif kind == "missing_identifier":
        lines[1] = lines[1].replace("990001.SZ", "")
    elif kind == "metadata":
        data = json.loads((csv_files / "metadata.json").read_text())
        data["universe"]["members"] = []
        (csv_files / "metadata.json").write_text(json.dumps(data))
    else:
        lines[1] = '"unterminated'
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(MainlineInputError):
        convert(csv_files)


def test_csv_cli(tmp_path, sample):
    target = tmp_path / "input.json"
    args = ["from-csv"]
    for flag, name in (("metadata", "metadata.json"), ("sessions", "sessions.csv"), ("members", "members.csv"), ("bars", "bars.csv")):
        args += ["--" + flag, str(SAMPLE / name)]
    command = run_cli(*args, "--output", target)
    assert command.returncode == 0 and not command.stdout and not command.stderr
    assert load_input(target) == load_input(SAMPLE / "input.json")
    assert json.loads(run_cli("analyze", "--input", target).stdout) == compute_mainline(sample)
