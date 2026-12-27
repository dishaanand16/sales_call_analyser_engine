"""Agreement between AI and human ratings: quadratic-weighted kappa."""

from __future__ import annotations

from collections.abc import Sequence


def weighted_kappa(a: Sequence[int], b: Sequence[int], labels: Sequence[int]) -> float:
    idx = {v: i for i, v in enumerate(labels)}
    n, k = len(a), len(labels)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b, strict=True):
        obs[idx[x]][idx[y]] += 1
    row = [sum(r) for r in obs]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    num = den = 0.0
    for i in range(k):
        for j in range(k):
            w = (i - j) ** 2 / (k - 1) ** 2
            num += w * obs[i][j]
            den += w * row[i] * col[j] / n
    return 1.0 if den == 0 else round(1 - num / den, 4)
