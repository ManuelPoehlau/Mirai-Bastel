"""Guided eye test (the most important measurement): can MediaPipe tell gaze directions, blinks and lid positions
apart on this PC and camera - and does it stay stable when the head turns?

    python eye_test.py                 # webcam 0, protocol at 640x480 + the same frames scaled to 480x360 and 320x240
    python eye_test.py --res 480x360 --no-multi-res

About 2.5 minutes. The window says what to do (German); each step has 2 s to get there and 3 s of recording
(head sweeps: 6 s). Keep the head still unless the step says otherwise. Q aborts.

Every captured frame also goes through two more landmarkers on scaled-down copies, so all resolutions see the very
same eye movements. Output (results/eye_test_<time>.*):
  .json  per step and resolution: means, spreads, separability (d') of each direction pair, blink count,
         wink side check, head-sweep coupling; the calibration
  .md    the tables for the report
  calibration_<time>.json   per-person calibration for tracker.py / analyze_video.py (--calib)
  recordings/eye_test_<time>.avi  the protocol video (MJPG, stays on this PC, git-ignored) for re-analysis
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

import common
import gaze
from pipeline import FacePipeline

# key, German instruction, prep s, record s
STEPS = [
    ("center", "Geradeaus IN DIE KAMERA schauen. Kopf still.", 3, 3),
    ("left", "Nur die Augen: ganz nach LINKS (deine linke Seite). Kopf still.", 2, 3),
    ("right", "Nur die Augen: ganz nach RECHTS (deine rechte Seite). Kopf still.", 2, 3),
    ("up", "Nur die Augen: nach OBEN. Kopf still.", 2, 3),
    ("down", "Nur die Augen: nach UNTEN (nicht ganz zu). Kopf still.", 2, 3),
    ("center2", "Wieder geradeaus in die Kamera.", 2, 3),
    ("half_left", "Nur die Augen: HALB nach links.", 2, 3),
    ("half_right", "Nur die Augen: HALB nach rechts.", 2, 3),
    ("nose", "Finger 15 cm vor die Nasenspitze halten und ihn ansehen (beide Augen zur Nase).", 3, 3),
    ("blink3", "Geradeaus schauen und DREIMAL normal blinzeln.", 2, 4),
    ("wink_left", "Nur das LINKE Auge (dein linkes) schliessen, rechtes offen.", 2, 3),
    ("wink_right", "Nur das RECHTE Auge (dein rechtes) schliessen, linkes offen.", 2, 3),
    ("half_closed", "Beide Augen HALB schliessen (Schlafzimmerblick), geradeaus.", 2, 3),
    ("squint", "Augen zusammenkneifen (wie gegen die Sonne).", 2, 3),
    ("wide", "Augen weit aufreissen.", 2, 3),
    ("closed", "Beide Augen ganz schliessen.", 2, 3),
    ("head_yaw", "Blick FEST auf die Kamera, Kopf langsam etwas nach links und rechts drehen.", 2, 6),
    ("head_pitch", "Blick FEST auf die Kamera, Kopf langsam etwas nicken (hoch und runter).", 2, 6),
    ("head_left_look_center", "Kopf ca. 15 Grad nach links drehen, Augen auf die Kamera.", 3, 3),
    ("head_right_look_center", "Kopf ca. 15 Grad nach rechts drehen, Augen auf die Kamera.", 3, 3),
]
# The subject's own left = viewer's right = key "R" in the unmirrored image; looking to one's own left = gaze_x +.
PAIRS = [("left", "right", "gaze_x"), ("center", "left", "gaze_x"), ("center", "right", "gaze_x"),
         ("up", "down", "gaze_y"), ("center", "up", "gaze_y"), ("center", "down", "gaze_y"),
         ("center", "half_left", "gaze_x"), ("center", "half_right", "gaze_x"),
         ("center", "nose", "nasal")]


def frame_record(values, t):
    if values is None:
        return dict(t=t, face=False)
    raw, bs, head = values["raw"], values["bs"], values["head"]
    return dict(t=t, face=True,
                raw={e: dict(side=raw[e].side, height=raw[e].height, openness=raw[e].openness,
                             width_px=raw[e].width_px, iris_px=raw[e].iris_px) for e in gaze.EYES},
                bs={k: bs.get(k, 0.0) for k in gaze.EYE_BLENDSHAPES},
                head=head)


def calibrate(steps_data) -> gaze.Calibration:
    def med(step, e, k):
        v = [f["raw"][e][k] for f in steps_data.get(step, []) if f["face"]]
        return float(np.median(v)) if v else None

    c = gaze.Calibration.default()
    c.source = "eye_test " + time.strftime("%Y-%m-%d %H:%M")
    for e in gaze.EYES:
        n = {k: med("center", e, k) for k in ("side", "height", "openness")}
        if None in n.values():
            continue
        c.neutral[e] = n
        # own left look: viewer-right eye "R" goes temple-ward, "L" nose-ward; own right look: the opposite.
        temple_step, nasal_step = ("left", "right") if e == "R" else ("right", "left")
        for attr, step, sign in (("side_pos", temple_step, 1), ("side_neg", nasal_step, -1)):
            v = med(step, e, "side")
            if v is not None and sign * (v - n["side"]) > 0.01:
                getattr(c, attr)[e] = sign * (v - n["side"])
        for attr, step, sign in (("height_pos", "up", 1), ("height_neg", "down", -1)):
            v = med(step, e, "height")
            if v is not None and sign * (v - n["height"]) > 0.005:
                getattr(c, attr)[e] = sign * (v - n["height"])
    return c


def derived(f, calib, left_means):
    """Calibrated values of one stored frame."""
    raw = {e: gaze.EyeRaw(**f["raw"][e]) for e in gaze.EYES}
    n = gaze.normalize(raw, calib)
    g = gaze.blendshape_gaze(f["bs"], left_means)
    return dict(gaze_x=n["gaze_x"], gaze_y=n["gaze_y"], nasal=-(n["L"]["side"] + n["R"]["side"]) / 2,
                L_side=n["L"]["side"], R_side=n["R"]["side"], L_close=n["L"]["closure"], R_close=n["R"]["closure"],
                bs_gaze_x=g["gaze_x"], bs_gaze_y=g["gaze_y"], bs_nasal=-(g["L"]["side"] + g["R"]["side"]) / 2,
                L_blink=g["L"]["blink"], R_blink=g["R"]["blink"],
                yaw=f["head"]["yaw"] if f["head"] else None, pitch=f["head"]["pitch"] if f["head"] else None,
                eye_px=(raw["L"].width_px + raw["R"].width_px) / 2)


def dprime(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return None
    sd = np.sqrt((a.var() + b.var()) / 2) + 1e-9
    return float(abs(a.mean() - b.mean()) / sd)


def count_blinks(values, thr=0.5):
    v = np.asarray([x for x in values if x is not None], float)
    if len(v) < 3:
        return 0
    above = v > thr
    return int(np.sum(above[1:] & ~above[:-1]))


def analyse(data, calib, left_means):
    """data: step -> list of frame records (one resolution). -> dict of tables."""
    D = {s: [derived(f, calib, left_means) for f in fr if f["face"]] for s, fr in data.items()}
    face_rate = {s: (sum(f["face"] for f in fr) / len(fr) if fr else 0.0) for s, fr in data.items()}
    keys = ("gaze_x", "gaze_y", "nasal", "L_side", "R_side", "L_close", "R_close", "bs_gaze_x", "bs_gaze_y",
            "bs_nasal", "L_blink", "R_blink", "yaw", "pitch", "eye_px")
    steps = {}
    for s, rows in D.items():
        steps[s] = dict(n=len(rows), face_rate=face_rate[s])
        for k in keys:
            v = [r[k] for r in rows if r[k] is not None]
            steps[s][k] = dict(mean=float(np.mean(v)), std=float(np.std(v))) if v else None
    pairs = []
    for a, b, k in PAIRS:
        if a in D and b in D:
            bk = "bs_" + k
            pairs.append(dict(a=a, b=b, value=k,
                              d_landmarks=dprime([r[k] for r in D[a]], [r[k] for r in D[b]]),
                              d_blendshapes=dprime([r[bk] for r in D[a]], [r[bk] for r in D[b]]),
                              delta_landmarks=(np.mean([r[k] for r in D[b]]) - np.mean([r[k] for r in D[a]]))
                              if D[a] and D[b] else None,
                              delta_blendshapes=(np.mean([r[bk] for r in D[b]]) - np.mean([r[bk] for r in D[a]]))
                              if D[a] and D[b] else None))
    blink = dict(
        expected=3,
        bs_count=count_blinks([max(r["L_blink"], r["R_blink"]) for r in D.get("blink3", [])]),
        landmark_count=count_blinks([max(r["L_close"], r["R_close"]) for r in D.get("blink3", [])]),
        face_rate=face_rate.get("blink3"))
    # Wink: own left eye closed -> which values rise? Landmarks: own left eye = viewer-right "R".
    wink = {}
    for s in ("wink_left", "wink_right"):
        rows = D.get(s, [])
        if rows:
            wink[s] = dict(L_close=float(np.mean([r["L_close"] for r in rows])),
                           R_close=float(np.mean([r["R_close"] for r in rows])),
                           L_blink=float(np.mean([r["L_blink"] for r in rows])),
                           R_blink=float(np.mean([r["R_blink"] for r in rows])))
    # Head sweeps while fixating the camera: eye-in-head should move against the head (slope < 0) and stay smooth.
    sweeps = {}
    for s, hk, gk in (("head_yaw", "yaw", "gaze_x"), ("head_pitch", "pitch", "gaze_y")):
        rows = [r for r in D.get(s, []) if r[hk] is not None]
        if len(rows) >= 8:
            h = np.array([r[hk] for r in rows])
            for src in ("", "bs_"):
                g = np.array([r[src + gk] for r in rows])
                A = np.vstack([h, np.ones_like(h)]).T
                coef, *_ = np.linalg.lstsq(A, g, rcond=None)
                resid = g - A @ coef
                r2 = 1 - resid.var() / (g.var() + 1e-12)
                sweeps[f"{s}:{src or 'landmarks'}"] = dict(head_range_deg=float(h.max() - h.min()),
                                                            slope_per_deg=float(coef[0]), r2=float(r2),
                                                            resid_std=float(resid.std()),
                                                            face_rate=face_rate.get(s))
    return dict(steps=steps, pairs=pairs, blink=blink, wink=wink, sweeps=sweeps)


def wink_verdict(w):
    """Which eye do MediaPipe's '...Left' blendshapes describe? From the wink steps."""
    if "wink_left" not in w or "wink_right" not in w:
        return None
    # left_means="subject" maps viewer-right 'R' <- eyeBlinkLeft. Own left wink should raise R_blink then.
    subj = (w["wink_left"]["R_blink"] - w["wink_left"]["L_blink"]) + (w["wink_right"]["L_blink"]
                                                                      - w["wink_right"]["R_blink"])
    lm = (w["wink_left"]["R_close"] - w["wink_left"]["L_close"]) + (w["wink_right"]["L_close"]
                                                                    - w["wink_right"]["R_close"])
    return dict(blendshape_left_means="subject" if subj > 0 else "viewer", blendshape_margin=float(subj),
                landmark_sides_ok=bool(lm > 0), landmark_margin=float(lm))


