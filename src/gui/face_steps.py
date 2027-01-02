"""The face workflow's steps in the Animation area (AD-030 §17, face system review 2026-12-29 package 2; `PROVISIONAL`): which
step is done, missing or out of date, and what comes next. Pure reading of `Application`; the area panel draws it.
Texts German, Latin-1 only.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.controllers import capture as cap

DONE, MISSING, STALE, BUSY = "done", "missing", "stale", "busy"
RGBA = {DONE: (0.55, 0.88, 0.5, 1.0), MISSING: (0.68, 0.7, 0.75, 1.0), STALE: (1.0, 0.62, 0.35, 1.0),
        BUSY: (0.45, 0.82, 1.0, 1.0)}
WORDS = {DONE: "fertig", MISSING: "fehlt", STALE: "veraltet", BUSY: "rechnet"}
EXPRESSIONS = 33


@dataclass(frozen=True)
class Step:
    state: str
    tip: str  # the header's tooltip: what the state means here
    todo: str  # the sentence after „Als Nächstes:“ while this step is open
    word: str = ""  # in place of the state's word („12 von 33“)

    @property
    def text(self) -> str:
        return self.word or WORDS[self.state]

    @property
    def rgba(self) -> tuple:
        return RGBA[self.state]


def _video(app) -> Step:
    if app.face_mesh is None:
        return Step(MISSING, "Noch kein Face Mesh geladen", "Video und seine .facemesh.npz laden.")
    return Step(DONE, "Ein Face Mesh ist geladen", "")


def _performer(app) -> Step:
    room, profile = app.performer, app.face_map.current_profile()
    if profile is None:
        if room.rom is not None:
            return Step(MISSING, "Die Bewegungs-Aufnahme ist da, gewählte Ausdrücke fehlen noch",
                        "Im Darsteller den neutralen Bereich und die Ausdrücke wählen.", "begonnen")
        return Step(MISSING, "Noch kein Darsteller-Profil",
                    "Ein Darsteller-Profil laden oder aus deiner Bewegungs-Aufnahme bauen.")
    if room.dirty and profile is room.profile:
        return Step(STALE, "Die Wahl ist noch nicht als Profil gespeichert", "Das Darsteller-Profil speichern.",
                    "nicht gespeichert")
    return Step(DONE, f"{len(profile.picked())} von {EXPRESSIONS} Ausdrücken gewählt", "")


def _mapping(app) -> Step:
    room = app.face_map
    if app.face_refresh.waiting:
        return Step(BUSY, "Gollum-Formen werden neu geholt", "warten, die Gollum-Formen werden neu geholt.")
    head, bound = room.capture_bindings()
    if head is None:
        return Step(MISSING, "Gollums Kopf ist noch nicht zugeordnet",
                    "Gollums Kopf anwählen und sein Gesicht zuordnen.")
    targets, _layers = app.face_refresh.counts()
    if targets:
        return Step(STALE, f"{targets} Gollum-Ziele passen nicht mehr zum Darsteller-Profil",
                    'In "Gesicht zuordnen" auf "Alles auffrischen" klicken.')
    if not bound:
        return Step(MISSING, "Der Kopf ist zugeordnet, die Gollum-Ziele fehlen noch",
                    "Im Charakter-Satz die Vorschläge für alle Ausdrücke holen.", f"0 von {EXPRESSIONS}")
    return Step(DONE, f"{len(bound)} von {EXPRESSIONS} Ausdrücken bewegen ein Gollum-Ziel", "",
                f"{len(bound)} von {EXPRESSIONS}")


def _capture(app) -> Step:
    capture = app.capture
    if capture.busy:
        return Step(BUSY, "Die Aufnahme wird gerechnet", "warten, die Aufnahme wird gerechnet.")
    layers = [layer for layer, role, _src in capture.layer_rows() if role == cap.CAPTURE]
    if not layers:
        return Step(MISSING, "Noch keine Aufnahme in der Zeitleiste", 'Auf "Aufnahme importieren" klicken.')
    stale = len(capture.stale_layers())
    if stale:
        return Step(STALE, f"{stale} Aufnahme{'n' if stale > 1 else ''} nach einer Änderung noch nicht neu gerechnet",
                    'In "Aufnahme" auf "Alles auffrischen" oder "Neu rechnen" klicken.')
    return Step(DONE, "Die Aufnahme liegt in der Zeitleiste", "", "fertig" if len(layers) == 1 else f"{len(layers)} fertig")


def steps(app) -> dict:
    """{section key: `Step`} in the order of work."""
    return {"video": _video(app), "performer": _performer(app), "face_map": _mapping(app), "capture": _capture(app)}


def next_step(found: dict) -> tuple:
    """`(section key or None, sentence)`: what is out of date first, then the first missing step. With a take on the
    timeline the earlier steps need nothing: the curves are in the scene."""
    for state in (BUSY, STALE):
        for key, step in found.items():
            if step.state == state:
                return key, step.todo
    if found["capture"].state != DONE:
        for key, step in found.items():
            if step.state == MISSING:
                return key, step.todo
    return None, "abspielen und unter 5 nacharbeiten."
