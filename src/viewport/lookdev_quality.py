"""LookDev LD-3a quality manager (AD-040 §2–§4): the render configuration a LookDev frame draws, the room's activity
state and Auto - pure, no GL, no Core.

- `RenderConfig`: render fields only (Q1) - the effects a frame draws (a subset of the artist's allowed effects, Q2),
  the key map's size and its update policy while Interactive, the cube's sample count, and LD-3b's `samples` / `jitter`
  (1 / False in LD-3a) / `key_samples` (Stage 3: each sample moves the whole key over its disc, AD-040 §15.4).
- `resolve(tier, allowed, features, refine, state, idle_tier, drops, drag_updates, key_size)`: the one function that
  maps the tier, the allowed effects, the context's features, „In Ruhe verfeinern“ and the activity state to a
  `RenderConfig` (AD-040 §2.2 / §2.3). It can only switch an allowed effect off or raise a size / sample count; it never switches on an
  effect the artist switched off.
- `ActivityTracker`: Interactive → Settling → Refine(n) → Converged from the frame signature (`Viewport.
  lookdev_signature`), a held hint and the tick's dt (AD-040 §3.2). N = 1 in LD-3a; with LD-3b's accumulation (§15.3)
  n is the count of samples the viewport has accumulated.
- `RefineScheduler` (AD-040 §15.3, LD-3b Stage 2): when the next refinement sample is due - a duty share of the GPU
  from the measured sample time, between one tick and 300 ms.
- `halton_offsets` / `jitter_projection`: the sub-pixel camera offsets of the samples (sample 0 unjittered) and the
  projection moved by one (the Stage-0 probe's `progressive_math`, promoted with the accumulator).
- `AutoTier`: the interactive tier from measured GPU times of Interactive frames only (Q8), a moving p50, hysteresis and
  a pace limit (AD-040 §4.3).
- `IdleCeiling`: the 50 ms ceiling of an idle frame - drops the most expensive idle knob in a fixed order (§4.2).

Every tier name, threshold and label is `PROVISIONAL` until the LD-3a reference-PC run (AD-040 §11.1) calibrates it.
"""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass, field, fields, replace

from .lookdev_optics import LookdevEffects, effective

# -- names ----------------------------------------------------------------------------------------------------------

#: The interactive tier's choices (the panel's „Qualität (beim Arbeiten)“) and the tiers Auto moves between.
TIERS = ("auto", "hoch", "mittel", "entwurf")
AUTO_TIERS = ("hoch", "mittel", "entwurf")
#: The idle tier's choices („Ruhe-Qualität“, only with „In Ruhe verfeinern“). AD-040 §15.14 (Manu 2026-12-15): Maximal
#: is the jittered key with the highlight sets (B, the efficient default); „Maximal 64“ / „Maximal 128“ are the higher
#: tiers the artist switches on deliberately - the same, with 64 / 128 key samples at every key size (A).
IDLE_TIERS = ("hoch", "maximal", "maximal64", "maximal128")
TIER_LABELS = {"auto": "Auto", "hoch": "Hoch", "mittel": "Mittel", "entwurf": "Entwurf", "maximal": "Maximal",
               "maximal64": "Maximal 64", "maximal128": "Maximal 128"}

#: The activity states (AD-040 §3.2).
INTERACTIVE, SETTLING, REFINE, CONVERGED = "interactive", "settling", "refine", "converged"
STATES = (INTERACTIVE, SETTLING, REFINE, CONVERGED)
STATE_LABELS = {INTERACTIVE: "Interaktiv", SETTLING: "Interaktiv", REFINE: "Ruhe", CONVERGED: "Ruhe"}

#: The key map's update policies while Interactive (AD-040 §2.2, Q-LD3-1).
SHADOW_UPDATES = ("every", "every_2nd", "frozen")
SHADOW_UPDATE_LABELS = {"every": "jedes Frame", "every_2nd": "jedes 2. Frame", "frozen": "eingefroren"}
#: How many caster-only map changes in a row `KeyShadow.update` may postpone (None = until the policy changes).
SHADOW_DEFER = {"every": 0, "every_2nd": 1, "frozen": None}
#: Q-LD3-1 is open until the reference-PC run: Hoch / Mittel keep today's map (every frame) by default.
DEFAULT_DRAG_UPDATES = "every"

