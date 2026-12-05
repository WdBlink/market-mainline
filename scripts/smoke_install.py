"""Install a wheel in isolation and execute the actual documented offline blocks."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import venv

OFFLINE_EXAMPLES = {
    "README.md": ["analyze", "eligible", "csv", "python"],
    "README.zh-CN.md": ["analyze", "eligible", "csv", "python"],
    "docs/data-sources.md": ["csv-guide"],
}
BLOCK_PATTERN = r"<!-- offline: ([a-z-]+) -->\s*```(sh|python)\n(.*?)\n```"


def run(command, *, cwd, env, expected=0, input=None):
    result = subprocess.run(command, cwd=cwd, env=env, input=input, capture_output=True, text=True)
    if result.returncode != expected:
        raise AssertionError(f"{command!r}: exit {result.returncode}, expected {expected}\n{result.stdout}\n{result.stderr}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mainline-smoke-") as folder:
        folder = Path(folder)
        environment = folder / "venv"
        venv.EnvBuilder(with_pip=True, system_site_packages=False).create(environment)
        binary = environment / ("Scripts" if os.name == "nt" else "bin")
        python = str(binary / ("python.exe" if os.name == "nt" else "python"))
        env = {"PATH": str(binary) + os.pathsep + os.defpath, "HOME": str(folder),
               "LANG": "C.UTF-8", "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
               "PYTHONNOUSERSITE": "1"}
        if "SYSTEMROOT" in os.environ:
            env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        run([python, "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)], cwd=folder, env=env)
        imports = """from market_mainline import compute_mainline, MainlineInputError, load_input, dump_result, __version__
from importlib.metadata import requires, version
assert __version__ == version('market-mainline') == '0.1.0'
assert not [r for r in requires('market-mainline') or [] if 'extra ==' not in r]
"""
        run([python, "-I", "-c", imports], cwd=folder, env=env)
        for args in (["--help"], ["--version"], ["analyze", "--help"], ["from-csv", "--help"]):
            run([str(binary / "market-mainline"), *args], cwd=folder, env=env)
        executed = []
        for filename, names in OFFLINE_EXAMPLES.items():
            blocks = re.findall(BLOCK_PATTERN, (root / filename).read_text(encoding="utf-8"), re.S)
            assert [name for name, _, _ in blocks] == names, filename
            for name, language, code in blocks:
                command = [python, "-c", code] if language == "python" else ["/bin/sh", "-eu", "-c", code]
                result = run(command, cwd=root, env=env)
                if language == "python":
                    assert json.loads(result.stdout)["status"] == "ok"
                executed.append(filename + ":" + name)
        sample = root / "examples/synthetic"
        console = [str(binary / "market-mainline"), "analyze", "--input", str(sample / "input.json")]
        full = run(console, cwd=folder, env=env)
        module = run([python, "-m", "market_mainline", *console[1:]], cwd=folder, env=env)
        assert full.stdout == module.stdout and not full.stderr
        empty = json.loads(run([*console, "--eligible-codes", str(sample / "eligible-empty.json")], cwd=folder, env=env).stdout)
        base = json.loads(full.stdout)
        assert empty["industries"] == base["industries"] and empty["candidates"] == [] and empty["status"] == "ok"
        for index, value in enumerate((None, ["999999.SZ"])):
            bad = folder / f"invalid-pool-{index}.json"
            bad.write_text(json.dumps(value))
            result = run([*console, "--eligible-codes", str(bad)], cwd=folder, env=env, expected=2)
            assert not result.stdout and json.loads(result.stderr)["error"]["code"] == "INVALID_ELIGIBLE_CODES"
        bad = run([str(binary / "market-mainline"), "analyze", "--input", "-"], cwd=folder, env=env, input="{}", expected=2)
        assert not bad.stdout and json.loads(bad.stderr)["error"]["code"] == "INVALID_INPUT"
        assembled = run([str(binary / "market-mainline"), "from-csv", "--metadata", str(sample / "metadata.json"),
                         "--sessions", str(sample / "sessions.csv"), "--members", str(sample / "members.csv"),
                         "--bars", str(sample / "bars.csv")], cwd=folder, env=env)
        analyzed = run([str(binary / "market-mainline"), "analyze", "--input", "-"], cwd=folder, env=env, input=assembled.stdout)
        assert analyzed.stdout == full.stdout
        print(json.dumps({"status": "passed", "offline_blocks": executed, "offline_block_count": len(executed),
                          "runtime_dependencies": 0, "clean_wheel_install": True, "outside_source_import": True,
                          "console_module_equal": True, "csv_equal": True, "empty_pool": True,
                          "invalid_pools": 2, "invalid_input": True}, indent=2))


if __name__ == "__main__":
    main()
