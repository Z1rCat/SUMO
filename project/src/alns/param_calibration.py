from __future__ import annotations

import math
from typing import Any


def derive_stop_params(
    *,
    time_limit_sec: float,
    avg_iter_ms: float,
    iters: int,
    rho: float = 0.35,
    eta: float = 0.85,
    n_min: int = 10,
) -> dict[str, int]:
    """Derive ALNS stop and full-verification cadence from runtime budget."""
    i_conf = max(1, int(iters))
    avg_iter_time = max(float(avg_iter_ms) / 1000.0, 1e-6)
    if time_limit_sec > 0:
        by_time = int(math.floor(float(eta) * float(time_limit_sec) / avg_iter_time))
        i_max = max(1, min(i_conf, by_time))
    else:
        i_max = i_conf
    n_stop = min(max(i_max - 1, 1), max(int(n_min), int(math.ceil(float(rho) * i_max))))
    verify_every = max(10, i_max // 4)
    return {"I_max": i_max, "N_stop": n_stop, "verify_every": verify_every}


def apply_auto_calibration(params: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    iters = int(out.get("iters", 2000))
    if bool(out.get("auto_calibrate", False)):
        derived = derive_stop_params(
            time_limit_sec=float(out.get("time_limit_sec", out.get("time_limit_s", 120))),
            avg_iter_ms=float(out.get("avg_iter_ms", 100.0)),
            iters=iters,
            rho=float(out.get("rho", 0.35)),
            eta=float(out.get("eta", 0.85)),
            n_min=int(out.get("n_min", 10)),
        )
        out["iters"] = derived["I_max"]
        out["no_improve_limit"] = derived["N_stop"]
        out["verify_full_obj_every"] = derived["verify_every"]
        out["derived_stop_params"] = derived
    else:
        out["verify_full_obj_every"] = int(out.get("verify_full_obj_every", max(10, iters // 4)))
    return out

