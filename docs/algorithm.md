# Fixed algorithm

[README](../README.md) · [Input/output](input-output.md) · [Data sources](data-sources.md)

This is a descriptive industry ranking inside a declared universe. The original research scope used a current CSI300 snapshot. Version 1 generalizes the universe declaration and separates optional candidate eligibility. It preserves the original arithmetic, gates, populations, caps, and statuses. Boundary improvements reject malformed supplied rows and unexpected fields, normalize dates, and check finite arithmetic. Full application documents are not byte-compatible; metadata and strategy-specific policy are outside this package.

## Alignment and validity

Sort declared members by code. Take the final 26 supplied trading sessions, including the signal date. Earlier supplied sessions are retained in normalized input but not calculated. Every supplied bar, including earlier bars and excluded members, is validated before exclusions.

The 26-bar requirement is a preserved validity rule. A 20-session return mathematically needs 21 prices. For indices `0..25`, index 0 is checked for validity but is absent from every numerical formula below.

Choose exactly one exclusion per stock in this order.

1. `insufficient_sessions`: fewer than 26 sessions.
2. `missing_aligned_bar`: an absent history or any missing window date.
3. `confirmed_suspension`: any window bar has `suspended=true`.
4. `missing_price_factor_or_amount`: any required window numeric field is absent or null.
5. `nonpositive_price_or_factor`: raw close or factor is zero or negative anywhere in the window.
6. `suspended_or_nonpositive_amount`: original amount is zero or negative anywhere in the window.

Unknown suspension flags alone do not exclude a complete positive bar. Valid members with any unknown flag are listed in `data_quality.valid_members_with_unknown_suspension_evidence`. This is not a certificate of trading eligibility.

## Stock metrics and benchmark

For each valid member, let `p[t] = close[t] * adj_factor[t]`, using raw close and the factor for that same date. Multiplication happens once. Do not supply preadjusted prices.

```text
return5 = p[25] / p[20] - 1
return20 = p[25] / p[5] - 1
adjusted_close = p[25]
adjusted_ma20 = sum(p[6:26]) / 20
amount5 = sum(amount[21:26])
amount20 = sum(amount[1:21])
amount_ratio = (amount5 / 5) / (amount20 / 20)
```

Slices are zero-based, with the end excluded. The 5 and prior-20 amount windows do not overlap. Amount is original turnover in one declared unit, with no adjustment, price-volume proxy, or internal conversion.

Compute `benchmark.return5` and `benchmark.return20` as separate medians over **every valid member**, including unclassified members and members of industries failing data gates. An even median averages the two central values. Subtract these medians from each stock's respective return to obtain `relative5` and `relative20`.

Use ordinary finite Python floats, `sum`, and `statistics.median`, without intermediate rounding. Member iteration follows sorted code order; industry iteration follows ordinary case-sensitive Unicode label order. Any nonfinite adjusted price or metric, nonpositive adjusted price, or nonpositive arithmetic denominator raises `NONFINITE_METRIC`, including overflow or underflow from individually finite inputs.

## Coverage and industry data gates

Let `N` be the full declared member count.

```text
price_ratio = valid_price_count / N
classified_valid_ratio = classified_valid_count / N
```

Both must be at least 0.8. `classified_member_count` is diagnostic and is never used as the second denominator. Valid classified members count toward global coverage even in undersized industries.

Within each normalized nonempty industry label, `member_count` includes all declared members assigned to that label, including invalid-price members. `valid_count` includes only valid members. `coverage = valid_count / member_count`.

Append `insufficient_industry_members` if `valid_count < 3`, then `insufficient_industry_coverage` if coverage is below 0.8. Such rows omit numeric return/score metrics. They do not create a new global status. If no stock is valid, the benchmark is null and both industry arrays are empty, preserving the original early return.

## Industry metrics and leadership

For every industry passing both data gates, calculate separate medians of its valid stocks' 5- and 20-session returns. Subtract the universe benchmark to obtain industry relative returns. Define:

