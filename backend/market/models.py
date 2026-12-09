"""Forecasting models. Each predicts, for horizon h: P(price up) and the expected log return.

Baselines (the bar every model must clear): random walk (50%, zero return) and climatology (the
historical up-frequency and mean return of the training window). Learned models: L2 logistic
regression (Newton/IRLS) for direction and ridge regression for return, plus their ensemble.
Heavier models (gradient boosting, LSTM, TFT) can be added behind the same interface, but only
kept if walk-forward results show they beat these; on daily data for single stocks they often don't."""
from __future__ import annotations

import math

from backend.market import mathx as M


class Standardizer:
    def fit(self, X: list[list[float]]):
        d = len(X[0])
        self.mu = [M.mean([x[j] for x in X]) for j in range(d)]
        self.sd = [M.std([x[j] for x in X]) or 1.0 for j in range(d)]
        return self

    def t(self, x: list[float]) -> list[float]:
        return [1.0] + [(v - m) / s for v, m, s in zip(x, self.mu, self.sd)]


class RandomWalk:
    name = "random_walk"
    baseline = True

    def fit(self, X, y):
        self.resid = list(y)
        return self

    def predict(self, x):
        return 0.5, 0.0


class Climatology:
    name = "climatology"
    baseline = True

    def fit(self, X, y):
        self.p = (sum(1 for v in y if v > 0) + 1) / (len(y) + 2)
        self.mu = M.mean(y)
        self.resid = [v - self.mu for v in y]
        return self

    def predict(self, x):
        return self.p, self.mu


class Ridge:
    name = "ridge"
    baseline = False

    def __init__(self, lam: float = 10.0):
        self.lam = lam

    def fit(self, X, y):
        self.st = Standardizer().fit(X)
        Z = [self.st.t(x) for x in X]
        d = len(Z[0])
        A = [[sum(z[i] * z[j] for z in Z) + (self.lam if i == j and i > 0 else 0) for j in range(d)] for i in range(d)]
        b = [sum(z[i] * v for z, v in zip(Z, y)) for i in range(d)]
        self.w = M.solve(A, b)
        self.resid = [v - self._mu(z) for z, v in zip(Z, y)]
        self.sigma = M.std(self.resid) or 1e-6
        return self

    def _mu(self, z):
        return sum(a * b for a, b in zip(self.w, z))

    def predict(self, x):
        mu = self._mu(self.st.t(x))
        return min(0.99, max(0.01, M.norm_cdf(mu / self.sigma))), mu


class Logistic:
    name = "logistic"
    baseline = False

    def __init__(self, lam: float = 5.0, iters: int = 8):
        self.lam, self.iters = lam, iters

    def fit(self, X, y):
        self.st = Standardizer().fit(X)
        Z = [self.st.t(x) for x in X]
        t = [1.0 if v > 0 else 0.0 for v in y]
        d = len(Z[0])
        w = [0.0] * d
        for _ in range(self.iters):
            p = [M.sigmoid(sum(a * b for a, b in zip(w, z))) for z in Z]
            g = [sum((pi - ti) * z[i] for pi, ti, z in zip(p, t, Z)) + (self.lam * w[i] if i else 0) for i in range(d)]
            H = [[sum(pi * (1 - pi) * z[i] * z[j] for pi, z in zip(p, Z)) + (self.lam if i == j and i else 0) for j in range(d)]
                 for i in range(d)]
            step = M.solve(H, g)
            w = [a - b for a, b in zip(w, step)]
        self.w = w
        self.mu_up = M.mean([v for v in y if v > 0]) if any(v > 0 for v in y) else 0.0
        self.mu_dn = M.mean([v for v in y if v <= 0]) if any(v <= 0 for v in y) else 0.0
        self.resid = [v - self._mu(self._p(z)) for z, v in zip(Z, y)]
        return self

    def _p(self, z):
        return M.sigmoid(sum(a * b for a, b in zip(self.w, z)))

    def _mu(self, p):
        return p * self.mu_up + (1 - p) * self.mu_dn

    def predict(self, x):
        p = min(0.99, max(0.01, self._p(self.st.t(x))))
        return p, self._mu(p)


class Ensemble:
    name = "ensemble"
    baseline = False

    def fit(self, X, y):
        self.a, self.b = Logistic().fit(X, y), Ridge().fit(X, y)
        self.resid = self.b.resid
        return self

    def predict(self, x):
        pa, ma = self.a.predict(x)
        pb, mb = self.b.predict(x)
        return (pa + pb) / 2, (ma + mb) / 2


def all_models():
    return [RandomWalk(), Climatology(), Logistic(), Ridge(), Ensemble()]


def by_name(name: str):
    return {m.name: m for m in all_models()}[name]


def interval(model, mu: float, q: float) -> float:
    """Empirical forecast range: the prediction plus the q-quantile of the model's training residuals."""
    return mu + M.quantile(model.resid, q) if getattr(model, "resid", None) else mu


def logret_to_simple(r: float) -> float:
    return math.exp(r) - 1
