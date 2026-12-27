"""Pure logic of the panel „Kamera“ (AD-042 §8.2, M2 §18.6, M4a §19.7, M5a §20.4; AD-047 the section „Video“): labels, rows, ranges, enabled states - tested headless.

The panel (`likeness_panel`) only draws this and calls `Application`; it holds no state of its own. Lens and photo rows
edit the **active** camera; without a camera only „Neu aus Ansicht“ is enabled. The cameras are saved with the scene
(`view.likeness`, Q-LC-3); no Undo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mirai.controllers import likeness as likeness_ctl
from mirai.viewport import lens as lens_math
from mirai.viewport import photo_fit as fit_math

from . import video_lane_model as vlm

TITLE = "Kamera"
NEW = "Neu aus Ansicht"
LOOK = "Durchschauen"
LEAVE = "Verlassen"
DELETE = "Löschen"
FIX = "Kamera fixieren"
LOAD = "Laden …"
TURN = "90° drehen"
REMOVE = "Entfernen"
SHOW = "Foto ein"
MORE = "Mehr"
# AD-042 §18 (M2): comparing and fitting
COMPARE_LABELS = {likeness_ctl.BEHIND: "Hinter", likeness_ctl.FRONT: "Vor", likeness_ctl.WIPE: "Wischen"}
COMPARE_TITLE = "Vergleich"
WIPE = "Wischlinie"
FLIP = "Nur Foto (halten)"
FLIP_HINT = "Solange gedrückt: nur das Foto, volle Deckkraft; loslassen: zurück zum Vergleich"
DOLLY = "Dolly-Zoom (mm)"
DOLLY_HINT = "Ziehen: Brennweite und Abstand zusammen - der Kopf bleibt gleich groß, nur die Perspektive ändert sich"
ROTATE = "Drehen (°)"
SHIFT_X = "Verschieben ←→"
SHIFT_Y = "Verschieben ↑↓"
CROPPED = "Beschnittenes Foto"
SCALE = "Skalieren"
MIRROR = "Spiegeln"
FIT_RESET = "Einpassen zurücksetzen"
ADOPT = "Übernehmen"
# AD-042 §19.7 (M4a): the section „Prüfen“
CHECK_TITLE = "Prüfen"
OUTLINE = "Umriss"
OUTLINE_HINT = "Der Umriss des Modells als Linie über dem Foto - nur in der Kameraansicht, nie in „Bild speichern“"
OUTLINE_STYLE_TITLE = "Art"
OUTLINE_STYLE_LABELS = {"outer": "Außen", "inner": "+ Innen", "mask": "Maske"}
OUTLINE_COLOUR_TITLE = "Farbe"
OUTLINE_COLOUR_LABELS = {"cyan": "Cyan", "magenta": "Magenta", "yellow": "Gelb"}
OUTLINE_WIDTH_TITLE = "Linie"
OUTLINE_WIDTH_LABELS = {1: "1 px", 2: "2 px"}
OUTLINE_THRESHOLD = "Schwelle Innenkontur"
OUTLINE_THRESHOLD_HINT = "Kleiner = mehr Innenkanten (Tiefensprung relativ zum Abstand)"
OUTLINE_THRESHOLD_RANGE = likeness_ctl.OUTLINE_THRESHOLD_RANGE
OUTLINE_VIEW_HINT = "nur in der Kameraansicht"
# AD-042 §20.4 (M5a): the section „Merkpunkte“
MARKS_TITLE = "Merkpunkte"
MARKS_START = "Setzen"
MARKS_END = "Fertig"
MARKS_SHOW = "Zeigen"
MARKS_LABELS = "Namen"
MARKS_ANCHOR = "Anker"
MARKS_ANCHOR_HINT = "Stabiler Punkt (Augenwinkel, Nasenwurzel, Tragus) - für ein späteres „Pose nachjustieren“"
MARKS_DELETE = "×"
MARKS_DELETE_HINT = "Diesen Merkpunkt auf diesem Foto löschen (kein Rückgängig)"
MARKS_CLEAR = "Alle auf diesem Foto löschen"
MARKS_ADD = "Name hinzufügen"
MARKS_DELETE_NAME = "Gewählten Namen löschen"
MARKS_HINT = ("Klick aufs Foto setzt den gewählten Namen, dann geht es zum nächsten; einen Punkt ziehen verschiebt ihn; "
              "Esc = fertig. L / R = links / rechts der Person. Doppelklick auf einen Namen benennt ihn um. "
              "Kein Rückgängig.")
MARKS_VIEW_HINT = "nur in der Kameraansicht mit Foto"
# AD-042 §21.9 (M5b): model points and residual arrows in the section „Merkpunkte“
MARKS_TARGET_TITLE = "Klick auf"
MARKS_TARGET_LABELS = {"photo": "Foto", "model": "Modell"}
MARKS_TARGET_HINT = ("Foto: Merkpunkte aufs Foto setzen. Modell: dieselben Namen als Modellpunkte auf die Oberfläche "
                     "des Edit-Objekts setzen (sie folgen Sculpten, Morph und Pose).")
MARKS_ARROWS = "Pfeile"
MARKS_ARROWS_HINT = "Gelber Pfeil vom Modellpunkt zum Merkpunkt auf dem Foto: dorthin müsste das Modell"
MARKS_ARROW_SCALE = "Übertreibung ×"
MARKS_ARROW_SCALE_HINT = "Zeichnet die Pfeile 1- bis 5-mal so lang: kleine Abweichungen werden lesbar"
MARKS_MODEL_MARKERS = {"none": "-", "set": "*", "tracked": "?"}
MARKS_MODEL_HINT = ("Modellpunkt: * gesetzt, - fehlt, ? nachgeführt (Geometrie darunter gelöscht - bitte prüfen; "
                    "ziehen oder neu setzen bestätigt)")
MARKS_DELETE_MODEL = "Modellpunkt des gewählten Namens löschen"
MARKS_CLEAR_MODEL = "Alle Modellpunkte löschen"
MARKS_CONFIRM = "Nachgeführte bestätigen"
MARKS_RESIDUAL_VIEW = "Abweichung: nur in der Kameraansicht"
# AD-047 (no key; the scene file names the video, §16): the section „Video“
VIDEO_TITLE = "Video"
VIDEO_LOAD = "Video laden …"
VIDEO_LOAD_HINT = ("Ein Video statt des Fotos hinter das Modell (die Szene merkt sich, wo die Datei liegt). Am besten "
                   "eine Arbeitskopie: H.264 All-Intra, feste Bildrate (prepare_reference.py)")
VIDEO_REMOVE = "Entfernen##video"
VIDEO_REMOVE_HINT = "Video freigeben; die Kamera zeigt wieder ihr Foto"
VIDEO_OTHER = "Video liegt auf ›{name}‹"
# AD-047 §15: < Play > and the timeline live in the video lane above the timeline strip (`video_lane_model`); the panel
# keeps the range of the lane's track (`PROVISIONAL`); Latin-1 texts only (the default ImGui font has no „“ – …)
VIDEO_FROM = "Von"
VIDEO_TO = "Bis"
VIDEO_FROM_HINT = ("Erstes Bild der Videospur (nur zum Navigieren; Abspielen läuft darüber hinaus). Enter oder Feld "
                   "verlassen übernimmt")
VIDEO_TO_HINT = "Letztes Bild der Videospur (nur zum Navigieren). Enter oder Feld verlassen übernimmt"
VIDEO_FROM_CURRENT = "Start = aktuelles Bild"
VIDEO_TO_CURRENT = "Ende = aktuelles Bild"
VIDEO_CURRENT_HINT = "Nimmt das Bild, das die Videoleiste gerade zeigt (Bild {frame})"
VIDEO_ALL = "Ganzes Video"
VIDEO_ALL_HINT = "Die Spur zeigt wieder das ganze Video"
VIDEO_LANE_HINT = "Abspielen, ±1 und die Spur: in der Videoleiste über der Zeitleiste"
# AD-050 (no key; the scene file names it, AD-047 §16): the section "Face Mesh" - Latin-1 texts only
FACE_TITLE = "Face Mesh"
FACE_LOAD = "Face Mesh laden ..."
FACE_LOAD_HINT = ("Das animierte 3D-Gesichtsnetz aus analyze_video.py / tracker.py (.facemesh.npz) als Referenz: folgt der "
                  "Zeit des Videos, wird nie ein Objekt der Szene (sie merkt sich nur, wo die Datei liegt)")
FACE_REMOVE = "Entfernen##face_mesh"
FACE_REMOVE_HINT = "Referenz freigeben; eingefrorene Objekte bleiben"
FACE_SHOW = "Zeigen##face_mesh"
FACE_MODES = (("image", "Im Bild"), ("free", "Frei"), ("frontal", "Frontal"))
FACE_MODE_HINTS = {
    "image": "Auf den Strahlen der Kamera des Videos, in der Tiefe ihres Ziels: liegt in der Kameraansicht genau auf dem "
             "Video und ist von jeder anderen Seite echtes 3D",
    "free": "Am Ursprung, Blick nach +Z, Augenabstand außen 8,9 cm (MediaPipes Durchschnittsgesicht); die Kopfbewegung "
            "im Bild bleibt",
    "frontal": "Wie Frei, aber die Kopfdrehung jedes Bildes herausgerechnet: das Gesicht schaut immer nach +Z",
}
FACE_FREEZE = "Bild einfrieren"
FACE_FREEZE_HINT = ("Das gezeigte Netz wird ein normales, bearbeitbares Objekt (468 Punkte, Dreiecke von MediaPipe), "
                    "so wie es gerade dargestellt ist. Geschätzte Fläche, keine Messung")
FACE_NO_VIDEO = "kein Video: zeigt das erste Bild"
ROTATION_RANGE = fit_math.ROTATION_RANGE
OFFSET_RANGE = fit_math.OFFSET_RANGE
SCALE_RANGE = fit_math.SCALE_RANGE
FOCAL_BUTTONS = (24, 35, 50, 85, 105, 135, 200)
SENSOR_LABELS = {**{key: label for key, (label, *_rest) in lens_math.SENSORS.items()}, lens_math.CUSTOM: "eigene"}
FIT_LABELS = {"auto": "Auto", "width": "Breite", "height": "Höhe", "diagonal": "Diagonale"}
HINT_FOCAL = "Fotos ab 50 mm KB vergleichen sich am besten"
HINT_SESSION = "Kameras werden mit der Szene gespeichert, Fotos als Kopie in <Szene>_photos/ (kein Rückgängig)"
FIX_HINT = "Navigation verlässt die Kameraansicht und beginnt an der Kamera; die Kamera bleibt (Durchschauen kehrt zurück)"
FRAMING_HINT = "Kameraansicht: die Kamera ist die Rahmung"
EYE_FRAMING_HINT = "erst Kameraansicht verlassen"
MENU_ENTER = "Kameraansicht"
MENU_LEAVE = "Kameraansicht verlassen"
#: The overscan slider („Rand“) and the clip fields' ranges.
OVERSCAN_RANGE = lens_math.OVERSCAN_RANGE
FOCAL_RANGE = lens_math.FOCAL_RANGE_MM


@dataclass(frozen=True)
class CameraRow:
    index: int
    name: str
    active: bool
    viewing: bool
    look_label: str  # „Durchschauen“ or „Verlassen“


@dataclass(frozen=True)
class LensRow:
    focal_mm: float
    sensor: str
    sensor_label: str
    fit: str
    sensor_w_mm: float
    sensor_h_mm: float
    custom: bool
    clip_near: float
    clip_far: float


@dataclass(frozen=True)
class PhotoRow:
    loaded: bool
    line: str  # file name and size, or „kein Foto“
    pending: bool
    fit: fit_math.PhotoFit = fit_math.PhotoFit()
    exif_line: str = ""  # „EXIF: 26 mm KB“, "" without a focal length in the file
    exif_adoptable: bool = False  # the suggestion differs from the lens


def exif_line(suggestion: tuple[float, bool] | None) -> str:
    """„EXIF: 26 mm KB“ / „EXIF: 4,2 mm echt (Sensor prüfen)“, "" without a suggestion."""
    if suggestion is None:
        return ""
    mm, equiv = suggestion
    return f"EXIF: {_decimal(mm).removesuffix(',0')} mm KB" if equiv else (
        f"EXIF: {_decimal(mm).removesuffix(',0')} mm echt (Sensor prüfen)")


@dataclass(frozen=True)
class MarkRow:
    name: str
    anchor: bool
    placed: bool  # this camera's photo has the mark
    current: bool  # the tool's next click places it
    pair: str | None  # the L/R partner's name (naming rule, `likeness_marks.pair_of`)
    model: str = "none"  # AD-042 §21.9: the model point - "none", "set" or "tracked"
    residual: float | None = None  # its residual in % through the camera looked through, None = not both / free view


@dataclass(frozen=True)
class MarksState:
    rows: tuple[MarkRow, ...]
    index: int | None  # the camera whose marks are listed (looked through, else active)
    camera_name: str
    placed: int
    running: bool  # the tool runs
    can_start: bool
    shown: bool
    labels: bool
    current: str | None
    count_line: str  # „5 von 22 gesetzt auf ›Kamera 1‹“
    target: str = "photo"  # AD-042 §21.6: the tool's click target
    arrows: bool = True
    arrow_scale: int = 1
    model_line: str = ""  # „8 Modellpunkte · 1 nachgeführt“
    residual_line: str = ""  # „Abweichung Ø 2,1 % · max 4,0 % (Nasenspitze) · in % Pupillenabstand“
    tracked: int = 0


def marks_state(app) -> MarksState:
    """AD-042 §20.4: the section „Merkpunkte“."""
    from mirai import likeness_marks as marks_math

    session = app.likeness
    index = session.marks_index
    cam = None if index is None else session.cameras[index]
    marks = {} if cam is None else cam.marks
    names = session.mark_names
    points = session.model_points
    found = app.likeness_residuals()
    residuals, ref_label = found if found is not None else ({}, "")
    rows = tuple(MarkRow(n.name, n.anchor, n.name in marks, n.name == session.mark_current,
                         marks_math.pair_of(n.name, names),
                         "none" if n.name not in points else "tracked" if points[n.name].tracked else "set",
                         residuals.get(n.name)) for n in names)
    placed = sum(1 for r in rows if r.placed)
    running = app.likeness_marks_tool is not None
    line = "" if cam is None else f"{placed} von {len(rows)} gesetzt auf ›{cam.name}‹"
    tracked = sum(1 for p in points.values() if p.tracked)
    model_line = f"{len(points)} Modellpunkte" + (f" · {tracked} nachgeführt" if tracked else "") if points else ""
    return MarksState(rows, index, "" if cam is None else cam.name, placed, running,
                      running or app.likeness_marks_refusal() is None, session.marks_shown, session.mark_labels,
                      session.mark_current, line, session.mark_target, session.arrows_shown, session.arrow_scale,
                      model_line, residual_line(residuals, ref_label), tracked)


def percent(value: float) -> str:
    return f"{_decimal(value)} %"


def residual_line(residuals: dict[str, float], ref_label: str) -> str:
    """AD-042 §21.9: „Abweichung Ø 2,1 % · max 4,0 % (Nasenspitze) · in % Pupillenabstand“ ("" without a pair)."""
    if not residuals:
        return ""
    mean = sum(residuals.values()) / len(residuals)
    worst = max(residuals, key=residuals.get)
    return (f"Abweichung Ø {percent(mean)} · max {percent(residuals[worst])} ({worst}) · in % {ref_label}")


@dataclass(frozen=True)
class VideoRow:
    """AD-047: the section „Video“ for the active camera."""
    available: bool  # libmpv is there and nothing blocks a load
    refusal: str  # why „Video laden …“ is disabled ("" = it is not)
    here: bool  # the session's video belongs to the active camera (loaded or loading)
    pending: bool  # loading
    loaded: bool  # open: the transport works
    line: str  # „name · 1280 × 720 · 30 fps · 600 Bilder“, or where the video is
    playing: bool = False
    frame: int = 0
    last: int = 0  # the last frame (0 without a frame rate)
    stepped: bool = False  # frame numbers exist (a frame rate is known)
    frame_line: str = ""  # „Bild 123 / 600 · 4,10 s“ (`video_lane_model.frame_line`)
    lo: int = 0  # AD-047 §15: the lane's range (the whole video without one)
    hi: int = 0
    ranged: bool = False  # a range other than the whole video is set


def video_state(app) -> VideoRow:
    session = app.likeness
    refusal = app.likeness_video_refusal() or ""
    index = session.active
    here = session.video_on(index)
    pending = session.pending_video is not None and session.pending_video[0] == index
    video = session.video if here else None
    if not here:
        line = ""
        other = session.video_camera if session.video is not None else (
            None if session.pending_video is None else session.pending_video[0])
        if other is not None and 0 <= other < len(session.cameras):
            line = VIDEO_OTHER.format(name=session.cameras[other].name)
        return VideoRow(not refusal, refusal, False, False, False, line)
    if video is None or not video.loaded:
        return VideoRow(not refusal, refusal, True, True, False, "wird geladen …")
    line = app._likeness_room.video_line()
    frame, last = video.frame, video.last_frame
    frame_line = vlm.frame_line(video)
    rng = app.likeness_video_range()
    if frame is None or last is None or rng is None:
        return VideoRow(not refusal, refusal, True, False, True, line, video.playing, 0, 0, False, frame_line)
    return VideoRow(not refusal, refusal, True, False, True, line, video.playing, frame, last, True, frame_line,
                    rng[0], rng[1], session.video_range is not None)


@dataclass(frozen=True)
class FaceMeshRow:
    """AD-050: the section "Face Mesh"."""
    loaded: bool
    line: str = ""  # „name · 640 × 480 · 600 Bilder (588 mit Gesicht) · 20,0 s · gehört zum Video“
    frame_line: str = ""  # „Bild 123 · 4,10 s“ (+ „kein Gesicht“), or where it stands
    shown: bool = True
    presentation: str = "free"
    modes: tuple = ()  # ((key, label, enabled, tooltip), ...)
    freeze_refusal: str = ""  # why „Bild einfrieren“ is disabled ("" = it is not)


def face_mesh_state(app) -> FaceMeshRow:
    from mirai.controllers.face_mesh import info_line

    ref = app.face_mesh
    if ref is None:
        return FaceMeshRow(False)
    video = app.likeness.video
    frame_known = app._face_mesh_camera_frame() is not None
    modes = tuple((key, label, ref.available(key, frame_known) is None,
                   ref.available(key, frame_known) or FACE_MODE_HINTS[key]) for key, label in FACE_MODES)
    frame_line = ref.frame_label()
    if video is None or not video.loaded:
        frame_line += " · " + FACE_NO_VIDEO
    return FaceMeshRow(True, info_line(ref, video), frame_line, ref.shown, ref.presentation, modes,
                       app.face_mesh_freeze_refusal() or "")


def toggle_marks_tool(app) -> bool:
    """„Setzen“ / „Fertig“."""
    if app.likeness_marks_tool is not None:
        return app.end_likeness_marks()
    return app.start_likeness_marks()


@dataclass(frozen=True)
class PanelState:
    rows: tuple[CameraRow, ...]
    has_camera: bool
    viewing: bool
    lens: LensRow | None
    photo: PhotoRow | None
    fixed: bool
    distance_line: str
    angles_line: str
    overscan: float
    photo_opacity: float
    photo_shown: bool
    compare: str = likeness_ctl.BEHIND
    wipe: float = likeness_ctl.WIPE_DEFAULT
    flip_held: bool = False
    outline: bool = False
    outline_style: str = "outer"
    outline_colour: str = "cyan"
    outline_width: int = 1
    outline_threshold: float = likeness_ctl.OUTLINE_THRESHOLD_DEFAULT
    video: bool = False  # AD-047: the active camera's backdrop shows the session's video


def _decimal(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def distance_line(distance: float) -> str:
    """„6,2 Einheiten · ≈ 0,06 m bei 1 Einheit = 1 cm“."""
    return f"{_decimal(distance)} Einheiten · ≈ {_decimal(distance / 100.0, 2)} m bei 1 Einheit = 1 cm"


def angles_line(lens: lens_math.Lens, photo_size: tuple[int, int] | None) -> str:
    """The gate's angles, vertical × horizontal („16,1° × 23,9°“)."""
    h, v = lens_math.gate_angles_degrees(lens, lens_math.frame_aspect(lens, photo_size))
    return f"{_decimal(v)}° × {_decimal(h)}°"


