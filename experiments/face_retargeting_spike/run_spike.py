"""Face-retargeting spike: transfer a MediaPipe face deformation onto Gollum's own mesh and measure it.

    python run_spike.py                                   # synthetic Compressed / Stretched (no person), all studies
    python run_spike.py --frozen-scene my.mirai.json --neutral "Face Mesh Frame 010" \
        --deformed "Face Mesh Frame 042,Face Mesh Frame 118"        # Manu's frozen objects (AD-050 "Bild einfrieren")
    python run_spike.py --facemesh take.facemesh.npz --neutral-row 5 --deformed-rows 40,118
    (without --neutral / --neutral-row the midpoint of the two deformed shapes stands in for the neutral)

Writes into ``--out`` (default ``out/``, git-ignored): ``figures/*.png``, ``metrics.json``, ``profile.json`` (the
character mapping profile) and a *copy* of the scene with the transferred morph targets. Production scenes are never
written. Research doc: docs/research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import features as ft  # noqa: E402
import geometry as G  # noqa: E402
import jaw  # noqa: E402
import mediapipe_face as mf  # noqa: E402
import metrics as mt  # noqa: E402
import mirai_io as io  # noqa: E402
import register as rg  # noqa: E402
import transfer as tr  # noqa: E402

DEFAULT_SCENE = io.SCENES / "Gollum_Head_09_angry_test.mirai.json"
DEFAULT_OBJECT = 9  # "Gollum_backup_noscale1 ZBrush": the visible, skinned, rigged head (research doc §2.2)


class Character:
    """The one-time character setup: markers, fit, correspondence, factorised solver (profile)."""

    def __init__(self, scene, object_id, neutral, log=print):
        self.timing = {}
        t0 = time.perf_counter()
        self.info = io.load_scene(scene)
        self.tm = io.target_mesh(self.info, object_id)
        self.timing["load_scene_s"] = time.perf_counter() - t0
        self.eyes = io.eye_spheres(self.info, self.tm)
        if len(self.eyes) != 2:
            raise SystemExit(f"the scene needs the head's two eye objects (Eye panel, AD-033); found {len(self.eyes)}")
        self.r = float(np.mean([e[2] for e in self.eyes]))
        t0 = time.perf_counter()
        occ = [io.sphere(c, rr) for _, c, rr in self.eyes]
        self.mk = ft.gollum_markers(self.tm.V, self.tm.faces, self.tm.T, self.eyes, occ)
        self.timing["markers_s"] = time.perf_counter() - t0
        self.Tm = mf.topology()
        self.N = neutral
        t0 = time.perf_counter()
        self.fit = rg.fit(neutral, self.Tm, self.tm.V, self.tm.T, self.mk["outer"], self.mk, self.r)
        self.timing["fit_s"] = time.perf_counter() - t0
        for line in self.fit.log:
            log("  fit: " + line)
        t0 = time.perf_counter()
        self.corr = rg.correspond(self.fit.S_fit, self.Tm, self.tm.V, self.tm.T, self.r)
        self.timing["correspondence_s"] = time.perf_counter() - t0
        pts = np.array([k == "point" for k in self.fit.kind])
        rows = np.array([self.mk["rows"][n] for n in ft.MARKER_MAP])
        self.setup = tr.TransferSetup(self.tm.V, self.tm.T, self.fit.srt, self.fit.S_sim, self.fit.S_fit, self.Tm,
                                      self.corr, self.mk["outer"], self.fit.src_idx[pts], rows)
        t0 = time.perf_counter()
        self.setup.solver()
        self.timing["factorise_s"] = time.perf_counter() - t0
        self.partners = mt.mirror_partners(self.tm.V)
        self.jaw_info = io.jaw_info(self.info)
        self.mandible = jaw.mandible_landmarks(neutral, self.Tm)
        self.jaw_w_modes = dict(height=jaw.weights_by_height(neutral), topology=jaw.weights(neutral, self.Tm))
        rig_w = self.rig_jaw_weights()
        if rig_w is not None:
            self.jaw_w_modes["rig"] = rig_w
        self.jaw_max_deg = None  # --jaw-max-deg: the performer's angle that gives Gollum's 100 % (O-5)
        self.jaw_mode = "measured"  # per frame (jaw.participation); the fixed maps stay for the comparison
        self.face_tris = (self.corr.v_weight[self.tm.T] > 0).any(1)

    def rig_jaw_weights(self):
        """Per MediaPipe landmark, the jaw-bone skin weight of Gollum at the landmark's place on his skin (the fit):
        the source jaw motion is removed exactly where and as much as Gollum's own rig will put it back, so the morph
        keeps only what the rig does not do (no double jaw, no missing jaw at the lips and corners). None without a
        jaw control or skin."""
        if not (self.jaw_info and self.tm.skin):
            return None
        bone = int(self.jaw_info["bone_id"])
        wv = np.zeros(len(self.tm.V))
        for row, pairs in self.tm.skin.items():
            wv[row] = sum(float(w) for b, w in pairs if int(b) == bone)
        To = self.tm.T[self.mk["outer"][self.tm.T].all(1)]
        tri, bary, _, _ = G.closest_on_triangles(self.fit.S_fit, self.tm.V, To)
        return np.clip((bary * wv[To[tri]]).sum(1), 0.0, 1.0)

    # -- transfer ------------------------------------------------------------------------------------------------------

    def plain(self, method, S0, S1):
        return tr.METHODS[method](self.setup, S0, S1)

    def hybrid(self, S0, S1, method="dt_anchored", guard=True, jaw_max_deg=None, partial=False):
        """Jaw separated: (jaw fraction, rest-space residual target positions, final posed positions, angle). The rest
        space residual is kept off the eyeballs (`transfer.eye_guard`).

        The performer's **whole** rigid jaw motion is always taken out of the source; the jaw slider gets
        angle / `jaw_max_deg` clamped to 0..100 % (default `jaw_max_deg` = Gollum's own open angle = "same angle").
        An opening beyond Gollum's range is therefore lost, not pushed into the morph: Manu's take (25° against
        Gollum's range) showed that a jaw remainder in the morph drags the lower lip down to the chin while the chin,
        held by the neck, cannot follow (research doc §6.3). `partial=True` keeps the old behaviour for comparison."""
        angle, R, t = jaw.estimate(S0, S1, self.mandible)
        open_deg = (self.jaw_info or {}).get("open_degrees") or 0.0
        ref = jaw_max_deg or self.jaw_max_deg or open_deg
        f = min(max(jaw.gollum_fraction(angle, ref), 0.0), 1.0)
        S_res = S1
        if f > 0:
            q = min(1.0, f * open_deg / angle) if partial else 1.0
            Rq, tq = (R, t) if q >= 1.0 else (_rot_fraction(R, q), None)
            if tq is None:
                tq = _partial_t(S0[self.mandible], R, t, q, Rq)
            w = (jaw.participation(S0, S1, Rq, tq, self.Tm) if self.jaw_mode == "measured"
                 else self.jaw_w_modes[self.jaw_mode])
            S_res = jaw.remove(S1, Rq, tq, w)
        X_res = self.plain(method, S0, S_res)
        if guard:
            X_res = tr.eye_guard(self.tm.V, X_res, self.eyes, T=self.tm.T)
        return f, X_res, self.posed(X_res, f), angle

    def posed(self, X, f):
        if not f:
            return X
        M, t = io.jaw_affines(self.info, self.tm, f)
        return jaw.skin(X, M, t)

    # -- measures ------------------------------------------------------------------------------------------------------

    def measure(self, X, S0=None, S1=None, intersections=True):
        V0 = self.tm.V
        out = dict(max_disp_r=float(np.linalg.norm(X - V0, axis=1).max() / self.r))
        out["triangles"] = mt.triangle_quality(V0, X, self.tm.T, self.face_tris)
        out["edges"] = mt.edge_strain(V0, X, self.tm.T)
        out["smoothness"] = mt.smoothness(V0, X, self.tm.T)
        out["symmetry"] = mt.symmetry_error(V0, X, self.partners)
        out["eyes"] = mt.eye_clearance(V0, X, self.eyes, self.r)
        outside = self.corr.v_weight <= 1e-6
        out["outside_region_max_disp_r"] = float(np.linalg.norm((X - V0)[outside], axis=1).max() / self.r)
        if intersections:
            if not hasattr(self, "_rest_si"):
                self._rest_si = mt.self_intersections(V0, self.tm.T, self.face_tris, pairs=True)
            si = mt.self_intersections(X, self.tm.T, self.face_tris, pairs=True)
            out["self_intersections"] = dict(total=len(si), new=len(si - self._rest_si), rest=len(self._rest_si))
        if S0 is not None:
            src = mt.feature_ratios(S1, ft.MARKER_MAP)
            src0 = mt.feature_ratios(S0, ft.MARKER_MAP)
            tgt = mt.feature_ratios(X, self.mk["rows"])
            tgt0 = mt.feature_ratios(V0, self.mk["rows"])
            out["feature_change"] = {k: dict(source=src[k] - src0[k], target=tgt[k] - tgt0[k]) for k in src}
            d_src = np.array([(S1 - S0)[lm] for lm in ft.MARKER_MAP.values()])
            fid = mt.direction_fidelity(V0, X, self.mk["rows"], d_src, self.fit.srt[1])
            out["direction_cos_median"] = float(np.median(list(fid.values()))) if fid else None
            out["direction_cos_min"] = float(min(fid.values())) if fid else None
        return out

    def profile(self) -> dict:
        """The character mapping profile (research doc §4): markers by VertexId, contours, parameters and the
        correspondence by VertexId (recomputable in seconds; stored to show the format)."""
        vid = [int(v) for v in self.tm.vids]
        c = self.corr
        return dict(
            schema="mirai-face-retarget-profile/0 (spike, PROVISIONAL)",
            scene=self.info.path.name, object_id=self.tm.object_id, object=self.tm.name,
            vertices=len(vid), source="MediaPipe canonical face (468) + tessellation (852)",
            markers={n: dict(vertex=vid[r], mediapipe=ft.MARKER_MAP[n]) for n, r in self.mk["rows"].items()},
            contours={k: {h: np.round(v[h], 6).tolist() for h in ("upper", "lower")}
                      for k, v in self.mk["contours"].items()},
            parameters=dict(coverage_near_r=0.25, coverage_far_r=0.9, oval_band_r=1.2, inner_stiffness=0.02,
                            jaw_mapping="same angle / captured open angle, clamped 0..100 %"),
            jaw=self.jaw_info,
            correspondence={str(vid[i]): [int(c.v_tri[i]), *np.round(c.v_bary[i], 5).tolist(),
                                          round(float(c.v_weight[i]), 4)]
                            for i in range(len(vid)) if c.v_weight[i] > 0},
        )


def _rot_fraction(R, q):
    """Rotation by the fraction q of R's angle about the same axis."""
    ang = math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2)))
    if ang < 1e-12:
        return np.eye(3)
    axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(ang))
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    a = q * ang
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def _partial_t(P, R, t, q, Rq):
    """Translation of the partial rigid motion that moves the mandible centroid the fraction q of the way."""
    c = P.mean(0)
    full = R @ c + t
    return c + q * (full - c) - Rq @ c


