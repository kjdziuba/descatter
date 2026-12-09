"""Cassegrain-like annular illumination and collection (E1e Part D).

docs/EXPERIMENTS.md -> E1e -> Part D. Request:
comms/2026-12-09_mac_to_watford_12.md.

Part C modelled the microscope as plane-wave light with a filled collection
cone. A real Cassegrain illuminates AND collects over an annulus. This module
provides the geometry kernel and a Q_coll fast enough to sit inside a fit.

**The kernel.** For a sphere under unpolarised light the scattered intensity
depends only on the angle psi from the incident direction, so the whole
geometry collapses to

    K(psi) = P(a direction at angle psi from a random illumination direction
              lands in the collection annulus)

with the illumination direction uniform in solid angle over the annulus
(see the weighting note below) and the azimuth about it uniform. Then

    Q_coll = 2 pi * integral i(mu) K(arccos mu) dmu,     Q_app = Q_ext - Q_coll

Two independent implementations of K are given: `kernel_2d`, a brute-force
quadrature over illumination direction and azimuth, and `kernel_analytic`,
which does the azimuth in closed form and leaves a 1-D quadrature. They must
agree; a definitional error shared by a quadrature and a Monte Carlo
resampling of the same definition would not be caught by either alone.

**Why uniform in solid angle.** With a uniformly filled pupil and the sine
condition, rho = f sin(theta), so power per solid angle goes as cos(theta). A
ray at theta crosses a slab along 1/cos(theta) and so meets that many more
spheres. Since `physics.apparent_absorbance` is -log10(1 - phi Q), the
transmittance is LINEAR in Q, and the power-weighted average gives

    T = 1 - (phi / <cos theta>) * <Q>_uniform

exactly, not to first order. So Q is averaged uniformly in solid angle and the
residual factor 1/<cos theta> is absorbed by phi -- by phi, not the amplitude,
since it multiplies phi*Q. At G0 that factor is 1.055862, so a fit without it
recovers phi about 5.6 % high by construction.

**Speed.** The direct route -- `i_unpolarized` at >= 801 angles for each of 441
wavenumbers -- costs about 2.6 s per forward evaluation against 29 ms for plain
exact Mie, i.e. 89x, which puts Part D 32x over its budget (reply 21). Here the
angular functions pi_n and tau_n are precomputed once on the mu grid, because
they depend only on mu and not on the sphere, and the per-wavenumber work
becomes a matrix product over the ~15 Mie terms.
"""

from __future__ import annotations

import numpy as np

__all__ = [
    "annulus_angles", "kernel_2d", "kernel_analytic", "kernel_cone",
    "AperturePrecompute",
    "q_coll_fast", "mean_cos_theta",
]


def annulus_angles(na: float, eps: float, n_m: float) -> tuple[float, float]:
    """In-medium half-angles (theta_in, theta_out) for outer NA and obscuration
    ratio eps, refracted at a flat interface."""
    return float(np.arcsin(eps * na / n_m)), float(np.arcsin(na / n_m))


def mean_cos_theta(th_in: float, th_out: float, n: int = 20001) -> float:
    """<cos theta> over the annulus, uniform in solid angle.

    Its reciprocal is the factor absorbed by phi. Note this is 1/<cos theta>,
    not <1/cos theta>; they differ (Jensen) though only in the fourth decimal
    at G0.
    """
    t = np.linspace(th_in, th_out, n)
    w = np.sin(t)
    return float(np.trapezoid(np.cos(t) * w, t) / np.trapezoid(w, t))


def _illum_nodes(th_in: float, th_out: float, n_theta: int):
    """Illumination polar angles and their solid-angle weights."""
    t = np.linspace(th_in, th_out, n_theta)
    w = np.sin(t)
    return t, w / np.trapezoid(w, t), t


def kernel_2d(psi, th_in: float, th_out: float, n_theta: int = 241,
              n_phi: int = 481) -> np.ndarray:
    """K(psi) by direct quadrature over illumination direction and azimuth."""
    psi = np.atleast_1d(np.asarray(psi, dtype=float))
    t, w, tgrid = _illum_nodes(th_in, th_out, n_theta)
    phi = np.linspace(0.0, np.pi, n_phi)                 # symmetric in phi
    ct, st = np.cos(t)[:, None, None], np.sin(t)[:, None, None]
    cps, sps = np.cos(psi)[None, :, None], np.sin(psi)[None, :, None]
    cph = np.cos(phi)[None, None, :]
    cs = ct * cps + st * sps * cph                        # cos(theta_scattered)
    inside = (cs <= np.cos(th_in) + 1e-15) & (cs >= np.cos(th_out) - 1e-15)
    frac = np.trapezoid(inside.astype(float), phi, axis=2) / np.pi
    return np.trapezoid(frac * w[:, None], tgrid, axis=0)