#: Sizes (AD-040 §2.2): the P3 map and cube, and Maximal's.
SHADOW_SIZE = 1024
SHADOW_SIZE_MAX = 2048
CUBE_SAMPLES = 64
CUBE_SAMPLES_MAX = 256

#: The waiting time before the room counts as quiet (F-R4) and its panel bounds, seconds.
WAIT_DEFAULT = 0.3
WAIT_MIN, WAIT_MAX = 0.1, 2.0

#: Auto (AD-040 §4.2 / §4.3, `PROVISIONAL`, Q-LD3-2): the GPU target per interactive frame, the step-up threshold,
#: the windows (frames) and the pace (seconds).
AUTO_TARGET_MS = 12.0
AUTO_UP_MS = 6.0
AUTO_DOWN_WINDOW = 30
AUTO_UP_WINDOW = 60
AUTO_PACE_S = 2.0

#: The idle frame's ceiling (AD-040 §4.2) and the knobs it drops, in order (LD-3b Stage 3 puts the jittered key in
#: front, §15.3). A knob the idle configuration does not use is dropped without effect (the 2048² map exists only
#: without accumulation since Stage 3, Q-LD3B-3).
IDLE_CEILING_MS = 50.0
#: AD-040 §15.14.6 (Manu 2026-12-15, „Grenze 100 ms bei Maximal“): the ceiling of the jittered-key idle tiers (Maximal,
#: Maximal 64 / 128) - a maximised window close up passes 50 ms per sample even without the highlight sets.
#: AD-040 §15.17.5 (Manu 2026-12-21, „ok, nehmen wir 200. Den Ruckler müssen wir in Kauf nehmen“): 200 ms - with the
#: fill / rim occlusion a maximised close-up sample measured 112 ms (Maximal) / 159 ms (Maximal 64)
IDLE_CEILING_KEY_MS = 200.0
IDLE_CEILING_FRAMES = 5
IDLE_DROPS = ("key_samples", "soft_shadow", "shadow_size")
IDLE_DROP_LABELS = {"key_samples": "Wandernder Key", "soft_shadow": "Weicher Schatten", "shadow_size": "Schatten 2048²"}

#: LD-3b Stage 2 (AD-040 §15.3, `PROVISIONAL`): the samples of a refinement with the camera jitter alone, the GPU duty
#: share of the refinement, the longest wait between two samples (s) and the crossfade from the last frame (F-R4, s).
REFINE_SAMPLES = 8
REFINE_DUTY = 0.25
REFINE_MAX_INTERVAL_S = 0.3
REFINE_TICK_S = 1.0 / 60.0
REFINE_WINDOW = 5
#: AD-040 §15.19: a jittered-key sample longer than the tier's ceiling is drawn in horizontal bands, one per due tick, of
#: about `BAND_MS` each, at most `MAX_BANDS`; the pace per sample stays, up to `BAND_DUTY` of the GPU.
BAND_MS = 100.0
MAX_BANDS = 8
BAND_DUTY = 0.8
CROSSFADE_S = 0.2
#: LD-3b Stage 3 (AD-040 §15.3 / §15.4, `PROVISIONAL`): the samples of Maximal's whole jittered key - 16 up to key size
#: `KEY_SAMPLES_SIZE`, 32 above (the 16-sample steps at size 1 are visible, reassessment §13).
KEY_SAMPLES = 16
KEY_SAMPLES_LARGE = 32
KEY_SAMPLES_SIZE = 0.45
#: AD-040 §15.14 (Manu 2026-12-15): the key samples of the higher idle tiers, at every key size.
KEY_SAMPLES_TIER = {"maximal64": 64, "maximal128": 128}

#: The effects Entwurf switches off, and the ones Mittel does (AD-040 §2.2).
_ENTWURF_OFF = ("shadow", "eye_shadow", "thickness", "dual_lobe", "area_diffuse", "soft_shadow")
_MITTEL_OFF = ("soft_shadow",)