# -- source states -----------------------------------------------------------------------------------------------------


def recover(cap, resolution, ref, k, focal, canon):
    """Simulated / real MediaPipe output -> aligned source space: perspective-correct un-projection with the depth
    calibration k (`mediapipe_face.unproject`), then Procrustes on the stable points onto `ref` (head motion out)."""
    pts, M = cap
    return mf.align_to(mf.unproject(pts, resolution, M, focal, k, canon), ref)


def recover_frei(pts, resolution, ref, k):
    """The orthographic alternative (AD-050 "Frei" + depth scale), kept for the comparison in the doc §5.3."""
    P = mf.align_to(mf.frei(pts, resolution), ref)
    c = P.mean(0)
    P[:, 2] = c[2] + (P[:, 2] - c[2]) * k
    return mf.align_to(P, ref)


SYN_RES, SYN_FOCAL = (640, 480), 600.0  # the synthetic camera (make_sample_face_mesh.FOCAL_PX)
SYN_POSES = dict(neutral=dict(yaw=2.0, pitch=-1.0, roll=0.5, distance=45.0),
                 compressed=dict(yaw=-6.0, pitch=4.0, roll=-2.0, distance=43.0, shift=(0.8, -0.5)),
                 stretched=dict(yaw=9.0, pitch=-7.0, roll=3.0, distance=48.0, shift=(-1.0, 1.2)))


