<p align="center">
  <img src="docs/images/cover.png" alt="Market Mainline 封面" width="100%">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-mainline-dark.svg">
    <img src="assets/logo-mainline.svg" width="32" height="32" alt="Market Mainline 标识" align="top">
  </picture>
  Market Mainline
</h1>

<p align="center">
  <strong>在调用者声明的 A 股股票池内，可解释地识别行业主线</strong><br>
  <sub>Python 3.11–3.14 · 库 + CLI · Linux / macOS · 运行时零第三方依赖</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/WdBlink/market-mainline?label=license" alt="MIT 许可"></a>
  <a href="https://github.com/WdBlink/market-mainline/actions/workflows/ci.yml"><img src="https://github.com/WdBlink/market-mainline/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB" alt="Python 3.11–3.14">
</p>

[English](README.md) · [功能](#功能) · [离线示例](#离线示例) · [命令行](#命令行参考) · [准备数据](#准备自己的数据) · [算法](docs/algorithm.md) · [输入输出](docs/input-output.md) · [限制](#限制) · [许可](#开发与许可)

Market Mainline 在调用者声明的 A 股股票池内识别行业主线，并对符合可选资格池的研究候选排序。

工具提供 Python 3.11+ 库和 CLI，核心运行时零第三方依赖，算法固定。它比较复权价格收益、行业上涨广度及原始成交额份额变化。最初研究范围是当前沪深 300 快照；公开版本接受任意非空、使用支持代码格式的声明股票池。工具不核验成分或上市真实性，任意股票池和历史股票池均无盈利验证。

## 功能

- **算法固定、可审计。** 四个加权信号——20 日与 5 日相对收益、上涨广度、成交额份额比——外加硬门槛，不提供任何调参开关。
- **先看股票池，再看候选池。** 行业主线在完整声明股票池上计算，再与可选资格池取交集；资格池只能缩小候选范围。
- **允许回答"没有明确主线"。** 三种明确状态（`ok`、`no_clear_mainline`、`unavailable`），并给出行业与个股层面的原因，而不是强行给出结果。
- **数据质量门槛。** 26 个交易日、全局与行业覆盖率至少 80%、停牌与缺失 bar 排除，以及带路径的错误码；具名输出文件不会被覆盖。
- **确定性、零依赖。** 只用标准库；相同输入产生相同字节。提供 JSON 输入、CSV 转换、Python API 和 CLI。
- **边界诚实。** 分数只是声明股票池内的排名，不是概率、资金净流入，也不是已验证的交易表现。

## 离线示例

从公开源码仓库安装。下面的 `python3` 必须为 Python 3.11 或更新版本。

```sh
git clone https://github.com/WdBlink/market-mainline.git
cd market-mainline
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

也可直接从源码安装 `python -m pip install "git+https://github.com/WdBlink/market-mainline.git"`，示例文件仍需仓库副本。这些是源码安装方式，不表示已有 PyPI 发布。安装可能下载构建依赖；安装后，下列示例均可离线运行，无需供应商 token 或账户。

在仓库根目录分析提交的虚构数据。

<!-- offline: analyze -->
```sh
market-mainline analyze --input examples/synthetic/input.json
python -m market_mainline analyze --input examples/synthetic/input.json
```

完整输出包含诊断明细。下面是实际合成结果的简短投影，不是市场表现证据。

```json
{
  "status": "ok",
  "leading_industries": ["Synthetic Solar", "Synthetic Industrials"],
  "candidate_codes": ["990001.SZ", "990002.SZ", "990003.SZ", "990004.SZ", "990005.SZ", "990006.SZ"],
  "coverage": {"price_ratio": 1.0, "classified_valid_ratio": 1.0}
}
```

样例含 12 只虚构股票和 26 个虚构工作日。Solar 组复权价格增长更快，成交额份额上升；Industrials 组也通过固定门槛。分数只用于研究池内排序，既不是概率，也不是资金净流入。

`ok` 表示至少一个行业通过数据与市场门槛。`no_clear_mainline` 表示全局覆盖合格但没有选中行业，也包括每个行业的数据都不足的情况。`unavailable` 表示交易日不足或全局覆盖低于 80%。候选排名从 1 开始，两项全局覆盖率的分母都是声明股票总数。

## 命令行参考

`-` 对 `analyze --input` 表示标准输入，对任何 `--output` 表示标准输出。具名输出文件以独占方式创建，不会被覆盖。

| 命令 | 参数 | 含义 |
| --- | --- | --- |
| `analyze` | `--input` | 输入 JSON 路径，或 `-` 表示标准输入。必填。 |
| `analyze` | `--eligible-codes` | 含声明代码唯一子集的 JSON 文件。可选。 |
| `analyze` | `--output` | 新输出路径，或 `-` 表示标准输出（默认）。 |
| `from-csv` | `--metadata` | metadata 文件路径。必填。 |
| `from-csv` | `--sessions` | sessions 文件路径。必填。 |
| `from-csv` | `--members` | members 文件路径。必填。 |
| `from-csv` | `--bars` | bars 文件路径。必填。 |
| `from-csv` | `--output` | 新输出路径，或 `-` 表示标准输出（默认）。 |

完整结构、错误码与状态见[输入输出参考](docs/input-output.md)。

## 限定研究候选池

可选资格池是一组声明股票池内的代码。它只改变候选过滤和候选分位分母，并在前 20 名上限之前生效，行业识别完全不变。`None` 表示全部声明成员，空列表表示一个也不选。调用者可传入自己策略产生的代码，无需把策略实现嵌入工具。资格池不授予交易权限。

<!-- offline: eligible -->
```sh
market-mainline analyze --input examples/synthetic/input.json --eligible-codes examples/synthetic/eligible.json
market-mainline analyze --input examples/synthetic/input.json --eligible-codes examples/synthetic/eligible-empty.json
```

第一个命令选中 `990001.SZ` 和 `990004.SZ`，分数分别为 1.0 和 0.0。第二个命令仍为 `ok`，保留两个领先行业，候选数量为零。

## 准备自己的数据

需要有日期的成员快照、独立注明日期的行业映射、交易所会话日历、原始收盘价、同日复权因子、原始成交额及停牌证据。[完整数据来源指南](docs/data-sources.md) 提供官方 Tushare 字段配方和离线导出步骤。供应商配方要求调用者自行取得合法数据权限；本工具不包含供应商客户端。

先用提交的 CSV 完整执行离线导入。`from-csv` 输出校验后的输入 JSON，不运行分析。每次创建临时目录避免重名；已有具名输出文件不会被覆盖。

<!-- offline: csv -->
```sh
demo_dir=$(mktemp -d)
trap 'rm -rf "$demo_dir"' EXIT
market-mainline from-csv --metadata examples/synthetic/metadata.json --sessions examples/synthetic/sessions.csv --members examples/synthetic/members.csv --bars examples/synthetic/bars.csv --output "$demo_dir/input.json"
market-mainline analyze --input "$demo_dir/input.json" --output "$demo_dir/result.json"
python -m json.tool "$demo_dir/result.json"
```

本地数据可放入已忽略的 `inputs/` 和 `outputs/`。不要提交供应商导出或凭证。同份输入的成交额必须统一使用 `amount_unit` 声明的 `CNY` 或 `thousand_CNY`；成交额不复权，也不从价格乘成交量重建。

## 算法与 Python API

方法要求最后 26 个会话，每根都参与有效性检查。数值指标使用 5 日、20 日复权收益，全体有效成员的收益中位数作为基准，以及行业收益中位数、上涨广度、最近 5 日相对之前 20 日的原始成交额份额。最旧的有效性检查 bar 不进入任何数值窗口。

行业分数对 20 日相对收益分位、5 日相对收益分位、广度和成交额份额比分位分别赋予 45%、20%、20%、15% 权重。绝对与相对收益为正，再满足广度和成交额门槛后，最多选三个行业。候选分数对 20 日相对收益、5 日相对收益、成交额比分位分别赋予 50%、25%、25%，在趋势及资格过滤后最多选 20 只。全部阈值和并列规则见[算法规范](docs/algorithm.md)。

下面的 Python 示例在安装后的仓库根目录离线运行。

<!-- offline: python -->
```python
from market_mainline import compute_mainline, load_input, dump_result

data = load_input("examples/synthetic/input.json")
result = compute_mainline(data)
empty = compute_mainline(data, eligible_codes=[])
assert empty["industries"] == result["industries"]
assert empty["leading_industries"] == result["leading_industries"]
assert empty["candidates"] == []
print(dump_result({
    "status": result["status"],
    "leading_industries": result["leading_industries"],
    "candidate_codes": [row["code"] for row in result["candidates"]],
    "coverage": {key: result["coverage"][key]
                 for key in ("price_ratio", "classified_valid_ratio")},
}), end="")
```

`compute_mainline` 校验全部已提供 bar，不修改调用者对象。非法输入抛出带 `code` 与 `path` 的 `MainlineInputError`。[输入输出参考](docs/input-output.md) 说明完整结构、CLI 参数、错误及状态。[JSON Schema](schemas/input.schema.json) 用于编辑器辅助；Python 校验还检查真实日期、排序、跨字段约束和有限数运算。

## 限制

主线仅相对于声明股票池，不代表全市场或主题主线。带日期的快照不是历史时点重建。`as_of` 声明快照日期，不是下载时间；次日下载不能证明数据在信号日已经可知。当前行业或成员应用于旧价格可能产生偏差。工具输出调用者声明，不核验来源或时效。

缺失或陈旧字段会降低覆盖率。窗口内任意已确认停牌，包括盘中部分停牌，都保守排除该成员。未知停牌证据另行报告，不等于可交易证明。代码格式合格不代表真实上市。普通浮点计算精度有限，算术溢出明确报错。本方法没有盈利验证，也没有券商集成。

## 技术栈

- **运行时：** Python 3.11–3.14，只用标准库。
- **打包：** setuptools 构建后端；从本仓库或本地构建的 wheel 安装。
- **开发：** pytest、wheel 构建，以及干净安装后的离线验证脚本。
- **CI：** GitHub Actions 在 Python 3.11、3.12、3.13、3.14 上执行测试、wheel 构建和离线验证。
- **数据：** JSON 输入与 CSV 文件；不包含供应商 SDK、数据库或网络客户端。

## 开发与许可

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m pip wheel --no-deps --wheel-dir dist .
python scripts/smoke_install.py --wheel dist/market_mainline-0.1.0-py3-none-any.whl
```

CI 在 Python 3.11、3.12、3.13、3.14 上执行单元测试、wheel 构建及干净安装后的离线验证。测试和构建工具准备可联网，分析不联网。

代码及虚构样例使用 [MIT 许可](LICENSE)。提取的计算和校验保留 Vibe-Trading Contributors 署名，并增加 Market Mainline Contributors。第三方市场数据权利仍由各供应商管理，代码许可不授予其数据再分发权。
