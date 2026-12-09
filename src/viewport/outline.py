"""The outline seam (AD-042 §19, M4a): the model's outline drawn over the reference photo, from the depth buffer.

`src/viewport` receives a style, a colour, a width, a threshold and a mask alpha - never a camera record or anything of
`src/mirai` (VIEWPORT_V02 §2). The view depth is linearized with the bound camera's projection (the overlays' matrix
source), so the same value works for perspective and ortho.

- `OUTER`: the silhouette - model pixels next to background (depth 1.0, the clear value);
- `INNER`: the silhouette plus the occluding side of every depth jump larger than `threshold` times the pixel's view
  depth (nose before cheek in a ¾ view);
- `MASK`: every model pixel as a flat colour at `mask_alpha`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

OUTER, INNER, MASK = "outer", "inner", "mask"
STYLES = (OUTER, INNER, MASK)
WIDTHS = (1, 2)


@dataclass(frozen=True)
class Outline:
    style: str = OUTER
    colour: tuple[float, float, float] = (0.0, 1.0, 1.0)
    width: int = 1  # px
    threshold: float = 0.02  # INNER: a jump of the view depth larger than threshold · depth
    mask_alpha: float = 0.5  # MASK: the fill's alpha

    def __post_init__(self) -> None:
        if self.style not in STYLES:
            raise ValueError(f"unknown outline style {self.style!r}")
        if len(self.colour) != 3 or not all(math.isfinite(c) and 0.0 <= c <= 1.0 for c in self.colour):
            raise ValueError(f"colour must be three values in [0, 1], got {self.colour!r}")
        if isinstance(self.width, bool) or self.width not in WIDTHS:
            raise ValueError(f"width must be one of {WIDTHS}, got {self.width!r}")
        if not (math.isfinite(self.threshold) and self.threshold > 0.0):
            raise ValueError(f"threshold must be > 0, got {self.threshold!r}")
        if not (math.isfinite(self.mask_alpha) and 0.0 <= self.mask_alpha <= 1.0):
            raise ValueError(f"mask_alpha must be in [0, 1], got {self.mask_alpha!r}")
