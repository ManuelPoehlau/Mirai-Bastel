"""The Face Mapping intent (AD-051 §4, §6, §8; design §5, §7): what the artist decided about which MediaPipe point moves
which point of the character - pure values, no GL, no maths beyond a hash. The room (`controllers.face_map_room`) owns
the current value, the History steps replace it (`FaceMappingCommand`), the sidecar (`face_mapping_files`) writes it,
the algorithm (`mirai.face_retarget`) only ever reads it as arrays (`FaceMapRoom.pairs`).

- `FaceMapping` (frozen): the scheme, the correspondences, `next_id` (only grows: ids are never reused), the global
  values (strength, jaw mapping) and every unknown key of the profile's ``intent`` block, kept verbatim.
- `Correspondence` (frozen): a source (`SourceRef`: an existing landmark, concept A; a surface point, concept C, is
  parsed and kept but refused by the Phase-1 algorithm), its semantic group (from the source, never from the target),
  its kind (``point`` / ``contour_end``: a lid or mouth corner the contours are split at), its target anchor
  (`TargetAnchor`: up to three VertexIds + barycentric weights, the `likeness_points.ModelPoint` data, and its rest
  position on the base cage), origin (``auto`` from a rule / ``artist``), enabled, the confirmation (`PairKey`: the
  exact pair a group warning was confirmed for, AD-051 §6.1) and the rule that proposed it.
- `GROUPS`: the fixed semantic group table of the scheme ``mediapipe-face-mesh-468`` (groups_version 1): explicit
  landmark lists from MediaPipe's inner and outer lip lines and lid margins (checked against the canonical topology
  by `tests/test_face_retarget.py`), corners listed explicitly (compatible with both halves).

Every constructor that changes an entry's source or target drops its confirmation; Undo restores the old value with
its confirmation (it is part of the value). Values are replaced, never mutated.

Phase 2 (AD-052 §4, E-8/E-9): `RegionIntent` - the per-region gains (0…1.5, only entries ≠ 1 stored), the locks, the
L/R link and the artist's boundary corrections (`RegionOverride`: FaceId -> region or ``none``, with the face's rest
centroid to re-attach a dead id). The proposal itself is derived (`face_retarget.regions`), never stored. Region names
are the table's (`face_retarget.regions.NAMES`); unknown names from a newer file are kept verbatim and ignored, a newer
table version keeps the whole block verbatim (read only). Regions never enter `inputs_sha256`: they act after the
transfer, so a gain, a lock or a correction never needs „Neu anpassen“.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field, replace
from typing import Iterable, Optional

from .face_retarget.regions import NAMES as REGION_NAMES
from .face_retarget.regions import TABLE as REGION_TABLE
from .face_retarget.regions import TABLE_VERSION as REGION_TABLE_VERSION
from .face_retarget.regions import partner as region_partner

SCHEMA = "mirai-face-mapping/1"
SCHEMA_FAMILY = "mirai-face-mapping/"
SCHEME = "mediapipe-face-mesh-468"
GROUPS_VERSION = 1
LANDMARKS = 468
AUTO, ARTIST = "auto", "artist"
POINT, CONTOUR_END = "point", "contour_end"
LANDMARK, SURFACE = "landmark", "surface"
NONE_GROUP = "none"

# -- the semantic group table (AD-051 §6 item 1, design §6.1a; R = subject's right = -x) -------------------------------

#: MediaPipe's lip lines (FACEMESH_LIPS) and lid margins (the eye holes of the surface), corners excluded
_LIP_UPPER = (191, 80, 81, 82, 13, 312, 311, 310, 415,  # inner (the lips hole's upper half)
              185, 40, 39, 37, 0, 267, 269, 270, 409)  # outer
_LIP_LOWER = (95, 88, 178, 87, 14, 317, 402, 318, 324,
              146, 91, 181, 84, 17, 314, 405, 321, 375)
_LID = {
    "lid_upper_R": (246, 161, 160, 159, 158, 157, 173),
    "lid_lower_R": (7, 163, 144, 145, 153, 154, 155),
    "lid_upper_L": (466, 388, 387, 386, 385, 384, 398),
    "lid_lower_L": (249, 390, 373, 374, 380, 381, 382),
}
_CORNERS = {
    "mouth_corner_R": (78, 61), "mouth_corner_L": (308, 291),
    "eye_corner_in_R": (133,), "eye_corner_out_R": (33,),
    "eye_corner_in_L": (362,), "eye_corner_out_L": (263,),
}


def _table() -> dict:
    out = {}
    for name, members in (("lip_upper", _LIP_UPPER), ("lip_lower", _LIP_LOWER), *_LID.items(), *_CORNERS.items()):
        for lm in members:
            if lm in out:
                raise AssertionError(f"landmark {lm} in two groups")
            out[lm] = name
    return out


#: landmark -> group (absent = ``none``)
GROUPS: dict = _table()
GROUP_NAMES = ("lip_upper", "lip_lower", *_LID, *_CORNERS, NONE_GROUP)
#: the group a target area of the same family must not be (the only violation Phase 1 knows)
OPPOSITE = {"lip_upper": "lip_lower", "lip_lower": "lip_upper",
            "lid_upper_R": "lid_lower_R", "lid_lower_R": "lid_upper_R",
            "lid_upper_L": "lid_lower_L", "lid_lower_L": "lid_upper_L"}
_REASONS = {"lip_upper": "Oberlippen-Punkt liegt auf der Unterlippe",
            "lip_lower": "Unterlippen-Punkt liegt auf der Oberlippe",
            "lid_upper_R": "Oberlid-Punkt liegt auf dem Unterlid", "lid_upper_L": "Oberlid-Punkt liegt auf dem Unterlid",
            "lid_lower_R": "Unterlid-Punkt liegt auf dem Oberlid", "lid_lower_L": "Unterlid-Punkt liegt auf dem Oberlid"}
GROUP_LABELS = {"lip_upper": "Oberlippe", "lip_lower": "Unterlippe", "lid_upper_R": "Oberlid R",
                "lid_lower_R": "Unterlid R", "lid_upper_L": "Oberlid L", "lid_lower_L": "Unterlid L",
                "mouth_corner_R": "Mundwinkel R", "mouth_corner_L": "Mundwinkel L",
                "eye_corner_in_R": "Augenwinkel innen R", "eye_corner_out_R": "Augenwinkel außen R",
                "eye_corner_in_L": "Augenwinkel innen L", "eye_corner_out_L": "Augenwinkel außen L",
                NONE_GROUP: "ohne Gruppe"}


def group_of(landmark: int) -> str:
    return GROUPS.get(int(landmark), NONE_GROUP)


def violation(source_group: str, target_group: Optional[str]) -> Optional[str]:
    """The reason (German) when an anchor lies in the opposite area of its source's group, else None."""
    if target_group is not None and OPPOSITE.get(source_group) == target_group:
        return _REASONS[source_group]
    return None


