"""The face-mesh reference (AD-050): an animated MediaPipe face mesh beside the video reference; a scene file
names it (AD-047 §16).

`FaceMeshReference` holds one loaded `media.face_mesh.FaceMeshAsset` (never changed: the original tracking data),
the presentation, and the world positions of the frame shown (one reused float32 buffer). `Application` owns it,
ticks it with the video's time and the camera of the video (`update`), and freezes its frame into a normal mesh
object (`freeze_data` -> `ObjectController.add_mesh_object`). It is never a scene object: no picking, no selection,
no save, no Undo, no `Scene.animation` - the drawing is a viewport host overlay (`viewport.gl_reference_lines`).

Placement (AD-050 §4, all `PROVISIONAL`; 1 unit = 1 cm, Y up, the front looks down +Z). MediaPipe's points are
image coordinates plus a relative depth in the scale of x; nothing here is a measurement:

- **image** („Im Bild“): each point on the ray of the likeness camera through its image position (the same gate, crop,
  shift, roll and mirror as the video backdrop, `photo_fit.photo_point_ndc`), at the depth of the camera's target
  (where the model stands) plus its relative depth - so it lies exactly on the video in the camera view and is
  real 3-D geometry from any other view. Size = what the video shows at that depth.
- **free** („Frei“): at the origin, Y up, facing +Z, scaled so the outer eye-corner span (landmarks 33-263, the
  median of the take) is MediaPipe's canonical face's 8.89 cm; the head's movement in the image is kept.
- **frontal** („Frontal“): as free, but each frame's head rotation (the facial transformation matrix) is taken out,
  so the face looks straight down +Z - only when the file carries matrices.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..media.face_mesh import FACE_LANDMARKS, FaceMeshAsset, load_face_mesh

IMAGE, FREE, FRONTAL = "image", "free", "frontal"
PRESENTATIONS = (IMAGE, FREE, FRONTAL)
#: outer eye corners (MediaPipe landmark ids) and their span on MediaPipe's canonical face model, in cm
EYE_CORNERS = (33, 263)
CANONICAL_EYE_SPAN_CM = 8.8917


class CameraFrame:
    """The likeness camera a face mesh is placed for (AD-050 §4): its eye and basis, the gate's tangents and the
    picture's NDC corners in a view whose window is exactly the gate (so nothing depends on the window size)."""

    __slots__ = ("eye", "right", "up", "forward", "tw", "th", "corners", "depth", "key")

    def __init__(self, eye, right, up, forward, tw, th, corners, depth) -> None:
        self.eye = np.asarray(eye, dtype=np.float64)
        self.right = np.asarray(right, dtype=np.float64)
        self.up = np.asarray(up, dtype=np.float64)
        self.forward = np.asarray(forward, dtype=np.float64)
        self.tw, self.th = float(tw), float(th)
        self.corners = tuple(tuple(map(float, c)) for c in corners)
        self.depth = float(depth)
        self.key = (tuple(self.eye), tuple(self.forward), tuple(self.up), self.tw, self.th, self.corners, self.depth)

    @property
    def mirrored(self) -> bool:
        (tlx, tly), (trx, try_), _br, (blx, bly) = self.corners
        return (trx - tlx) * (bly - tly) - (try_ - tly) * (blx - tlx) > 0.0  # unmirrored: u right, v down -> negative


def camera_frame(cam, picture_size, shift=(0.0, 0.0, 0.0)) -> CameraFrame:
    """The `CameraFrame` of likeness camera `cam` showing a picture of `picture_size` (the video's), with the morph
    view's camera shift as `Application.look_through` applies it."""
    from ..viewport import lens as lens_math
    from ..viewport import photo_fit as fit_math
    from ..viewport.camera import OrbitCamera

    a = lens_math.frame_aspect(cam.lens, picture_size)
    tw, th = lens_math.gate_tan_half(cam.lens, a)
    corners = fit_math.photo_corners((1.0, 1.0), a, cam.photo_fit)
    orbit = OrbitCamera(target=tuple(float(cam.target[i]) + float(shift[i]) for i in range(3)),
                        distance=float(cam.distance), yaw=float(cam.yaw), pitch=float(cam.pitch))
    forward, right, up = orbit.basis()
    return CameraFrame(orbit.eye(), right, up, forward, tw, th, corners, cam.distance)


