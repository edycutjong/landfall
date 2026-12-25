"""Post-hoc model v2 (docs/CALIBRATION.md, "Post-gate attempt v2"): an isotonic pitch -> range curve along the aim.

Written after the pre-registered ballistic model failed its gate; labelled post hoc wherever it is reported.
"""

from __future__ import annotations

import numpy as np
from sklearn.isotonic import IsotonicRegression


def pitch_deg(view: np.ndarray) -> np.ndarray:
    v = np.asarray(view, dtype=float)
    n = np.linalg.norm(v, axis=1)
    return np.degrees(np.arcsin(np.clip(np.divide(v[:, 2], n, out=np.zeros(len(v)), where=n > 0), -1.0, 1.0)))


class RangeCurve:
    """Non-decreasing range (cm) as a function of aim pitch, fitted on origin -> proxy distances."""

    def __init__(self) -> None:
        self._iso = IsotonicRegression(increasing=True, out_of_bounds="clip")

    def fit(self, view: np.ndarray, origin_xy: np.ndarray, proxy_xy: np.ndarray) -> RangeCurve:
        d = np.hypot(*(np.asarray(proxy_xy, float) - np.asarray(origin_xy, float)).T)
        if len(d) < 2:
            raise ValueError("need >= 2 evidenced casts")
        self._iso.fit(pitch_deg(view), d)
        return self

    def range_cm(self, view: np.ndarray) -> np.ndarray:
        return self._iso.predict(pitch_deg(view))

    def landing(self, origin_xy: np.ndarray, bearing: np.ndarray, view: np.ndarray) -> np.ndarray:
        return np.asarray(origin_xy, float) + self.range_cm(view)[:, None] * np.asarray(bearing, float)
