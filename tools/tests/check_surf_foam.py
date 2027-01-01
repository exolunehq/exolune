"""The surf's web of foam covers the share asked for: SurfWeb and SurfLevel (MyPlanetEngine/SurfFoam.hlsli), in NumPy."""
import numpy as np

N = 256


def table(seed):
    return np.random.default_rng(seed).random((N, N, 2))


def noise(p, seed):
    t, i = table(seed), np.floor(p).astype(int)
    f = p - i
    s = f * f * (3 - 2 * f)
    at = lambda a, b: t[(i[..., 1] + b) % N, (i[..., 0] + a) % N]
    x, y = s[..., :1], s[..., 1:]
    return 2 * ((at(0, 0) * (1 - x) + at(1, 0) * x) * (1 - y) + (at(0, 1) * (1 - x) + at(1, 1) * x) * y) - 1


def cells(p, seed):
    t, i = table(seed), np.floor(p).astype(int)
    f = p - i
    d = np.stack([((np.array([x, y]) + t[(i[..., 1] + y) % N, (i[..., 0] + x) % N] - f) ** 2).sum(-1)
                  for y in (-1, 0, 1) for x in (-1, 0, 1)])
    d = np.sqrt(np.sort(d, 0)[:2])
    return d[1] - d[0]


def web(m):
    p = m + 1.6 * noise(m / 8, 3) + 0.8 * noise(m / 2, 5) + 0.32 * noise(m * 2, 7) + 0.12 * noise(m * 4, 9)
    return 0.42 * cells(p / 4, 11) + 0.32 * cells(p, 13) + 0.20 * cells(p * 2, 15) + 0.13 * noise(m / 2, 17)[..., 0]


def level(c):
    return 0.103 + 0.287 * c - 0.013 * c ** 3 + 0.196 * c ** 9 - 0.085 * (1 - c) ** 8


if __name__ == "__main__":
    h = web(np.random.default_rng(0).random((300000, 2)) * 200)
    for c in (0.05, 0.1, 0.25, 0.5, 0.75, 0.9):
        got = (h < level(c)).mean()
        print(f"cover {c:.2f}: {got:.3f}")
        assert abs(got - c) < 0.05, "refit SurfLevel"