def synthetic_states(C, log=print, noise_px=0.5):
    clean = dict(neutral=C, compressed=mf.expression(C, "compressed"), stretched=mf.expression(C, "stretched"))
    cap = {n: mf.capture(P, noise_px=noise_px, seed=i + 1, **SYN_POSES[n]) for i, (n, P) in enumerate(clean.items())}
    k = mf.calibrate_depth(cap["neutral"][0], SYN_RES, cap["neutral"][1], SYN_FOCAL, C, C)
    N = recover(cap["neutral"], SYN_RES, C, k, SYN_FOCAL, C)
    rec = dict(neutral=N)
    for name in ("compressed", "stretched"):
        rec[name] = recover(cap[name], SYN_RES, N, k, SYN_FOCAL, C)
    log(f"  synthetic capture: z gain 0.78 simulated, noise {noise_px} px, depth calibration k = {k:.3f} "
        f"(ideal {1 / 0.78:.3f})")
    return dict(clean=clean, captured=rec, k=k, cap=cap)


def source_recovery_study(C, log=print):
    """How much of the recovered *deformation* (expression minus neutral) is capture error: orthographic Frei vs.
    perspective-correct un-projection, with and without pixel noise (synthetic poses SYN_POSES)."""
    rows = []
    for noise in (0.0, 0.5):
        syn = synthetic_states(C, lambda *_: None, noise)
        cap, clean = syn["cap"], syn["clean"]
        n0 = mf.align_to(mf.frei(cap["neutral"][0], SYN_RES), C)
        k_f = mf.depth_scale(n0, C)
        Nf = recover_frei(cap["neutral"][0], SYN_RES, C, k_f)
        for mode in ("frei", "perspective"):
            row = dict(mode=mode, noise_px=noise, k=k_f if mode == "frei" else syn["k"])
            for name in ("compressed", "stretched"):
                if mode == "frei":
                    d = recover_frei(cap[name][0], SYN_RES, Nf, k_f) - Nf
                else:
                    d = syn["captured"][name] - syn["captured"]["neutral"]
                d_true = mf.align_to(clean[name], C) - C
                e = np.linalg.norm(d - d_true, axis=1)
                row[name] = dict(delta_error_rms_cm=float(np.sqrt((e ** 2).mean())), delta_error_max_cm=float(e.max()),
                                 true_delta_max_cm=float(np.linalg.norm(d_true, axis=1).max()))
            rows.append(row)
            log(f"  source recovery {mode:11s} noise {noise} px, k {row['k']:.3f}: deformation error rms/max "
                f"compressed {row['compressed']['delta_error_rms_cm']:.3f}/{row['compressed']['delta_error_max_cm']:.3f}"
                f" cm, stretched {row['stretched']['delta_error_rms_cm']:.3f}/"
                f"{row['stretched']['delta_error_max_cm']:.3f} cm")
    return rows


