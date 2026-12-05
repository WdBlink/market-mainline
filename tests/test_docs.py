import importlib.util
import json
import re
import subprocess
import sys
import unicodedata

from market_mainline import compute_mainline
from conftest import ROOT


def slug(text):
    text = re.sub(r"[`*_]", "", text.strip().lower())
    text = "".join(c for c in text if c == "-" or c.isspace() or unicodedata.category(c)[0] in "LN")
    return re.sub(r"\s", "-", text)


def test_local_markdown_links():
    for path in [ROOT / "README.md", ROOT / "README.zh-CN.md", *sorted((ROOT / "docs").glob("*.md"))]:
        for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", path.read_text()):
            if re.match(r"[a-z]+://", link):
                continue
            target, _, fragment = link.partition("#")
            destination = (path.parent / target).resolve() if target else path
            assert destination.is_file(), (path, link)
            if fragment:
                headings = re.findall(r"^#{1,6}\s+(.+)$", destination.read_text(), re.M)
                assert fragment in {slug(h) for h in headings}, (path, link)


def test_readme_blocks_and_projection(sample):
    spec = importlib.util.spec_from_file_location("smoke", ROOT / "scripts/smoke_install.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    english = None
    result = compute_mainline(sample)
    projection = {"status": result["status"], "leading_industries": result["leading_industries"],
                  "candidate_codes": [r["code"] for r in result["candidates"]],
                  "coverage": {k: result["coverage"][k] for k in ("price_ratio", "classified_valid_ratio")}}
    for name, expected in smoke.OFFLINE_EXAMPLES.items():
        text = (ROOT / name).read_text()
        blocks = re.findall(smoke.BLOCK_PATTERN, text, re.S)
        assert [b[0] for b in blocks] == expected
        if name.startswith("README"):
            if english is None:
                english = blocks
            else:
                assert blocks == english
            displayed = json.loads(re.findall(r"```json\n(.*?)\n```", text, re.S)[0])
            assert displayed == projection
            assert 'git clone https://github.com/WdBlink/market-mainline.git' in text
            assert 'pip install market-mainline' not in text
    assert len(sample["histories"]) == 12
    assert sum(map(len, sample["histories"].values())) == 312
    assert all(code.startswith("99") for code in sample["universe"]["members"])
    assert (ROOT / "schemas/input.schema.json").is_file()


def test_documented_cli_flags():
    help_text = "\n".join(subprocess.check_output([sys.executable, "-m", "market_mainline", *args], text=True)
                           for args in (["--help"], ["analyze", "--help"], ["from-csv", "--help"]))
    for filename in ("README.md", "README.zh-CN.md", "docs/input-output.md", "docs/data-sources.md"):
        text = (ROOT / filename).read_text()
        lines = [line for line in text.splitlines() if line.startswith(("market-mainline ", "python -m market_mainline "))]
        for flag in re.findall(r"--[a-z][a-z-]*", "\n".join(lines)):
            assert flag in help_text, (filename, flag)


def test_license_and_runtime_metadata():
    import tomllib
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert config["project"]["dependencies"] == []
    assert config["project"]["requires-python"] == ">=3.11"
    assert config["project"]["optional-dependencies"] == {"dev": ["pytest==8.4.2"]}
    license_text = (ROOT / "LICENSE").read_text()
    for name in ("Vibe-Trading Contributors", "Market Mainline Contributors"):
        assert "Copyright (c) 2026 " + name in license_text