class FaceMeshReference:
    def __init__(self, asset: FaceMeshAsset) -> None:
        self.asset = asset
        self.shown = True
        self.presentation = FREE
        self.interpolate = False  # AD-050 §5: off - the video shows discrete frames
        w, h = asset.resolution
        self._px_scale = np.array([w, h, w], dtype=np.float64)
        face_pts = asset.points[asset.face][:, :FACE_LANDMARKS].astype(np.float64) * self._px_scale
        a, b = EYE_CORNERS
        spans = np.linalg.norm(face_pts[:, a] - face_pts[:, b], axis=1)
        span = float(np.median(spans)) if len(spans) else 0.0
        if not (math.isfinite(span) and span > 1e-6):
            span = 0.25 * w
        #: units (cm) per image pixel for free / frontal
        self.scale = CANONICAL_EYE_SPAN_CM / span
        #: the take's median face centre in image pixels (x, y, z) - free mode's origin
        self.centre_px = np.median(face_pts.mean(axis=1), axis=0)
        self.points_count = asset.points.shape[1]
        self.edges = asset.edges
        self.positions = np.zeros((self.points_count, 3), dtype=np.float32)
        self._sample = np.zeros((self.points_count, 3), dtype=np.float32)
        self.index: int | None = None  # the recorded frame shown (None = outside the track)
        self.has_face = False
        self.t_ms = 0.0
        self.mirrored = False  # the positions are a mirror image (image mode with a mirrored picture)
        self._key = None
        self.revision = 0  # bumps when `positions` changed

    # -- lifecycle helpers ----------------------------------------------------------------------------------------

    @classmethod
    def load(cls, path) -> "FaceMeshReference":
        """`media.face_mesh.FaceMeshError` (the status line) for a file Mirai does not accept."""
        return cls(load_face_mesh(Path(path)))

    @property
    def has_matrix(self) -> bool:
        return self.asset.matrix is not None

    def available(self, presentation: str, frame_known: bool) -> str | None:
        """Why `presentation` cannot be shown now (None = it can)."""
        if presentation not in PRESENTATIONS:
            return f"Face Mesh: unbekannte Darstellung {presentation!r}"
        if presentation == FRONTAL and not self.has_matrix:
            return "Face Mesh: Frontal braucht die Kopfmatrizen - diese Datei hat keine"
        if presentation == IMAGE and not frame_known:
            return "Face Mesh: Im Bild braucht eine Kamera (Neu aus Ansicht)"
        return None

    # -- the tick ---------------------------------------------------------------------------------------------------

    def update(self, t_s: float, frame: CameraFrame | None) -> bool:
        """The mesh at video time `t_s` (seconds) in the current presentation; `frame` = the camera for „Im Bild“
        (None: that presentation falls back to free). True = `positions` changed (the overlay uploads them)."""
        t_ms = 1000.0 * float(t_s)
        index = self.asset.index_at(t_ms)
        mode = self.presentation
        if mode == IMAGE and frame is None:
            mode = FREE
        key = (index if not self.interpolate else round(t_ms, 3), mode, None if mode != IMAGE else frame.key,
               self.interpolate)
        self.t_ms = t_ms
        if key == self._key:
            return False
        self._key = key
        self.index, points = self.asset.points_at(t_ms, self.interpolate, out=self._sample)
        self.has_face = points is not None
        if points is None:
            return False
        self._place(points, mode, frame)
        self.revision += 1
        return True

    def _place(self, points: np.ndarray, mode: str, frame: CameraFrame | None) -> None:
        px = points.astype(np.float64) * self._px_scale  # (L, 3) image pixels, z in the scale of x
        c = self.centre_px
        if mode == IMAGE:
            w, h = self.asset.resolution
            (tlx, tly), (trx, try_), _br, (blx, bly) = frame.corners
            u, v = points[:, 0].astype(np.float64), points[:, 1].astype(np.float64)
            ndc_x = tlx + u * (trx - tlx) + v * (blx - tlx)
            ndc_y = tly + u * (try_ - tly) + v * (bly - tly)
            # world length of the picture's height per unit depth -> units per image pixel at the target's depth
            per_depth = math.hypot((blx - tlx) * frame.tw, (bly - tly) * frame.th)
            depth0 = frame.depth
            s = depth0 * per_depth / h
            depth = depth0 + (px[:, 2] - c[2]) * s
            dx, dy = ndc_x * frame.tw * depth, ndc_y * frame.th * depth
            out = (frame.eye[None, :] + dx[:, None] * frame.right[None, :] + dy[:, None] * frame.up[None, :]
                   + depth[:, None] * frame.forward[None, :])
            self.mirrored = frame.mirrored
        else:
            s = self.scale
            q = np.empty_like(px)
            q[:, 0] = (px[:, 0] - c[0]) * s
            q[:, 1] = (c[1] - px[:, 1]) * s
            q[:, 2] = (c[2] - px[:, 2]) * s  # MediaPipe: smaller z = closer to the camera -> +Z toward the viewer
            if mode == FRONTAL:
                m = self.asset.matrix[self.index]
                r = _rotation(m)
                centre = q[:FACE_LANDMARKS].mean(axis=0)
                q = (q - centre) @ r  # each row q -> R^T q: the head's rotation taken out
            out = q
            self.mirrored = False
        self.positions[...] = out

    # -- freeze (AD-050 §6) -------------------------------------------------------------------------------------------

    def freeze_refusal(self) -> str | None:
        if self.index is None:
            return "Einfrieren: das Video steht außerhalb der Face-Mesh-Aufnahme"
        if not self.has_face:
            return "Einfrieren: in diesem Bild wurde kein Gesicht erkannt"
        if not np.all(np.isfinite(self.positions[:FACE_LANDMARKS])):
            return "Einfrieren: die Punkte dieses Bildes sind ungültig"
        return None

    def freeze_data(self) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
        """(positions, triangles) of the frame shown - a copy, independent of the reference: the 468 face landmarks in
        landmark order (vertex i = landmark i) and MediaPipe's triangles, wound so the front faces outward."""
        pts = [tuple(map(float, p)) for p in self.positions[:FACE_LANDMARKS]]
        tris = self.asset.triangles
        if self.mirrored:
            tris = tris[:, ::-1]
        return pts, [tuple(map(int, t)) for t in tris]

    def frame_label(self) -> str:
        """„Bild 123 · 4,10 s“ for the frame shown (the source's frame number)."""
        if self.index is None:
            return "außerhalb der Aufnahme"
        n = int(self.asset.frame[self.index])
        text = f"Bild {n} · {self.asset.t_ms[self.index] / 1000.0:.2f} s".replace(".", ",")
        return text if self.has_face else text + " · kein Gesicht"

    def source_frame(self) -> int | None:
        return None if self.index is None else int(self.asset.frame[self.index])


def _rotation(m: np.ndarray) -> np.ndarray:
    """The nearest proper rotation to the matrix's 3×3 part (the geometry pipeline may scale it)."""
    r = np.asarray(m, dtype=np.float64)[:3, :3]
    u, _s, vt = np.linalg.svd(r)
    rot = u @ vt
    if np.linalg.det(rot) < 0:
        u[:, -1] *= -1
        rot = u @ vt
    return rot


def info_line(ref: FaceMeshReference, video=None) -> str:
    """„session.facemesh.npz · 640 × 480 · 600 Bilder (588 mit Gesicht) · 20,0 s“ (+ whether it fits the video)."""
    a = ref.asset
    w, h = a.resolution
    parts = [a.path.name, f"{w} × {h}", f"{a.frames} Bilder ({a.frames_with_face} mit Gesicht)",
             f"{a.duration_ms / 1000.0:.1f} s".replace(".", ",")]
    if video is not None and getattr(video, "path", None) is not None and a.source:
        parts.append("gehört zum Video" if a.belongs_to(video.path) else f"Quelle {a.source} - anderes Video?")
    return " · ".join(parts)