# -- the 29 rule markers (the proposer's names, `face_retarget.proposer.MARKER_MAP` order) ----------------------------

#: (rule, landmark, display name, kind)
MARKERS = (
    ("nose_tip", 1, "Nasenspitze", POINT), ("nasion", 168, "Nasenwurzel", POINT),
    ("subnasale", 2, "Nasensteg", POINT), ("lip_up_out", 0, "Oberlippe außen", POINT),
    ("lip_lo_out", 17, "Unterlippe außen", POINT), ("stomion_up", 13, "Oberlippe innen", POINT),
    ("stomion_lo", 14, "Unterlippe innen", POINT), ("chin_front", 175, "Kinn vorn", POINT),
    ("menton", 152, "Kinnspitze", POINT),
    ("eye_in_R", 133, "Augenwinkel innen R", CONTOUR_END), ("eye_out_R", 33, "Augenwinkel außen R", CONTOUR_END),
    ("lid_up_R", 159, "Oberlid R", POINT), ("lid_lo_R", 145, "Unterlid R", POINT),
    ("eye_in_L", 362, "Augenwinkel innen L", CONTOUR_END), ("eye_out_L", 263, "Augenwinkel außen L", CONTOUR_END),
    ("lid_up_L", 386, "Oberlid L", POINT), ("lid_lo_L", 374, "Unterlid L", POINT),
    ("mouth_R", 78, "Mundwinkel R", CONTOUR_END), ("mouth_L", 308, "Mundwinkel L", CONTOUR_END),
    ("brow_in_R", 107, "Braue innen R", POINT), ("brow_mid_R", 105, "Braue Mitte R", POINT),
    ("brow_out_R", 46, "Braue außen R", POINT), ("brow_in_L", 336, "Braue innen L", POINT),
    ("brow_mid_L", 334, "Braue Mitte L", POINT), ("brow_out_L", 276, "Braue außen L", POINT),
    ("ala_R", 129, "Nasenflügel R", POINT), ("ala_L", 358, "Nasenflügel L", POINT),
    ("cheek_R", 50, "Wange R", POINT), ("cheek_L", 280, "Wange L", POINT),
)
RULES = {rule: (lm, name, kind) for rule, lm, name, kind in MARKERS}
RULE_ORDER = {rule: i for i, (rule, *_rest) in enumerate(MARKERS)}


def pair_name(name: str) -> Optional[str]:
    """The L/R partner's name („Mundwinkel R“ <-> „Mundwinkel L“, the `likeness_marks.pair_of` rule), None without."""
    for a, b in ((" L", " R"), (" R", " L")):
        if name.endswith(a):
            return name[: -len(a)] + b
    return None


# -- values ------------------------------------------------------------------------------------------------------------


class ProfileError(ValueError):
    """A profile Mirai does not accept (the message is for the status line)."""


