"""The panel „Aufnahme“'s logic (AD-053 §13 slice 3; AD-030: pure logic headless, `capture_panel` only draws). Texts
German and Latin-1 only (the default ImGui font has no „“ – …, `video_lane_model`); layout and texts `PROVISIONAL`.

The panel reads `state(app)` and calls `Application.capture_action` (one call per button or released slider); it holds
no state of its own beyond the sliders' values while dragged and the start-frame field's text.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.capture import regions
from mirai.controllers import capture as cap
from mirai.performer.vocabulary import german

TITLE = "Aufnahme"
HINT_TAKE = 'Erst oben unter "Video und Face Mesh" das Video und seine .facemesh.npz laden'
ROLE_TEXT = {cap.CAPTURE: "Aufnahme", cap.HAND: "Hand-Korrektur", cap.EARLIER: "aus früherer Aufnahme",
             cap.UNKNOWN: "Herkunft unbekannt"}
ROLE_TIP = {
    cap.CAPTURE: "Die Kurven der Aufnahme (nur lesen). Stärke und Regionen schwächen sie ab.",
    cap.HAND: "Deine Korrekturen über der Aufnahme: die Raute keyt hier hinein.",
    cap.EARLIER: "Korrekturen für eine frühere Aufnahme: bleiben erhalten, nehmen keine neuen Keys.",
    cap.UNKNOWN: "Eine Ebene, deren Herkunft Mirai nicht lesen kann (wird trotzdem abgespielt).",
}
MAX_UNBOUND_SHOWN = 6


def latin1(text: str) -> str:
    """`text` with every character the panel font lacks replaced (file names, quotes, dashes)."""
    table = {"‚": "'", "‘": "'", "„": '"', "“": '"', "”": '"', "‹": "<", "›": ">", "–": "-", "—": "-", "…": "...",
             "→": "->"}
    out = "".join(table.get(ch, ch) for ch in text)
    return out.encode("latin-1", "replace").decode("latin-1")


@dataclass(frozen=True)
class RegionRow:
    key: str
    label: str
    weight: float
    gains: tuple = ()  # (key, label, factor) per expression, one for a control region (AD-053 §23.2)

    @property
    def muted(self) -> bool:
        return self.weight == 0.0


@dataclass(frozen=True)
class LayerRow:
    id: int
    name: str
    role: str
    muted: bool
    weight: float
    keys_here: bool  # the diamond keys this layer now
    can_key: bool  # a hand layer that takes keys
    take: str | None  # the take's file name (capture) / the take its keys were made on (hand)
    loaded: bool  # capture: its take is the loaded face mesh
    regions: tuple[RegionRow, ...] = ()
    can_resolve: bool = False  # capture: its take is loaded, or its file is where this session last read it
    stale: str | None = None  # capture: why its curves no longer fit the profile or the targets (§21.2)
    fps_note: str | None = None  # capture: the scene's rate is no longer the rate the take was imported at (§5.4)

    @property
    def role_text(self) -> str:
        return ROLE_TEXT[self.role]

    @property
    def tip(self) -> str:
        return ROLE_TIP[self.role]


@dataclass(frozen=True)
class CaptureState:
    take_name: str | None  # the loaded face mesh's file
    take_layer: str | None  # the capture layer that holds it
    profile_text: str
    profile_ok: bool
    binding_text: str
    unbound: tuple[str, ...]
    busy: bool
    busy_text: str
    progress: float
    start_frame: int
    range_text: str | None
    sync_on: bool
    sync_text: str
    layers: tuple[LayerRow, ...]
    base_keys_here: bool

    @property
    def can_import(self) -> bool:
        return self.take_name is not None and self.take_layer is None and self.profile_ok and not self.busy

    @property
    def import_tip(self) -> str:
        if self.take_name is None:
            return HINT_TAKE
        if self.take_layer is not None:
            return f'Diese Aufnahme ist schon die Ebene "{self.take_layer}": dort "Neu rechnen"'
        if not self.profile_ok:
            return self.profile_text
        return ("Die geladene Aufnahme wird eine Ebene der Animation (ein Undo-Schritt), darüber eine leere "
                "Hand-Ebene für deine Korrekturen")

    @property
    def unbound_text(self) -> str | None:
        if not self.unbound:
            return None
        shown = ", ".join(german(n) for n in self.unbound[:MAX_UNBOUND_SHOWN])
        more = f" und {len(self.unbound) - MAX_UNBOUND_SHOWN} weitere" if len(self.unbound) > MAX_UNBOUND_SHOWN else ""
        return (f"Noch ohne Gollum-Ziel ({len(self.unbound)}): {shown}{more}. Unter Gesicht zuordnen > Charakter-Satz "
                "ein Ziel zuweisen: die Kurve wandert dann mit (ein Undo-Schritt).")


def _profile(app) -> tuple[str, bool]:
    source = app.capture.host.solve_source()
    if isinstance(source, str):
        return latin1("Darsteller-Profil: " + source), False
    name = source.profile.display_name or "ohne Namen"
    return latin1(f"Darsteller-Profil: {name} (Satz {source.set_size}, {len(source.names)} Ausdrücke)"), True


def _binding(app) -> str:
    head, bound = app.capture.host.bindings()
    if head is None:
        return "Ohne Gesicht zuordnen: nur Kiefer, Lider und Blick"
    return f"Gollum-Ziele: {len(bound)} von 33 Ausdrücken zugeordnet"


def _fps(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _fps_note(imported: float, scene: float) -> str | None:
    if abs(imported - scene) < 1e-6:
        return None
    return latin1(f"Bildrate geändert: aufgenommen mit {_fps(imported)} fps, die Szene läuft mit {_fps(scene)} fps: "
                  "nur mit „Synchron mit Video“ stimmt das Timing, sonst läuft die Aufnahme zu schnell oder zu langsam")


def state(app) -> CaptureState:
    capture = app.capture
    asset = capture.loaded_take()
    held = capture.capture_of_loaded_take()
    profile_text, profile_ok = _profile(app)
    key_layer = app.animation_key_layer
    animation = app.scene.animation
    stale = capture.stale_layers()
    rows = []
    for layer, role, src in capture.layer_rows():
        take = None
        loaded = can_resolve = False
        region_rows: tuple = ()
        fps_note = None
        if role == cap.CAPTURE:
            take = src.take_name
            loaded = held is not None and held[0].id == layer.id
            can_resolve = loaded or capture.finds_take(src)
            region_rows = tuple(RegionRow(k, lbl, w, capture.gain_rows(layer.id, k)) for k, lbl, w in capture.region_rows(layer.id))
            fps_note = _fps_note(src.fps, animation.fps)
        elif src is not None and hasattr(src, "take_name"):
            take = src.take_name or None
        rows.append(LayerRow(layer.id, latin1(layer.name), role, layer.muted, layer.weight,
                             key_layer is not None and key_layer.id == layer.id,
                             role == cap.HAND and not layer.samples, None if take is None else latin1(take), loaded,
                             region_rows, can_resolve,
                             None if layer.id not in stale else latin1(stale[layer.id]), fps_note))
    lane = capture.host.video_range_seconds()
    mode = capture.busy_mode
    refusal = capture.sync_refusal()
    sync_text = ("synchron" + (" (das Video spielt)" if capture.driving else "")) if refusal is None else latin1(refusal)
    start = capture.start_frame
    if start is None:
        start = 1 if animation is None else animation.start
    return CaptureState(
        take_name=None if asset is None else latin1(asset.path.name),
        take_layer=None if held is None else latin1(held[0].name),
        profile_text=profile_text, profile_ok=profile_ok, binding_text=_binding(app),
        unbound=capture.unbound_names(), busy=capture.busy,
        busy_text="" if mode is None else f"{latin1(cap.LABELS[mode])}: rechnet ... {capture.progress:.0%}",
        progress=capture.progress, start_frame=int(start),
        range_text=None if lane is None else f"Nur Von-Bis der Videoleiste: {lane[0]:.2f}-{lane[1]:.2f} s",
        sync_on=capture.sync_on, sync_text=sync_text, layers=tuple(rows),
        base_keys_here=key_layer is None and bool(rows))


def region_label(key: str) -> str:
    return regions.LABELS.get(key, key)
