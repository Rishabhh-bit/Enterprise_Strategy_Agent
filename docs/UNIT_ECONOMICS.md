# Unit Economics & Plan Pricing (`esa/plans.py`)

## Pricing Method
Set monthly plan price at **no less than 4x** the expected monthly LLM + infrastructure cost of an active workspace/seat, measured from `Run.cost_usd` (`P1.6`) over 100 real runs.

- Expected cost formula:
  `monthly_llm_cost = avg_cost_per_run * runs_per_active_user_per_month`
- Minimum price floor:
  `price_monthly_usd >= 4 * monthly_llm_cost`

## Current Owner Defaults (`apps/api/esa/plans.py`)
| Plan | Price / mo | Runs / day | LLM Budget / mo | Storage | Max Files | Max File Size | Seats | Retention |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `free` | \$0 | 20 | \$5.00 | 0.5 GB | 25 | 50 MB | 2 | 30 days |
| `pro` | \$49 | 250 | \$75.00 | 10 GB | 500 | 250 MB | 10 | 365 days |
| `enterprise` | \$299 | 2,500 | \$750.00 | 100 GB | 10,000 | 1,024 MB | 100 | 3,650 days |

> **Note:** Prices and limits above are configurable defaults in `apps/api/esa/plans.py` and are served directly by `GET /plans`. Update `PLANS` after measuring your 100-run production model cost.