```text
breadth20 = count(valid industry stocks with return20 > 0) / valid_count
amount_share5 = sum(industry amount5) / sum(all valid members' amount5)
amount_share20 = sum(industry amount20) / sum(all valid members' amount20)
amount_share_ratio = amount_share5 / amount_share20
```

Both turnover denominators include unclassified valid stocks and stocks from undersized or low-coverage industries. Shares are activity measures, not net inflows.

For an exact-value tied group, assign its average zero-based ascending rank and divide by `n-1`. A singleton is 0.5. For example `[1,1,3]` produces `[0.25,0.25,1.0]`. No rounding precedes ties. Percentiles cover **all industries passing data gates**, before hard market gates.

```text
industry score = 0.45 * percentile(relative20)
               + 0.20 * percentile(relative5)
               + 0.20 * breadth20
               + 0.15 * percentile(amount_share_ratio)
```

Append every failed market gate in this order.

| Gate | Failure reason |
| --- | --- |
| `return20 > 0` | `return20_below_gate` |
| `relative20 > 0` | `relative20_below_gate` |
| `relative5 > 0` | `relative5_below_gate` |
| `breadth20 >= 0.5` | `breadth20_below_gate` |
| `amount_share_ratio >= 1` | `amount_share_ratio_below_gate` |

With global coverage passing, sort passing industries by descending unrounded score, then ascending label, and select at most three. A passing fourth industry keeps empty reasons and `leading=false`. All diagnostic industry rows are alphabetically ordered. Insufficient sessions or global coverage suppresses every leadership selection, while retaining available diagnostics.

## Status decisions

| Precedence | Condition | Status | Reason |
| --- | --- | --- | --- |
| 1 | Fewer than 26 sessions | `unavailable` | `insufficient_sessions` |
| 2 | Either global ratio below 0.8 | `unavailable` | `insufficient_global_coverage` |
| 3 | Global coverage passes; no industry selected | `no_clear_mainline` | `no_industry_passes_gate` |
| 4 | At least one industry selected | `ok` | null |

Row 3 includes flat markets, failed market gates, all undersized industries, and a mixture of industry size/coverage exclusions. It means a mainline cannot be established, not that every industry's data is sufficient. There is no `insufficient_industry_data` status or reason. An empty eligible candidate pool does not alter an `ok` industry result.

## Candidate evaluation and ranking

Create one evaluation per declared member, ordered by code. Base fields are `code`, normalized `industry`, `eligible`, `selected=false`, and `reasons=[]`. Add reasons in this order:

1. `outside_eligible_pool` if a supplied eligibility list excludes the code.
2. Its data-exclusion reason if invalid. Otherwise add all nine stock metrics, then `nonpositive_return20` if return20 is not positive and `not_above_adjusted_ma20` if adjusted close is not strictly above its MA20.
3. `mainline_unavailable` if global data is unavailable.
4. `missing_industry_classification` if the label is null.
5. `not_in_leading_industry` if the stock is outside the selected industries.

Rank only evaluations with no reasons. Compute percentiles within this final pool, after trend, industry, and optional eligibility filtering, before the capacity cap.

```text
candidate score = 0.50 * percentile(relative20)
                + 0.25 * percentile(relative5)
                + 0.25 * percentile(amount_ratio)
```

Sort by descending score then ascending code. The first 20 receive a 1-based `rank` and `selected=true`; copies of those complete rows form `candidates`. Over-cap evaluations keep their score, gain `research_pool_capacity`, and have no rank. Ineligible valid members retain their metrics but have no score.

`eligible_codes=None` means all declared members. `[]` means none. Unknown or duplicate codes are errors. Eligibility may change only `eligibility`, evaluations, and candidate rankings. It cannot change normalized universe declarations, method, validity, coverage, benchmark, industry rows, industry scores or selected industries. Constant positive stock-specific factor rescaling preserves returns and selections; uniform turnover scaling preserves shares, ratios, and scores while scaling raw sums. Ordinary float precision still applies.