def markdown(header, res_results, calib_json):
    out = [f"# Eye test {header['time']}", "",
           f"**Machine:** {header.get('cpu_name', header['processor'])}, Python {header['python']}, "
           f"mediapipe {header.get('mediapipe')}", ""]
    if not common.is_reference_pc(header):
        out += ["**NOT the reference PC (Q9550).**", ""]
    out += ["d' = distance of the two step means in units of their frame-to-frame spread (per frame, no "
            "smoothing). Rough reading: < 1 not separable, 1-2 weak, 2-4 usable, > 4 clear.", ""]
    for res, r in res_results.items():
        A = r["analysis"]
        out += [f"## {res}", "", f"Eye width {r['eye_px']:.1f} px (mean, center step); effective analysis rate "
                f"{r['fps']:.1f} frames/s for all resolutions together.", "",
                "| pair | value | d' landmarks | d' blendshapes | delta landmarks | delta blendshapes |",
                "|---|---|---|---|---|---|"]
        f = lambda x, d=2: "-" if x is None else f"{x:+.{d}f}"  # noqa: E731
        for p in A["pairs"]:
            out.append(f"| {p['a']} -> {p['b']} | {p['value']} | {f(p['d_landmarks'], 1)} | "
                       f"{f(p['d_blendshapes'], 1)} | {f(p['delta_landmarks'])} | {f(p['delta_blendshapes'])} |")
        out += ["", "| step | n | face | gaze_x | gaze_y | L/R closure | bs gaze_x | bs gaze_y | L/R blink (bs) "
                    "| head yaw/pitch |", "|---|---|---|---|---|---|---|---|---|---|"]
        for s, v in A["steps"].items():
            g = lambda k: "-" if not v.get(k) else f"{v[k]['mean']:+.2f}±{v[k]['std']:.2f}"  # noqa: E731
            m = lambda k: "-" if not v.get(k) else f"{v[k]['mean']:.2f}"  # noqa: E731
            out.append(f"| {s} | {v['n']} | {100 * v['face_rate']:.0f}% | {g('gaze_x')} | {g('gaze_y')} | "
                       f"{m('L_close')}/{m('R_close')} | {g('bs_gaze_x')} | {g('bs_gaze_y')} | "
                       f"{m('L_blink')}/{m('R_blink')} | {m('yaw')}/{m('pitch')} |")
        b = A["blink"]
        out += ["", f"Blinks counted (expected 3): blendshape {b['bs_count']}, landmarks {b['landmark_count']}.",
                f"Wink check: {json.dumps(r['wink_verdict'])}", ""]
        if A["sweeps"]:
            out += ["| head sweep (eyes on camera) | head range deg | gaze per head deg | R² | residual std |",
                    "|---|---|---|---|---|"]
            for k, s in A["sweeps"].items():
                out.append(f"| {k} | {s['head_range_deg']:.1f} | {s['slope_per_deg']:+.4f} | {s['r2']:.2f} | "
                           f"{s['resid_std']:.3f} |")
            out.append("")
    out += ["## Calibration", "", "```json", calib_json, "```", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    ap.add_argument("--video", default=None, help="re-analyse a recorded protocol video (eye_test_*.avi)")
    ap.add_argument("--res", default="640x480", choices=["640x480", "1280x720"])
    ap.add_argument("--no-multi-res", action="store_true")
    ap.add_argument("--no-save-video", action="store_true")
    a = ap.parse_args()

    header = common.machine_header()
    size = common.RESOLUTIONS[a.res]
    extra = [] if a.no_multi_res else [k for k in ("480x360", "320x240")]
    pipes = {a.res: FacePipeline("video")}
    for k in extra:
        pipes[k] = FacePipeline("video")
    video_times = None
    if a.video:
        cap = cv2.VideoCapture(a.video)
        fps_src = cap.get(cv2.CAP_PROP_FPS) or 15.0
        tpath = os.path.splitext(a.video)[0] + ".times.json"
        if os.path.exists(tpath):  # the live run's real frame times (the AVI's nominal fps is only a label)
            with open(tpath, encoding="utf-8") as fh:
                video_times = json.load(fh)
    else:
        cap, native = common.open_camera(a.camera, *size, backend=a.backend)
        fps_src = None
    stamp = time.strftime("%Y%m%d_%H%M%S")
    vw = None
    if not a.video and not a.no_save_video:
        os.makedirs(common.RECORDINGS_DIR, exist_ok=True)
        vpath = os.path.join(common.RECORDINGS_DIR, f"eye_test_{stamp}.avi")
        vw = cv2.VideoWriter(vpath, cv2.VideoWriter_fourcc(*"MJPG"), 15, size)
    win = "Augen-Test"
    data = {k: {} for k in pipes}
    t_global = time.perf_counter()
    written_times = []
    frame_i = 0
    n_frames = 0
    t_proc = 0.0
    # Steps are driven by wall time (live) or by the video's own time (re-analysis), with a step marker per frame.
    step_plan = []
    t = 0.0
    for key, text, prep, rec in STEPS:
        step_plan.append((key, text, t, t + prep, t + prep + rec))
        t += prep + rec
    total = t
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if (frame.shape[1], frame.shape[0]) != size:
                frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            if a.video:
                now = video_times[frame_i] if video_times and frame_i < len(video_times) else frame_i / fps_src
            else:
                now = time.perf_counter() - t_global
            frame_i += 1
            if now >= total:
                break
            cur = next(sp for sp in step_plan if sp[2] <= now < sp[4])
            key, text, t_a, t_rec, t_end = cur
            recording = now >= t_rec
            if vw is not None:
                vw.write(frame)
                written_times.append(round(now, 4))
            ts = now * 1000.0
            tp0 = time.perf_counter()
            for res_key, pipe in pipes.items():
                img = frame if res_key == a.res else cv2.resize(frame, common.RESOLUTIONS[res_key],
                                                                interpolation=cv2.INTER_AREA)
                r = pipe.process(img, ts)
                if recording:
                    data[res_key].setdefault(key, []).append(frame_record(r["values"], now))
            t_proc += time.perf_counter() - tp0
            n_frames += 1
            if not a.video:
                disp = cv2.flip(frame, 1)  # mirror: easier to follow instructions; data stay unmirrored
                disp = cv2.copyMakeBorder(disp, 0, 90, 0, 0, cv2.BORDER_CONSTANT, value=(30, 30, 30))
                col = (80, 80, 240) if recording else (60, 220, 230)
                cv2.putText(disp, text, (10, size[1] + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (240, 240, 240), 1,
                            cv2.LINE_AA)
                state = f"AUFNAHME {t_end - now:3.1f}s" if recording else f"gleich ... {t_rec - now:3.1f}s"
                step_no = [st[0] for st in STEPS].index(key) + 1
                rate = n_frames / max(t_proc, 1e-6)
                cv2.putText(disp, f"{state}   Schritt {step_no}/{len(STEPS)}   {rate:.0f} Bilder/s   Q = Abbruch",
                            (10, size[1] + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 1, cv2.LINE_AA)
                cv2.circle(disp, (size[0] // 2, 12), 8, (0, 0, 255) if recording else (0, 200, 255), -1)
                cv2.imshow(win, disp)
                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    print("abgebrochen")
                    break
    finally:
        cap.release()
        if vw is not None:
            vw.release()
            with open(os.path.splitext(vpath)[0] + ".times.json", "w", encoding="utf-8") as fh:
                json.dump(written_times, fh)
        cv2.destroyAllWindows()
        for p in pipes.values():
            p.close()

    fps = n_frames / t_proc if t_proc else 0.0
    calib = calibrate(data[a.res])
    calib_json = calib.to_json()
    res_results = {}
    for res_key, d in data.items():
        # One calibration per resolution (each from its own neutral/extremes), as a user would calibrate.
        c = calibrate(d)
        A = analyse(d, c, "subject")
        eye = A["steps"].get("center", {}).get("eye_px")
        res_results[res_key] = dict(analysis=A, wink_verdict=wink_verdict(A["wink"]), calibration=c.__dict__,
                                    eye_px=eye["mean"] if eye else float("nan"), fps=fps)
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    base = os.path.join(common.RESULTS_DIR, f"eye_test_{stamp}")
    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump(dict(header=header, args=vars(a), results=res_results,
                       raw={k: v for k, v in data.items()}), fh, indent=1)
    md = markdown(header, res_results, calib_json)
    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    cpath = os.path.join(common.RESULTS_DIR, f"calibration_{stamp}.json")
    with open(cpath, "w", encoding="utf-8") as fh:
        fh.write(calib_json)
    print(md)
    print("Gespeichert:", base + ".json/.md,", cpath)
    if vw is not None:
        print("Protokoll-Video:", vpath)
    return 0


if __name__ == "__main__":
    sys.exit(main())