# -- studies -----------------------------------------------------------------------------------------------------------


def head_motion_study(ch: "Character", C, log=print):
    """A neutral face filmed in different head poses must give (almost) no deformation on Gollum."""
    ref = mf.capture(C, yaw=0, pitch=0, distance=45.0)
    k = mf.calibrate_depth(ref[0], SYN_RES, ref[1], SYN_FOCAL, C, C)
    N_ref = recover(ref, SYN_RES, C, k, SYN_FOCAL, C)
    ref_m = mf.matrix_frontal(ref[0], SYN_RES, ref[1])
    k_f = mf.depth_scale(mf.align_to(mf.frei(ref[0], SYN_RES), C), C)
    ref_f = recover_frei(ref[0], SYN_RES, C, k_f)
    rows = []
    for yaw, pitch, roll, dist, noise in ((10, 0, 0, 45, 0), (20, 0, 0, 45, 0), (30, 0, 0, 45, 0), (0, 12, 0, 45, 0),
                                          (0, -12, 0, 45, 0), (15, -8, 5, 38, 0), (15, -8, 5, 55, 0), (0, 0, 0, 45, 0.5),
                                          (15, -8, 5, 45, 0.5)):
        cap = mf.capture(C, yaw=yaw, pitch=pitch, roll=roll, distance=dist, noise_px=noise, seed=7)
        P = recover(cap, SYN_RES, N_ref, k, SYN_FOCAL, C)
        X = ch.plain("dt_local", N_ref, P)
        Pm = mf.matrix_frontal(cap[0], SYN_RES, cap[1])
        Pm = Pm - Pm.mean(0) + ref_m.mean(0)
        Pf = recover_frei(cap[0], SYN_RES, ref_f, k_f)
        rows.append(dict(yaw=yaw, pitch=pitch, roll=roll, distance_cm=dist, noise_px=noise,
                         procrustes_rms_cm=float(np.sqrt(((P - N_ref) ** 2).sum(1).mean())),
                         frei_procrustes_rms_cm=float(np.sqrt(((Pf - ref_f) ** 2).sum(1).mean())),
                         matrix_rms_cm=float(np.sqrt(((Pm - ref_m) ** 2).sum(1).mean())),
                         gollum_max_disp_r=float(np.linalg.norm(X - ch.tm.V, axis=1).max() / ch.r)))
        log(f"  head motion yaw {yaw:3} pitch {pitch:4} roll {roll} dist {dist} noise {noise}: source rms "
            f"perspective+Procrustes {rows[-1]['procrustes_rms_cm']:.3f} cm / Frei+Procrustes "
            f"{rows[-1]['frei_procrustes_rms_cm']:.3f} / matrix only {rows[-1]['matrix_rms_cm']:.3f} cm, "
            f"Gollum max {rows[-1]['gollum_max_disp_r']:.4f} r")
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default=str(DEFAULT_SCENE))
    ap.add_argument("--object", type=int, default=DEFAULT_OBJECT, help="object id of the head (default 9)")
    ap.add_argument("--model", default=None, help="face_landmarker.task (default: the face_tracking_mediapipe copy)")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--frozen-scene", default=None, help="a Mirai scene with frozen Face Mesh objects (AD-050 §6)")
    ap.add_argument("--neutral", default=None, help="frozen object name of the neutral face")
    ap.add_argument("--deformed", default=None, help="comma-separated frozen object names (first = compressed)")
    ap.add_argument("--facemesh", default=None, help="a .facemesh.npz (AD-050 §3)")
    ap.add_argument("--neutral-row", type=int, default=None)
    ap.add_argument("--deformed-rows", default=None, help="comma-separated row numbers")
    ap.add_argument("--vfov", type=float, default=mf.MEDIAPIPE_VERTICAL_FOV_DEG,
                    help="vertical field of view the matrices were computed with (MediaPipe: 63)")
    ap.add_argument("--jaw-max-deg", type=float, default=None,
                    help="performer jaw angle that opens Gollum's jaw 100 %% (default: Gollum's own open angle)")
    ap.add_argument("--by-frame", action="store_true",
                    help="--neutral-row / --deformed-rows are source frame numbers (as in 'Face Mesh Frame 042')")
    ap.add_argument("--no-figures", action="store_true", help="skip the pictures (no matplotlib needed)")
    ap.add_argument("--quick", action="store_true", help="skip the slow studies (intersections, head motion)")
    ap.add_argument("--list-objects", action="store_true", help="print the scene's objects (to pick --object)")
    a = ap.parse_args(argv)
    if a.list_objects:
        _print_objects(a.scene)
        return 0
    for label, path in (("--scene", a.scene), ("--facemesh", a.facemesh), ("--frozen-scene", a.frozen_scene)):
        if path and not Path(path).is_file():
            hint = ""
            if label == "--facemesh":
                hint = " (analyze_video writes into experiments/face_tracking_mediapipe/recordings/)"
            print(f"{label}: file not found: {path}{hint}")
            return 2
    if a.facemesh and a.deformed_rows is None or a.frozen_scene and a.deformed is None:
        print("give the two deformed shapes: --deformed-rows C,S (with --facemesh) or --deformed \"C,S\"")
        return 2
    ids = {row[0] for row in io.load_scene(a.scene).objects}
    if a.object not in ids:
        print(f"Object {a.object} is not in {Path(a.scene).name}. Pick the visible head with skin and pass --object N:")
        _print_objects(a.scene)
        return 2
    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    log_lines = []

    def log(s):
        print(s)
        log_lines.append(s)

    C = mf.canonical(a.model)
    log(f"Scene {Path(a.scene).name}, object {a.object}")
    ch = Character(a.scene, a.object, C, log)
    ch.jaw_max_deg = a.jaw_max_deg
    log(f"  target '{ch.tm.name}': {len(ch.tm.V)} vertices, {len(ch.tm.faces)} faces, {len(ch.tm.T)} triangles; "
        f"skin rows {len(ch.tm.skin)}; morphs {list(ch.tm.morphs)}; eye radius r = {ch.r:.4f}")
    log(f"  setup timing: " + ", ".join(f"{k} {v:.2f}" for k, v in ch.timing.items()))
    if not (ch.jaw_info and ch.jaw_info.get("open_degrees")):
        log("  NOTE: this scene has no jaw control with an open pose (AD-044) - the jaw stays inside the morph")
    results = dict(target=dict(name=ch.tm.name, vertices=len(ch.tm.V), faces=len(ch.tm.faces),
                               triangles=len(ch.tm.T), eye_radius=ch.r, jaw=ch.jaw_info,
                               free_rows=int((~ch.setup.fixed()).sum()),
                               covered_rows=int((ch.corr.v_weight > 0).sum())), timing=ch.timing)
    results["fit_log"] = ch.fit.log

    # source
    real = a.frozen_scene or a.facemesh
    if a.frozen_scene:
        names = [n.strip() for n in a.deformed.split(",")]
        shapes = mf.frozen_objects(a.frozen_scene, ([a.neutral] if a.neutral else []) + names)
        if a.neutral:
            N_src, defs = shapes[0], shapes[1:]
        else:
            N_src, defs = None, shapes
        states = _real_states(C, N_src, defs, names, log)
    elif a.facemesh:
        rows = [int(x) for x in a.deformed_rows.split(",")]
        frames, meta = mf.facemesh_frames(a.facemesh, ([a.neutral_row] if a.neutral_row is not None else []) + rows,
                                          by_frame=a.by_frame)
        res = tuple(meta["resolution"])
        if all(f["matrix"] is not None for f in frames):  # perspective-correct (doc §5.3); FOV = MediaPipe's
            foc = mf.focal_px(res, a.vfov)
            ks = [mf.calibrate_depth(f["norm"], res, f["matrix"], foc, C, C) for f in frames[:1 if a.neutral_row
                                                                                               is not None else 2]]
            k = float(np.mean(ks))
            shapes = [mf.unproject(f["norm"], res, f["matrix"], foc, k, C) for f in frames]
            log(f"  facemesh: perspective un-projection, focal {foc:.0f} px, depth calibration k = {k:.3f}")
        else:
            shapes = [f["frei"] for f in frames]
            log("  facemesh: no matrix -> orthographic Frei shapes")
        N_src, defs = (shapes[0], shapes[1:]) if a.neutral_row is not None else (None, shapes)
        states = _real_states(C, N_src, defs, [f"row {r}" for r in rows], log, calibrate=not frames[0]["matrix"]
                              is not None)
    else:
        syn = synthetic_states(C, log)
        states = dict(syn["captured"], pseudo_neutral=False)
        results["synthetic"] = dict(depth_calibration_k=syn["k"], poses=SYN_POSES, noise_px=0.5, z_gain=0.78,
                                    focal_px=SYN_FOCAL, resolution=SYN_RES)
        results["source_recovery"] = source_recovery_study(C, log)

    N, K, S = states["neutral"], states["compressed"], states["stretched"]
    # 1. neutral preservation
    X_id = ch.plain("dt_local", N, N)
    results["neutral_preservation_max_r"] = float(np.abs(X_id - ch.tm.V).max() / ch.r)
    log(f"  identity source -> max |Δ| = {results['neutral_preservation_max_r']:.2e} r")

    # 2. methods
    shapes_out = {}
    results["methods"] = {}
    for name, S1 in (("compressed", K), ("stretched", S)):
        for m in ("rbf", "dense", "dt", "dt_local"):
            t0 = time.perf_counter()
            X = ch.plain(m, N, S1)
            dt_ms = (time.perf_counter() - t0) * 1000
            shapes_out[(name, m)] = X
            res = ch.measure(X, N, S1, intersections=not a.quick)
            res["time_ms"] = dt_ms
            results["methods"][f"{name}/{m}"] = res
        t0 = time.perf_counter()
        f, X_res, X_fin, angle = ch.hybrid(N, S1)
        dt_ms = (time.perf_counter() - t0) * 1000
        shapes_out[(name, "hybrid_rest")] = X_res
        shapes_out[(name, "hybrid")] = X_fin
        res = ch.measure(X_fin, N, S1, intersections=not a.quick)
        rig = ch.measure(ch.posed(ch.tm.V, f), intersections=not a.quick) if f else None
        res.update(time_ms=dt_ms, jaw_angle_deg=angle, jaw_fraction=f,
                   residual_max_r=float(np.linalg.norm(X_res - ch.tm.V, axis=1).max() / ch.r),
                   residual_flipped=ch.measure(X_res, intersections=False)["triangles"]["flipped"],
                   rig_only=None if rig is None else dict(flipped=rig["triangles"]["flipped"],
                                                         self_intersections=rig.get("self_intersections")))
        results["methods"][f"{name}/hybrid"] = res
        f2, _, X_na, _ = ch.hybrid(N, S1, method="dt_local")  # the same without the marker anchors
        res_na = ch.measure(X_na, N, S1, intersections=not a.quick)
        results["methods"][f"{name}/hybrid_no_anchors"] = res_na
        shapes_out[(name, "hybrid_no_anchors")] = X_na
        dense_fc = results["methods"][f"{name}/dense"]["feature_change"]
        for key in ("hybrid", "hybrid_no_anchors", "dt_local"):
            fc = results["methods"][f"{name}/{key}"]["feature_change"]
            results["methods"][f"{name}/{key}"]["feature_vs_dense"] = {
                k: (fc[k]["target"] / dense_fc[k]["target"] if abs(dense_fc[k]["target"]) > 1e-3 else None)
                for k in fc}
        # double application: dense (which already carries the jaw drop) + the jaw rig on top
        X_dbl = ch.posed(shapes_out[(name, "dense")], f)
        shapes_out[(name, "double")] = X_dbl
        chin = ch.mk["rows"]["menton"]
        results["methods"][f"{name}/double_jaw"] = dict(
            jaw_fraction=f, menton_drop_r=float((ch.tm.V[chin, 1] - X_dbl[chin, 1]) / ch.r),
            menton_drop_hybrid_r=float((ch.tm.V[chin, 1] - X_fin[chin, 1]) / ch.r),
            menton_drop_dense_r=float((ch.tm.V[chin, 1] - shapes_out[(name, 'dense')][chin, 1]) / ch.r))
        log(f"  {name}: jaw {angle:.1f}° -> {100 * f:.0f} %; " + ", ".join(
            f"{m} max {results['methods'][f'{name}/{m}']['max_disp_r']:.3f} r / flips "
            f"{results['methods'][f'{name}/{m}']['triangles']['flipped']}"
            for m in ("rbf", "dense", "dt", "dt_local", "hybrid")))

    # 3. exaggeration of the hybrid morph (weights like Mirai's sliders -100 .. 200 %, the jaw scaled and clamped)
    results["exaggeration"] = {}
    for name in ("compressed", "stretched"):
        f = results["methods"][f"{name}/hybrid"]["jaw_fraction"]
        d = shapes_out[(name, "hybrid_rest")] - ch.tm.V
        for w in (-1.0, -0.5, 1.5, 2.0):
            X = ch.posed(ch.tm.V + w * d, min(max(w * f, 0.0), 1.0))
            shapes_out[(name, f"hybrid_{w:+.1f}")] = X
            r_ = ch.measure(X, intersections=not a.quick)
            results["exaggeration"][f"{name}/{w:+.1f}"] = dict(
                flipped=r_["triangles"]["flipped"], area_ratio_min=r_["triangles"]["area_ratio_min"],
                eyes=r_["eyes"], self_intersections=r_.get("self_intersections"),
                stretch_max=r_["edges"]["stretch_max"])
        Xd = ch.tm.V + 2.0 * (shapes_out[(name, "dense")] - ch.tm.V)
        r_ = ch.measure(Xd, intersections=not a.quick)
        results["exaggeration"][f"{name}/dense+2.0"] = dict(flipped=r_["triangles"]["flipped"],
                                                            self_intersections=r_.get("self_intersections"),
                                                            eyes=r_["eyes"])

    # 4. no neutral: the midpoint of Compressed and Stretched as a stand-in, and one bipolar morph C -> S
    Kn = mf.align_to(K, S)
    Mid = 0.5 * (Kn + S)
    Mid = mf.align_to(Mid, N)
    Kn, Sn = mf.align_to(K, Mid), mf.align_to(S, Mid)
    nn = {}
    for name, S1, Sm in (("compressed", K, Kn), ("stretched", S, Sn)):
        f_t, _, X_true, _ = ch.hybrid(N, S1)
        f_p, _, X_pseudo, _ = ch.hybrid(Mid, Sm)
        nn[name] = dict(error_max_r=float(np.linalg.norm(X_pseudo - X_true, axis=1).max() / ch.r),
                        error_mean_face_r=float(np.linalg.norm(X_pseudo - X_true, axis=1)[ch.corr.v_weight > 0.5]
                                                .mean() / ch.r), jaw_true=f_t, jaw_pseudo=f_p)
        shapes_out[(name, "pseudo")] = X_pseudo
    f_cs, X_cs_res, _, ang_cs = ch.hybrid(Kn, Sn)
    d_cs = X_cs_res - ch.tm.V
    shapes_out[("cs", "bipolar_rest")] = X_cs_res
    for w in (-0.5, 0.5, 1.0):
        shapes_out[("cs", f"{w:+.1f}")] = ch.posed(ch.tm.V + w * d_cs, min(max(w * f_cs, 0.0), 1.0))
    nn["bipolar"] = dict(jaw_angle_deg=ang_cs, jaw_fraction=f_cs,
                         vs_true_stretched_at_plus50_max_r=float(np.linalg.norm(
                             shapes_out[("cs", "+0.5")] - shapes_out[("stretched", "hybrid")], axis=1).max() / ch.r),
                         vs_true_compressed_at_minus50_max_r=float(np.linalg.norm(
                             shapes_out[("cs", "-0.5")] - shapes_out[("compressed", "hybrid")], axis=1).max() / ch.r))
    results["no_neutral"] = nn
    log(f"  no neutral: {json.dumps(nn, default=float)}")

    # 5. head motion
    if not a.quick and not real:
        results["head_motion"] = head_motion_study(ch, C, log)

    # 6. per-frame cost for a recording (path B, offline)
    t0 = time.perf_counter()
    for _ in range(20):
        ch.plain("dt_local", N, S)
    per = (time.perf_counter() - t0) / 20
    results["per_frame_ms"] = dict(dt_local=per * 1000)
    n = len(ch.tm.V)
    results["cache_estimate"] = dict(bytes_per_frame_float32=n * 12, mb_per_minute_30fps=n * 12 * 1800 / 1e6,
                                     mb_per_minute_30fps_face_only=int((ch.corr.v_weight > 0).sum()) * 12 * 1800 / 1e6)

    # outputs
    try:
        import matplotlib  # noqa: F401  (pictures only; not a Mirai dependency)
    except ImportError:
        a.no_figures = True
        log("  matplotlib missing: no pictures (pip install matplotlib, or --no-figures)")
    if not a.no_figures:
        import figures

        figures.make_all(ch, C, states, shapes_out, results, out / "figures")
    copy = out / f"{Path(a.scene).stem}_retarget_spike.mirai.json"
    fK = results["methods"]["compressed/hybrid"]["jaw_fraction"]
    fS = results["methods"]["stretched/hybrid"]["jaw_fraction"]
    targets = {
        f"MP Compressed (Kiefer {round(100 * fK)} %)": shapes_out[("compressed", "hybrid_rest")] - ch.tm.V,
        f"MP Stretched (Kiefer {round(100 * fS)} %)": shapes_out[("stretched", "hybrid_rest")] - ch.tm.V,
        f"MP Compressed-Stretched (Kiefer {round(100 * f_cs)} % bei 100 %)": d_cs,
        "MP Stretched dense (Vergleich, ohne Kiefer)": shapes_out[("stretched", "dense")] - ch.tm.V,
    }
    io.write_scene_copy(ch.info, ch.tm, targets, copy)
    log(f"  scene copy with {len(targets)} morph targets: {copy}")
    (out / "profile.json").write_text(json.dumps(ch.profile(), indent=1), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(results, indent=1, default=float), encoding="utf-8")
    (out / "log.txt").write_text("\n".join(log_lines), encoding="utf-8")
    return 0