# -- the configuration ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class RenderConfig:
    """What one LookDev frame draws (render fields only, AD-040 Q1)."""

    effects: LookdevEffects
    shadow_size: int = SHADOW_SIZE
    shadow_updates: str = "every"
    cube_samples: int = CUBE_SAMPLES
    samples: int = 1
    jitter: bool = False
    #: AD-040 §15.4 (Stage 3): sample k of `samples` moves the whole key to direction k of its disc (size 0, its own
    #: map); only in the idle configuration with refinement, Maximal.
    key_samples: bool = False

    def __post_init__(self) -> None:
        if self.shadow_updates not in SHADOW_UPDATES:
            raise ValueError(f"RenderConfig: shadow_updates one of {SHADOW_UPDATES}")
        if self.samples < 1:
            raise ValueError("RenderConfig: samples >= 1")
        if self.key_samples and self.samples < 2:
            raise ValueError("RenderConfig: key_samples needs samples > 1")

    @property
    def shadow_defer(self) -> int | None:
        return SHADOW_DEFER[self.shadow_updates]


def masked(effects: LookdevEffects, off) -> LookdevEffects:
    """`effects` with the names in `off` switched off (never one switched on)."""
    return replace(effects, **{name: False for name in off})


def intersect(a: LookdevEffects, b: LookdevEffects) -> LookdevEffects:
    """The effects on in both."""
    return LookdevEffects(**{name: bool(getattr(a, name)) and bool(getattr(b, name))
                             for name in LookdevEffects.names()})


def subset(a: LookdevEffects, b: LookdevEffects) -> bool:
    """Every effect on in `a` is on in `b` (AD-040 Q2)."""
    return all(getattr(b, name) for name in LookdevEffects.names() if getattr(a, name))


def resolve(tier: str, allowed: LookdevEffects, features=None, refine: bool = False, state: str = INTERACTIVE,
            idle_tier: str = "hoch", drops=(), drag_updates: str = DEFAULT_DRAG_UPDATES,
            key_size: float = 0.0) -> RenderConfig:
    """AD-040 §2.2 / §2.3: the configuration for the interactive `tier` ("hoch" / "mittel" / "entwurf"; Auto's current
    one, never "auto"), the artist's `allowed` effects, the context's `features` (None = nothing known missing),
    „In Ruhe verfeinern“, the activity `state`, the idle tier and the idle knobs the ceiling dropped (`IDLE_DROPS`).

    - Refinement off: the tier in every state; Hoch is today's frame (S9 as allowed).
    - Refinement on: Interactive / Settling draw the tier without S9 (the idle-only rule, F-R3); Refine / Converged
      draw the idle tier (Hoch: as allowed; Maximal: the 2048² map, 256 cube samples) minus the dropped knobs, and
      LD-3b Stage 2 (AD-040 §15.3, Q-LD3B-2) accumulates `REFINE_SAMPLES` camera-jittered samples of it - when the
      context has `accum_rgba16f` (missing: one sample, LD-3a's idle frame, §6.6).
    - LD-3b Stage 3 (AD-040 §15.4, Q-LD3B-2 / Q-LD3B-3): with accumulation Maximal moves the whole key per sample
      (`key_samples`, `KEY_SAMPLES` / `KEY_SAMPLES_LARGE` by `key_size`, camera jitter as well; §15.14: Maximal 64 /
      128 the same with `KEY_SAMPLES_TIER` samples, `key_sample_count`): S9 off in it (the
      samples are the penumbra), no 2048² map (each sample has its own full-resolution map). The ceiling's first drop
      („key_samples“) returns Maximal to Stage 2's form (S9, `REFINE_SAMPLES`). Without accumulation Maximal stays
      LD-3a's (S9, the 2048² map).
    - `shadow_updates` is the tier's policy while Interactive only (Entwurf frozen, else `drag_updates`); "every" in
      every other state, so the first Settling frame brings the map up to date."""
    if tier not in AUTO_TIERS:
        raise ValueError(f"resolve: tier one of {AUTO_TIERS}, got {tier!r}")
    if idle_tier not in IDLE_TIERS:
        raise ValueError(f"resolve: idle tier one of {IDLE_TIERS}, got {idle_tier!r}")
    if state not in STATES:
        raise ValueError(f"resolve: state one of {STATES}, got {state!r}")
    if drag_updates not in SHADOW_UPDATES:
        raise ValueError(f"resolve: drag_updates one of {SHADOW_UPDATES}")
    base = effective(allowed, features)
    idle = refine and state in (REFINE, CONVERGED)
    if idle:
        maximal = idle_tier != "hoch"
        accumulate = accumulation_available(features)
        cube = CUBE_SAMPLES_MAX if maximal else CUBE_SAMPLES
        if maximal and accumulate and "key_samples" not in drops:
            count = key_sample_count(idle_tier, key_size)
            return RenderConfig(masked(base, ("soft_shadow",)), SHADOW_SIZE, "every", cube, count, True, True)
        effects = masked(base, ("soft_shadow",)) if "soft_shadow" in drops else base
        size = SHADOW_SIZE_MAX if maximal and not accumulate and "shadow_size" not in drops else SHADOW_SIZE
        return RenderConfig(effects, size, "every", cube, REFINE_SAMPLES if accumulate else 1, accumulate)
    off = {"entwurf": _ENTWURF_OFF, "mittel": _MITTEL_OFF, "hoch": ()}[tier]
    if refine:
        off = tuple(off) + ("soft_shadow",)
    updates = "every"
    if state == INTERACTIVE:
        updates = "frozen" if tier == "entwurf" else drag_updates
    return RenderConfig(masked(base, off), SHADOW_SIZE, updates, CUBE_SAMPLES)


