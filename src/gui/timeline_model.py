"""Die Zeitleiste (AD-046 §12.3, AD-030): reine Logik ohne imgui und pyglet - was der Streifen zeigt, wo er liegt, wie der
Key-Diamant aussieht. Texte, Maße und Farben `PROVISIONAL` (Mirai UX gestaltet später). Keine Taste (D9).

Das Panel liest den Zustand und ruft `Application`; es hält keinen Dokumentzustand. Bild, Abspielen und Scrubben sind
Ansichtszustand (kein Undo-Schritt), FPS / Start / Ende / Loop und jeder Key ein Undo-Schritt (AD-046 §6).
"""

from __future__ import annotations

from dataclasses import dataclass

from .capture_model import latin1
from .zone_layout import MARGIN, Rect

#: Höhe des Streifens über dem HUD (Pixel, `PROVISIONAL`).
STRIP_HEIGHT = 40.0

#: Key-Zustände (`Application.animation_key_state`) → Diamant. D2: „gekeyt“, „animiert“ und „von Hand geändert“ sind
#: sichtbar verschieden; D7: „tot“ ist eigens markiert.
KEYED, ANIMATED, MODIFIED, DEAD, NONE = "keyed", "animated", "modified", "dead", "none"


@dataclass(frozen=True)
class Diamond:
    filled: bool
    color: tuple[float, float, float, float]
    tooltip: str


_YELLOW = (0.98, 0.80, 0.25, 1.0)
_ORANGE = (1.0, 0.45, 0.15, 1.0)
_GREY = (0.6, 0.6, 0.6, 1.0)
_RED = (0.9, 0.25, 0.25, 1.0)
_HOW = "Klick = Key setzen (aktueller Wert bei diesem Bild, ein Undo-Schritt); Shift+Klick = Key bei diesem Bild löschen"

DIAMONDS = {
    KEYED: Diamond(True, _YELLOW, "Key bei diesem Bild. " + _HOW),
    ANIMATED: Diamond(False, _YELLOW, "Animiert: der Wert kommt aus der Kurve (kein Key bei diesem Bild). " + _HOW),
    MODIFIED: Diamond(True, _ORANGE, "Von Hand geändert, noch kein Key: beim nächsten Bildwechsel gilt wieder die Kurve. "
                      "Klick = als Key übernehmen; Shift+Klick = Key bei diesem Bild löschen"),
    DEAD: Diamond(False, _RED, "Tote Spur: ihr Regler fehlt, sie wird nicht ausgewertet; die Keys bleiben erhalten"),
    NONE: Diamond(False, _GREY, "Nicht animiert. Klick = ersten Key bei diesem Bild setzen"),
}


def diamond(state: str) -> Diamond:
    return DIAMONDS.get(state, DIAMONDS[NONE])


@dataclass(frozen=True)
class TimelineState:
    frame: int
    start: int
    end: int
    fps: float
    loop: bool
    playing: bool
    ticks: tuple[int, ...]  # Bilder mit einem Key auf einer lebenden Spur (die Marken auf dem Scrub-Regler)
    dead: tuple[tuple[object, str], ...]  # (Kanal, Beschriftung) je toter Spur (D7)
    busy: str | None  # eine Interaktion läuft: Einstellungen und Keys gesperrt (der Text dazu)


def timeline_state(app) -> TimelineState:
    settings = app.animation_settings()
    ticks: set[int] = set()
    dead = []
    for channel, label, live, frames in app.animation_tracks():
        if live:
            ticks.update(frames)
        elif channel.kind != "expression":  # AD-053 SO-1.5: an expression without a Gollum target waits, it is not dead
            dead.append((channel, label))
    owner = app.interaction_owner
    return TimelineState(
        frame=app.animation_frame, start=settings.start, end=settings.end, fps=settings.fps, loop=settings.loop,
        playing=app.animation_playing, ticks=tuple(sorted(ticks)), dead=tuple(dead),
        busy=None if owner is None else f"nicht während der {owner}-Interaktion",
    )


