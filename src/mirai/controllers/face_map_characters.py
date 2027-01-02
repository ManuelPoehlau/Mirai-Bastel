"""The character set of the Face Mapping room (AD-053 §5.3, §13 slice 2, §21): which Gollum target belongs to which
performer expression, the proposals from the performer profile, and the take as a preview on Gollum. The half of
`face_map_room.FaceMapRoom` that is about targets, not anchors; texts and thresholds `PROVISIONAL`.

- **The profile** is the performer room's as it is now (`current_profile`); a file loaded here counts until the
  performer room's profile changes again. The capture import asks the same method, so proposals and curves always come
  from one profile.
- **Out of date** (`outdated_targets`, §21.2): a proposal remembers what it was measured from (`PerformerPick`); once
  another frame is picked, its row says so, and „Neu holen“ (or the one button for all) fetches the new shape.
- **Only a proposal nobody worked on is written over** (§21.3). A target that is kept, was sculpted or was bound by
  hand stays as it is: „Neu holen“ makes a new target and binds that one.
- A target renamed in the Morph panel stays bound (`rename_command` joins the rename's Undo step); one renamed by
  other means shows „umbenannt“ and is connected again with one click (`reconnect_character`).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

import numpy as np

from .. import character_propose as cp
from .. import face_mapping as fm
from .. import face_mapping_files as fmf
from ..morph_targets import MAX_TARGETS, morph_target_ids
from ..performer import solver as perf_solver

#: row status besides `character_propose`'s three: the target is gone / has another name than when it was bound
DEAD, RENAMED = "dead", "renamed"


class FaceMappingCommand:
    """One mapping edit as a History entry: the document's value before / after (immutable `FaceMapping`s, AD-051
    §7). `changed` (the room's `after_history`) is called by the app after every Undo / Redo, not from here."""

    def __init__(self, document: fmf.FaceMapDocument, before, after, description: str) -> None:
        self.document = document
        self.before = before
        self.after = after
        self.description = description

    def undo(self) -> None:
        self.document.mapping = self.before
        self.document.dirty = True

    def redo(self) -> None:
        self.document.mapping = self.after
        self.document.dirty = True


@dataclass(frozen=True)
class CharacterFrame:
    """One take frame on Gollum (P-12): the targets' mix in rest space, the jaw, the lids and the gaze."""

    offsets: np.ndarray  # (V, 3), `TargetArrays` order
    jaw_percent: int
    lids: dict  # {lid slot: percent}
    gaze: Optional[tuple]  # (yaw, pitch) in degrees, None = the take has none
    weights: dict  # {LayerId: percent} of the mixed targets (what a combination corrective reads)


def _ausdruecke(n: int) -> str:
    return f"{n} {'Ausdruck' if n == 1 else 'Ausdrücke'}"


class CharacterSetRoom:
    """The character-set half of `FaceMapRoom` (module docstring); state in `_init_characters`."""

    def _init_characters(self) -> None:
        self.performer_profile = None  # a profile file loaded here (`current_profile` decides), None = none
        self.performer_profile_path = None
        self.performer_profile_error: Optional[str] = None
        self._live_at_load = None  # the performer room's profile when that file was loaded
        self.character_preview = False  # P-12: a session-only preview on Gollum, never saved
        self._character_preview_frame: Optional[tuple] = None
        self._solver = None
        self._solver_key: Optional[tuple] = None
        self._frame_key: Optional[tuple] = None
        self._frame_fit: Optional[tuple] = None  # (weights, jaw angle)
        self._offsets_version: Optional[int] = None  # `_offsets` {target: (rows, offsets)} read at this version
        self._offsets: dict = {}
        self._controls_of: Optional[tuple] = None  # (asset, rig, lid range) `_controls` was planned for
        self._controls: Optional[tuple] = None  # (fps, `importer.Plan`)
        #: `character_rows()` classifies every entry by hashing its layer's values - too costly to redo on every
        #: GUI frame (`gui.face_map_model.state` polls it for drawing). Bumped by `_changed()` / `enter()` (mesh or
        #: mapping may differ); the profile object is the key's other half (which names are picked).
        self._character_version = 0
        self._character_rows_cache_key: Optional[tuple] = None
        self._character_rows_cache: tuple = ()
        self._outdated_key: Optional[tuple] = None  # (character set, profile)
        self._outdated: dict = {}
        self._sha_of: tuple = (None, "")  # (profile, its content hash)

    def _reset_characters(self) -> None:
        """The room opens: no preview, the rows read anew."""
        self.character_preview = False
        self._character_preview_frame = None
        self._character_version += 1

    # -- the profile ------------------------------------------------------------------------------------------------

    def current_profile(self):
        """The performer profile everything here (and the capture import) works with, None = none: the performer
        room's, or the file loaded here since that one last changed."""
        live = self.host.live_profile()
        if live is not None and not live.picked():
            live = None  # a movement take that has no picked expression yet
        if self.performer_profile is not None and (live is None or live is self._live_at_load):
            return self.performer_profile
        return live

    def profile_sha256(self, profile) -> str:
        if self._sha_of[0] is not profile:
            self._sha_of = (profile, "" if profile is None else profile.content_sha256)
        return self._sha_of[1]

    def load_performer_profile(self, path) -> bool:
        """A performer profile file for the proposals and the Gollum preview (session state, like the Test-Aufnahme
        - not part of the document)."""
        from ..performer import profile as pf

        try:
            profile = pf.load(path)
        except pf.ProfileError as exc:
            self.performer_profile_error = str(exc)
            self.services.status(str(exc))
            return False
        self.performer_profile = profile
        self.performer_profile_path = Path(path)
        self.performer_profile_error = None
        self._live_at_load = self.host.live_profile()
        self.services.status(
            f"Darsteller-Profil geladen: {profile.display_name or Path(path).name} ({len(profile.picked())} Ausdrücke)"
        )
        return True

    # -- the rows ---------------------------------------------------------------------------------------------------

    def character_rows(self) -> tuple:
        """One row per performer expression that is picked or already bound: `(expression, picked, entry, status)`;
        `status` is `character_propose.UNTOUCHED` / `.TOPOLOGY_ONLY` / `.EDITED`, `DEAD` (the target is gone),
        `RENAMED` or None (no entry, nothing to compare). `classify()` hashes a layer's values, so this is cached
        across the GUI's per-frame polling (`gui.face_map_model.state`) and only recomputed when `_character_version`
        moves (a real mesh/mapping change) or the profile is another one - Manu 2026-12-28, the batch proposal made
        the panel crawl."""
        profile = self.current_profile()
        old = self._character_rows_cache_key
        if old is not None and old[0] == self._character_version and old[1] is profile:
            return self._character_rows_cache
        from ..performer.vocabulary import NAMES

        mapping = self.mapping
        character_set = fm.CharacterSet() if mapping is None else mapping.character_set
        picked = set(() if profile is None else profile.picked())
        mesh = self.head.mesh if self.head is not None else None
        rows = []
        for name in NAMES:
            entry = character_set.entry(name)
            if entry is None and name not in picked:
                continue
            rows.append((name, name in picked, entry, None if entry is None else self._status(mesh, entry)))
        self._character_rows_cache_key = (self._character_version, profile)
        self._character_rows_cache = tuple(rows)
        return self._character_rows_cache

    @staticmethod
    def _status(mesh, entry) -> str:
        lid = _live_target(mesh, entry.layer_id)
        if lid is None:
            return DEAD
        if mesh.point_layer_info(lid).name != entry.layer_name:
            return RENAMED
        return cp.classify(mesh, entry.layer_id, entry)

    def outdated_targets(self) -> dict:
        """{expression: why its proposal no longer fits the performer profile} (`character_propose.outdated`, German).
        Works while the room is closed too: the hints in „Darsteller“ and „Aufnahme“ read it."""
        mapping, profile = self.mapping, self.current_profile()
        if mapping is None or profile is None:
            return {}
        old = self._outdated_key
        if old is None or old[0] is not mapping.character_set or old[1] is not profile:
            sha = self.profile_sha256(profile)
            found = {e.expression: cp.outdated(e, profile, sha) for e in mapping.character_set.entries}
            self._outdated = {name: why for name, why in found.items() if why is not None}
            self._outdated_key = (mapping.character_set, profile)
        return self._outdated

    def refreshable(self) -> tuple:
        """The out-of-date targets that may be fetched again without asking: proposals, neither kept nor bound by
        hand (one that was sculpted meanwhile is found and protected by the run itself)."""
        if not self.outdated_targets():
            return ()
        character_set = self.mapping.character_set
        return tuple(n for n in self._outdated if character_set.entry(n).state == fm.PROPOSED)

    # -- proposals ----------------------------------------------------------------------------------------------------

    @staticmethod
    def _free_layer_name(mesh, base: str) -> str:
        taken = {mesh.point_layer_info(x).name for x in mesh.point_layer_ids()}
        if base not in taken:
            return base
        k = 2
        while f"{base} ({k})" in taken:
            k += 1
        return f"{base} ({k})"

    @staticmethod
    def _free_to_overwrite(mesh, entry) -> bool:
        """A living target nobody worked on: still a proposal, and its points as proposed (§21.3)."""
        return (entry is not None and entry.state == fm.PROPOSED and _live_target(mesh, entry.layer_id) is not None
                and cp.classify(mesh, entry.layer_id, entry) != cp.EDITED)

    def _apply_character_proposals(self, proposals: dict, description: str) -> bool:
        """Writes `proposals` (name -> `character_propose.Proposal`) into the target of an untouched proposal, else as
        a new point layer, each with a fresh ``proposed`` `CharacterSetEntry` - one Undo step (the layer writes and
        one `FaceMappingCommand`, AD-053 §5.3: "one `CompositeCommand`")."""
        from core import PointLayerInfo
        from core.ids import LayerId, VertexId

        from ..performer.vocabulary import VOCABULARY_ID
        from ..scene_objects import CompositeCommand

        services = self.services
        mapping = self.mapping
        profile = self.current_profile()
        character_set = mapping.character_set
        if not character_set.vocabulary:
            character_set = replace(character_set, vocabulary=VOCABULARY_ID)
        performer_sha = self.profile_sha256(profile) or None
        mesh = services.scene.mesh
        new = [n for n in proposals if not self._free_to_overwrite(mesh, character_set.entry(n))]
        if len(morph_target_ids(mesh)) + len(new) > MAX_TARGETS:
            services.status(f"{description}: dafür fehlen Plätze, der Kopf kann höchstens {MAX_TARGETS} Morph-Ziele "
                            "haben")
            return False
        companion = FaceMappingCommand(self.document, mapping, None, description)
        # AD-053 SO-1.5: the capture's expression channels of the names bound here are converted in the same step
        bundle = CompositeCommand([companion], description)
        head_id = mapping.object_id if mapping.object_id is not None else (None if self.head is None else self.head.id)

        def mutate(m):
            result = character_set
            bound = {}
            for name, proposal in proposals.items():
                if name in new:
                    lid = m.add_point_layer(PointLayerInfo(self._free_layer_name(m, name)))
                else:
                    lid = LayerId(int(character_set.entry(name).layer_id))
                    for vid, _value in cp.layer_rows(m, lid):  # nothing of the shape before stays mixed in
                        if vid not in proposal.offsets:
                            m.set_layer_value(lid, VertexId(vid), (0.0, 0.0, 0.0))
                for vid, offset in proposal.offsets.items():
                    m.set_layer_value(lid, VertexId(vid), offset)
                vertex_ids = proposal.vertex_ids()
                rows = [(v, proposal.offsets[v]) for v in vertex_ids]
                entry = fm.CharacterSetEntry(
                    name, int(lid), m.point_layer_info(lid).name, fm.PROPOSED, proposal.content_sha256(),
                    cp.offsets_sha256(rows), performer_sha, vertex_ids, performer_pick=cp.pick_of(profile, name))
                result = result.with_entry(entry)
                bound[name] = lid
            companion.after = mapping.with_character_set(result)
            converted = self.host.capture_binding(head_id, bound)
            if converted is not None:
                bundle.commands.append(converted)
            return None

        done = services.mesh_transaction(description, mutate, moved_of=lambda _: set(), companion=bundle)
        if done.changed:
            self._changed()
            if len(bundle.commands) > 1:
                self.host.capture_changed()
        return done.changed

    def _proposals(self, profile, names: tuple) -> dict:
        mapping = self.mapping
        f, hold = self.region_field() or (None, None)
        return cp.propose(self.derived, self.target, profile, mapping.jaw_max_deg, mapping.strength, f, hold,
                          names=names)

    def propose_character_set(self, names: Optional[tuple] = None) -> bool:
        """„Vorschläge für alle Ausdrücke“: batch-proposes Gollum targets from the performer profile through the
        current Face Mapping (`character_propose.propose`, the live preview's own pipeline). A `kept` / `artist` entry
        is never touched; a `proposed` entry whose layer drifted without protection is promoted to `artist` (never
        overwritten); one still awaiting its „nur Topologie geändert“ confirmation is left for that action, unless
        its shape is out of date anyway. Default `names`: every expression the profile has picked."""
        services = self.services
        label = "Vorschläge (Gesicht zuordnen)"
        profile = self.current_profile()
        mapping = self.mapping
        if profile is None:
            services.status(f"{label}: erst ein Darsteller-Profil laden")
            return False
        if mapping is None or self.derived is None or self.target is None:
            services.status(f"{label}: erst einen vollständigen Aufbau abwarten")
            return False
        picked = profile.picked()
        names = picked if names is None else tuple(n for n in names if n in picked)
        if not names:
            services.status(f"{label}: das Profil hat noch keinen gewählten Ausdruck")
            return False
        mesh = services.scene.mesh
        outdated = self.outdated_targets()
        build_names, promote = [], []
        for name in names:
            entry = mapping.character_set.entry(name)
            if entry is not None and entry.state != fm.PROPOSED:
                continue  # kept / artist: never touched by a batch run
            if entry is None or _live_target(mesh, entry.layer_id) is None:
                build_names.append(name)
                continue
            status = cp.classify(mesh, entry.layer_id, entry)
            if status == cp.EDITED:
                promote.append(entry)
            elif status == cp.UNTOUCHED or name in outdated:
                build_names.append(name)
            # TOPOLOGY_ONLY: its own action first ("nur Topologie geändert")
        if not build_names and not promote:
            services.status(f"{label}: nichts zu tun (geschützt oder „nur Topologie geändert“ wartet)")
            return False
        proposals = self._proposals(profile, tuple(build_names))
        if promote:
            character_set = mapping.character_set
            for entry in promote:
                character_set = character_set.with_entry(replace(entry, state=fm.CHAR_ARTIST))
            self._push(mapping.with_character_set(character_set),
                       f"{label}: {len(promote)} bearbeitet - geschützt", before=mapping)
        if not proposals:
            services.status(f"{label}: {len(promote)} bearbeitete Ziele geschützt, sonst nichts zu tun")
            return True
        done = self._apply_character_proposals(proposals, f"{label} ({_ausdruecke(len(proposals))})")
        if done:
            note = f" · {len(promote)} bearbeitete Ziele geschützt" if promote else ""
            services.status(f"{label}: {_ausdruecke(len(proposals))} vorgeschlagen{note} (Strg+Z nimmt es zurück)")
        return done or bool(promote)

    def apply_character_proposal(self, name: str) -> bool:
        """„Neu holen“: a fresh proposal for exactly `name`. An untouched proposal is written over in place; a target
        that is kept, sculpted or bound by hand stays, and the new shape becomes a target of its own (§21.3)."""
        from ..performer.vocabulary import german

        services = self.services
        label = f"Neu holen ({german(name)})"
        profile = self.current_profile()
        mapping = self.mapping
        if profile is None or mapping is None or self.derived is None or self.target is None:
            services.status(f"{label}: Darsteller-Profil und ein vollständiger Aufbau nötig")
            return False
        if name not in profile.picked():
            services.status(f"{label}: im Profil nicht gewählt")
            return False
        mesh = services.scene.mesh
        old = mapping.character_set.entry(name)
        spared = None if old is None or self._free_to_overwrite(mesh, old) else _live_target(mesh, old.layer_id)
        done = self._apply_character_proposals(self._proposals(profile, (name,)), label)
        if done:
            entry = self.mapping.character_set.entry(name)
            note = "" if spared is None else f", ›{mesh.point_layer_info(spared).name}‹ bleibt, wie es ist"
            services.status(f"{label}: Form im Ziel ›{entry.layer_name}‹{note} (Strg+Z nimmt es zurück)")
        return done

    # -- one target -------------------------------------------------------------------------------------------------

    def keep_character(self, name: str) -> bool:
        """„Behalten“: a `proposed` entry becomes `kept` - protected like `artist`, one Undo step, no mesh change."""
        mapping = self.mapping
        if mapping is None:
            return False
        entry = mapping.character_set.entry(name)
        if entry is None or entry.state != fm.PROPOSED:
            return False
        after = mapping.with_character_set(mapping.character_set.with_entry(replace(entry, state=fm.KEPT)))
        done = self._push(after, f"Charakter-Ziel {name!r} behalten")
        if done:
            self.services.status(f"{name!r}: behalten (geschützt, Strg+Z nimmt es zurück)")
        return done

    def bind_existing_character(self, name: str, layer_id) -> bool:
        """An existing Gollum target bound by hand - `artist`, no proposal (AD-053 §5.3); the capture's curve of the
        expression moves to it. A morph target only (the „Skin“ weights are a point layer too). No mesh change, one
        Undo step."""
        mesh = self.head.mesh if self.head is not None else None
        lid = _live_target(mesh, layer_id)
        if lid is None or self.mapping is None:
            return False
        target = mesh.point_layer_info(lid).name
        entry = fm.CharacterSetEntry(name, int(lid), target, fm.CHAR_ARTIST)
        return self._rebind(name, entry, f"Charakter-Ziel {name!r}: {target!r} zugewiesen",
                            f"{name!r}: {target!r} zugewiesen")

    def reconnect_character(self, name: str) -> bool:
        """„Wieder verbinden“: the bound target was renamed outside the Morph panel - the entry takes its name of now
        and keeps everything else (state, proposal)."""
        mesh = self.head.mesh if self.head is not None else None
        entry = None if self.mapping is None else self.mapping.character_set.entry(name)
        lid = None if entry is None else _live_target(mesh, entry.layer_id)
        if lid is None:
            return False
        target = mesh.point_layer_info(lid).name
        return self._rebind(name, replace(entry, layer_name=target), f"Charakter-Ziel {name!r}: {target!r} verbunden",
                            f"{name!r}: wieder mit {target!r} verbunden")

    def unbind_character(self, name: str) -> bool:
        """„Verbindung lösen“: the expression has no Gollum target any more; the target itself stays on the mesh, and
        the capture's curve waits for the next one. One Undo step."""
        if self.mapping is None or self.mapping.character_set.entry(name) is None:
            return False
        return self._rebind(name, None, f"Charakter-Ziel {name!r}: Verbindung gelöst",
                            f"{name!r}: Verbindung gelöst, das Morph-Ziel bleibt")

    def _rebind(self, name: str, entry, description: str, status: str) -> bool:
        from core.ids import LayerId

        mapping = self.mapping
        character_set = mapping.character_set
        character_set = character_set.without(name) if entry is None else character_set.with_entry(entry)
        companion = self.host.capture_binding(
            self.head.id if mapping.object_id is None else mapping.object_id,
            {name: None if entry is None else LayerId(int(entry.layer_id))})
        done = self._push(mapping.with_character_set(character_set), description, companion=companion)
        if done:
            self.services.status(f"{status} (Strg+Z nimmt es zurück)")
        return done

    def rename_command(self, object_id, layer_id, new: str):
        """A not yet applied command that lets the entries bound to a target follow its new name - for the rename's own
        Undo step (`MorphController.rename_target`); None = nothing is bound to it."""
        mapping = self.mapping
        if mapping is None or mapping.object_id != object_id:
            return None
        character_set = mapping.character_set
        mesh = self.services.scene.objects[object_id].mesh
        now = mesh.point_layer_info(layer_id).name
        followers = [e for e in character_set.by_layer(layer_id) if e.layer_name == now]
        if not followers:
            return None
        for entry in followers:
            character_set = character_set.with_entry(replace(entry, layer_name=new))
        return FaceMappingCommand(self.document, mapping, mapping.with_character_set(character_set),
                                  f"Charakter-Ziel folgt dem Namen {new!r}")

    def capture_bindings(self) -> tuple:
        """`(head ObjectId or None, {expression: LayerId})` for the capture import (AD-053 §6.2): the mapping's head
        and every character-set entry whose target is still there under the name it was bound with (§5.3's
        `layer_name` check: a deleted target, or one renamed outside the Morph panel, counts as unbound, so its samples
        stay `expression`)."""
        mapping = self.mapping
        if mapping is None or mapping.object_id is None:
            return None, {}
        head = self.services.scene.objects.get(mapping.object_id)
        if head is None or head.mesh is None:
            return None, {}
        live = {int(x): x for x in morph_target_ids(head.mesh)}
        bound = {}
        for entry in mapping.character_set.entries:
            lid = live.get(int(entry.layer_id))
            if lid is not None and head.mesh.point_layer_info(lid).name == entry.layer_name:
                bound[entry.expression] = lid
        return mapping.object_id, bound

    # -- „nur Topologie geändert“ -----------------------------------------------------------------------------------

    def topology_only_names(self) -> tuple:
        """Expressions whose target only gained vertices (a Loop Insert) since the last proposal - shown as one
        group, one confirmation for all of them (AD-053 §5.3). Reads `character_rows()`'s own (cached) classification
        rather than hashing the layers again - this and `character_rows()` used to each run `classify()` once per
        entry, per GUI frame."""
        return tuple(name for name, _picked, entry, status in self.character_rows()
                     if entry is not None and entry.state == fm.PROPOSED and status == cp.TOPOLOGY_ONLY)

    def confirm_topology_only(self) -> bool:
        """The „nur Topologie geändert“ group's one action: rebases every such entry's hashes and VertexIds on the
        target as it is now (the artist's values untouched) - no mesh change, one Undo step for the whole group."""
        mapping = self.mapping
        names = self.topology_only_names()
        if mapping is None or not names:
            return False
        mesh = self.head.mesh
        character_set = mapping.character_set
        for name in names:
            entry = character_set.entry(name)
            lid = entry.layer_id
            full_hash = cp.layer_sha256(mesh, lid)
            vertex_ids = tuple(sorted(int(v) for v, _ in cp.layer_rows(mesh, lid)))
            character_set = character_set.with_entry(replace(
                entry, proposal_sha256=full_hash, proposal_vertices_sha256=full_hash, proposal_vertex_ids=vertex_ids))
        done = self._push(mapping.with_character_set(character_set),
                          f"„Nur Topologie geändert“ bestätigt ({len(names)})")
        if done:
            self.services.status(f"{len(names)} Ziel{'e' if len(names) != 1 else ''}: Topologie-Änderung bestätigt "
                                 "(Strg+Z nimmt es zurück)")
        return done

    # -- the session-only Gollum preview (P-12, decided) ---------------------------------------------------------------

    def set_character_preview(self, on: bool) -> bool:
        """P-12: „Vorschau auf Gollum“ - view state, never saved, no keys."""
        on = bool(on)
        if on == self.character_preview:
            return False
        self.character_preview = on
        self._character_preview_frame = None
        if self.session is not None:
            self._show_preview()
        return True

    def _character_tick(self) -> None:
        """Once per tick: the preview follows the take's frame and the profile."""
        if not self.character_preview:
            return
        ref = self.host.face_mesh()
        key = None if ref is None or ref.index is None else (id(ref.asset), int(ref.index), id(self.current_profile()))
        if key != self._character_preview_frame:
            self._character_preview_frame = key
            self._show_preview()

    def character_preview_result(self) -> Optional[CharacterFrame]:
        """P-12: the shown take's current frame on Gollum as the capture import would write it - the weighted mix of
        the bound targets, the jaw, the lids and the gaze (one frame, so without „Glätten“) - `None` outside the
        preview or without everything it needs. Never a mesh write, never a key, never saved (module docstring: the
        preview stage only)."""
        if not self.character_preview or self.target is None:
            return None
        profile = self.current_profile()
        ref = self.host.face_mesh()
        if self.mapping is None or profile is None or ref is None or ref.index is None:
            return None
        asset, row = ref.asset, int(ref.index)
        if not asset.face[row] or asset.matrix is None:
            return None
        _head, bound = self.capture_bindings()
        names = tuple(sorted(set(bound) & set(profile.picked())))
        weights, jaw_deg = self._fit_frame(profile, names, asset, row)
        strongest: dict = {}  # target -> weight: two expressions on one target take the stronger, as the import does
        for name, weight in zip(names, weights):
            strongest[bound[name]] = max(strongest.get(bound[name], 0.0), float(weight))
        D = np.zeros_like(self.target.V)
        for lid, weight in strongest.items():
            if weight > 0.0:
                rows, values = self._target_offsets(lid)
                D[rows] += weight * values
        lids, gaze = self._frame_controls(asset, row)
        percents = {lid: int(round(100.0 * weight)) for lid, weight in strongest.items()}
        return CharacterFrame(D, self._jaw_percent(jaw_deg), lids, gaze, percents)

    def _target_offsets(self, lid) -> tuple:
        """(rows, offsets) of one target as arrays, read from the mesh once per change (the preview plays)."""
        if self._offsets_version != self._character_version:
            self._offsets_version, self._offsets = self._character_version, {}
        if lid not in self._offsets:
            row_of = self.target.row_of()
            items = [(row_of[v], value) for v, value in cp.layer_rows(self.head.mesh, lid) if v in row_of]
            self._offsets[lid] = (np.array([r for r, _ in items], dtype=np.int64),
                                  np.array([v for _, v in items], dtype=np.float64).reshape(-1, 3))
        return self._offsets[lid]

    def _fit_frame(self, profile, names: tuple, asset, row: int) -> tuple:
        """(weights of `names`, jaw angle in degrees) of one take row."""
        from ..performer import prep

        settings = self.host.solve_settings() or perf_solver.Settings()
        solver_key = (id(profile), names, settings)
        key = (id(asset), row, solver_key)
        if self._frame_key == key:
            return self._frame_fit
        frame = prep.frame(asset.points[row], asset.matrix[row], asset.resolution, profile.depth_k, profile.neutral)
        weights = np.zeros(0)
        if names:
            if self._solver is None or self._solver_key != solver_key:
                self._solver = perf_solver.Solver(profile.neutral, profile.solve_shapes(settings.carry), names, settings)
                self._solver_key = solver_key
            fitted, _rebuilt = self._solver.fit(frame.residual[None])
            weights = fitted[0]
        self._frame_key, self._frame_fit = key, (weights, float(frame.jaw_deg))
        return self._frame_fit

    def _jaw_percent(self, jaw_deg: float) -> int:
        """The import's jaw (§6.3): the performer's opening angle as a share of Gollum's open pose."""
        from ..face_retarget.jaw import gollum_fraction
        from .face_map_room import jaw_of

        _control, open_deg = jaw_of(self.services.scene.rig)
        return int(round(100.0 * min(max(gollum_fraction(jaw_deg, open_deg), 0.0), 1.0)))

    def _frame_controls(self, asset, row: int) -> tuple:
        """({lid slot: percent}, (yaw, pitch) or None) of one take row: the import's own lid and gaze curves
        (`capture.importer.plan`), planned once per take."""
        from core.ids import BoneId

        from ..animation import channels as kinds
        from ..capture import importer, lid_range, track_csv
        from .face_map_room import eye_objects

        scene = self.services.scene
        of = self._controls_of
        lids_range = lid_range.of_profile(self.current_profile())
        if of is None or of[0] is not asset or of[1] is not scene.rig or of[2] != lids_range:
            dt = float(asset.median_dt_ms)
            fps = 1000.0 / dt if dt > 0 else 24.0
            none = np.zeros(0)
            plan = importer.plan(
                t_ms=asset.t_ms, face=asset.face, rows=none, weights=none, jaw_deg=none, names=(),
                eyes=track_csv.read(asset.path, asset.frame), rig=scene.rig, head=None, bound={},
                opts=importer.Options(fps=fps, start=0, lids=lids_range), has_eyes=bool(eye_objects(scene)))
            self._controls_of, self._controls = (asset, scene.rig, lids_range), (fps, plan)
        fps, plan = self._controls
        i = min(max(int(round(float(asset.t_ms[row]) / 1000.0 * fps)), 0), plan.frames - 1)
        lids: dict = {}
        gaze: dict = {}
        for sample in plan.samples:
            if sample.channel.kind == kinds.LID:
                eye, kind = sample.channel.ref
                lids[(BoneId(eye), kind)] = int(sample.values[i])
            elif sample.channel.kind == kinds.GAZE:
                gaze[sample.channel.ref[0]] = float(sample.values[i])
        return lids, None if kinds.YAW not in gaze else (gaze[kinds.YAW], gaze.get(kinds.PITCH, 0.0))


def _live_target(mesh, layer_id):
    """The `LayerId` of a morph target that is still on `mesh`, else None (skin weights are no morph target)."""
    if mesh is None:
        return None
    return next((x for x in morph_target_ids(mesh) if int(x) == int(layer_id)), None)
