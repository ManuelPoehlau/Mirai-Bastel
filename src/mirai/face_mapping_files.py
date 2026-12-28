"""The Face Mapping sidecar (AD-051 §8, A-2 Manu 2026-12-20): ``<scene>.facemap.json`` beside the scene file, written by
every scene save (`Application.save_scene_file`: Strg+S and Save As are the same function), read after a load.

Identity of the head (§8.1): in the file ``target.object_index`` = the head's position in the scene file's ``objects``
list written by the same save, plus ``object_name`` and ``topology_sha256`` as checks; at runtime the mapping's
`object_id` is the session's ObjectId, found after a load as ``list(scene.objects)[object_index]`` (`replace_scene`
adds the loaded objects in the file's order - the rule `view_state._capture_morph` and the likeness model points rely
on). Duplicate names do not matter (the index decides); no search by name, no guess.

Lifecycle and the failure rows (§8.2, §8.3):

- no sidecar -> no document;
- unreadable / wrong schema / malformed -> state ``unreadable``: the file is kept as it is and never overwritten by a
  save unless the artist creates a new mapping (then it is first renamed to ``<scene>.facemap.unreadable.json``, the
  only rename);
- index out of range, or neither the name nor the topology matches -> state ``refused``: the raw profile is kept in
  memory unchanged and written back unchanged on save (a load never drops the artist's work);
- topology / rest / rig / canonical face changed -> state ``review`` with the reasons (the room re-snaps and drops the
  derived data, design §7.3);
- the head deleted during the session -> written with its last resolved ``object_index``, name and fingerprints
  unchanged, so reopening the old file still finds it;
- Save As -> beside the new path; the old sidecar is left as it is (Mirai deletes no file on save).

Every write is atomic (tmp + `os.replace`); a failed write leaves the old sidecar.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import face_mapping as fm

SUFFIX = ".facemap.json"
UNREADABLE_SUFFIX = ".facemap.unreadable.json"
NEW, OK, REVIEW, REFUSED, UNREADABLE = "new", "ok", "review", "refused", "unreadable"
_TOP_KEYS = ("schema", "source", "target", "intent", "algorithm", "derived", "character_set")
FINGERPRINTS = ("topology_sha256", "rest_sha256", "rig_sha256")


def _stem(scene_path: Path) -> str:
    name = scene_path.name
    for suffix in (".mirai.json", ".json"):
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return scene_path.stem


def sidecar_path(scene_path) -> Path:
    scene_path = Path(scene_path)
    return scene_path.with_name(_stem(scene_path) + SUFFIX)


def unreadable_path(scene_path) -> Path:
    scene_path = Path(scene_path)
    return scene_path.with_name(_stem(scene_path) + UNREADABLE_SUFFIX)


@dataclass
class FaceMapDocument:
    """The session's mapping of one scene (released with the scene, like the face-mesh reference, AD-050 §5).
    `mapping` the current value (None while ``refused`` / ``unreadable``); `raw` the profile as read (its unknown keys
    are written back; ``refused`` writes it back unchanged); `binding` the last resolved ``target`` block (index, name,
    fingerprints, eye objects); `algorithm` the ``algorithm`` block; `reasons` what the load found (German);
    `cache` the in-memory derived data (never written in Phase 1)."""

    mapping: Optional[fm.FaceMapping]
    state: str
    raw: Optional[dict] = None
    binding: dict = field(default_factory=dict)
    algorithm: dict = field(default_factory=dict)
    reasons: tuple = ()
    dirty: bool = False
    source_sha256: Optional[str] = None
    cache: dict = field(default_factory=dict)
    #: the scene file the document was read from (an unreadable file is renamed there, never elsewhere)
    path: Optional[Path] = None

    @property
    def readable(self) -> bool:
        return self.state not in (REFUSED, UNREADABLE)


def read(scene_path, objects: list, fingerprints_of: Callable, canonical_sha256: str) -> Optional[FaceMapDocument]:
    """The sidecar of `scene_path` resolved against the loaded scene's `objects` (`[(ObjectId, object), ...]` in the
    file's order), None without a sidecar. `fingerprints_of(obj)` -> {topology_sha256, rest_sha256, rig_sha256}
    of an object as it is now. No maths beyond the fingerprints (the room re-snaps and re-validates on open)."""
    path = sidecar_path(scene_path)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("schema") != fm.SCHEMA:
            schema = raw.get("schema") if isinstance(raw, dict) else None
            raise fm.ProfileError(f"falsches Schema {schema!r}")
        target = raw.get("target")
        if not isinstance(target, dict):
            raise fm.ProfileError("target fehlt")
        index = target.get("object_index")
        if isinstance(index, bool) or not isinstance(index, int):
            raise fm.ProfileError("target.object_index fehlt")
        source = raw.get("source") if isinstance(raw.get("source"), dict) else {}
        if source.get("scheme", fm.SCHEME) != fm.SCHEME:
            raise fm.ProfileError(f"unbekanntes Schema der Quelle {source.get('scheme')!r}")
        mapping = fm.FaceMapping.from_intent(raw.get("intent"))
        algorithm = raw.get("algorithm") if isinstance(raw.get("algorithm"), dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, fm.ProfileError) as exc:
        return FaceMapDocument(None, UNREADABLE, reasons=(f"Zuordnung: Datei nicht lesbar ({exc})",),
                               path=Path(scene_path))
    binding = {k: target.get(k) for k in ("object_index", "object_name", "eye_objects", *FINGERPRINTS)}
    if not 0 <= index < len(objects):
        return FaceMapDocument(None, REFUSED, raw, binding, algorithm,
                               (f"Zuordnung: Objekt Nr. {index} fehlt in der Szene – unverändert behalten",),
                               path=Path(scene_path))
    oid, obj = objects[index]
    now = fingerprints_of(obj)
    same_topology = now.get("topology_sha256") == target.get("topology_sha256")
    same_name = obj.name == target.get("object_name")
    if not same_topology and not same_name:
        return FaceMapDocument(None, REFUSED, raw, binding, algorithm,
                               ("Zuordnung: Profil gehört zu einem anderen Kopf – unverändert behalten",),
                               path=Path(scene_path))
    reasons = []
    if not same_topology:
        reasons.append("Topologie geändert – Zuordnung prüfen")
    elif now.get("rest_sha256") != target.get("rest_sha256"):
        reasons.append("Form geändert – Neu anpassen nötig")
    if now.get("rig_sha256") != target.get("rig_sha256"):
        reasons.append("Rig geändert – Neu anpassen nötig")
    if source.get("canonical_sha256") not in (None, canonical_sha256):
        reasons.append("Anderes MediaPipe-Modell – Neu anpassen nötig")
    mapping = fm.FaceMapping.from_intent(raw["intent"], object_id=oid)
    mapping = mapping.with_character_set(fm.CharacterSet.from_dict(raw.get("character_set")))
    return FaceMapDocument(mapping, REVIEW if reasons else OK, raw, binding, algorithm, tuple(reasons),
                           source_sha256=source.get("canonical_sha256"), path=Path(scene_path))


def profile(document: FaceMapDocument, target_block: dict, algorithm: dict, canonical_sha256: str) -> dict:
    """The file's content for `document` (its unknown top-level keys kept)."""
    raw = document.raw or {}
    out = {k: v for k, v in raw.items() if k not in _TOP_KEYS}
    out.update({
        "schema": fm.SCHEMA,
        "source": {"scheme": fm.SCHEME, "canonical_sha256": canonical_sha256, "groups_version": fm.GROUPS_VERSION,
                   "requirements": {"neutral_frames_min": 15, "matrix": True}},
        "target": target_block,
        "intent": document.mapping.intent_dict(),
        "algorithm": algorithm,
        "derived": {},
    })
    character_set = document.mapping.character_set.to_dict()
    if character_set is not None:
        out["character_set"] = character_set
    return out


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write(scene_path, document: Optional[FaceMapDocument], object_order: list, target_block_of: Callable,
          algorithm: dict, canonical_sha256: str) -> Optional[str]:
    """Write the sidecar of `scene_path` for `document` after the scene file was written (module docstring). Returns a
    note for the status line (None = nothing to say). `object_order`: the saved file's ObjectIds in order;
    `target_block_of(index, object_id)` -> the ``target`` block of the object at that index as it is now. Raises
    `OSError` when the disk refuses (the old sidecar then stays)."""
    if document is None:
        return None
    path = sidecar_path(scene_path)
    if document.state == UNREADABLE and document.mapping is None:
        return None  # kept as it is
    if document.state == REFUSED and document.mapping is None:
        _atomic_write(path, json.dumps(document.raw, indent=1))
        return "Zuordnung unverändert gespeichert (gehört zu keinem Objekt dieser Szene)"
    mapping = document.mapping
    note = None
    if document.state == UNREADABLE and document.path is not None and Path(document.path) == Path(scene_path):
        old = sidecar_path(scene_path)
        if old.is_file():  # the only rename: a new mapping replaces an unreadable file
            os.replace(old, unreadable_path(scene_path))
            note = f"alte Zuordnung als {unreadable_path(scene_path).name} behalten"
    order = list(object_order)
    if mapping.object_id in order:
        index = order.index(mapping.object_id)
        target = target_block_of(index, mapping.object_id)
    else:  # the head was deleted: the last binding, unchanged
        target = dict(document.binding)
        note = "Zuordnung: Kopf fehlt – unverändert gespeichert"
    _atomic_write(path, json.dumps(profile(document, target, algorithm, canonical_sha256), indent=1))
    document.binding = dict(target)
    document.dirty = False
    if document.state == UNREADABLE:
        document.state = OK
    return note
