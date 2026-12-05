"""Offline command-line interface."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .core import compute_mainline
from .io import decode_json, dump_result, from_csv, load_input, read_json, write_output
from .validation import MainlineInputError, fail


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="market-mainline", description="Describe industry leadership in a declared universe.")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze", help="Analyze caller-supplied market JSON offline.")
    analyze.add_argument("--input", required=True, help="Input JSON path, or - for stdin.")
    analyze.add_argument("--eligible-codes", help="JSON file containing a unique subset of declared identifiers.")
    analyze.add_argument("--output", help="New output path, or - for stdout (default).")
    convert = commands.add_parser("from-csv", help="Assemble and validate input JSON from offline CSV files.")
    for name in ("metadata", "sessions", "members", "bars"):
        convert.add_argument("--" + name, required=True, help=name.capitalize() + " file path.")
    convert.add_argument("--output", help="New output path, or - for stdout (default).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "analyze":
            data = decode_json(sys.stdin.read()) if args.input == "-" else load_input(args.input)
            eligible = None
            if args.eligible_codes is not None:
                eligible = read_json(args.eligible_codes)
                if not isinstance(eligible, list):
                    fail("INVALID_ELIGIBLE_CODES", "/eligible_codes", "Expected a JSON list of declared identifiers.")
            result = compute_mainline(data, eligible_codes=eligible)
        else:
            result = from_csv(args.metadata, args.sessions, args.members, args.bars)
        text = dump_result(result)
        write_output(text, args.output)
        return 0
    except MainlineInputError as exc:
        error = {"code": exc.code, "message": str(exc), "path": exc.path}
        exit_code = 2
    except OSError:
        error = {"code": "IO_ERROR", "message": "Could not read input or exclusively create output.", "path": "/"}
        exit_code = 3
    except UnicodeError:
        error = {"code": "INVALID_INPUT", "message": "Expected valid UTF-8 text.", "path": "/"}
        exit_code = 2
    sys.stderr.write(json.dumps({"error": error}, sort_keys=True, ensure_ascii=False) + "\n")
    return exit_code