def state(app) -> PanelState:
    session = app.likeness
    view = session.view
    rows = tuple(
        CameraRow(i, cam.name, i == session.active, view is not None and view.index == i,
                  LEAVE if view is not None and view.index == i else LOOK)
        for i, cam in enumerate(session.cameras))
    cam = session.active_camera
    lens = photo = None
    fixed, dist, angles = False, "", ""
    if cam is not None:
        ln = cam.lens
        lens = LensRow(ln.focal_mm, ln.sensor, SENSOR_LABELS.get(ln.sensor, ln.sensor), ln.fit, ln.sensor_w_mm,
                       ln.sensor_h_mm, ln.sensor == lens_math.CUSTOM, cam.clip_near, cam.clip_far)
        pending = session.pending_photo is not None and session.pending_photo[0] == session.active
        if cam.photo is None:
            if pending:
                line = "wird geladen …"
            elif cam.photo_missing is not None:
                line = f"fehlt: {Path(cam.photo_missing[0]).name}"
            else:
                line = "kein Foto"
            photo = PhotoRow(False, line, pending, cam.photo_fit)
        else:
            w, h = cam.photo.size
            line = f"{cam.photo.path.name} · {w} × {h}"
            if cam.photo.source_size != (w, h) and sorted(cam.photo.source_size) != sorted((w, h)):
                line += f" (aus {cam.photo.source_size[0]} × {cam.photo.source_size[1]})"
            suggestion = app.likeness_exif_suggestion(session.active)
            adoptable = suggestion is not None and (
                abs(suggestion[0] - ln.focal_mm) > 1e-9 or (suggestion[1] and ln.sensor != "equiv35"))
            photo = PhotoRow(True, line, pending, cam.photo_fit, exif_line(suggestion), adoptable)
        if session.video_on(session.active):  # AD-047 §6: the video stands in for the photo in the backdrop
            photo = PhotoRow(photo.loaded, photo.line + " (Video davor)", photo.pending, photo.fit, photo.exif_line,
                             photo.exif_adoptable)
        fixed = cam.fixed
        dist = distance_line(cam.distance)
        angles = angles_line(ln, session.picture_size(session.active))
    return PanelState(rows, cam is not None, view is not None, lens, photo, fixed, dist, angles, session.overscan,
                      session.photo_opacity, session.photo_shown, session.compare, session.wipe, session.flip_held,
                      session.outline, session.outline_style, session.outline_colour, session.outline_width,
                      session.outline_threshold, session.video_on(session.active))


def framing_locked(app) -> bool:
    """The LookDev framing buttons and „Auge rahmen“ are disabled in the camera view (AD-042 §5.5)."""
    return app.camera_view_open


def menu_label(app) -> str | None:
    """The SPACE row, shown once a camera exists."""
    session = app.likeness
    if session.view is not None:
        return MENU_LEAVE
    return MENU_ENTER if session.cameras else None


def toggle_row(app, index: int) -> bool:
    """„Durchschauen“ / „Verlassen“ of a row."""
    view = app.likeness.view
    if view is not None and view.index == index:
        return app.leave_camera_view()
    return app.look_through(index)
