from __future__ import annotations

import math
import random


def accept_sa(delta_obj: float, temperature: float, rng: random.Random) -> bool:
    if delta_obj <= 0:
        return True
    if temperature <= 1e-12:
        return False
    p = math.exp(-delta_obj / temperature)
    return rng.random() < p


def cool_down(temperature: float, alpha: float) -> float:
    return max(1e-9, temperature * alpha)


if __name__ == "__main__":
    rng = random.Random(1)
    print(accept_sa(1.0, 1000.0, rng), cool_down(1000.0, 0.99))
