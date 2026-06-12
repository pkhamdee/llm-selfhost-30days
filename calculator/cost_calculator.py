#!/usr/bin/env python3
"""
Self-host vs API cost estimator.

Plug in your own traffic profile and rates; get the 4-config comparison
from the blog post plus a break-even estimate.

Defaults reproduce the numbers in:
"Ran Your Own LLM on Kubernetes for 30 Days — Here's the Real Cost"

Usage:
  python3 cost_calculator.py                          # reproduce the post
  python3 cost_calculator.py --avg-rpm 120 --prompt-tokens 800 --completion-tokens 350
  python3 cost_calculator.py --help
"""
import argparse


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    t = p.add_argument_group("traffic")
    t.add_argument("--avg-rpm", type=float, default=339.0,
                   help="average requests per minute")
    t.add_argument("--prompt-tokens", type=float, default=380,
                   help="average prompt tokens per request")
    t.add_argument("--completion-tokens", type=float, default=240,
                   help="average completion tokens per request")

    r = p.add_argument_group("rates")
    r.add_argument("--api-price", type=float, default=5.20,
                   help="blended API $/1M tokens (your bill / your tokens)")
    r.add_argument("--od-rate", type=float, default=6.88,
                   help="on-demand $/GPU-hr (p5 H100, us-east-1, Jun 2026)")
    r.add_argument("--spot-rate", type=float, default=2.30,
                   help="spot $/GPU-hr")
    r.add_argument("--spot-fraction", type=float, default=0.60,
                   help="fraction of GPU-hours on spot in the mixed config")

    c = p.add_argument_group("capacity model (measured in our run; tune to your engine/model)")
    c.add_argument("--tokens-per-gpu-day-fp16", type=float, default=15.2e6,
                   help="effective tokens/day per GPU, FP16 TP=4 (incl. headroom + diurnal idle)")
    c.add_argument("--tokens-per-gpu-day-awq", type=float, default=24.4e6,
                   help="effective tokens/day per GPU, AWQ 4-bit 1-GPU replicas")
    c.add_argument("--warm-floor-gpus", type=int, default=2,
                   help="always-on GPUs (cold-start protection)")

    e = p.add_argument_group("engineering & shared infra")
    e.add_argument("--setup-cost", type=float, default=30000,
                   help="one-time month-1 cost: setup eng + evals + obs + compliance")
    e.add_argument("--ongoing-monthly", type=float, default=3000,
                   help="recurring ops cost (~6 hr/week senior time)")
    e.add_argument("--other-monthly", type=float, default=3100,
                   help="EKS, NAT, EBS, S3, LB, CloudWatch etc.")

    h = p.add_argument_group("hybrid")
    h.add_argument("--hybrid-api-share", type=float, default=0.30,
                   help="fraction of traffic served by the API tier")
    h.add_argument("--hybrid-cluster-factor", type=float, default=0.94,
                   help="hybrid cluster cost as a fraction of config D's. Shifting "
                        "30%% of traffic to the API only trims the fleet ~6%% — the "
                        "cluster is sized for the steady base, not the shifted burst")
    return p.parse_args()


def main():
    a = parse_args()
    tok_per_req = a.prompt_tokens + a.completion_tokens
    tokens_month = a.avg_rpm * 60 * 24 * 30 * tok_per_req
    tokens_day = tokens_month / 30

    def gpus_needed(tokens_per_gpu_day):
        return max(a.warm_floor_gpus, tokens_day / tokens_per_gpu_day)

    def compute_cost(gpus, rate):
        return gpus * 24 * 30 * rate

    blend = (1 - a.spot_fraction) * a.od_rate + a.spot_fraction * a.spot_rate

    api_total = tokens_month / 1e6 * a.api_price

    g_b = gpus_needed(a.tokens_per_gpu_day_fp16)
    g_c = gpus_needed(a.tokens_per_gpu_day_awq)
    g_d = g_c * 0.80  # burst-shed to API trims avg fleet ~20% (measured)

    b_total = compute_cost(g_b, a.od_rate) + a.other_monthly
    c_total = compute_cost(g_c, a.od_rate) + a.other_monthly
    d_total = compute_cost(g_d, blend) + a.other_monthly * 1.10

    hybrid = d_total * a.hybrid_cluster_factor + api_total * a.hybrid_api_share

    def row(name, total):
        per_m = total / (tokens_month / 1e6)
        delta = (total / api_total - 1) * 100
        print(f"  {name:<38} ${total:>10,.0f}   ${per_m:>5.2f}/M   {delta:>+6.0f}%")

    print(f"\nTraffic: {a.avg_rpm:,.0f} req/min avg, {tok_per_req:.0f} tok/req "
          f"-> {tokens_month/1e9:.2f}B tokens/month ({tokens_day/1e6:,.0f}M/day)\n")
    print(f"  {'config':<38} {'monthly':>11}   {'$/1M tok':>8}   {'vs API':>7}")
    row("A: API (baseline)", api_total)
    row(f"B: self-host FP16 on-demand ({g_b:.1f} GPUs)", b_total)
    row(f"C: self-host AWQ on-demand ({g_c:.1f} GPUs)", c_total)
    row(f"D: self-host AWQ {a.spot_fraction:.0%} spot ({g_d:.1f} GPUs)", d_total)
    row(f"Hybrid: {1-a.hybrid_api_share:.0%} tier-1 + {a.hybrid_api_share:.0%} API", hybrid)

    steady_saving = api_total - (d_total + a.ongoing_monthly)
    print(f"\n  Month-1 all-in (D + setup):  ${d_total + a.setup_cost:,.0f}  "
          f"(API: ${api_total:,.0f})")
    if steady_saving > 0:
        print(f"  Steady-state saving (D):     ${steady_saving:,.0f}/month")
        print(f"  Break-even:                  month {a.setup_cost / steady_saving + 1:.1f}")
    else:
        print(f"  Steady-state: self-hosting LOSES ${-steady_saving:,.0f}/month. Use the API.")
    if tokens_day < 5e6:
        print("\n  >> Under 5M tokens/day: use the API. Engineering cost dominates.")
    print()


if __name__ == "__main__":
    main()
