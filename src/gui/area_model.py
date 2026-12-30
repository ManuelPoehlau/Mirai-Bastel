"""Work areas of the panels (AD-030 §16, Manu 2026-12-22 „Nur sortieren“, `PROVISIONAL`): pure logic, no imgui, no pyglet.

An area only decides which panel sections the right zone shows; the timeline strip has one switch for all areas (Manu
2026-12-25). It locks no tool, binds no key and touches no document state; nothing is saved (session view state). `gui.area_panel` draws from it.
"""

from __future__ import annotations

from dataclasses import dataclass

MODELLING, RIGGING, SKINNING, ANIMATION, LOOKDEV = "modelling", "rigging", "skinning", "animation", "lookdev"
AREAS = (MODELLING, RIGGING, SKINNING, ANIMATION, LOOKDEV)
AREA_LABELS = {MODELLING: "Modelling", RIGGING: "Rigging", SKINNING: "Skinning", ANIMATION: "Animation",
               LOOKDEV: "LookDev"}


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    open: bool = True  # unfolded the first time it is shown


_CAMERAS = Section("cameras", "Kameras", False)
_STRAIN = Section("strain", "Stauchung und Dehnung", False)  # deformation diagnostics: where the surface is changed
SECTIONS: dict[str, tuple[Section, ...]] = {
    MODELLING: (Section("brush", "Brush Mode"), Section("morph_shape", "Morph-Ziele formen"), _STRAIN, _CAMERAS,
                Section("photo", "Fotoreferenz", False), Section("mesh", "Mesh und UV-Prüfung", False),
                Section("goz", "GoZ", False)),
    RIGGING: (Section("chain", "Knochen-Kette"), Section("bone", "Aktueller Knochen"),
              Section("lid_setup", "Lider einrichten", False), Section("jaw_setup", "Kiefer einrichten", False),
              Section("follow", "Korrekturen: Ziel folgt", False), _CAMERAS),
    SKINNING: (Section("weight", "Gewichte malen"), Section("skin", "Gewichte aus der Auswahl"), _STRAIN, _CAMERAS),
    ANIMATION: (Section("jaw", "Kiefer"), Section("lids", "Lider"), Section("gaze", "Blick"),
                Section("morph_weights", "Morph-Gewichte"), Section("face_map", "Gesicht zuordnen", False),
                Section("performer", "Darsteller", False), Section("capture", "Aufnahme", False), _STRAIN, _CAMERAS,
                Section("video", "Video und Face Mesh", False)),
    LOOKDEV: (Section("lookdev", "Studio, Licht, Material"), Section("eye_look", "Augen-Look", False),
              Section("paint", "Bemalen", False), _CAMERAS, Section("lens", "Objektiv", False)),
}

#: The face controls: they can be pinned on top of every area (posing while weighting or shaping).
PINNABLE = ("jaw", "lids", "gaze", "morph_weights")
_BY_KEY = {s.key: s for sections in SECTIONS.values() for s in sections}

#: A room / mode -> the (area, section) that shows it.
ROOM_HOMES = {
    "brush": (MODELLING, "brush"), "weight": (SKINNING, "weight"), "face_map": (ANIMATION, "face_map"),
    "performer": (ANIMATION, "performer"),
    "paint": (LOOKDEV, "paint"), "eye_lab": (LOOKDEV, "eye_look"), "lookdev": (LOOKDEV, "lookdev"),
}


def rooms_to_close(target: str, open_rooms) -> list[str]:
    """What ends when the artist goes to `target`: rooms whose panel would be out of sight while they keep the left mouse
    button (or the camera, Eye Lab). The LookDev light takes no input and stays on; the area row can switch it off."""
    return [r for r in ROOM_HOMES if r in set(open_rooms) and r != "lookdev" and ROOM_HOMES[r][0] != target]


class AreaState:
    """The session's area, the pinned face controls, the timeline strip."""

    def __init__(self, on: bool = False) -> None:
        self.on = on  # False = the arrangement of AD-030 §15 (chips and tabs)
        self.area = MODELLING
        self.pinned: list[str] = []
        self.timeline_open = True  # one switch for all areas (Manu 2026-12-25); open at the start
        self.unfold: set[str] = set()  # sections to unfold in the next frame (their room just opened)
        self._rooms: frozenset[str] = frozenset()

    def toggle_pin(self, key: str) -> None:
        if key not in PINNABLE:
            raise ValueError(key)
        if key in self.pinned:
            self.pinned.remove(key)
        else:
            self.pinned = [k for k in PINNABLE if k in self.pinned or k == key]  # fixed order

    def toggle_timeline(self) -> None:
        self.timeline_open = not self.timeline_open

    def follow_rooms(self, open_rooms) -> bool:
        """Once per frame: a room that just opened (SPACE menu, key, another panel) brings its area to the front.
        True = one opened."""
        now = frozenset(open_rooms)
        fresh = [r for r in ROOM_HOMES if r in now - self._rooms]
        self._rooms = now
        if not fresh:
            return False
        if self.on:
            self.area = ROOM_HOMES[fresh[0]][0]
        self.unfold |= {ROOM_HOMES[r][1] for r in fresh}
        return True

    def pinned_sections(self) -> tuple[Section, ...]:
        return tuple(_BY_KEY[k] for k in self.pinned)

    def sections(self) -> tuple[Section, ...]:
        """The area's own sections; a pinned one is drawn on top, not twice."""
        return tuple(s for s in SECTIONS[self.area] if s.key not in self.pinned)