def kernel_analytic(psi, th_in: float, th_out: float,
                    n_theta: int = 2001) -> np.ndarray:
    """K(psi) with the azimuth in closed form, leaving a 1-D quadrature.

    For illumination at theta_i, cos(theta_s) = A + B cos(phi) with
    A = cos(theta_i) cos(psi) and B = sin(theta_i) sin(psi). The fraction of
    azimuths with cos(theta_s) >= c is arccos((c - A)/B)/pi, clipped.
    """
    psi = np.atleast_1d(np.asarray(psi, dtype=float))
    t, w, tgrid = _illum_nodes(th_in, th_out, n_theta)
    A = np.cos(t)[:, None] * np.cos(psi)[None, :]
    B = np.sin(t)[:, None] * np.sin(psi)[None, :]

    def frac_ge(c):
        """Fraction of azimuths with cos(theta_s) >= c."""
        out = np.where(c <= A - B, 1.0, 0.0)
        mid = (c > A - B) & (c < A + B)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.clip(np.where(B > 0, (c - A) / np.where(B > 0, B, 1.0), 0.0),
                        -1.0, 1.0)
        return np.where(mid, np.arccos(r) / np.pi, out)

    inside = frac_ge(np.cos(th_out)) - frac_ge(np.cos(th_in))
    # B -> 0: the azimuth stops mattering and cos(theta_s) = A, so the
    # direction is in the annulus iff cos(theta_out) <= A <= cos(theta_in).
    # At psi = 0 that is always true (A = cos theta_i, and theta_i is in the
    # annulus); at psi = pi it is always false. An earlier version forced 1
    # whenever B was small, which was right at psi = 0 and wrong at psi = pi.
    degenerate = B <= 1e-12
    inside = np.where(degenerate,
                      ((A <= np.cos(th_in) + 1e-12)
                       & (A >= np.cos(th_out) - 1e-12)).astype(float),
                      inside)
    return np.trapezoid(inside * w[:, None], tgrid, axis=0)


def kernel_cone(psi, th_out: float) -> np.ndarray:
    """Part C's cone: axial illumination, filled collection to th_out.

    K is then just the indicator psi <= th_out. Kept here so the new machinery
    can be driven into Part C's special case and checked against
    `medium.qext_na_medium`, which Part C already validated.
    """
    psi = np.atleast_1d(np.asarray(psi, dtype=float))
    return (psi <= th_out + 1e-15).astype(float)


def _pi_tau(mu: np.ndarray, n_max: int):
    """Mie angular functions pi_n, tau_n. Depend on mu only, not the sphere."""
    mu = np.asarray(mu, dtype=float)
    pi = np.zeros((n_max + 1, mu.size))
    tau = np.zeros((n_max + 1, mu.size))
    pi[1] = 1.0
    tau[1] = mu
    for n in range(2, n_max + 1):
        pi[n] = ((2 * n - 1) / (n - 1)) * mu * pi[n - 1] - (n / (n - 1)) * pi[n - 2]
        tau[n] = n * mu * pi[n] - (n + 1) * pi[n - 1]
    return pi[1:], tau[1:]


class AperturePrecompute:
    """Everything that depends on the geometry but not on the sphere."""

    def __init__(self, th_in: float, th_out: float, n_mu: int = 801,
                 n_max: int = 48, analytic: bool = True, kernel=None,
                 mu_lo: float | None = None):
        self.th_in, self.th_out, self.n_max = th_in, th_out, n_max
        # K vanishes beyond psi = 2*theta_out, so the grid covers only that.
        # Any DISCONTINUITY in K must land on a node: a step smeared across a
        # cell costs O(h). Part C's cone is a hard step at theta_out, so it
        # passes mu_lo = cos(theta_out) and then agrees to 1e-15 instead of
        # 2e-04. The annular K reaches zero continuously at 2*theta_out.
        if mu_lo is None:
            mu_lo = float(np.cos(min(np.pi, 2.0 * th_out)))
        self.mu = np.linspace(float(mu_lo), 1.0, n_mu)
        psi = np.arccos(np.clip(self.mu, -1.0, 1.0))
        if kernel is not None:
            self.K = np.asarray(kernel(psi), dtype=float)
        else:
            kern = kernel_analytic if analytic else kernel_2d
            self.K = kern(psi, th_in, th_out)
        self.pi_n, self.tau_n = _pi_tau(self.mu, n_max)
        #: trapezoid weights for the mu grid, folded in with K once.
        #: np.gradient here would be a rectangle rule and would give the
        #: mu = 1 endpoint -- the forward peak -- its full weight, which cost
        #: 7.4e-03 relative against the reference integral.
        dmu = np.diff(self.mu)
        tw = np.zeros_like(self.mu)
        tw[:-1] += dmu / 2.0
        tw[1:] += dmu / 2.0
        self._w = self.K * tw
        self.mean_cos = mean_cos_theta(th_in, th_out)


def q_coll_fast(m: np.ndarray, x: np.ndarray, pre: AperturePrecompute) -> np.ndarray:
    """Collected scattered efficiency, vectorised over wavenumbers.

    i(mu) = (|S1|^2 + |S2|^2) / (2 pi x^2) is the `norm="qsca"` convention, so
    2 pi * integral i dmu = Q_sca. The angular functions are precomputed, so
    the per-wavenumber cost is a product over the ~15 Mie terms.
    """
    import miepython

    m = np.atleast_1d(m)
    x = np.atleast_1d(x)
    out = np.empty(x.size, dtype=float)
    for i in range(x.size):
        a, b = miepython.an_bn(m[i], float(x[i]))
        n = np.arange(1, len(a) + 1)
        c = (2 * n + 1) / (n * (n + 1))
        p = pre.pi_n[:len(a)]
        t = pre.tau_n[:len(a)]
        s1 = (c * a) @ p + (c * b) @ t
        s2 = (c * a) @ t + (c * b) @ p
        inten = (np.abs(s1) ** 2 + np.abs(s2) ** 2) / (2 * np.pi * x[i] ** 2)
        out[i] = 2 * np.pi * float(inten @ pre._w)
    return out