def ceiling_ms(idle_tier: str) -> float:
    """AD-040 §4.2 / §15.14.6: the idle ceiling of `idle_tier` - 200 ms (§15.17.5) for the jittered-key tiers, 50 ms for Hoch."""
    return IDLE_CEILING_MS if idle_tier == "hoch" else IDLE_CEILING_KEY_MS


def key_sample_count(idle_tier: str, key_size: float) -> int:
    """AD-040 §15.4 / §15.14: the jittered key's samples of an idle tier - Maximal 16 up to `KEY_SAMPLES_SIZE`, 32
    above; Maximal 64 / 128 that many at every size."""
    if idle_tier in KEY_SAMPLES_TIER:
        return KEY_SAMPLES_TIER[idle_tier]
    return KEY_SAMPLES_LARGE if float(key_size) > KEY_SAMPLES_SIZE else KEY_SAMPLES


def accumulation_available(features) -> bool:
    """AD-040 §6.6 / §15.3: the context can accumulate - `accum_rgba16f`, and `stored_frame` (sample 0's depth and the
    crossfade's start live in the stored frame); None = nothing known missing."""
    return features is None or (bool(getattr(features, "accum_rgba16f", True))
                                and bool(getattr(features, "stored_frame", True)))


def reachable(tier: str, allowed: LookdevEffects, features=None, refine: bool = False, idle_tier: str = "hoch",
              drag_updates: str = DEFAULT_DRAG_UPDATES, key_size: float = 0.0) -> tuple[RenderConfig, ...]:
    """AD-040 §5: every configuration the room can draw with these settings (with Auto every interactive tier, with
    refinement the idle tier and its drops) - the union `prepare_lookdev` compiles."""
    tiers = AUTO_TIERS if tier == "auto" else (tier,)
    out: list[RenderConfig] = []
    for t in tiers:
        for state in (INTERACTIVE, SETTLING):
            out.append(resolve(t, allowed, features, refine, state, idle_tier, (), drag_updates))
    if refine:
        for n in range(len(IDLE_DROPS) + 1):
            out.append(resolve(AUTO_TIERS[0], allowed, features, True, REFINE, idle_tier, IDLE_DROPS[:n],
                               drag_updates, key_size))
    seen, unique = set(), []
    for config in out:
        if config not in seen:
            seen.add(config)
            unique.append(config)
    return tuple(unique)


# -- the activity state ---------------------------------------------------------------------------------------------

def clamp_wait(seconds: float) -> float:
    return max(WAIT_MIN, min(WAIT_MAX, float(seconds)))