def _print_objects(scene):
    for row in io.load_scene(scene).objects:
        print("  id {:>3}  {:<40} hidden {!s:<5} V {:>6} F {:>6} skin {!s:<5} targets {} bone {} eye {}".format(*row))


def _real_states(C, N_src, defs, names, log, calibrate=True):
    """Real input: align everything to the canonical face, calibrate depth on the neutral (or the midpoint) unless
    the shapes are already calibrated (`unproject`)."""
    if len(defs) < 2:
        raise SystemExit("need two deformed shapes (compressed, stretched)")
    pseudo = N_src is None
    base = N_src if not pseudo else 0.5 * (mf.align_to(defs[0], defs[1]) + defs[1])
    base = mf.align_to(base, C)
    k = mf.depth_scale(base, C) if calibrate else 1.0
    log(f"  real input {names}: depth calibration k = {k:.3f}" + (" (no neutral: midpoint stands in)" if pseudo else ""))

    def cal(P, ref):
        P = mf.align_to(P, ref)
        c = P.mean(0)
        P[:, 2] = c[2] + (P[:, 2] - c[2]) * k
        return mf.align_to(P, ref)

    N = cal(base, C)
    return dict(neutral=N, compressed=cal(defs[0], N), stretched=cal(defs[1], N), pseudo_neutral=pseudo)


if __name__ == "__main__":
    sys.exit(main())
