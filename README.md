# llm-selfhost-30days

Raw data, configs, and a reusable cost model behind the blog post
**[Ran Your Own LLM on Kubernetes for 30 Days — Here's the Real Cost](https://pkhamdee.github.io/blog/)**.

30 days, ~9.1B tokens of production traffic, four serving configurations,
every line item. The headline:

| Config | Total (30 days) | $/1M tokens | vs. API |
|---|---:|---:|---:|
| A: OpenAI API (baseline) | $47,200 | $5.20 | — |
| B: Self-host FP16, on-demand H100 | $101,500 | $11.18 | +115% |
| C: Self-host AWQ 4-bit, on-demand | $64,600 | $7.12 | +37% |
| D: Self-host AWQ + 60% spot | $32,600 | $3.59 | **−31%** |
| Hybrid (70% tier-1 + 30% API) | $44,800 | $4.93 | −5% (month 1) |

…and the honest version: month one all-in (config D + ~$30K of engineering
time) was **$63K vs. the API's $47.2K**. Break-even ≈ month 3–4.

## What's in here

```
data/
  traffic-profile.csv             daily requests + token volumes (30 days)
  config-a-openai-billing.csv     daily API cost at the blended rate
  config-b-fp16-billing.csv       daily GPU-hours + cost, FP16 on-demand
  config-c-awq-billing.csv        daily GPU-hours + cost, AWQ on-demand
  config-d-spot-billing.csv       daily spot/on-demand split + cost
  spot-interruption-events.csv    the 4 reclaim events, with impact
  other-costs.csv                 EKS / NAT / EBS / etc. breakdown
  hidden-costs.csv                engineering, evals, compliance — the real story
  cost-summary.csv                the headline table
calculator/
  cost_calculator.py              plug in YOUR traffic, get YOUR comparison
configs/
  vllm-deployment.yaml            vLLM 0.21, 70B AWQ, 1 GPU/replica, drain hooks
  keda-scaledobject.yaml          KEDA 2.20, cron floor + queue-depth trigger
  litellm-config.yaml             hybrid routing: self-hosted tier + API fallback
```

## Run the calculator with your own numbers

```bash
# reproduce the post
python3 calculator/cost_calculator.py

# your traffic
python3 calculator/cost_calculator.py \
  --avg-rpm 120 --prompt-tokens 800 --completion-tokens 350 \
  --api-price 5.20 --od-rate 6.88 --spot-rate 2.30
```

No dependencies — stdlib only, Python 3.8+.

The capacity model defaults (`--tokens-per-gpu-day-*`) are **effective**
throughput measured in our run — they include autoscaler headroom and
diurnal idle, not benchmark-peak numbers. If your engine/model/traffic
shape differs, measure your own and override.

## Methodology & caveats — read before quoting

- **Baseline (config A)** is our actual OpenAI bill from the prior month,
  divided by our actual token count. $5.20/M is blended across our 380/240
  prompt/completion mix with prompt caching.
- **Configs B and C** ran weeks 1–2 against mirrored production traffic;
  **config D** ran weeks 3–4 live. All daily figures are normalized to a
  full 30 days at the measured traffic profile. Normalization is a judgment
  call; the daily CSVs let you re-cut it.
- **Rates**: p5 H100 on-demand $6.88/GPU-hr, spot ≈ $2.30/GPU-hr,
  us-east-1, June 2026. Spot prices vary daily — check current prices
  before trusting config D's math.
- **Rounding**: daily rows are rounded to cents, so column sums can differ
  from headline totals by a few cents (e.g. config D compute sums to
  $29,199.96 vs. $29,200).
- **Engineering costs** in `hidden-costs.csv` assume a $250K loaded senior
  salary. Scale to your market.
- **Quality**: AWQ 4-bit showed a 2–3% regression vs. FP16 on our internal
  eval set. Your tolerance for that is workload-specific — build your eval
  pipeline *before* migrating.

## Got different numbers?

Good — that's the point. If you run a different setup (different model,
engine, cloud, region, quantization) and your results disagree,
[open an issue](../../issues). The goal of this repo is a reference point,
not a verdict.

## License

MIT — see [LICENSE](LICENSE). Data and configs provided as-is; verify
prices and capacity against your own environment before committing budget.
