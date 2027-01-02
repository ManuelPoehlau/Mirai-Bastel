"""The performer room (AD-053 slice 1, §6.1, §10, §13): build the performer set from a range-of-motion (ROM) take, solve
any take against it and compare it side by side - tracked face left, rebuilt face right - with the performer-side
gap view. No Core, no format, no scene data: the profile is its own file in ``performers/`` (git-ignored). The scene
file only names the ROM take and the profile and keeps the picks and options (`scene_state`, AD-047 §16).

**Takes.** The room has no file loading of its own: the take it works on is the session's face-mesh reference
(AD-050, „Video und Face Mesh“), shown at the video's time. „Als Bewegungs-Aufnahme übernehmen“ makes the loaded take
the ROM take (kept while another take is loaded); frames can be picked only while the ROM take is the loaded one.
MediaPipe's scores come from the CSV beside the ``.facemesh.npz`` (`performer.scores`); three movements they do not see
are looked up in the measured motion (`performer.motion`, §21.1).

**History.** The draft (neutral range, one frame per expression, left/right split) has a **room-local history** that
ends with the room (DEVCHAT-001 SO-5.1, the Knife's isolated history, AD-017): while the room is open Ctrl+Z / Ctrl+Y
step it, never the scene. Saved on „Profil speichern“; closing with unsaved changes is refused once (the panel then
offers „Verwerfen und schließen“).

**View.** Solve settings and the gap view are view state (no Undo). The frame shown is prepared, solved and measured on
the main thread (one frame is cheap); the strip „Lücke“ over the whole take comes from one worker
(`performer.analysis`). The rebuilt face gets the frame's jaw motion back (the displacement the jaw split removed), so
it opens its mouth like the tracked one; the gap is measured on the jaw-removed frame, so both are the same number.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..capture import lid_range, track_csv
from ..performer import analysis as an
from ..performer import gap, motion, prep
from ..performer import profile as pf
from ..performer import report
from ..performer import scores as sc
from ..performer.solver import Settings, Solver
from ..performer.vocabulary import BY_KEY, INDEX, MOVEMENT_OF, MOVEMENTS, SETS

#: why a suggested frame needs a look (`PerformerRoom.doubt`)
MEASURED, UNSURE = "measured", "unsure"
OFFSET_CM = 12.0  # PROVISIONAL: each face this far from x = 0 (tracked at -x, the viewer's left)
OFFSET_RANGE = (4.0, 40.0)
HEIGHT_CM = 0.0
#: the rebuilt face's wire (violet; the tracked one keeps the face-mesh reference's orange) - `PROVISIONAL`
REBUILT_RGBA = (0.72, 0.55, 1.0, 1.0)
REBUILT_HIDDEN_RGBA = (0.72, 0.55, 1.0, 0.28)


def face_edges() -> np.ndarray:
    """(E, 2) every edge of the 468-point face tessellation once (both wires)."""
    from ..face_retarget import canonical

    _C, T = canonical.load()
    pairs = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    return np.unique(pairs, axis=0).astype(np.int32)


@dataclass
class PerformerHost:
    """What the room needs from the app (AD-027: controllers do not import each other)."""

    face_mesh: Callable[[], object]  # the session's `FaceMeshReference` or None
    seek_seconds: Callable[[float], bool]  # seek the video to a time (s); False = no video
    video_range_seconds: Callable[[], Optional[tuple[float, float]]]  # the lane's Von/Bis as times, None = whole


#: the options a scene file keeps (`PerformerRoom.set_option`)
OPTIONS = ("set_size", "bounded", "smooth", "prior", "pose", "carry", "gaps_on", "side_by_side", "offset_cm")


@dataclass(frozen=True)
class SceneState:
    """What a scene file keeps of the room (AD-047 §16): file names, frame numbers and options - never a face."""

    rom: Optional[Path]
    rom_sha256: str
    profile: Optional[Path]
    display_name: str
    draft: pf.Draft
    options: dict
    open: bool


@dataclass(frozen=True)
class FrameView:
    """The frame shown (session only)."""

    row: int
    tracked: np.ndarray  # (468, 3) world
    rebuilt: np.ndarray  # (468, 3) world
    weights: dict  # name -> weight of the active names
    gaps: np.ndarray  # (21,)
    point_bins: np.ndarray  # (468,)
    jaw_deg: float
    errors_cm: np.ndarray  # (21,) rms distance tracked ↔ rebuilt per region


class PerformerRoom:
    def __init__(self, services, host: PerformerHost) -> None:
        self.services = services
        self.host = host
        self.open = False
        # the ROM take
        self.rom = None  # FaceMeshAsset
        self.rom_sha256 = ""
        self.rom_scores: Optional[np.ndarray] = None
        # the draft and its room-local history
        self.draft = pf.Draft()
        self._history: list[pf.Draft] = [self.draft]
        self._at = 0
        self._saved: Optional[pf.Draft] = self.draft
        self._close_asked = False
        self.selected: Optional[str] = None  # movement key
        # the profile (built from the draft, or loaded)
        self.profile: Optional[pf.PerformerProfile] = None
        self._lids_of: Optional[tuple] = None  # (what it was measured on, the lid range or None)
        self.profile_error: Optional[str] = None
        self.loaded_profile: Optional[pf.PerformerProfile] = None  # what „Profil laden“ read (meta kept on save)
        self.display_name = ""
        self.saved_path: Optional[Path] = None
        self.kept: Optional[SceneState] = None  # a scene file's state whose ROM take is missing: saved again as it was
        # view / solve settings (session)
        self.set_size = 33  # Manu 2026-12-27 (Praxistest): „bei Satz 33 sieht man das einrollen- 16 reichen also nicht“
        self.bounded = True
        self.smooth = True  # Manu 2026-12-28 on „Glätten“: „viel besser“; on from the start since 2026-12-29
        self.prior = False
        self.pose = True  # „Kopf nachführen“ (2026-12-27)
        self.carry = True  # „Mitbewegung“ (2026-12-27, AD-053 §18.7)
        self.gaps_on = False
        self.side_by_side = True
        self.offset_cm = OFFSET_CM
        # caches
        self._build_cache = pf.BuildCache()  # prepared ROM frames between profile builds
        self._solver: Optional[Solver] = None
        self._solver_key = None
        self._filtered: dict = {}  # asset path -> filtered landmarks
        self._filter_failed: set = set()
        self._scores: dict = {}  # asset path -> scores or None
        self._found: Optional[tuple] = None  # (ROM asset, {movement key: `motion.Found`}) - measured once per ROM take
        self._candidate: dict = {}  # movement key -> index of the candidate shown last
        self._view_key = None
        self.view: Optional[FrameView] = None
        self.revision = 0
        # the strip
        self.worker = an.AnalysisWorker()
        self.filter_worker = an.FilterWorker()  # „Glätten“, independent of the strip
        self.strip: Optional[an.Result] = None
        self.strip_error: Optional[str] = None
        self._strip_cells: dict = {}

    # -- lifecycle ------------------------------------------------------------------------------------------------------

    def open_room(self) -> bool:
        if self.open:
            return False
        self.open = True
        self._close_asked = False
        self.services.status("Darsteller geöffnet: Strg+Z wirkt jetzt nur hier")
        return True

    @property
    def dirty(self) -> bool:
        return self.draft != self._saved

    def close(self, force: bool = False) -> bool:
        """True = closed. Unsaved changes refuse once (status line); `force` discards them."""
        if not self.open:
            return False
        if self.dirty and not force:
            self._close_asked = True
            self.services.status("Darsteller: ungespeicherte Änderungen - erst „Profil speichern“ oder "
                                 "„Verwerfen und schließen“")
            return False
        self.worker.cancel()
        self.open = False
        self.view = None
        self._view_key = None
        self.services.status("Darsteller geschlossen")
        return True

    @property
    def close_asked(self) -> bool:
        return self._close_asked

    def shutdown(self) -> None:
        self.worker.shutdown()
        self.filter_worker.shutdown()

    # -- takes ----------------------------------------------------------------------------------------------------------

    def current_asset(self):
        ref = self.host.face_mesh()
        return None if ref is None else ref.asset

    def rom_loaded(self) -> bool:
        a, rom = self.current_asset(), self.rom
        if a is None or rom is None:
            return False
        return a is rom or (a.path == rom.path and a.frames == rom.frames)

    def adopt_rom(self) -> bool:
        """„Als Bewegungs-Aufnahme übernehmen“: the loaded take becomes the ROM take. A new take starts a new draft
        (with MediaPipe's suggestions) and a new history; the same file again keeps everything."""
        asset = self.current_asset()
        if asset is None:
            self.services.status("Darsteller: erst unter „Video und Face Mesh“ ein Face Mesh laden")
            return False
        try:
            prep.check_take(asset)
        except prep.PrepError as exc:
            self.services.status(str(exc))
            return False
        sha = pf.file_sha256(asset.path)
        if self.rom is not None and sha == self.rom_sha256:
            self.rom = asset
            self.services.status(f"Darsteller: ›{asset.path.name}‹ ist schon die Bewegungs-Aufnahme")
            return True
        self.rom, self.rom_sha256 = asset, sha
        self.kept = None
        self.rom_scores = self._scores_of(asset)
        draft = pf.Draft()
        lp = self.loaded_profile
        own = lp is not None and lp.meta.get("rom_take", {}).get("sha256") == sha
        if own:
            draft = lp.draft()  # the profile's own ROM take: its picks again
        else:
            self.loaded_profile, self.saved_path = None, None  # a new ROM take starts a new profile
            if self.rom_scores is not None:
                draft = self._suggest(draft)
        self._history, self._at = [draft], 0
        outdated = own and lp.outdated
        # an outdated profile is rebuilt here from its own picks and counts as unsaved, so it gets saved in the new cut
        self._saved = draft if (own and not outdated) or not draft.picks else None
        self._set_draft(draft, push=False)
        hint = self._suggestion_text(draft)
        if outdated:
            hint = "Profil neu berechnet (neue Rechnung) - bitte „Profil speichern“"
        self.services.status(f"Bewegungs-Aufnahme: ›{asset.path.name}‹ · {hint}")
        return True

    def _scores_of(self, asset):
        key = (str(asset.path), asset.frames)
        if key not in self._scores:
            self._scores[key] = sc.read_scores(asset.path, asset.frame)
        return self._scores[key]

    def _usable(self, neutral) -> np.ndarray:
        """The ROM rows a suggestion may name: a face, outside the neutral range."""
        usable = np.asarray(self.rom.face, dtype=bool).copy()
        if neutral is not None:
            frames = np.asarray(self.rom.frame)
            usable &= ~((frames >= neutral[0]) & (frames <= neutral[1]))
        return usable

    def found(self) -> dict:
        """{movement key: `motion.Found`} for the movements MediaPipe's scores do not see (`motion.MEASURED`): searched
        once per ROM take in the measured motion. {} without a ROM take or its scores."""
        if self.rom is None or self.rom_scores is None:
            return {}
        if self._found is None or self._found[0] is not self.rom:
            neutral = self.draft.neutral
            rows = None if neutral is None else pf._rows_for(self.rom, *neutral)
            rows = None if rows is None or not len(rows) else rows
            self._found = (self.rom, motion.search(self.rom, self.rom_scores, self._usable(neutral), rows))
            self._candidate = {}
        return self._found[1]

    def _peak(self, m, usable) -> tuple:
        """(row, score) where MediaPipe's score of a movement's names peaks, (None, 0.0) without one. The score is the
        higher of a pair's two sides; the row is where both together are highest."""
        s = self.rom_scores[:, [INDEX[n] for n in m.names]]
        col = np.nansum(s, axis=1)
        col = np.where(usable & np.isfinite(col), col, -np.inf)
        if not np.isfinite(col).any() or col.max() <= 0.0:
            return None, 0.0
        r = int(col.argmax())
        return r, float(np.nanmax(s[r]))

    def _suggest(self, draft: pf.Draft) -> pf.Draft:
        """Every movement without a pick gets a frame, origin „vorgeschlagen“: where MediaPipe's score of its names
        peaks (outside the neutral range); a movement whose score never leaves the noise gets the frame its measured
        motion peaks at (`motion.search`) or none - no guess (Manu 2026-12-29, AD-053 §21.1)."""
        if self.rom_scores is None or self.rom is None:
            return draft
        frames = np.asarray(self.rom.frame)
        usable = self._usable(draft.neutral)
        for m in MOVEMENTS:
            if any(draft.pick(n) is not None for n in m.names):
                continue
            row, score = self._peak(m, usable)
            if row is not None and score >= motion.MIN_SCORE:
                draft = draft.with_pick(m.key, int(frames[row]), pf.SUGGESTED)
                continue
            found = self.found().get(m.key)
            if found is not None and found.frame is not None:
                draft = draft.with_pick(m.key, found.frame, pf.SUGGESTED)
        return draft

    def doubt(self, key: str, side: Optional[str] = None) -> Optional[str]:
        """Why a suggested pick needs a look, None = MediaPipe names it clearly, the artist chose it, or there is no
        pick / no score to judge by: `MEASURED` (found in the measured motion) or `UNSURE` (neither the score nor the
        motion speaks for this frame - also a guess an older version made)."""
        p = self.draft.pick(self._name(key, side))
        if p is None or p[1] != pf.SUGGESTED or self.rom is None or self.rom_scores is None:
            return None
        row = pf.row_of(self.rom, p[0])
        if row is None:
            return UNSURE
        scores = self.rom_scores[row, [INDEX[n] for n in BY_KEY[key].names]]
        if np.isfinite(scores).any() and float(np.nanmax(scores)) >= motion.MIN_SCORE:
            return None
        found = self.found().get(key)
        if found is not None and found.sure and any(f == p[0] and v >= motion.MIN_CM[key] for f, v in found.candidates):
            return MEASURED
        return UNSURE

    def candidates(self, key: str) -> tuple:
        """The frames the measured motion offers for a movement (best first), () for one MediaPipe's scores see."""
        found = self.found().get(key)
        return () if found is None else tuple(f for f, _v in found.candidates)

    def show_candidate(self, key: str) -> bool:
        """„Kandidat“: the video jumps to the movement's next candidate frame; „Hier“ then takes it. No pick changes."""
        if not self._need_rom():
            return False
        frames = self.candidates(key)
        label = BY_KEY[key].label
        if not frames:
            self.services.status(f"{label}: kein Kandidat in dieser Aufnahme")
            return False
        k = (self._candidate.get(key, -1) + 1) % len(frames)
        self._candidate[key] = k
        self.selected = key
        r = pf.row_of(self.rom, frames[k])
        shown = r is not None and bool(self.host.seek_seconds(float(self.rom.t_ms[r]) / 1000.0))
        self.services.status(f"{label}: Kandidat {k + 1} von {len(frames)}, Bild {frames[k]}"
                             + (" - passt es, dann „Hier“" if shown else " - kein Video geladen"))
        return shown

    def _suggestion_text(self, draft: pf.Draft) -> str:
        if self.rom_scores is None:
            return "keine MediaPipe-Werte (CSV fehlt)"
        n = len({m.key for m in MOVEMENTS for name in m.names if draft.pick(name) is not None})
        missing = [m.label for m in MOVEMENTS if all(draft.pick(name) is None for name in m.names)]
        text = f"{n} Vorschläge"
        return text + (f", nicht gefunden: {', '.join(missing)}" if missing and len(missing) <= 3 else
                       f", {len(missing)} nicht gefunden" if missing else "")

    # -- the draft (room-local history) -----------------------------------------------------------------------------------

    def _set_draft(self, draft: pf.Draft, push: bool = True) -> bool:
        if push:
            if draft == self.draft:
                return False
            del self._history[self._at + 1:]
            self._history.append(draft)
            self._at = len(self._history) - 1
        self.draft = draft
        self._close_asked = False
        self._rebuild_profile()
        return True

    def can_undo(self) -> bool:
        return self._at > 0

    def can_redo(self) -> bool:
        return self._at < len(self._history) - 1

    def undo(self) -> bool:
        if not self.can_undo():
            self.services.status("Darsteller: nichts rückgängig zu machen")
            return False
        self._at -= 1
        self._set_draft(self._history[self._at], push=False)
        self.services.status("Darsteller: Rückgängig")
        return True

    def redo(self) -> bool:
        if not self.can_redo():
            self.services.status("Darsteller: nichts zu wiederholen")
            return False
        self._at += 1
        self._set_draft(self._history[self._at], push=False)
        self.services.status("Darsteller: Wiederholen")
        return True

    def _need_rom(self) -> bool:
        if self.rom is None:
            self.services.status("Darsteller: erst eine Bewegungs-Aufnahme übernehmen")
            return False
        if not self.rom_loaded():
            self.services.status("Darsteller: Bilder wählen geht nur, solange die Bewegungs-Aufnahme geladen ist")
            return False
        return True

    def current_frame(self) -> Optional[int]:
        """The source frame number shown now (the face-mesh reference's), None outside the take / without a face."""
        ref = self.host.face_mesh()
        if ref is None or ref.index is None or not ref.asset.face[ref.index]:
            return None
        return int(ref.asset.frame[ref.index])

    def set_neutral_end(self, end: str) -> bool:
        """„Neutral von“ (`"start"`) / „Neutral bis“ (`"end"`) = the frame shown."""
        if not self._need_rom():
            return False
        f = self.current_frame()
        if f is None:
            self.services.status("Darsteller: in diesem Bild ist kein Gesicht")
            return False
        lo, hi = self.draft.neutral or (f, f)
        lo, hi = (f, max(f, hi)) if end == "start" else (min(lo, f), f)
        return self._set_draft(self.draft.with_neutral(lo, hi))

    def set_neutral_from_lane(self) -> bool:
        """„Bereich der Videoleiste“: the lane's Von / Bis as the neutral range."""
        if not self._need_rom():
            return False
        rng = self.host.video_range_seconds()
        if rng is None:
            self.services.status("Darsteller: auf der Videoleiste ist kein Bereich gesetzt (Kamera > Video: Von / Bis)")
            return False
        rows = [self.rom.index_at(1000.0 * t) for t in rng]
        if any(r is None for r in rows):
            self.services.status("Darsteller: der Bereich liegt außerhalb der Aufnahme")
            return False
        lo, hi = (int(self.rom.frame[r]) for r in rows)
        return self._set_draft(self.draft.with_neutral(lo, hi))

    def set_neutral(self, lo: int, hi: int) -> bool:
        return self._set_draft(self.draft.with_neutral(lo, hi))

    def _face_rows(self) -> np.ndarray:
        return np.nonzero(np.asarray(self.rom.face, dtype=bool))[0]

    def pick_current(self, key: str, side: Optional[str] = None) -> bool:
        """„Dieses Bild“: the frame shown becomes the movement's pick (origin artist)."""
        if not self._need_rom():
            return False
        f = self.current_frame()
        if f is None:
            self.services.status("Darsteller: in diesem Bild ist kein Gesicht")
            return False
        return self._set_draft(self.draft.with_pick(key, f, pf.ARTIST, side))

    def set_pick(self, key: str, frame: Optional[int], side: Optional[str] = None, origin: str = pf.ARTIST) -> bool:
        return self._set_draft(self.draft.with_pick(key, frame, origin, side))

    def step_pick(self, key: str, direction: int, side: Optional[str] = None) -> bool:
        """`<` / `>`: the pick moves to the previous / next frame with a face (origin artist) and the video follows."""
        if not self._need_rom():
            return False
        name = self._name(key, side)
        p = self.draft.pick(name)
        rows = self._face_rows()
        frames = np.asarray(self.rom.frame)[rows]
        if p is None:
            f = self.current_frame()
            if f is None:
                return False
            target = f
        else:
            i = int(np.searchsorted(frames, p[0]))
            i = min(max(i + (1 if direction > 0 else -1), 0), len(frames) - 1)
            target = int(frames[i])
        changed = self._set_draft(self.draft.with_pick(key, target, pf.ARTIST, side))
        self.show_pick(key, side)
        return changed

    def confirm(self, key: str) -> bool:
        """„Passt“: a suggested pick becomes the artist's (same frame)."""
        d = self.draft
        for name in BY_KEY[key].names:
            p = d.pick(name)
            if p is not None and p[1] != pf.ARTIST:
                d = pf.Draft(d.neutral, tuple(sorted((n, f, pf.ARTIST if n == name else o) for n, f, o in d.picks)),
                             d.unsplit)
        return self._set_draft(d)

    def confirm_all(self) -> bool:
        """„Alle Vorschläge passen“: every suggested pick becomes the artist's - except the unsure ones (`doubt`), which
        want a look of their own."""
        d = self.draft
        unsure = {n for m in MOVEMENTS for side, n in zip(("L", "R"), m.names) if self.doubt(m.key, side) == UNSURE}
        d = pf.Draft(d.neutral, tuple((n, f, o if n in unsure else pf.ARTIST) for n, f, o in d.picks), d.unsplit)
        done = self._set_draft(d)
        if unsure:
            labels = dict.fromkeys(MOVEMENT_OF[n].label for n in sorted(unsure))
            self.services.status(f"Unsicher, bitte einzeln ansehen: {', '.join(labels)}")
        return done

    def set_split(self, key: str, on: bool) -> bool:
        return self._set_draft(self.draft.with_split(key, on))

    def _name(self, key: str, side: Optional[str]) -> str:
        m = BY_KEY[key]
        if m.paired and side == "R":
            return m.names[1]
        return m.names[0]

    def select(self, key: str, side: Optional[str] = None) -> bool:
        """A click on a movement: it becomes the current row and the video shows its pick."""
        self.selected = key
        return self.show_pick(key, side)

    def show_pick(self, key: str, side: Optional[str] = None) -> bool:
        p = self.draft.pick(self._name(key, side))
        if p is None or not self.rom_loaded():
            return False
        r = pf.row_of(self.rom, p[0])
        if r is None:
            return False
        return bool(self.host.seek_seconds(float(self.rom.t_ms[r]) / 1000.0))

    # -- the profile ----------------------------------------------------------------------------------------------------

    def _rebuild_profile(self) -> None:
        if self.rom is None:
            return
        if self.draft.neutral is None:
            self.profile, self.profile_error = None, "erst den neutralen Bereich setzen"
            return
        try:
            self.profile = pf.build(self.draft, self.rom, rom_sha256=self.rom_sha256, cache=self._build_cache,
                                    base_meta=None if self.loaded_profile is None else self.loaded_profile.meta,
                                    display_name=self.display_name, settings=self.settings().as_dict())
            lids = self._lid_range()
            if lids is not None:
                self.profile = replace(self.profile, meta={**self.profile.meta, lid_range.META_KEY: lids})
            self.profile_error = None
        except (pf.ProfileError, prep.PrepError) as exc:
            self.profile, self.profile_error = None, str(exc).replace("Darsteller: ", "")

    def _lid_range(self) -> Optional[dict]:
        """The performer's own lid range (AD-053 §23.1) from the ROM take's CSV and the neutral range, None without."""
        key = (str(self.rom.path), self.rom_sha256, self.draft.neutral)
        if self._lids_of is None or self._lids_of[0] != key:
            eyes = track_csv.read(self.rom.path, self.rom.frame)
            rows = pf._rows_for(self.rom, *self.draft.neutral)
            found = None if eyes is None else lid_range.measure(eyes.raw_open, self.rom.face, rows)
            self._lids_of = (key, found)
        return self._lids_of[1]

    def settings(self) -> Settings:
        return Settings(bounded=self.bounded, prior=self.prior, pose=self.pose, carry=self.carry)

    def active_names(self) -> tuple[str, ...]:
        if self.profile is None:
            return ()
        picked = set(self.profile.picked())
        return tuple(n for n in SETS[self.set_size] if n in picked)

    def missing_names(self) -> tuple[str, ...]:
        """Names of the chosen set without a pick (not in the solve)."""
        picked = set(self.profile.picked()) if self.profile is not None else set()
        return tuple(n for n in SETS[self.set_size] if n not in picked)

    def solver(self) -> Optional[Solver]:
        prof = self.profile
        if prof is None:
            return None
        names = self.active_names()
        key = (prof.content_sha256, names, self.settings())
        if key != self._solver_key:
            settings = self.settings()
            self._solver = Solver(prof.neutral, prof.solve_shapes(settings.carry), names, settings)
            self._solver_key = key
        return self._solver

    def save(self, display_name: Optional[str] = None, folder: Optional[Path] = None) -> Optional[Path]:
        """„Profil speichern“ into ``performers/`` (`folder` for tests). The path = saved, None = refused."""
        folder = pf.PERFORMER_DIR if folder is None else Path(folder)
        if display_name is not None:
            self.display_name = display_name.strip()
        if not self.display_name:
            self.services.status("Darsteller: erst einen Namen eingeben")
            return None
        self._rebuild_profile()
        if self.profile is None:
            self.services.status(f"Darsteller: nicht gespeichert - {self.profile_error}")
            return None
        if not self.profile.picked():
            self.services.status("Darsteller: nicht gespeichert - noch kein Ausdruck gewählt")
            return None
        path = folder / pf.safe_file_name(self.display_name)
        try:
            pf.save(self.profile, path)
        except OSError as exc:
            self.services.status(f"Darsteller: nicht gespeichert ({exc.strerror or exc})")
            return None
        self._saved = self.draft
        self.saved_path = path
        self.loaded_profile = pf.load(path)
        self._close_asked = False
        self.services.status(f"Profil gespeichert: performers/{path.name} ({len(self.profile.picked())} Ausdrücke)")
        return path

    def load_profile(self, path) -> bool:
        """„Profil laden“: the profile is used for the solve at once; its picks come back when its ROM take is adopted
        (the same file, by SHA-256)."""
        if self.dirty and self.rom is not None:
            self.services.status("Darsteller: ungespeicherte Änderungen - erst speichern oder verwerfen")
            return False
        try:
            prof = pf.load(path)
        except pf.ProfileError as exc:
            self.services.status(str(exc))
            return False
        self.loaded_profile = prof
        self.kept = None
        self.profile, self.profile_error = prof, None
        self.display_name = prof.display_name
        self.saved_path = Path(path)
        draft = prof.draft()
        self._history, self._at = [draft], 0
        self.draft = self._saved = draft
        if self.rom is not None and prof.meta.get("rom_take", {}).get("sha256") != self.rom_sha256:
            self.rom, self.rom_sha256, self.rom_scores = None, "", None  # another ROM take: picks need its own file
        elif self.rom is not None and prof.outdated:
            self._rebuild_profile()  # its own ROM take is here: the new cut at once, unsaved until „Profil speichern“
            self._saved = None
        note = ""
        if prof.outdated:
            note = (" · neu berechnet (neue Rechnung) - bitte „Profil speichern“" if self._saved is None else
                    " · ältere Rechnung: Bewegungs-Aufnahme laden, übernehmen, neu speichern")
        self.services.status(f"Profil geladen: {prof.display_name or Path(path).name} ({len(prof.picked())} Ausdrücke)"
                             f"{note}")
        return True

    def discard(self) -> bool:
        """„Verwerfen und schließen“."""
        if self._saved is not None:
            self.draft = self._saved
        self._history, self._at = [self.draft], 0
        self._saved = self.draft
        self._rebuild_profile()
        return self.close(force=True)

    # -- the scene file (AD-047 §16) --------------------------------------------------------------------------------------

    def scene_state(self) -> Optional[SceneState]:
        """What a save of the scene keeps; None = nothing was set up."""
        if self.rom is None and self.kept is not None:
            return replace(self.kept, open=self.open)
        if self.rom is None and self.saved_path is None:
            return None
        return SceneState(None if self.rom is None else self.rom.path, self.rom_sha256, self.saved_path,
                          self.display_name, self.draft, {name: getattr(self, name) for name in OPTIONS}, self.open)

    def restore(self, state: SceneState, rom) -> list[str]:
        """Set the room up as a scene file kept it; `rom` = the ROM take's asset (None = missing or not named). Unsaved
        picks come back unsaved. Returns the problems (German, one phrase each). Work not saved as a profile yet is
        never replaced."""
        if self.dirty:
            return ["Darsteller: ungespeicherte Auswahl behalten, die der Szene nicht geladen"]
        problems = []
        prof = None
        if state.profile is not None:
            try:
                prof = pf.load(state.profile)
            except pf.ProfileError as exc:
                problems.append(str(exc))
        if rom is not None:
            try:
                prep.check_take(rom)
            except prep.PrepError as exc:
                problems.append(str(exc))
                rom = None
        for name, value in state.options.items():
            try:
                self.set_option(name, value)
            except (TypeError, ValueError):
                continue  # the option keeps its value
        self.loaded_profile, self.saved_path = prof, state.profile
        self.display_name = state.display_name
        self.rom, self.rom_sha256, self.rom_scores = None, "", None
        self.profile, self.profile_error = prof, None
        draft = state.draft
        if rom is None:
            self.kept = state if state.rom is not None else None
            draft = pf.Draft() if prof is None else prof.draft()
            self._saved = draft
        else:
            self.kept = None
            self.rom, self.rom_sha256 = rom, pf.file_sha256(rom.path)
            self.rom_scores = self._scores_of(rom)
            if state.rom_sha256 and self.rom_sha256 != state.rom_sha256:
                problems.append(f"Darsteller: ›{rom.path.name}‹ wurde neu analysiert, bitte die Auswahl prüfen")
            own = prof is not None and prof.meta.get("rom_take", {}).get("sha256") == self.rom_sha256
            if own and not prof.outdated:
                self._saved = prof.draft()
            else:
                self._saved = draft if draft == pf.Draft() else None
        self._history, self._at = [draft], 0
        self._set_draft(draft, push=False)
        return problems

    # -- view settings (no Undo) ------------------------------------------------------------------------------------------

    def set_option(self, name: str, value) -> bool:
        if name == "set_size":
            value = 33 if int(value) == 33 else 16
        elif name == "offset_cm":
            value = float(min(max(float(value), OFFSET_RANGE[0]), OFFSET_RANGE[1]))
        else:
            value = bool(value)
        if getattr(self, name) == value:
            return False
        setattr(self, name, value)
        self._view_key = None
        return True

    # -- the tick -------------------------------------------------------------------------------------------------------

    def frame(self) -> bool:
        """Once per tick while open: a finished strip applied, the frame shown recomputed when it changed. True = the
        view changed (the overlays upload)."""
        if not self.open:
            return False
        result = self.worker.poll()
        if result is not None:
            if result.error:
                self.strip_error = result.error
            elif result.key == self._strip_key():
                self.strip, self.strip_error, self._strip_cells = result, None, {}
            if result.filtered is not None and result.key:
                self._filtered[result.key[0]] = result.filtered
                self._view_key = None
        done = self.filter_worker.poll()
        if done is not None:
            key, filtered = done
            if filtered is not None:
                self._filtered[key] = filtered
                self._view_key = None
            else:
                self.services.status("Glätten: diese Aufnahme ließ sich nicht glätten")
                self._filter_failed.add(key)
        self._want_filter()
        self._want_strip()
        return self._update_view()

    def _asset_key(self, asset) -> tuple:
        return (str(asset.path), asset.frames, float(asset.t_ms[-1]))

    def _strip_key(self):
        asset = self.current_asset()
        solver = self.solver()
        if asset is None or solver is None or not solver.K:
            return None
        return (self._asset_key(asset), self.profile.content_sha256, solver.names, self.settings(), self.smooth)

    def _want_filter(self) -> None:
        if not self.smooth:
            return
        asset = self.current_asset()
        if asset is None:
            return
        akey = self._asset_key(asset)
        if akey in self._filtered or akey in self._filter_failed:
            return
        self.filter_worker.request(akey, asset.points, asset.t_ms, asset.face, asset.resolution, asset.median_dt_ms)

    @property
    def filter_progress(self) -> float:
        """0..1 of „Glätten“ for the shown take (1 when ready or not running)."""
        asset = self.current_asset()
        if asset is not None and self.filter_worker.key == self._asset_key(asset):
            return float(self.filter_worker.progress)
        return 1.0 if self.filtered_ready() else 0.0

    def _want_strip(self) -> None:
        if not self.gaps_on:
            return
        if self.smooth and not self.filtered_ready():
            return  # the strip waits for „Glätten“ (`_want_filter`) instead of filtering a second time
        key = self._strip_key()
        if key is None or (self.strip is not None and self.strip.key == key):
            return
        job = self.worker.job
        if job is not None and job.key == key:
            return
        self.worker.request(self.analysis_job(key, self.current_asset(), self.profile, self.solver().names))
        self.strip = None
        self._strip_cells = {}

    def analysis_job(self, key: tuple, asset, profile: pf.PerformerProfile, names: tuple) -> an.Job:
        """A whole-take job for `asset` with `profile` and this room's options (smoothing, prior, solve settings) -
        the strip's, and the capture import's (AD-053 §13 slice 3: the same solve, so the curves match the strip)."""
        settings = self.settings()
        prior = None
        if self.prior:
            s = self._scores_of(asset)
            prior = None if s is None else s[:, [INDEX[n] for n in names]]
        return an.Job(key, asset.points, asset.t_ms, asset.face, asset.matrix, asset.resolution, asset.median_dt_ms,
                      self.smooth, self._filtered.get(self._asset_key(asset)), profile.depth_k, profile.neutral,
                      profile.solve_shapes(settings.carry), profile.noise, tuple(names), settings, prior)

    def names_of(self, profile: pf.PerformerProfile) -> tuple[str, ...]:
        """The names of the chosen set (16 / 33) that `profile` has picked, in the set's order."""
        picked = set(profile.picked())
        return tuple(n for n in SETS[self.set_size] if n in picked)

    @property
    def strip_busy(self) -> bool:
        return self.worker.busy

    def filtered_ready(self) -> bool:
        asset = self.current_asset()
        return asset is not None and self._asset_key(asset) in self._filtered

    def _update_view(self) -> bool:
        ref = self.host.face_mesh()
        solver = self.solver()
        if ref is None or solver is None or ref.index is None or not ref.asset.face[ref.index]:
            changed = self.view is not None
            self.view, self._view_key = None, None
            return changed
        asset = ref.asset
        row = int(ref.index)
        akey = self._asset_key(asset)
        smooth = self.smooth and akey in self._filtered
        key = (akey, row, self._solver_key, smooth, self.offset_cm)
        if key == self._view_key:
            return False
        try:
            prep.check_take(asset)
        except prep.PrepError:
            self.view, self._view_key = None, key
            return True
        pts = self._filtered[akey] if smooth else asset.points
        prof = self.profile
        fr = prep.frame(pts[row], asset.matrix[row], asset.resolution, prof.depth_k, prof.neutral)
        prior = None
        if self.prior:
            s = self._scores_of(asset)
            if s is not None:
                prior = s[row, [INDEX[n] for n in solver.names]][None]
        w, rebuilt = solver.fit(fr.residual[None], prior)
        w, rebuilt = w[0], rebuilt[0]
        gaps = gap.region_gaps(fr.residual, rebuilt, prof.noise, prof.neutral)
        shown = rebuilt + (fr.aligned - fr.residual)  # the jaw's displacement back (module docstring)
        shift = np.array([self.offset_cm, HEIGHT_CM, 0.0])
        self.view = FrameView(row, (fr.aligned - shift).astype(np.float32), (shown + shift).astype(np.float32),
                              {n: float(v) for n, v in zip(solver.names, w)}, gaps, gap.point_bins(gaps),
                              fr.jaw_deg, gap.region_errors(fr.residual, rebuilt))
        self._view_key = key
        self.revision += 1
        return True

    # -- the strip „Lücke“ ------------------------------------------------------------------------------------------------

    def write_report(self, folder: Optional[Path] = None) -> Optional[Path]:
        """„Lücken-Bericht“: the finished strip of the loaded take as a text file in ``performers/reports/`` (`folder`
        for tests). None = refused (status line)."""
        asset = self.current_asset()
        res = self.strip
        if asset is None or res is None or res.key != self._strip_key():
            self.services.status("Lücken-Bericht: erst „Lücken“ einschalten und warten, bis der Streifen fertig ist")
            return None
        prof = self.profile
        onoff = lambda v: "an" if v else "aus"  # noqa: E731
        header = [
            f"Lücken-Bericht - {time.strftime('%d.%m.%Y %H:%M')}",
            f"Aufnahme: {asset.path.name}",
            f"Darsteller: {prof.display_name or self.display_name or '(ohne Namen)'}, Satz {self.set_size} "
            f"({len(res.weights[0]) if len(res.weights) else 0} Ausdrücke gewählt)",
            f"Begrenzt {onoff(self.bounded)}, Glätten {onoff(self.smooth)}, MediaPipe-Hilfe {onoff(self.prior)}, "
            f"Kopf nachführen {onoff(self.pose)}, Mitbewegung {onoff(self.carry)}",
        ]
        names = self._strip_key()[2]
        content = report.text(res.rows, res.weights, res.gaps, names, asset.t_ms, asset.frame, header,
                              report.head_angles(asset.matrix))
        try:
            path = report.write(pf.PERFORMER_DIR if folder is None else Path(folder), asset.path.name, content)
        except OSError as exc:
            self.services.status(f"Lücken-Bericht nicht geschrieben ({exc.strerror or exc})")
            return None
        self.services.status(f"Lücken-Bericht: performers/{report.REPORT_DIR}/{path.name}")
        return path

    def strip_cells(self, lo: int, hi: int, fps: float) -> Optional[list]:
        """Per video frame lo..hi: (bin, region code, gap) of the worst region, None where the take has no frame / no
        face; None without a finished strip. Cached until the strip or the range changes."""
        res = self.strip
        asset = self.current_asset()
        if res is None or asset is None or res.key != self._strip_key() or not fps:
            return None
        key = (lo, hi, round(float(fps), 6))
        cells = self._strip_cells.get(key)
        if cells is not None:
            return cells
        codes, values = gap.worst(res.gaps)
        b = gap.bins(values)
        pos = {int(r): i for i, r in enumerate(res.rows)}
        cells = []
        for f in range(lo, hi + 1):
            r = asset.index_at(1000.0 * f / fps)
            i = pos.get(int(r)) if r is not None else None
            cells.append(None if i is None else (int(b[i]), int(codes[i]), float(values[i])))
        self._strip_cells = {key: cells}
        return cells
