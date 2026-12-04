"""A free-a refit that can actually move (E1e Part C, task 0).

Part B's refit never left its start. The diagnosis, from the arm M case at
n_m = 1.42, a = 3.5 um:

- The optimum is real and exact. Rescaling n_m -> n_m/s, a -> a*s, n_inf -> /s
  and amplitude -> /s leaves in-medium Mie invariant, so the zero-misfit point
  sits at a = 3.549296, n_inf = 1.479167, amplitude = 0.986111 with
  **chi^2 = 1.8e-23**.
- The valley to it is narrow and curved. From the start, moving `a` ALONE to
  that radius takes chi^2 from 0.0433 to **1357**: the descent direction is a
  coordinated move in three parameters at a specific ratio, not a step in a.
  Along the symmetry direction chi^2 falls monotonically to zero.
- In the pure-a coordinate the start is already at a minimum, so a quasi-Newton
  on the scalar chi^2 sees nothing to do there, and an absolute finite-
  difference step of 1e-7 on parameters whose scales run from 0.1 (f_beta) to
  3.5 (a_um) resolves the valley badly.

So the fix is not a bigger step. It is to optimise the RESIDUAL VECTOR rather
than the scalar: `least_squares` builds the full 364 x 7 Jacobian and solves a
linearised subproblem each iteration, which follows a narrow curved valley that
a scalar quasi-Newton cannot, and `x_scale` removes the scale mismatch.

`scripts/e1e_part_b.py` is deliberately untouched: its refit is the broken
variant that task 0's tests must still fail.
"""

from __future__ import annotations

from typing import Callable, Sequence

import numpy as np
from scipy.optimize import least_squares

__all__ = ["refit_free_a", "RefitResult"]


class RefitResult(dict):
    """A dict with the fields the plan asks to be stored for every solve."""

    @property
    def x(self) -> np.ndarray:
        return self["x"]

    @property
    def chi2(self) -> float:
        return self["chi2"]


def refit_free_a(
    residual: Callable[[np.ndarray], np.ndarray],
    x0: Sequence[float],
    bounds: Sequence[tuple[float, float]],
    x_scale: Sequence[float] | None = None,
    diff_step: float = 1e-6,
    max_nfev: int = 4000,
) -> RefitResult:
    """Least-squares refit on the residual vector.

    ``residual(x)`` must return ``(data - model) / sigma`` over the fitted
    window, so ``chi^2 = sum(r**2)``.

    ``x_scale`` defaults to the span of each parameter's bounds, which is what
    makes a step in ``a_um`` comparable with one in ``f_beta``. ``diff_step`` is
    RELATIVE, unlike the absolute ``eps`` that Part B passed to L-BFGS-B.
    """
    x0 = np.asarray(x0, dtype=float)
    lo = np.array([b[0] for b in bounds], dtype=float)
    hi = np.array([b[1] for b in bounds], dtype=float)
    x0 = np.clip(x0, lo, hi)
    if x_scale is None:
        span = hi - lo
        # an unbounded or degenerate span would make the scaling meaningless
        x_scale = np.where(np.isfinite(span) & (span > 0), span, 1.0)
    x_scale = np.asarray(x_scale, dtype=float)

    # nudge a start that sits exactly on a bound, which would otherwise give
    # least_squares a zero-width trust region in that coordinate
    eps = 1e-12 * np.maximum(np.abs(x0), 1.0)
    x0 = np.clip(x0, lo + eps, hi - eps)

    res = least_squares(
        residual, x0, bounds=(lo, hi), method="trf", jac="2-point",
        x_scale=x_scale, diff_step=diff_step,
        ftol=1e-15, xtol=1e-15, gtol=1e-15, max_nfev=max_nfev,
    )
    r = np.asarray(res.fun, dtype=float)
    return RefitResult({
        "x": np.asarray(res.x, dtype=float),
        "chi2": float(r @ r),
        "status": int(res.status),
        "message": str(res.message),
        "nfev": int(res.nfev),
        "njev": int(getattr(res, "njev", 0) or 0),
        "optimality": float(res.optimality),
        "success": bool(res.success),
    })