def strip_rect(window_w: float, window_h: float, bottom_inset: float) -> Rect:
    """Der Streifen: volle Breite (Ränder `MARGIN`), direkt über dem HUD-Streifen."""
    return (MARGIN, max(0.0, window_h - bottom_inset - MARGIN - STRIP_HEIGHT), max(0.0, window_w - 2 * MARGIN),
            STRIP_HEIGHT)


def zone_bottom_inset(bottom_inset: float, open_: bool, video_open: bool = False, tracks_height: float = 0.0) -> float:
    """Die Zonen enden über dem Streifen, solange er offen ist, über der Videoleiste (AD-047 §15), solange sie
    sichtbar ist, und über der Spurenliste (§16; `tracks_height` 0 = zu)."""
    inset = bottom_inset + (STRIP_HEIGHT + MARGIN if open_ else 0.0)
    if video_open:
        inset += VIDEO_LANE_HEIGHT + (LANE_GAP if open_ else MARGIN)
    if tracks_height:
        inset += tracks_height + LANE_GAP
    return inset


#: AD-047 §15: die Videoleiste, ein eigenes Fenster direkt über dem Streifen (Höhe und Abstand `PROVISIONAL`)
VIDEO_LANE_HEIGHT = 40.0
LANE_GAP = 2.0


def video_lane_rect(window_w: float, window_h: float, bottom_inset: float, strip_open: bool) -> Rect:
    """Die Videoleiste: volle Breite wie der Streifen, `LANE_GAP` darüber, solange er offen ist, sonst direkt über dem
    HUD-Streifen (dort, wo der Streifen säße)."""
    if strip_open:
        y = strip_rect(window_w, window_h, bottom_inset)[1] - LANE_GAP - VIDEO_LANE_HEIGHT
    else:
        y = window_h - bottom_inset - MARGIN - VIDEO_LANE_HEIGHT
    return (MARGIN, max(0.0, y), max(0.0, window_w - 2 * MARGIN), VIDEO_LANE_HEIGHT)


def tick_fraction(frame: int, start: int, end: int) -> float | None:
    """Wo eine Marke auf dem Scrub-Regler liegt (0…1), None außerhalb von Start…Ende (E4: solche Keys bleiben, nur ohne
    Marke)."""
    if frame < start or frame > end:
        return None
    return 0.0 if end == start else (frame - start) / (end - start)


def play_label(playing: bool) -> str:
    return "Pause" if playing else "Play"


def key_click(app, bone, shift: bool) -> bool:
    """Der Diamant neben „Öffnen“: Klick = Key setzen, Shift+Klick = Key bei diesem Bild löschen."""
    return app.delete_jaw_open_key(bone) if shift else app.key_jaw_open(bone)


def channel_click(app, channel, shift: bool) -> bool:
    """Ein Diamant eines Reglers (Lider, Morph-Gewicht; AD-046 §14.2): Klick = Key setzen, Shift+Klick = Key löschen."""
    return app.delete_key(channel) if shift else app.key_property(channel)


def gaze_click(app, shift: bool) -> bool:
    """Der Diamant neben dem Blick-Pad: Seite und Höhe zusammen (ein Undo-Schritt); Shift+Klick löscht beide Keys."""
    return app.delete_gaze_key() if shift else app.key_gaze()


# -- die Spurenliste (AD-046 §16) ---------------------------------------------------------------------------------------

TRACKS_BUTTON = "Spuren"
PLAYBLAST_HINT = ("Start bis Ende einmal Bild für Bild aufnehmen (SubD an, ohne Linien und Gizmo) und dann flüssig in "
                  "Echtzeit abspielen; im Viewport oder in LookDev, was gerade zu sehen ist. Esc bricht ab / schließt")
