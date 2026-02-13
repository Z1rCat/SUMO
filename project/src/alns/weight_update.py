from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class AdaptiveOperatorSelector:
    names: list[str]
    rho: float = 0.2
    score_global_best: float = 5.0
    score_improve: float = 3.0
    score_accept: float = 1.0
    min_weight: float = 0.05

    weights: dict[str, float] = field(default_factory=dict)
    reward_sum: dict[str, float] = field(default_factory=dict)
    used_count: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.names:
            raise ValueError("Operator list cannot be empty")
        self.weights = {n: 1.0 for n in self.names}
        self.reward_sum = {n: 0.0 for n in self.names}
        self.used_count = {n: 0 for n in self.names}

    def sample(self, rng: random.Random) -> str:
        names = self.names
        ws = [self.weights[n] for n in names]
        return rng.choices(names, weights=ws, k=1)[0]

    def add_result(self, name: str, is_global_best: bool, is_improve: bool, is_accepted: bool) -> None:
        score = 0.0
        if is_global_best:
            score = self.score_global_best
        elif is_improve:
            score = self.score_improve
        elif is_accepted:
            score = self.score_accept
        self.reward_sum[name] += score
        self.used_count[name] += 1

    def update_weights(self) -> None:
        for n in self.names:
            c = self.used_count[n]
            if c <= 0:
                continue
            avg_reward = self.reward_sum[n] / c
            self.weights[n] = max(self.min_weight, (1 - self.rho) * self.weights[n] + self.rho * avg_reward)
            self.reward_sum[n] = 0.0
            self.used_count[n] = 0


if __name__ == "__main__":
    rng = random.Random(1)
    sel = AdaptiveOperatorSelector(["a", "b"])
    for _ in range(10):
        op = sel.sample(rng)
        sel.add_result(op, is_global_best=False, is_improve=(op == "a"), is_accepted=True)
    sel.update_weights()
    print(sel.weights)