class ActivityTracker:
    """AD-040 §3.2. `step(signature, held, dt, done)` once per tick, before the frame is drawn; returns the state the
    frame draws in. A changed signature or `held` → Interactive in the same tick; an unchanged one → Settling; `wait`
    seconds of Settling → Refine(0); `samples` refine frames → Converged.

    LD-3b Stage 2 (§15.3): `done` = the samples the viewport has accumulated for the frame it drew last (None = no
    accumulation: each Refine tick counts one, LD-3a). From the second Refine tick on n follows it, so Converged means
    `samples` samples are in the mean; a Converged room whose mean was started again (a configuration change at the
    draw, a resize) returns to Refine. The tick that enters Refine counts 0 whatever `done` says: that number still
    belongs to the frame before."""

    def __init__(self, wait: float = WAIT_DEFAULT, samples: int = 1) -> None:
        self.wait = clamp_wait(wait)
        self.samples = max(1, int(samples))
        self.state = INTERACTIVE
        self.n = 0  # refine frames drawn
        self.quiet = 0.0  # seconds of Settling
        self._signature = None
        self._started = False

    def reset(self) -> None:
        self.state, self.n, self.quiet = INTERACTIVE, 0, 0.0
        self._signature, self._started = None, False

    def step(self, signature, held: bool, dt: float, done: int | None = None) -> str:
        changed = not self._started or signature != self._signature
        self._signature, self._started = signature, True
        if changed or held:
            self.state, self.n, self.quiet = INTERACTIVE, 0, 0.0
            return self.state
        if self.state == INTERACTIVE:
            self.state, self.quiet = SETTLING, 0.0
        elif self.state == SETTLING:
            self.quiet += max(0.0, float(dt))
            if self.quiet + 1e-9 >= self.wait:
                self.state, self.n = REFINE, 0
        elif self.state in (REFINE, CONVERGED):
            if done is not None:
                self.n = max(0, int(done))
            elif self.state == REFINE:
                self.n += 1
            self.state = CONVERGED if self.n >= self.samples else REFINE
        return self.state

    @property
    def idle(self) -> bool:
        return self.state in (REFINE, CONVERGED)


# -- LD-3b Stage 2: the refinement's samples (AD-040 §15.3) ------------------------------------------------------------

class RefineScheduler:
    """AD-040 §15.3: a refinement sample is due when `now - last >= clamp(sample_ms / duty, one tick, 300 ms)`;
    `sample_ms` is the p50 of the last measured samples (the room's GPU timer, Refine frames). Before a measurement
    every tick is due. The ticks in between composite the current mean, so a refinement holds about `duty` of the GPU
    and an input waits at most one sample."""

    def __init__(self, duty: float = REFINE_DUTY, tick: float = REFINE_TICK_S,
                 longest: float = REFINE_MAX_INTERVAL_S) -> None:
        self.duty, self.tick, self.longest = float(duty), float(tick), float(longest)
        self._times: deque = deque(maxlen=REFINE_WINDOW)
        self._last = None
        #: AD-040 §15.19: the bands a sample is drawn in (the room, from `band_count`), and the times of the sample whose
        #: bands are arriving.
        self.bands = 1
        self._partial: list[float] = []

    def reset(self) -> None:
        """A room entry: no measurement, the next sample due at once."""
        self._times.clear()
        self._last, self.bands, self._partial = None, 1, []

    def restart(self) -> None:
        """A new refinement: its first sample is due at once (the measurements stay)."""
        self._last = None

    def feed(self, ms: float) -> None:
        self._times.append(float(ms))

    def feed_band(self, ms: float, band: int, bands: int) -> float | None:
        """AD-040 §15.19: the GPU time of band `band` of `bands`. Returns the whole sample's time with its last band;
        None before, and for a sample with an unmeasured band."""
        if band == 0:
            self._partial = []
        self._partial.append(float(ms))
        if band != bands - 1:
            return None
        whole, self._partial = self._partial, []
        return sum(whole) if len(whole) == bands else None

    @property
    def last_ms(self) -> float | None:
        """The newest sample's time: what the next one's bands follow (a move to a close-up shows at once)."""
        return self._times[-1] if self._times else None

    @property
    def sample_ms(self) -> float | None:
        return statistics.median(self._times) if self._times else None

    def interval(self) -> float:
        """Seconds between two samples - with bands between two bands: a sample takes as long as in one piece."""
        ms = self.sample_ms
        if ms is None:
            return self.tick
        whole = max(self.tick, min(self.longest, ms / 1000.0 / self.duty))
        if self.bands <= 1:
            return whole
        return max(self.tick, whole / self.bands, ms / 1000.0 / self.bands / BAND_DUTY)

    def due(self, now: float) -> bool:
        """A sample is due at `now` (seconds); True also marks it as taken."""
        if self._last is not None and now - self._last + 1e-9 < self.interval():
            return False
        self._last = now
        return True


