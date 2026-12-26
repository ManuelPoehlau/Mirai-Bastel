"""Die Videoleiste (AD-047 §15): reine Logik ohne imgui und pyglet - was die Leiste zeigt, wie ein Pixel der Spur zu
einem Videobild wird und zurück, die Marke außerhalb des Bereichs, der Abstand der Striche. Texte, Maße und Farben
`PROVISIONAL`. Die Texte bleiben in Latin-1: die Standardschrift von ImGui hat weder „“ noch – noch … (gemessen).

Die Spur bildet den Bereich `Von–Bis` (`Application.likeness_video_range`, nur Navigation) auf ihre volle Breite ab:
jedes Bild eine gleich breite Zelle, das Bild sitzt in der Mitte seiner Zelle (beide Endbilder bekommen eine volle
Zelle). Die Wiedergabe kennt den Bereich nicht: läuft das Video darüber hinaus, zeigt die Leiste eine Marke am Rand.
Videobilder zählen ab 0 (AD-047 §7), die Animationsbilder ab 1 - zwei getrennte Zeitbereiche, zwei Leisten.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

LABEL = "Video"
PREV = "<##vl_prev"
NEXT = ">##vl_next"
PREV_HINT = "Ein Bild zurück (halten wiederholt)"
NEXT_HINT = "Ein Bild vor (halten wiederholt)"
PLAY_HINT = "Abspielen / Pause (nur in der Kameraansicht der Kamera mit dem Video); läuft über 'Bis' hinaus"
TRACK_HINT = "Klicken oder ziehen = genau dieses Bild (hält an)"
RANGE_ALL = "ganzes Video"
RANGE_HINT = "Bereich der Spur (nur zum Navigieren; Abspielen läuft weiter). Einstellen im Panel 'Kamera' > Video"
NO_RATE = "ohne Bildrate: keine Spur"

#: AD-053 §5.7: die Höhe des Streifens „Lücke“ oben in der Spur (Pixel, `PROVISIONAL`)
GAP_STRIP_PX = 5.0

#: Strich-Abstände (Bilder); der kleinste, der mindestens `MIN_TICK_PX` Pixel Abstand lässt
TICK_STEPS = (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000)
MIN_TICK_PX = 6.0
#: jeder fünfte Strich ist länger
MAJOR_EVERY = 5

# Farben (RGBA 0…1, `PROVISIONAL`): die Spur etwas wärmer getönt als der Scrub-Regler der Zeitleiste, damit die zwei
# Leisten nicht wie ein gemeinsamer Zeitbereich wirken
TRACK_BG = (0.21, 0.18, 0.13, 1.0)
TRACK_BORDER = (0.42, 0.37, 0.28, 1.0)
TICK = (0.55, 0.5, 0.42, 1.0)
TICK_MAJOR = (0.75, 0.69, 0.58, 1.0)
PLAYHEAD = (0.97, 0.97, 1.0, 1.0)
OFF_RANGE = (1.0, 0.6, 0.2, 1.0)
MUTED = (0.6, 0.62, 0.66, 1.0)


@dataclass(frozen=True)
class VideoLaneState:
    playing: bool
    stepped: bool  # frame numbers exist (a frame rate is known): the track is drawn
    frame: int  # the exact source frame (a pending or scrub target first, AD-047 §7); 0 without a frame rate
    last: int  # the last frame, 0 without a frame rate
    lo: int  # the track's range (the whole video without one)
    hi: int
    ranged: bool  # a range other than the whole video is set
    side: int  # -1 / 0 / +1: the frame lies before / inside / after the range
    frame_line: str  # „Bild 123 / 599 · 4,10 s“, or „4,10 s“ without a frame rate
    range_label: str  # „78 – 244“ or „ganzes Video“


def visible(app) -> bool:
    """The lane shows while the session has a loaded video (`PROVISIONAL`, no own switch)."""
    video = app.likeness.video
    return video is not None and bool(video.loaded)


def _decimal(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def frame_line(video) -> str:
    """„Bild 123 / 599 · 4,10 s“ (the exact frame) - also the panel's line (`likeness_model.video_state`)."""
    seconds = _decimal(video.time)
    frame, last = video.frame, video.last_frame
    if frame is None or last is None:
        return f"{seconds} s"
    return f"Bild {frame} / {last} · {seconds} s"


def frame_line_template(last: int, duration: float | None) -> str:
    """The widest frame line of this video (the lane reserves its width, so the track does not jitter)."""
    widest = f"Bild {last} / {last} · {_decimal(duration or 0.0)} s"
    return re.sub(r"\d", "8", widest)


def range_label(lo: int, hi: int, ranged: bool) -> str:
    return f"{lo} - {hi}" if ranged else RANGE_ALL


def lane_state(app) -> VideoLaneState | None:
    """None = no lane (no loaded video)."""
    if not visible(app):
        return None
    video = app.likeness.video
    frame, last = video.frame, video.last_frame
    line = frame_line(video)
    rng = app.likeness_video_range()
    if frame is None or last is None or rng is None:
        return VideoLaneState(video.playing, False, 0, 0, 0, 0, False, 0, line, "")
    lo, hi = rng
    ranged = app.likeness.video_range is not None
    return VideoLaneState(video.playing, True, frame, last, lo, hi, ranged, off_range(frame, lo, hi), line,
                          range_label(lo, hi, ranged))


# -- the track's mapping (cell-centred) ---------------------------------------------------------------------------------

def cell_width(width: float, lo: int, hi: int) -> float:
    return width / max(1, hi - lo + 1)


def frame_at_x(x: float, x0: float, width: float, lo: int, hi: int) -> int:
    """The frame whose cell holds `x`; beyond either end of the track the end frame (the drag never leaves the range)."""
    if width <= 0.0:
        return lo
    cell = cell_width(width, lo, hi)
    return min(max(lo + int(math.floor((x - x0) / cell)), lo), hi)


def x_of_frame(frame: int, x0: float, width: float, lo: int, hi: int) -> float:
    """The centre of `frame`'s cell."""
    return x0 + (frame - lo + 0.5) * cell_width(width, lo, hi)


def off_range(frame: int, lo: int, hi: int) -> int:
    """-1 before the range, +1 after it, 0 inside (the playhead is drawn only then)."""
    return -1 if frame < lo else 1 if frame > hi else 0


def tick_step(n: int, width: float) -> int:
    """The smallest step of `TICK_STEPS` that keeps `MIN_TICK_PX` between ticks for `n` frames across `width`."""
    cell = width / max(1, n)
    for step in TICK_STEPS:
        if step * cell >= MIN_TICK_PX:
            return step
    return TICK_STEPS[-1]


def ticks(lo: int, hi: int, width: float) -> list[tuple[int, bool]]:
    """(frame, major) for every tick of the range: multiples of the step, every `MAJOR_EVERY`th one major."""
    step = tick_step(hi - lo + 1, width)
    first = -(-lo // step) * step
    return [(f, (f // step) % MAJOR_EVERY == 0) for f in range(first, hi + 1, step)]