def _finite(x, what: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ProfileError(f"{what}: keine Zahl ({x!r})")
    return float(x)


def _int(x, what: str) -> int:
    if isinstance(x, bool) or not isinstance(x, int):
        raise ProfileError(f"{what}: keine ganze Zahl ({x!r})")
    return int(x)


@dataclass(frozen=True)
class SourceRef:
    """Concept A: ``landmark`` with `index`; concept C (parsed, refused by Phase 1): ``surface`` with `corners`
    ((landmark, weight) × 3)."""

    kind: str
    index: Optional[int] = None
    corners: tuple = ()

    def __post_init__(self) -> None:
        if self.kind == LANDMARK:
            if self.index is None or not 0 <= int(self.index) < LANDMARKS:
                raise ProfileError(f"Quellpunkt {self.index!r} gibt es nicht (0–{LANDMARKS - 1})")
        elif self.kind == SURFACE:
            if len(self.corners) != 3:
                raise ProfileError("Flächen-Quellpunkt braucht drei Ecken")
        else:
            raise ProfileError(f"unbekannte Quellart {self.kind!r}")

    @staticmethod
    def landmark(index: int) -> "SourceRef":
        return SourceRef(LANDMARK, int(index))

    def to_dict(self) -> dict:
        if self.kind == LANDMARK:
            return {"kind": LANDMARK, "index": int(self.index)}
        return {"kind": SURFACE, "corners": [[int(i), float(w)] for i, w in self.corners]}

    @staticmethod
    def from_dict(raw) -> "SourceRef":
        if not isinstance(raw, dict):
            raise ProfileError("source ist kein Objekt")
        kind = raw.get("kind")
        if kind == LANDMARK:
            return SourceRef(LANDMARK, _int(raw.get("index"), "source.index"))
        if kind == SURFACE:
            corners = raw.get("corners")
            if not isinstance(corners, list):
                raise ProfileError("source.corners fehlt")
            return SourceRef(SURFACE, None, tuple((_int(c[0], "source.corners"), _finite(c[1], "source.corners"))
                                                  for c in corners))
        raise ProfileError(f"unbekannte Quellart {kind!r}")

    @property
    def label(self) -> str:
        return f"{self.index}" if self.kind == LANDMARK else "Flächenpunkt"


@dataclass(frozen=True)
class TargetAnchor:
    """Up to three (VertexId as int, weight) corners, weights finite, ≥ 0, summing to 1; `rest` = Σ w·p on the base
    cage when it was last evaluated (object space; kept to re-snap after a topology edit, design §5.5)."""

    corners: tuple
    rest: tuple

    def __post_init__(self) -> None:
        if not 1 <= len(self.corners) <= 3:
            raise ProfileError("ein Anker braucht 1–3 Ecken")
        total = 0.0
        for vid, w in self.corners:
            if isinstance(vid, bool) or not isinstance(vid, int) or vid < 0:
                raise ProfileError(f"Anker-Ecke {vid!r} ist keine Punktnummer")
            if not (isinstance(w, float) and math.isfinite(w) and w >= 0.0):
                raise ProfileError(f"Anker-Gewicht {w!r} ungültig")
            total += w
        if abs(total - 1.0) > 1e-6:
            raise ProfileError(f"Anker-Gewichte ergeben {total:.6f}, nicht 1")
        if len(self.rest) != 3 or not all(isinstance(x, float) and math.isfinite(x) for x in self.rest):
            raise ProfileError("Anker-Ruheposition ungültig")

    @staticmethod
    def make(corners: Iterable, rest) -> "TargetAnchor":
        """From `face_hit`-like corners ((VertexId, w), ...): ints and floats, zero-weight corners kept (they name the
        triangle), weights renormalised only when they drift by rounding."""
        cs = tuple((int(v), float(w)) for v, w in corners)
        total = sum(w for _, w in cs)
        if total > 0 and abs(total - 1.0) > 1e-12:
            cs = tuple((v, w / total) for v, w in cs)
        return TargetAnchor(cs, tuple(float(x) for x in rest))

    @property
    def vertex_ids(self) -> tuple:
        return tuple(v for v, _ in self.corners)

    def to_dict(self) -> dict:
        return {"corners": [[v, w] for v, w in self.corners], "rest": list(self.rest)}

    @staticmethod
    def from_dict(raw) -> "TargetAnchor":
        if not isinstance(raw, dict) or not isinstance(raw.get("corners"), list) or not isinstance(raw.get("rest"), list):
            raise ProfileError("target ist kein Anker")
        corners = tuple((_int(c[0], "target.corners"), _finite(c[1], "target.corners")) for c in raw["corners"])
        return TargetAnchor(corners, tuple(_finite(x, "target.rest") for x in raw["rest"]))


@dataclass(frozen=True)
class PairKey:
    """The exact pair a confirmation was given for (AD-051 §6.1)."""

    source: SourceRef
    corners: tuple

    def to_dict(self) -> dict:
        return {"source": self.source.to_dict(), "corners": [[v, w] for v, w in self.corners]}

    @staticmethod
    def from_dict(raw) -> Optional["PairKey"]:
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise ProfileError("confirmation ist kein Objekt")
        corners = tuple((_int(c[0], "confirmation"), _finite(c[1], "confirmation")) for c in raw.get("corners", []))
        return PairKey(SourceRef.from_dict(raw.get("source")), corners)


_ENTRY_KEYS = ("id", "name", "source", "group", "kind", "target", "origin", "enabled", "confirmation", "rule",
               "tracked")


@dataclass(frozen=True)
class Correspondence:
    id: int
    name: str
    source: SourceRef
    group: str
    kind: str = POINT
    target: Optional[TargetAnchor] = None
    origin: str = AUTO
    enabled: bool = True
    confirmation: Optional[PairKey] = None
    rule: Optional[str] = None
    #: re-snapped after its corner vertices went (design §7.3 „?“), until the artist touches or confirms it
    tracked: bool = False
    #: the entry's unknown keys, verbatim (canonical JSON)
    extra: str = "{}"

    def __post_init__(self) -> None:
        if self.origin not in (AUTO, ARTIST):
            raise ProfileError(f"unbekannte Herkunft {self.origin!r}")
        if self.kind not in (POINT, CONTOUR_END):
            raise ProfileError(f"unbekannte Art {self.kind!r}")
        if self.group not in GROUP_NAMES:
            raise ProfileError(f"unbekannte Gruppe {self.group!r}")
        if self.target is None and self.origin != AUTO:
            raise ProfileError(f"{self.name}: nur ein Vorschlag darf ohne Anker sein")
        if self.confirmation is not None and self.confirmation != self.pair_key():
            # a stored confirmation that no longer matches is not an error: it simply does not count (§6.1)
            pass

    # -- the pair ------------------------------------------------------------------------------------------------

    def pair_key(self) -> Optional[PairKey]:
        return None if self.target is None else PairKey(self.source, self.target.corners)

    @property
    def confirmed(self) -> bool:
        return self.confirmation is not None and self.confirmation == self.pair_key()

    @property
    def missing(self) -> bool:
        return self.target is None

    def with_target(self, target: TargetAnchor, origin: str = ARTIST) -> "Correspondence":
        """A new anchor (drag, place, re-snap, re-proposal): the confirmation goes, `tracked` too."""
        return replace(self, target=target, origin=origin, confirmation=None, tracked=False)

    def with_source(self, source: SourceRef) -> "Correspondence":
        return replace(self, source=source, group=group_of(source.index) if source.kind == LANDMARK else NONE_GROUP,
                       confirmation=None, origin=ARTIST)

    def with_rest(self, rest) -> "Correspondence":
        """The rest position re-evaluated after a base-cage edit (same corners): the pair is unchanged."""
        if self.target is None:
            return self
        return replace(self, target=TargetAnchor(self.target.corners, tuple(float(x) for x in rest)))

    def confirm(self) -> "Correspondence":
        """„Gruppe bestätigen“: bound to exactly the current pair; a tracked anchor counts as looked at."""
        return replace(self, confirmation=self.pair_key(), tracked=False, origin=ARTIST)

    def to_dict(self) -> dict:
        out = json.loads(self.extra)
        out.update({
            "id": self.id, "name": self.name, "source": self.source.to_dict(), "group": self.group,
            "kind": self.kind, "target": None if self.target is None else self.target.to_dict(),
            "origin": self.origin, "enabled": self.enabled,
            "confirmation": None if self.confirmation is None else self.confirmation.to_dict(), "rule": self.rule,
        })
        if self.tracked:
            out["tracked"] = True
        return out

    @staticmethod
    def from_dict(raw) -> "Correspondence":
        if not isinstance(raw, dict):
            raise ProfileError("Zuordnung ist kein Objekt")
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ProfileError("Zuordnung ohne Namen")
        enabled = raw.get("enabled", True)
        tracked = raw.get("tracked", False)
        rule = raw.get("rule")
        if not isinstance(enabled, bool) or not isinstance(tracked, bool) or not (rule is None or isinstance(rule, str)):
            raise ProfileError(f"{name}: enabled / tracked / rule ungültig")
        source = SourceRef.from_dict(raw.get("source"))
        target = raw.get("target")
        extra = {k: v for k, v in raw.items() if k not in _ENTRY_KEYS}
        return Correspondence(
            id=_int(raw.get("id"), "id"), name=name, source=source, group=raw.get("group", NONE_GROUP),
            kind=raw.get("kind", POINT), target=None if target is None else TargetAnchor.from_dict(target),
            origin=raw.get("origin", AUTO), enabled=enabled,
            confirmation=PairKey.from_dict(raw.get("confirmation")), rule=rule, tracked=tracked,
            extra=json.dumps(extra, sort_keys=True))


# -- regions (AD-052 §4) ----------------------------------------------------------------------------------------------

GAIN_MIN, GAIN_MAX = 0.0, 1.5  # B-2 (Manu 2026-12-21): 0–150 %
REGION_NONE = "none"
#: German names for the panel (`PROVISIONAL`); linked sides show the family name
REGION_LABELS = {
    "forehead": "Stirn", "brow_R": "Braue R", "brow_L": "Braue L", "lid_upper_R": "Oberlid R",
    "lid_upper_L": "Oberlid L", "lid_lower_R": "Unterlid R", "lid_lower_L": "Unterlid L",
    "eye_surround_R": "Augenumgebung R", "eye_surround_L": "Augenumgebung L", "nose": "Nase",
    "nostril_R": "Nasenflügel R", "nostril_L": "Nasenflügel L", "cheek_R": "Wange R", "cheek_L": "Wange L",
    "lip_upper": "Oberlippe", "lip_lower": "Unterlippe", "mouth_corner_R": "Mundwinkel R",
    "mouth_corner_L": "Mundwinkel L", "chin": "Kinn", "jaw_R": "Kiefer R", "jaw_L": "Kiefer L", REGION_NONE: "keine",
}
#: display colours (RGB 0..1, `PROVISIONAL`): pastel, sides of one region alike, clearly not the polygroup palette
REGION_RGB = {
    "forehead": (0.55, 0.62, 0.95), "brow_R": (0.78, 0.48, 0.78), "brow_L": (0.86, 0.56, 0.86),
    "lid_upper_R": (0.35, 0.78, 0.86), "lid_upper_L": (0.45, 0.86, 0.94), "lid_lower_R": (0.95, 0.55, 0.70),
    "lid_lower_L": (1.0, 0.65, 0.78), "eye_surround_R": (0.98, 0.66, 0.45), "eye_surround_L": (1.0, 0.74, 0.55),
    "nose": (0.92, 0.40, 0.55), "nostril_R": (0.62, 0.44, 0.88), "nostril_L": (0.70, 0.52, 0.94),
    "cheek_R": (0.50, 0.82, 0.62), "cheek_L": (0.58, 0.90, 0.70), "lip_upper": (0.85, 0.88, 0.45),
    "lip_lower": (0.98, 0.90, 0.30), "mouth_corner_R": (0.95, 0.45, 0.35), "mouth_corner_L": (1.0, 0.55, 0.45),
    "chin": (0.60, 0.70, 0.40), "jaw_R": (0.40, 0.62, 0.55), "jaw_L": (0.48, 0.70, 0.62), REGION_NONE: (0.4, 0.4, 0.42),
}


def region_label(name: str) -> str:
    return REGION_LABELS.get(name, name)


def region_family_label(name: str) -> str:
    """„Braue“ for brow_R / brow_L (the linked row), else the region's own label."""
    label = region_label(name)
    return label[:-2] if label.endswith((" R", " L")) and region_partner(name) != name else label


@dataclass(frozen=True)
class RegionOverride:
    """The artist's correction of one face's region (`region` a table name or ``none``)."""

    face: int
    region: str
    rest_centroid: tuple

    def to_dict(self) -> dict:
        return {"face": int(self.face), "region": self.region, "rest_centroid": [float(x) for x in self.rest_centroid]}


@dataclass(frozen=True)
class RegionIntent:
    """The profile's ``intent.regions`` (module docstring). `gains` and `overrides` are sorted tuples (the value is
    hashable and compares by content); `ignored` the entries a newer Mirai wrote that this one does not know
    (canonical JSON, written back unchanged); `raw` the whole block when its table version is newer (then nothing
    here is used and editing is refused)."""

    gains: tuple = ()  # ((name, gain), ...) sorted, only gains ≠ 1
    locks: frozenset = frozenset()
    link_sides: bool = True  # B-2 (Manu 2026-12-21): linked by default
    overrides: tuple = ()  # (RegionOverride, ...) sorted by face
    table: str = REGION_TABLE
    table_version: int = REGION_TABLE_VERSION
    ignored: str = "{}"
    raw: Optional[str] = None
    extra: str = "{}"

    def __post_init__(self) -> None:
        if self.raw is not None:
            return
        for name, g in self.gains:
            if name not in REGION_NAMES:
                raise ProfileError(f"Region {name!r} gibt es nicht")
            if not (isinstance(g, float) and math.isfinite(g) and GAIN_MIN <= g <= GAIN_MAX):
                raise ProfileError(f"Stärke {name}: {g!r} außerhalb 0…1,5")
        for name in self.locks:
            if name not in REGION_NAMES:
                raise ProfileError(f"Region {name!r} gibt es nicht")
        faces = set()
        for o in self.overrides:
            if o.region not in REGION_NAMES and o.region != REGION_NONE:
                raise ProfileError(f"Region {o.region!r} gibt es nicht")
            if o.face in faces:
                raise ProfileError(f"Fläche {o.face} doppelt korrigiert")
            faces.add(o.face)

    # -- reading -----------------------------------------------------------------------------------------------

    @property
    def readable(self) -> bool:
        """False when a newer table version wrote the block (kept verbatim, regions ignored)."""
        return self.raw is None

    def gain(self, name: str) -> float:
        return dict(self.gains).get(name, 1.0) if self.raw is None else 1.0

    def locked(self, name: str) -> bool:
        return self.raw is None and name in self.locks

    def override_of(self) -> dict:
        """FaceId (int) -> region name."""
        return {o.face: o.region for o in self.overrides} if self.raw is None else {}

    def unknown_names(self) -> tuple:
        ign = json.loads(self.ignored)
        names = set(ign.get("gains", {})) | set(ign.get("locks", []))
        names |= {o.get("region") for o in ign.get("overrides", []) if isinstance(o, dict)}
        return tuple(sorted(str(n) for n in names))

    @property
    def is_default(self) -> bool:
        return self == RegionIntent()

    # -- new values ------------------------------------------------------------------------------------------------

    def _names(self, name: str) -> tuple:
        other = region_partner(name)
        return (name, other) if self.link_sides and other != name else (name,)

    def with_gain(self, name: str, gain: float) -> "RegionIntent":
        """`name`'s gain (and, linked, its partner's), clamped to 0…1.5."""
        if name not in REGION_NAMES:
            raise KeyError(name)
        g = min(max(float(gain), GAIN_MIN), GAIN_MAX)
        gains = dict(self.gains)
        for n in self._names(name):
            if g == 1.0:
                gains.pop(n, None)
            else:
                gains[n] = g
        return replace(self, gains=tuple(sorted(gains.items())))

    def with_lock(self, name: str, on: bool) -> "RegionIntent":
        if name not in REGION_NAMES:
            raise KeyError(name)
        locks = set(self.locks)
        for n in self._names(name):
            (locks.add if on else locks.discard)(n)
        return replace(self, locks=frozenset(locks))

    def with_link(self, on: bool) -> "RegionIntent":
        """Switching the link on when R and L differ sets L to R's gain and lock (AD-052 §7, `PROVISIONAL`)."""
        out = replace(self, link_sides=bool(on))
        if not on:
            return out
        gains, locks = dict(self.gains), set(self.locks)
        for name in REGION_NAMES:
            if name.endswith("_R"):
                left = region_partner(name)
                if name in gains:
                    gains[left] = gains[name]
                else:
                    gains.pop(left, None)
                (locks.add if name in locks else locks.discard)(left)
        return replace(out, gains=tuple(sorted(gains.items())), locks=frozenset(locks))

    def with_overrides(self, assigned: dict) -> "RegionIntent":
        """`assigned`: FaceId -> (region, rest centroid); replaces those faces' corrections."""
        by_face = {o.face: o for o in self.overrides}
        for face, (region, centroid) in assigned.items():
            by_face[int(face)] = RegionOverride(int(face), region, tuple(float(x) for x in centroid))
        return replace(self, overrides=tuple(by_face[f] for f in sorted(by_face)))

    def without_overrides(self, region: Optional[str] = None, faces=None) -> "RegionIntent":
        """Drop the corrections to `region` (None = all), or those of `faces`."""
        keep = []
        for o in self.overrides:
            if faces is not None:
                if o.face in faces:
                    continue
            elif region is None or o.region == region:
                continue
            keep.append(o)
        return replace(self, overrides=tuple(keep))

    # -- the profile block -------------------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        if self.raw is not None:
            return json.loads(self.raw)
        out = json.loads(self.extra)
        ign = json.loads(self.ignored)
        gains = dict(ign.get("gains", {}))
        gains.update({n: g for n, g in self.gains})
        out.update({
            "table": self.table, "table_version": self.table_version,
            "gains": gains,
            "locks": sorted(set(self.locks) | set(ign.get("locks", []))),
            "link_sides": self.link_sides,
            "overrides": [o.to_dict() for o in self.overrides] + list(ign.get("overrides", [])),
        })
        return out

    @staticmethod
    def from_dict(raw) -> "RegionIntent":
        if raw is None:
            return RegionIntent()
        if not isinstance(raw, dict):
            raise ProfileError("intent.regions ist kein Objekt")
        version = raw.get("table_version", REGION_TABLE_VERSION)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ProfileError("intent.regions.table_version ist keine ganze Zahl")
        if raw.get("table", REGION_TABLE) != REGION_TABLE or version > REGION_TABLE_VERSION:
            return RegionIntent(raw=json.dumps(raw, sort_keys=True))
        gains_raw = raw.get("gains", {}) or {}
        locks_raw = raw.get("locks", []) or []
        over_raw = raw.get("overrides", []) or []
        link = raw.get("link_sides", True)
        if not isinstance(gains_raw, dict) or not isinstance(locks_raw, list) or not isinstance(over_raw, list) \
                or not isinstance(link, bool):
            raise ProfileError("intent.regions: gains / locks / overrides / link_sides ungültig")
        ignored = {"gains": {}, "locks": [], "overrides": []}
        gains = {}
        for name, g in gains_raw.items():
            if name not in REGION_NAMES:
                ignored["gains"][name] = g
                continue
            g = _finite(g, f"regions.gains.{name}")
            if not GAIN_MIN <= g <= GAIN_MAX:
                raise ProfileError(f"Stärke {name}: {g} außerhalb 0…1,5")
            if g != 1.0:
                gains[name] = g
        locks = set()
        for name in locks_raw:
            if name in REGION_NAMES:
                locks.add(name)
            else:
                ignored["locks"].append(name)
        overrides = {}
        for o in over_raw:
            if not isinstance(o, dict):
                raise ProfileError("intent.regions.overrides: kein Objekt")
            region = o.get("region")
            if region not in REGION_NAMES and region != REGION_NONE:
                ignored["overrides"].append(o)
                continue
            centroid = o.get("rest_centroid")
            if not isinstance(centroid, list) or len(centroid) != 3:
                raise ProfileError("intent.regions.overrides: rest_centroid fehlt")
            face = _int(o.get("face"), "regions.overrides.face")
            overrides[face] = RegionOverride(face, region, tuple(_finite(x, "rest_centroid") for x in centroid))
        extra = {k: v for k, v in raw.items()
                 if k not in ("table", "table_version", "gains", "locks", "link_sides", "overrides")}
        ignored = {k: v for k, v in ignored.items() if v}
        return RegionIntent(tuple(sorted(gains.items())), frozenset(locks), link,
                            tuple(overrides[f] for f in sorted(overrides)), REGION_TABLE, version,
                            json.dumps(ignored, sort_keys=True), None, json.dumps(extra, sort_keys=True))


#: AD-053 §5.3: a Gollum target's protection - `proposed` (Mirai's, untouched since), `kept` (accepted unchanged,
#: protected like `artist`), `artist` (shaped by hand, or an existing target bound by hand)
PROPOSED, KEPT, CHAR_ARTIST = "proposed", "kept", "artist"
CHARACTER_STATES = (PROPOSED, KEPT, CHAR_ARTIST)
_CHAR_ENTRY_KEYS = ("expression", "layer_id", "layer_name", "state", "proposal_sha256", "proposal_vertices_sha256",
                    "performer_sha256", "proposal_vertex_ids", "performer_pick")


@dataclass(frozen=True)
class PerformerPick:
    """What an expression's performer shape was measured from (AD-053 §21.2): the ROM take, the picked frame, the
    neutral range, whether a pair was split from one frame, and the cut (`performer.profile.BUILD`). Kept with a
    proposal, so Mirai can say that its Gollum target is out of date once another frame is picked - without the
    profile file the proposal was made from."""

    rom_sha256: str
    frame: int
    neutral: Optional[tuple] = None
    split: bool = True
    build: int = 1

    def to_dict(self) -> dict:
        return {"rom_sha256": self.rom_sha256, "frame": int(self.frame),
                "neutral": None if self.neutral is None else [int(v) for v in self.neutral], "split": bool(self.split),
                "build": int(self.build)}

    @staticmethod
    def from_dict(raw) -> Optional["PerformerPick"]:
        """None for a missing or unreadable block: the entry then falls back to `performer_sha256`."""
        try:
            neutral = raw.get("neutral")
            return PerformerPick(str(raw["rom_sha256"]), int(raw["frame"]),
                                 None if neutral is None else (int(neutral[0]), int(neutral[1])),
                                 bool(raw.get("split", True)), int(raw.get("build", 1)))
        except (AttributeError, KeyError, TypeError, ValueError, IndexError):
            return None


@dataclass(frozen=True)
class CharacterSetEntry:
    """One ARKit expression bound to a Gollum target (AD-053 §5.3): `layer_id` / `layer_name` name the target (a
    morph point layer of the head the sidecar names by object index, AD-051 §8.1); `layer_name` is the check value.
    `proposal_sha256` / `proposal_vertices_sha256` / `performer_sha256` are None for an `artist` entry with no
    proposal (an existing target bound by hand). `proposal_vertex_ids` are the VertexIds `proposal_vertices_sha256`
    was last computed over (frozen at (re-)proposal time) - needed to tell "only gained vertices" (a Loop Insert)
    from an edit once the target has grown; an implementation detail, not in the AD's illustrative JSON."""

    expression: str
    layer_id: int
    layer_name: str
    state: str = PROPOSED
    proposal_sha256: Optional[str] = None
    proposal_vertices_sha256: Optional[str] = None
    performer_sha256: Optional[str] = None
    proposal_vertex_ids: tuple = ()
    extra: str = "{}"
    performer_pick: Optional[PerformerPick] = None

    def __post_init__(self) -> None:
        if not isinstance(self.expression, str) or not self.expression:
            raise ProfileError("character_set: Ausdruck ohne Namen")
        if self.state not in CHARACTER_STATES:
            raise ProfileError(f"character_set {self.expression}: unbekannter Zustand {self.state!r}")

    @property
    def has_proposal(self) -> bool:
        return self.proposal_sha256 is not None

    def to_dict(self) -> dict:
        out = json.loads(self.extra)
        out.update({
            "expression": self.expression, "layer_id": int(self.layer_id), "layer_name": self.layer_name,
            "state": self.state, "proposal_sha256": self.proposal_sha256,
            "proposal_vertices_sha256": self.proposal_vertices_sha256, "performer_sha256": self.performer_sha256,
        })
        if self.proposal_vertex_ids:
            out["proposal_vertex_ids"] = [int(v) for v in self.proposal_vertex_ids]
        if self.performer_pick is not None:
            out["performer_pick"] = self.performer_pick.to_dict()
        return out

    @staticmethod
    def from_dict(raw) -> "CharacterSetEntry":
        if not isinstance(raw, dict):
            raise ProfileError("character_set: Eintrag ist kein Objekt")
        expression = raw.get("expression")
        if not isinstance(expression, str) or not expression:
            raise ProfileError("character_set: expression fehlt")
        state = raw.get("state", PROPOSED)
        if state not in CHARACTER_STATES:
            raise ProfileError(f"character_set {expression}: unbekannter Zustand {state!r}")
        vids = raw.get("proposal_vertex_ids") or []
        if not isinstance(vids, list):
            raise ProfileError(f"character_set {expression}: proposal_vertex_ids ist keine Liste")
        extra = {k: v for k, v in raw.items() if k not in _CHAR_ENTRY_KEYS}
        return CharacterSetEntry(
            expression=expression, layer_id=_int(raw.get("layer_id"), "character_set.layer_id"),
            layer_name=str(raw.get("layer_name", "")), state=state,
            proposal_sha256=raw.get("proposal_sha256"), proposal_vertices_sha256=raw.get("proposal_vertices_sha256"),
            performer_sha256=raw.get("performer_sha256"),
            proposal_vertex_ids=tuple(_int(v, "character_set.proposal_vertex_ids") for v in vids),
            extra=json.dumps(extra, sort_keys=True),
            performer_pick=PerformerPick.from_dict(raw.get("performer_pick")))


@dataclass(frozen=True)
class CharacterSet:
    """The sidecar's ``character_set`` block (AD-053 §5.3): additive, beside ``intent`` / ``algorithm`` / ``derived``
    - but part of the immutable `FaceMapping` value, so the existing `FaceMappingCommand` (which swaps only
    ``document.mapping``) covers it; no second command (DEVCHAT-001 SO-4.1). Never enters `inputs_sha256` (it names
    targets, it does not feed the correspondence build)."""

    vocabulary: str = ""
    entries: tuple = ()  # (CharacterSetEntry, ...) sorted by expression, unique

    def __post_init__(self) -> None:
        names = set()
        for e in self.entries:
            if e.expression in names:
                raise ProfileError(f"character_set: Ausdruck {e.expression!r} doppelt")
            names.add(e.expression)

    @property
    def is_empty(self) -> bool:
        return not self.entries and not self.vocabulary

    def entry(self, expression: str) -> Optional[CharacterSetEntry]:
        for e in self.entries:
            if e.expression == expression:
                return e
        return None

    def by_layer(self, layer_id) -> tuple:
        """Every entry bound to `layer_id` (usually zero or one)."""
        return tuple(e for e in self.entries if e.layer_id == int(layer_id))

    def with_entry(self, entry: CharacterSetEntry) -> "CharacterSet":
        """`entry` replaces any entry of the same expression (added when there is none)."""
        kept = tuple(e for e in self.entries if e.expression != entry.expression)
        return replace(self, entries=tuple(sorted((*kept, entry), key=lambda e: e.expression)))

    def without(self, expression: str) -> "CharacterSet":
        return replace(self, entries=tuple(e for e in self.entries if e.expression != expression))

    def to_dict(self) -> Optional[dict]:
        if self.is_empty:
            return None
        return {"vocabulary": self.vocabulary, "entries": [e.to_dict() for e in self.entries]}

    @staticmethod
    def from_dict(raw) -> "CharacterSet":
        if raw is None:
            return CharacterSet()
        if not isinstance(raw, dict):
            raise ProfileError("character_set ist kein Objekt")
        entries = raw.get("entries")
        if not isinstance(entries, list):
            raise ProfileError("character_set.entries fehlt")
        return CharacterSet(str(raw.get("vocabulary", "")), tuple(CharacterSetEntry.from_dict(e) for e in entries))


def check_region_invariants(regions: RegionIntent) -> None:
    """AD-052 §4's invariants (tests): names known, gains finite and in range (`__post_init__`); linked sides equal."""
    if regions.raw is not None or not regions.link_sides:
        return
    for name in REGION_NAMES:
        if name.endswith("_R"):
            left = region_partner(name)
            if regions.gain(name) != regions.gain(left) or regions.locked(name) != regions.locked(left):
                raise AssertionError(f"{name} / {left} differ while linked")


_INTENT_KEYS = ("next_id", "correspondences", "global", "regions")


@dataclass(frozen=True)
class FaceMapping:
    """The profile's ``intent`` (module docstring). `object_id` is the runtime ObjectId of the head (never written to
    a file, AD-051 §8.1)."""

    correspondences: tuple = ()
    next_id: int = 1
    strength: float = 1.0
    jaw_mapping: tuple = (("mode", "same_angle"),)
    object_id: object = None
    scheme: str = SCHEME
    groups_version: int = GROUPS_VERSION
    extra: str = "{}"
    regions: RegionIntent = RegionIntent()
    #: AD-053 §5.3: the Gollum character set, a sidecar sibling of ``intent`` (not part of `intent_dict`, never in
    #: `inputs_sha256`); read and written beside the sidecar's other top-level keys (`face_mapping_files`)
    character_set: CharacterSet = CharacterSet()

    def __post_init__(self) -> None:
        ids, names = set(), set()
        for c in self.correspondences:
            if c.id in ids:
                raise ProfileError(f"Zuordnungs-Nummer {c.id} doppelt")
            if c.name in names:
                raise ProfileError(f"Zuordnungs-Name {c.name!r} doppelt")
            if c.id >= self.next_id or c.id < 1:
                raise ProfileError(f"Zuordnungs-Nummer {c.id} außerhalb 1…{self.next_id - 1}")
            ids.add(c.id)
            names.add(c.name)
        if not 0.0 <= self.strength <= 1.5:
            raise ProfileError(f"Stärke {self.strength} außerhalb 0…1,5")

    # -- reading ---------------------------------------------------------------------------------------------------

    def entry(self, cid: int) -> Optional[Correspondence]:
        for c in self.correspondences:
            if c.id == cid:
                return c
        return None

    def by_name(self, name: str) -> Optional[Correspondence]:
        for c in self.correspondences:
            if c.name == name:
                return c
        return None

    def partner(self, cid: int) -> Optional[Correspondence]:
        c = self.entry(cid)
        other = None if c is None else pair_name(c.name)
        return None if other is None else self.by_name(other)

    @property
    def jaw_max_deg(self) -> Optional[float]:
        mapping = dict(self.jaw_mapping)
        return float(mapping["deg"]) if mapping.get("mode") == "max_deg" and "deg" in mapping else None

    # -- new values (never mutated) ---------------------------------------------------------------------------------

    def with_entry(self, entry: Correspondence) -> "FaceMapping":
        """`entry` replaces the entry with its id."""
        if self.entry(entry.id) is None:
            raise KeyError(entry.id)
        return replace(self, correspondences=tuple(entry if c.id == entry.id else c for c in self.correspondences))

    def with_entries(self, entries: Iterable[Correspondence]) -> "FaceMapping":
        by_id = {e.id: e for e in entries}
        return replace(self, correspondences=tuple(by_id.get(c.id, c) for c in self.correspondences))

    def added(self, name: str, source: SourceRef, target: Optional[TargetAnchor], origin: str = ARTIST,
              kind: str = POINT, rule: Optional[str] = None) -> tuple["FaceMapping", Correspondence]:
        """A new entry with the next id (ids only grow)."""
        group = group_of(source.index) if source.kind == LANDMARK else NONE_GROUP
        entry = Correspondence(self.next_id, name, source, group, kind, target, origin, True, None, rule)
        return replace(self, correspondences=self.correspondences + (entry,), next_id=self.next_id + 1), entry

    def removed(self, cid: int) -> "FaceMapping":
        return replace(self, correspondences=tuple(c for c in self.correspondences if c.id != cid))

    def free_name(self, base: str) -> str:
        names = {c.name for c in self.correspondences}
        if base not in names:
            return base
        k = 2
        while f"{base} ({k})" in names:
            k += 1
        return f"{base} ({k})"

    # -- the profile block -------------------------------------------------------------------------------------------

    def intent_dict(self) -> dict:
        out = json.loads(self.extra)
        out.update({
            "next_id": self.next_id,
            "correspondences": [c.to_dict() for c in self.correspondences],
            "global": {"strength": self.strength, "jaw_mapping": dict(self.jaw_mapping)},
        })
        if not self.regions.is_default:
            out["regions"] = self.regions.to_dict()
        return out

    def with_regions(self, regions: RegionIntent) -> "FaceMapping":
        return replace(self, regions=regions)

    def with_character_set(self, character_set: CharacterSet) -> "FaceMapping":
        return replace(self, character_set=character_set)

    @staticmethod
    def from_intent(raw, object_id=None) -> "FaceMapping":
        if not isinstance(raw, dict):
            raise ProfileError("intent fehlt")
        entries = raw.get("correspondences")
        if not isinstance(entries, list):
            raise ProfileError("intent.correspondences fehlt")
        glob = raw.get("global", {}) or {}
        if not isinstance(glob, dict):
            raise ProfileError("intent.global ist kein Objekt")
        jaw = glob.get("jaw_mapping", {"mode": "same_angle"})
        if not isinstance(jaw, dict) or jaw.get("mode") not in ("same_angle", "max_deg"):
            raise ProfileError(f"unbekannte Kiefer-Zuordnung {jaw!r}")
        if jaw.get("mode") == "max_deg":
            _finite(jaw.get("deg"), "jaw_mapping.deg")
        extra = {k: v for k, v in raw.items() if k not in _INTENT_KEYS}
        return FaceMapping(
            correspondences=tuple(Correspondence.from_dict(e) for e in entries),
            next_id=_int(raw.get("next_id"), "next_id"),
            strength=_finite(glob.get("strength", 1.0), "strength"),
            jaw_mapping=tuple(sorted(jaw.items())), object_id=object_id, extra=json.dumps(extra, sort_keys=True),
            regions=RegionIntent.from_dict(raw.get("regions")))


def from_proposal(rows_vid: dict, rest_of: dict, object_id=None) -> FaceMapping:
    """A new mapping from the proposer: one ``auto`` entry per rule marker (MARKERS order), anchored at its vertex;
    a rule without a result is a "missing" proposal (no anchor). `rows_vid`: rule -> VertexId (int); `rest_of`:
    VertexId -> rest position."""
    mapping = FaceMapping(object_id=object_id)
    for rule, lm, name, kind in MARKERS:
        vid = rows_vid.get(rule)
        target = None if vid is None else TargetAnchor(((int(vid), 1.0),), tuple(float(x) for x in rest_of[vid]))
        mapping, _ = mapping.added(name, SourceRef.landmark(lm), target, AUTO, kind, rule)
    return mapping


def check_invariants(mapping: FaceMapping) -> None:
    """AD-051 §4's invariants (tests): unique ids and names (`__post_init__`), auto entries carry a rule, a stored
    confirmation is either None or the entry's current pair, weights valid (`TargetAnchor`)."""
    for c in mapping.correspondences:
        if c.origin == AUTO and c.rule is None:
            raise AssertionError(f"{c.name}: auto without a rule")
        if c.confirmation is not None and not c.confirmed:
            raise AssertionError(f"{c.name}: a stale confirmation")


# -- fingerprints (design §7.2) -----------------------------------------------------------------------------------------


def _sha(payload) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def topology_sha256(mesh) -> str:
    """The live VertexIds and each face's vertex-id cycle (faces by id)."""
    vids = sorted(int(v) for v in mesh.all_vertex_ids())
    faces = sorted((int(f), [int(v) for v in mesh.face_vertices(f)]) for f in mesh.all_face_ids())
    return _sha({"v": vids, "f": faces})


def rest_sha256(mesh) -> str:
    """The base cage's rest positions, quantised to 1e-6 (VertexId order)."""
    rows = []
    for v in sorted(mesh.all_vertex_ids(), key=int):
        p = mesh.vertex_position(v)
        rows.append([int(v)] + [int(round(c * 1e6)) for c in p])
    return _sha(rows)


def rig_sha256(jaw_open_deg, jaw_curve, lid_controls_text: str, eyes) -> str:
    """The jaw open pose and curve, the lid controls (as text), the eye centres and radii the jaw split and the eye guard
    use."""
    return _sha({"jaw": None if jaw_open_deg is None else round(float(jaw_open_deg), 9),
                 "curve": None if jaw_curve is None else round(float(jaw_curve), 9),
                 "lids": lid_controls_text,
                 "eyes": [[n, [round(float(x), 9) for x in c], round(float(r), 9)] for n, c, r in eyes]})


def inputs_sha256(mapping: FaceMapping, algorithm: dict, fingerprints: dict, canonical_sha256: str) -> str:
    """design §7.2: the intent without display names + the algorithm + the target fingerprints + the canonical face."""
    intent = mapping.intent_dict()
    intent.pop("regions", None)  # AD-052 §4: gains, locks and corrections act after the transfer
    for c in intent["correspondences"]:
        c.pop("name", None)
    return _sha({"intent": intent, "algorithm": algorithm, "target": fingerprints, "canonical": canonical_sha256})