def band_count(sample_ms: float | None, limit_ms: float) -> int:
    """AD-040 §15.19: the bands a sample that took `sample_ms` is drawn in - one up to `limit_ms` (or unmeasured)."""
    if sample_ms is None or sample_ms <= limit_ms:
        return 1
    return min(MAX_BANDS, int(-(-sample_ms // BAND_MS)))


def band_rows(height: int, band: int, bands: int) -> tuple[int, int]:
    """(first row, rows) of band `band` of `bands` in `height` rows: together every row once."""
    first = height * band // bands
    return first, height * (band + 1) // bands - first


def halton(index: int, base: int) -> float:
    """The radical inverse of `index` in `base` (index 0 = 0.0)."""
    if index < 0 or base < 2:
        raise ValueError("halton: index >= 0, base >= 2")
    f, r, i = 1.0, 0.0, int(index)
    while i > 0:
        f /= base
        r += f * (i % base)
        i //= base
    return r


def sample_offset(index: int) -> tuple[float, float]:
    """AD-040 §15.3: sample `index`'s sub-pixel offset (pixels, each in [-0.5, 0.5)). Sample 0 is unjittered - its depth
    serves the overlays for the whole refinement; sample k >= 1 is Halton(2, 3) at index k, centred."""
    if index < 0:
        raise ValueError("sample_offset: index >= 0")
    if index == 0:
        return (0.0, 0.0)
    return (halton(index, 2) - 0.5, halton(index, 3) - 0.5)


def jitter_projection(proj, dx_px: float, dy_px: float, width: int, height: int) -> list[float]:
    """The column-major 4x4 `proj` moved by (dx, dy) pixels on the screen: clip.xy += 2 (dx / width, dy / height) *
    clip.w, so every vertex lands the same sub-pixel amount over, perspective or orthographic."""
    if len(proj) != 16 or width <= 0 or height <= 0:
        raise ValueError("jitter_projection: a 16-value matrix and a positive size")
    out = [float(v) for v in proj]
    jx, jy = 2.0 * dx_px / width, 2.0 * dy_px / height
    for c in range(4):
        w = out[c * 4 + 3]
        out[c * 4 + 0] += jx * w
        out[c * 4 + 1] += jy * w
    return out


def crossfade(seconds: float) -> float:
    """F-R4: the share of the refined image `seconds` after the refinement began (0 → 1 over `CROSSFADE_S`)."""
    if CROSSFADE_S <= 0.0:
        return 1.0
    return max(0.0, min(1.0, float(seconds) / CROSSFADE_S))


# -- Auto -----------------------------------------------------------------------------------------------------------

class AutoTier:
    """AD-040 §4.3: the interactive tier Auto draws. Fed only with the GPU times of Interactive frames drawn in the
    current tier (Q8); a moving p50 over `AUTO_DOWN_WINDOW` frames above the target steps down, a p50 below
    `AUTO_UP_MS` over `AUTO_UP_WINDOW` frames with the next tier's remembered p50 below the target steps up; at most one
    change per `AUTO_PACE_S`. Without a timer it holds Mittel."""

    def __init__(self, target_ms: float = AUTO_TARGET_MS, up_ms: float = AUTO_UP_MS) -> None:
        self.target_ms = float(target_ms)
        self.up_ms = float(up_ms)
        self.tier = AUTO_TIERS[0]
        self.available = True
        #: the last p50 measured in each tier this session (the step-up check)
        self.remembered: dict[str, float] = {}
        self._times: deque = deque(maxlen=AUTO_UP_WINDOW)
        self._last_change = None

    def reset(self) -> None:
        """A room entry: Hoch (today's frame) again; the session's remembered p50s stay."""
        self.tier = AUTO_TIERS[0] if self.available else "mittel"
        self._times.clear()
        self._last_change = None

    def unavailable(self) -> None:
        """No timer in this context: Mittel, no measurement."""
        self.available = False
        self.tier = "mittel"
        self._times.clear()

    @property
    def p50(self) -> float | None:
        times = list(self._times)[-AUTO_DOWN_WINDOW:]
        return statistics.median(times) if times else None

    def feed(self, ms: float, tier: str, now: float) -> bool:
        """One Interactive frame's GPU time, drawn in `tier` at `now` (seconds). True = the tier changed."""
        if not self.available or tier != self.tier:
            return False
        self._times.append(float(ms))
        recent = list(self._times)[-AUTO_DOWN_WINDOW:]
        if len(recent) < AUTO_DOWN_WINDOW:
            return False
        down_p50 = statistics.median(recent)
        self.remembered[self.tier] = down_p50
        if self._last_change is not None and now - self._last_change < AUTO_PACE_S:
            return False
        index = AUTO_TIERS.index(self.tier)
        if down_p50 > self.target_ms and index + 1 < len(AUTO_TIERS):
            return self._change(AUTO_TIERS[index + 1], now)
        if index > 0 and len(self._times) >= AUTO_UP_WINDOW and statistics.median(self._times) < self.up_ms:
            better = AUTO_TIERS[index - 1]
            if self.remembered.get(better, 0.0) < self.target_ms:
                return self._change(better, now)
        return False

    def _change(self, tier: str, now: float) -> bool:
        self.tier = tier
        self._times.clear()
        self._last_change = now
        return True

    def reason(self) -> str:
        """The status line's note: below Hoch why Auto is not one tier higher (that tier's remembered p50,
        „Auto: 14 ms > 12 ms“); at Hoch the current p50 („Auto: 8 ms“); „Auto“ before a measurement."""
        if not self.available:
            return "Auto aus – Zeitmessung nicht verfügbar"
        index = AUTO_TIERS.index(self.tier)
        above = self.remembered.get(AUTO_TIERS[index - 1]) if index > 0 else None
        if above is not None and above > self.target_ms:
            return f"Auto: {above:.0f} ms > {self.target_ms:.0f} ms"
        p50 = self.p50
        if p50 is None:
            p50 = self.remembered.get(self.tier)
        if p50 is None:
            return "Auto"
        if p50 > self.target_ms:
            return f"Auto: {p50:.0f} ms > {self.target_ms:.0f} ms"
        return f"Auto: {p50:.0f} ms"


# -- the idle ceiling -----------------------------------------------------------------------------------------------

@dataclass
class IdleCeiling:
    """AD-040 §4.2: idle frames above `IDLE_CEILING_MS` (p50 over `IDLE_CEILING_FRAMES` frames) drop the next knob of
    `IDLE_DROPS`; the drops stay until the quality settings change or the room is entered again (`reset`)."""

    limit_ms: float = IDLE_CEILING_MS
    drops: tuple = ()
    last_p50: float | None = None
    #: the p50 that dropped the last knob (the status line names it; `last_p50` is the newest window's, after the drop)
    drop_p50: float | None = None
    _times: list = field(default_factory=list)

    def reset(self) -> None:
        self.drops, self.last_p50, self.drop_p50, self._times = (), None, None, []

    def feed(self, ms: float) -> bool:
        """One idle frame's GPU time. True = a knob was dropped."""
        self._times.append(float(ms))
        if len(self._times) < IDLE_CEILING_FRAMES:
            return False
        self.last_p50 = statistics.median(self._times)
        self._times = []
        if self.last_p50 > self.limit_ms and len(self.drops) < len(IDLE_DROPS):
            self.drops = IDLE_DROPS[:len(self.drops) + 1]
            self.drop_p50 = self.last_p50
            return True
        return False

    def note(self) -> str:
        if not self.drops:
            return ""
        names = ", ".join(IDLE_DROP_LABELS[d] for d in self.drops)
        return f"ohne {names}: {self.drop_p50:.0f} ms > {self.limit_ms:.0f} ms"


# -- the status line ------------------------------------------------------------------------------------------------

ACCUMULATION_MISSING = "Verfeinern aus – Akkumulation nicht verfügbar"


def progress_text(state: str, progress) -> str:
    """AD-040 §8.1 (LD-3b): „Verfeinern 3/8“ while refining, „Fertig – 8 Samples, 0.6 s“ when converged; `progress` =
    (samples in the mean, N, seconds since the refinement began)."""
    n, total, seconds = progress
    if state == CONVERGED and n >= total:
        return f"Fertig – {total} Samples, {seconds:.1f} s"
    return f"Verfeinern {min(n, total)}/{total}"


def status_line(state: str, tier: str, auto: AutoTier | None, refine: bool, idle_tier: str,
                ceiling: IdleCeiling | None = None, progress=None, accumulation: bool = True) -> str:
    """AD-040 §8.1: „Interaktiv – Mittel (Auto: 14 ms > 12 ms)“, „Ruhe – Maximal“, „Ruhe – Hoch“; with LD-3b's
    refinement (`progress`, see `progress_text`) „Ruhe – Hoch · Verfeinern 3/8“, „Ruhe – Hoch · Fertig – 8 Samples,
    0.6 s“, and without the context's accumulation „Ruhe – Hoch · Verfeinern aus – Akkumulation nicht verfügbar“."""
    if state in (REFINE, CONVERGED):
        name = TIER_LABELS[idle_tier if refine else tier]
        note = ceiling.note() if refine and ceiling is not None else ""
        text = f"Ruhe – {name}" + (f" ({note})" if note else "")
        if refine and not accumulation:
            text += f" · {ACCUMULATION_MISSING}"
        elif refine and progress is not None:
            text += f" · {progress_text(state, progress)}"
        return text
    text = f"Interaktiv – {TIER_LABELS[tier]}"
    if auto is not None:
        text += f" ({auto.reason()})"
    return text


def held_back(config: RenderConfig, allowed: LookdevEffects, features=None, tier: str = "auto",
              refine: bool = False, idle_tier: str = "hoch") -> dict[str, str]:
    """AD-040 §8.1: per effect that is in force (allowed, its feature present) but not drawn by `config`, where the
    settings draw it - „aktiv in: Hoch, Maximal“, „in Ruhe“ (refinement on, only the idle tier has it) or „aktiv in:
    keiner Stufe“ (a dropped idle knob)."""
    base = effective(allowed, features)
    out: dict[str, str] = {}
    idle_config = resolve(AUTO_TIERS[0], allowed, features, refine, REFINE, idle_tier) if refine else None
    for name in LookdevEffects.names():
        if not getattr(base, name) or getattr(config.effects, name):
            continue
        if name == "soft_shadow" and idle_config is not None and idle_config.key_samples:
            # AD-040 §15.4: in Ruhe the whole jittered key draws the penumbra S9 approximates
            out[name] = f"in Ruhe ({TIER_LABELS[idle_tier]}) ersetzt durch den wandernden Key"
            continue
        tiers = [t for t in (AUTO_TIERS if tier == "auto" else (tier,))
                 if getattr(resolve(t, allowed, features, refine, INTERACTIVE, idle_tier).effects, name)]
        idle = refine and getattr(resolve(AUTO_TIERS[0], allowed, features, True, REFINE, idle_tier).effects, name)
        if idle and not tiers:
            out[name] = f"in Ruhe ({TIER_LABELS[idle_tier]})"
            continue
        labels = [TIER_LABELS[t] for t in tiers] + ([TIER_LABELS[idle_tier] + " (Ruhe)"] if idle else [])
        out[name] = f"aktiv in: {', '.join(labels)}" if labels else "aktiv in: keiner Stufe"
    return out


def config_fields() -> tuple[str, ...]:
    """`RenderConfig`'s field names (AD-040 G-5: render fields only)."""
    return tuple(f.name for f in fields(RenderConfig))
