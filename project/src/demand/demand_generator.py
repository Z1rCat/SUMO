from __future__ import annotations

import random
import statistics
from typing import Any


def _sample_poisson(rng: random.Random, lam: float) -> int:
    # Knuth algorithm
    if lam <= 0:
        return 0
    l = pow(2.718281828459045, -lam)
    k = 0
    p = 1.0
    while p > l:
        k += 1
        p *= rng.random()
    return k - 1


def _quantiles(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {"p25": 0.0, "p50": 0.0, "p75": 0.0}
    sv = sorted(vals)
    def pick(q: float) -> float:
        idx = min(len(sv) - 1, max(0, int(q * (len(sv) - 1))))
        return float(sv[idx])
    return {"p25": pick(0.25), "p50": pick(0.5), "p75": pick(0.75)}


def generate_d_w(
    SE: list[str],
    seed: int,
    d_mode: str,
    d_params: dict[str, Any],
    w_mode: str,
    w_params: dict[str, Any],
) -> tuple[dict[str, int], dict[str, float]]:
    rng = random.Random(seed)

    d: dict[str, int] = {}
    w: dict[str, float] = {}

    for eid in SE:
        if d_mode == "poisson":
            lam = float(d_params.get("lambda", 3.0))
            mn = int(d_params.get("min", 1))
            mx = int(d_params.get("max", 10))
            val = _sample_poisson(rng, lam)
            d[eid] = max(mn, min(mx, int(val)))
        elif d_mode == "fixed":
            d[eid] = int(d_params.get("value", 1))
        elif d_mode == "tiered":
            tiers = list(d_params.get("tiers", [1, 2, 3]))
            probs = list(d_params.get("probs", [0.6, 0.3, 0.1]))
            d[eid] = int(rng.choices(tiers, weights=probs, k=1)[0])
        else:
            raise ValueError(f"Unsupported d_mode: {d_mode}")

        if w_mode == "uniform":
            lo = float(w_params.get("low", 1.0))
            hi = float(w_params.get("high", 5.0))
            w[eid] = float(rng.uniform(lo, hi))
        elif w_mode == "tiered":
            tiers = list(w_params.get("tiers", [1, 2, 5]))
            probs = list(w_params.get("probs", [0.6, 0.3, 0.1]))
            w[eid] = float(rng.choices(tiers, weights=probs, k=1)[0])
        else:
            raise ValueError(f"Unsupported w_mode: {w_mode}")

    d_vals = list(map(float, d.values()))
    w_vals = list(map(float, w.values()))
    d_q = _quantiles(d_vals)
    w_q = _quantiles(w_vals)
    print(
        "[demand] d(min/max/mean)=({:.2f}/{:.2f}/{:.2f}) d_q={} | "
        "w(min/max/mean)=({:.2f}/{:.2f}/{:.2f}) w_q={}".format(
            min(d_vals) if d_vals else 0.0,
            max(d_vals) if d_vals else 0.0,
            statistics.mean(d_vals) if d_vals else 0.0,
            d_q,
            min(w_vals) if w_vals else 0.0,
            max(w_vals) if w_vals else 0.0,
            statistics.mean(w_vals) if w_vals else 0.0,
            w_q,
        )
    )
    return d, w


if __name__ == "__main__":
    se = [f"e{i}" for i in range(10)]
    d_, w_ = generate_d_w(
        se,
        seed=20260207,
        d_mode="poisson",
        d_params={"lambda": 3, "min": 1, "max": 10},
        w_mode="tiered",
        w_params={"tiers": [1, 2, 5], "probs": [0.6, 0.3, 0.1]},
    )
    print("sample", list(d_.items())[:3], list(w_.items())[:3])