TRACKS_HINT = "Alle Spuren zeigen: einzelne Keys oder ganze Spuren löschen"
NO_TRACKS = "Noch keine Spuren: ein Klick auf eine Raute neben einem Regler setzt den ersten Key"
LANE_HINT = "Klick auf eine Marke = zu diesem Bild springen; Shift+Klick = diesen Key löschen"
SAMPLED_HINT = ("Kurve der Aufnahme: ein Wert pro Bild, keine einzelnen Keys. Ganze Spur löschen geht; "
                '"Neu rechnen" holt sie zurück')
#: Zeilenhöhe, Kopf, höchster Anteil am Fenster, Fangweite einer Marke in Pixeln (`PROVISIONAL`)
TRACK_ROW, TRACKS_HEADER, TRACKS_MAX_PART, MARK_REACH = 20.0, 44.0, 0.35, 6.0


@dataclass(frozen=True)
class TrackLine:
    stored: object  # `controllers.animation.StoredTrack`: was ein Löschen trifft
    label: str
    live: bool
    waiting: bool  # ein Ausdruck ohne Gollum-Ziel (AD-053 SO-1.5): wartet, ist nicht tot
    frames: tuple[int, ...]
    span: tuple[int, int] | None  # Aufnahme-Spur: erstes und letztes Bild
    here: bool  # ein Key beim aktuellen Bild

    @property
    def count_text(self) -> str:
        if self.span is not None:
            return "Aufnahme"
        return "1 Key" if len(self.frames) == 1 else f"{len(self.frames)} Keys"


@dataclass(frozen=True)
class TrackGroup:
    layer_id: int
    name: str
    lines: tuple[TrackLine, ...]


def track_groups(app) -> tuple[TrackGroup, ...]:
    """Die Spuren je Ebene, die oberste zuerst, die Basis zuletzt; Ebenen ohne Spur fehlen."""
    groups: dict[int, tuple[str, list]] = {}
    for stored in app.stored_animation_tracks():
        frames = stored.frames
        span = None if frames else (stored.track.start, stored.track.end)
        line = TrackLine(stored, latin1(stored.label), stored.live,
                         not stored.live and stored.track.channel.kind == "expression", frames, span,
                         app.animation_frame in frames)
        groups.setdefault(stored.layer_id, (latin1(stored.layer_name), []))[1].append(line)
    return tuple(TrackGroup(layer_id, name, tuple(lines)) for layer_id, (name, lines) in groups.items())


def lane_range(groups, start: int, end: int) -> tuple[int, int]:
    """Der Bereich der Spuren-Leisten: Start…Ende, erweitert um Keys außerhalb (E4: sie bleiben erhalten - hier muss man
    sie sehen, um sie löschen zu können)."""
    frames = [f for group in groups for line in group.lines for f in line.frames]
    return min([start, *frames]), max([end, *frames])


def mark_at(x: float, frames, lo: int, hi: int, width: float) -> int | None:
    """Der Key, dessen Marke `x` (Pixel ab dem ersten Bild) am nächsten liegt, None außerhalb von `MARK_REACH`."""
    if not frames:
        return None
    scale = width / max(1, hi - lo)
    nearest = min(frames, key=lambda frame: abs((frame - lo) * scale - x))
    return nearest if abs((nearest - lo) * scale - x) <= MARK_REACH else None


def tracks_height(groups, window_h: float) -> float:
    """So hoch wie der Inhalt, höchstens `TRACKS_MAX_PART` des Fensters (darüber rollt die Liste)."""
    rows = sum(1 + len(group.lines) for group in groups) or 1
    return min(TRACKS_HEADER + rows * TRACK_ROW, max(TRACKS_HEADER + 2 * TRACK_ROW, window_h * TRACKS_MAX_PART))


def tracks_rect(window_w: float, window_h: float, bottom_inset: float, video_open: bool, height: float) -> Rect:
    """Die Spurenliste: volle Breite, direkt über dem Streifen bzw. der Videoleiste."""
    top = window_h - zone_bottom_inset(bottom_inset, True, video_open) - LANE_GAP - height
    return (MARGIN, max(0.0, top), max(0.0, window_w - 2 * MARGIN), height)
