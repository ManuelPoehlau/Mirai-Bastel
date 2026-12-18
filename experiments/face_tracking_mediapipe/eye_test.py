"""Guided eye test (the most important measurement): can MediaPipe tell gaze directions, blinks and lid positions
apart on this PC and camera - and does it stay stable when the head turns?

    python eye_test.py                 # webcam 0, protocol at 640x480 + the same frames scaled to 480x360 and 320x240
    python eye_test.py --res 480x360 --no-multi-res
    python eye_test.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 \
                       --screen-cm 52 --distance-cm 60     # phone camera; screen size/distance give degrees
    python eye_test.py --video recordings/eye_test_<time>.avi   # offline: every recorded frame, all sizes

Self-paced, about 5-8 minutes. The window shows each instruction (German) and waits for the space bar, so the
person reads first and only then looks away. After the space bar: 2-3 s to get there, one high tone = recording
(3 s; head sweeps 6 s, the jumping dot 12 s), two low tones = done, look back (tones on Windows). W redoes the last
step, Q aborts. The main movements are done twice (repeatability). Only the running steps are recorded; their real
times go to the protocol's times.json (``plan``), which the re-analysis uses.

Live, a grabber thread records every frame the source delivers (phone: 30/s) into the protocol video, while MediaPipe
takes the newest frame it can (phone: only the main size live, ``--multi-res`` for all three). ``--video`` re-analyses
that video offline, every frame at all sizes: the comparison live vs offline. Output (results/eye_test_<time>.*):
  .json  per step and resolution: means, spreads, separability (d') of each direction pair (also per eye), blink
         count, wink side check, head-sweep coupling, neutral jitter and drift, repeatability, per-eye signs, wink
         cross-talk, lid vs vertical gaze, blink spikes, response to the jumping target; the calibration
  .md    the tables for the report
  calibration_<time>.json   per-person calibration for tracker.py / analyze_video.py (--calib)
  recordings/eye_test_<time>.avi + .times.json  the protocol video (MJPG, stays on this PC, git-ignored) with each
         frame's time, the phone's capture time and seq, and when the dot jumped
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
import export
import gaze
import phone_source
from pipeline import FacePipeline

# key, German instruction, prep s, record s. A "#2" key repeats a movement (repeatability); analysis pools both.
STEPS = [
    ("center", "Geradeaus IN DIE KAMERA schauen. Kopf still.", 3, 3),
    ("left", "Nur die Augen: ganz nach LINKS (deine linke Seite). Kopf still.", 2, 3),
    ("right", "Nur die Augen: ganz nach RECHTS (deine rechte Seite). Kopf still.", 2, 3),
    ("up", "Nur die Augen: nach OBEN. Kopf still.", 2, 3),
    ("down", "Nur die Augen: nach UNTEN (nicht ganz zu). Kopf still.", 2, 3),
    ("nose", "Finger 15 cm vor die Nasenspitze halten und ihn ansehen (beide Augen zur Nase).", 3, 3),
    ("center2", "Wieder geradeaus in die Kamera.", 2, 3),
    ("left#2", "Noch einmal: Augen ganz nach LINKS.", 2, 3),
    ("right#2", "Noch einmal: Augen ganz nach RECHTS.", 2, 3),
    ("up#2", "Noch einmal: Augen nach OBEN.", 2, 3),
    ("down#2", "Noch einmal: Augen nach UNTEN (nicht ganz zu).", 2, 3),
    ("nose#2", "Noch einmal: Finger vor die Nase, ansehen.", 3, 3),
    ("half_left", "Nur die Augen: HALB nach links.", 2, 3),
    ("half_right", "Nur die Augen: HALB nach rechts.", 2, 3),
    ("center3", "Wieder geradeaus in die Kamera.", 2, 3),
    ("blink3", "Geradeaus schauen und DREIMAL normal blinzeln.", 2, 4),
    ("wink_left", "Nur das LINKE Auge (dein linkes) schliessen, rechtes offen.", 2, 3),
    ("wink_right", "Nur das RECHTE Auge (dein rechtes) schliessen, linkes offen.", 2, 3),
    ("wink_left#2", "Noch einmal: nur das LINKE Auge zu.", 2, 3),
    ("wink_right#2", "Noch einmal: nur das RECHTE Auge zu.", 2, 3),
    ("half_closed", "Beide Augen HALB schliessen (Schlafzimmerblick), geradeaus.", 2, 3),
    ("squint", "Augen zusammenkneifen (wie gegen die Sonne).", 2, 3),
    ("wide", "Augen weit aufreissen.", 2, 3),
    ("closed", "Beide Augen ganz schliessen.", 2, 3),
    ("saccade", "Nach der Leertaste wird der Bildschirm schwarz: immer den WEISSEN PUNKT ansehen, er springt. Kopf still.", 3, 12),
    ("head_yaw", "Blick FEST auf die Kamera, Kopf langsam etwas nach links und rechts drehen.", 2, 6),
    ("head_pitch", "Blick FEST auf die Kamera, Kopf langsam etwas nicken (hoch und runter).", 2, 6),
    ("head_left_look_center", "Kopf ca. 15 Grad nach links drehen, Augen auf die Kamera.", 3, 3),
    ("head_right_look_center", "Kopf ca. 15 Grad nach rechts drehen, Augen auf die Kamera.", 3, 3),
    ("center_end", "Zum Schluss: Kopf wie am Anfang, geradeaus in die Kamera.", 3, 3),
]
# Protocol of the first version (recordings made before 2026-12-17 evening): times.json is a plain list then.
STEPS_V1 = [
    ("center", "", 3, 3), ("left", "", 2, 3), ("right", "", 2, 3), ("up", "", 2, 3), ("down", "", 2, 3),
    ("center2", "", 2, 3), ("half_left", "", 2, 3), ("half_right", "", 2, 3), ("nose", "", 3, 3), ("blink3", "", 2, 4),
    ("wink_left", "", 2, 3), ("wink_right", "", 2, 3), ("half_closed", "", 2, 3), ("squint", "", 2, 3),
    ("wide", "", 2, 3), ("closed", "", 2, 3), ("head_yaw", "", 2, 6), ("head_pitch", "", 2, 6),
    ("head_left_look_center", "", 3, 3), ("head_right_look_center", "", 3, 3),
]
NEUTRAL_STEPS = ("center", "center2", "center3", "center_end")
# The subject's own left = viewer's right = key "R" in the unmirrored image; looking to one's own left = gaze_x +.
PAIRS = [("left", "right", "gaze_x"), ("center", "left", "gaze_x"), ("center", "right", "gaze_x"),
         ("up", "down", "gaze_y"), ("center", "up", "gaze_y"), ("center", "down", "gaze_y"),
         ("center", "half_left", "gaze_x"), ("center", "half_right", "gaze_x"),
         ("center", "nose", "nasal"),
         # per eye: each eye alone must separate the directions (monocular signal)
         ("left", "right", "L_side"), ("left", "right", "R_side"), ("up", "down", "L_height"),
         ("up", "down", "R_height"), ("center", "nose", "L_side"), ("center", "nose", "R_side")]
# Expected sign of each eye's side (+ temple) per step. Own left look: viewer-right eye "R" goes to its temple.
EXPECTED_SIDES = {"left": dict(L=-1, R=+1), "right": dict(L=+1, R=-1), "nose": dict(L=-1, R=-1)}


def base_key(step: str) -> str:
    return step.split("#")[0]


def frame_record(values, t, info=None):
    rec = dict(t=t, face=values is not None)
    if info:
        rec.update({k: info[k] for k in ("seq", "capture_ms") if k in info})
    if values is None:
        return rec
    raw, bs, head = values["raw"], values["bs"], values["head"]
    rec.update(raw={e: dict(side=raw[e].side, height=raw[e].height, openness=raw[e].openness,
                            width_px=raw[e].width_px, iris_px=raw[e].iris_px) for e in gaze.EYES},
               bs={k: bs.get(k, 0.0) for k in gaze.EYE_BLENDSHAPES}, head=head)
    return rec


def pooled(data: dict) -> dict:
    """step -> frames, with repeats ("left#2") merged into their base step."""
    out = {}
    for s, fr in data.items():
        out.setdefault(base_key(s), []).extend(fr)
    return out


def calibrate(steps_data) -> gaze.Calibration:
    steps_data = pooled(steps_data)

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
    """Calibrated values of one stored frame (landmarks, and the same quantities from MediaPipe's blendshapes)."""
    raw = {e: gaze.EyeRaw(**f["raw"][e]) for e in gaze.EYES}
    n = gaze.normalize(raw, calib)
    g = gaze.blendshape_gaze(f["bs"], left_means)
    eye_px = (raw["L"].width_px + raw["R"].width_px) / 2
    valid = eye_px >= export.MIN_EYE_WIDTH_PX and max(n["L"]["closure"], n["R"]["closure"]) <= \
        export.MAX_CLOSURE_FOR_GAZE
    return dict(t=f["t"], gaze_x=n["gaze_x"], gaze_y=n["gaze_y"], nasal=-(n["L"]["side"] + n["R"]["side"]) / 2,
                L_side=n["L"]["side"], R_side=n["R"]["side"], L_height=n["L"]["height"], R_height=n["R"]["height"],
                L_close=n["L"]["closure"], R_close=n["R"]["closure"],
                bs_gaze_x=g["gaze_x"], bs_gaze_y=g["gaze_y"], bs_nasal=-(g["L"]["side"] + g["R"]["side"]) / 2,
                bs_L_side=g["L"]["side"], bs_R_side=g["R"]["side"], bs_L_height=g["L"]["height"],
                bs_R_height=g["R"]["height"],
                L_blink=g["L"]["blink"], R_blink=g["R"]["blink"],
                yaw=f["head"]["yaw"] if f["head"] else None, pitch=f["head"]["pitch"] if f["head"] else None,
                eye_px=eye_px, valid=valid)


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


def _mean(rows, k):
    v = [r[k] for r in rows if r.get(k) is not None]
    return float(np.mean(v)) if v else None


def _jitter(rows, k):
    """Median absolute frame-to-frame change (per frame, unsmoothed) - the noise a still eye shows."""
    v = np.asarray([r[k] for r in rows if r.get(k) is not None], float)
    return float(np.median(np.abs(np.diff(v)))) if len(v) > 3 else None


def saccade_delays(rows, events, key="gaze_x", pre=0.4, settle=(0.6, 1.0)):
    """Response to the jumping target: per jump, the time from the dot appearing to the first frame past half-way
    between the levels before and after. Includes the human saccade latency (typically 150-250 ms, literature) plus
    camera, transfer and processing. rows: derived frames with t (s, protocol clock); events: [(t, x -1/+1)]."""
    out = []
    for i, (t, x) in enumerate(events):
        t_next = events[i + 1][0] if i + 1 < len(events) else t + 2.0
        before = [r[key] for r in rows if t - pre <= r["t"] < t and r.get(key) is not None]
        after = [r[key] for r in rows if t + settle[0] <= r["t"] < min(t + settle[1], t_next) and
                 r.get(key) is not None]
        if len(before) < 2 or len(after) < 2:
            continue
        b0, b1 = float(np.median(before)), float(np.median(after))
        half = (b0 + b1) / 2.0
        hit = next((r for r in rows if t <= r["t"] < t_next and r.get(key) is not None and
                    (r[key] - half) * (b1 - b0) > 0), None)
        out.append(dict(t=t, target_x=x, before=b0, after=b1, jump=b1 - b0,
                        delay_ms=(hit["t"] - t) * 1000.0 if hit else None))
    return out


def analyse(data, calib, left_means, events=None):
    """data: step -> list of frame records (one resolution). -> dict of tables."""
    D_sep = {s: [derived(f, calib, left_means) for f in fr if f["face"]] for s, fr in data.items()}
    D = pooled(D_sep)
    P = pooled(data)
    face_rate = {s: (sum(f["face"] for f in fr) / len(fr) if fr else 0.0) for s, fr in P.items()}
    keys = ("gaze_x", "gaze_y", "nasal", "L_side", "R_side", "L_height", "R_height", "L_close", "R_close",
            "bs_gaze_x", "bs_gaze_y", "bs_nasal", "bs_L_side", "bs_R_side", "L_blink", "R_blink", "yaw", "pitch",
            "eye_px")
    steps = {}
    for s, rows in D.items():
        steps[s] = dict(n=len(rows), face_rate=face_rate[s],
                        valid_rate=(sum(r["valid"] for r in rows) / len(rows)) if rows else 0.0)
        for k in keys:
            v = [r[k] for r in rows if r[k] is not None]
            steps[s][k] = dict(mean=float(np.mean(v)), std=float(np.std(v))) if v else None
    pairs = []
    for a, b, k in PAIRS:
        if D.get(a) and D.get(b):
            bk = "bs_" + k
            pairs.append(dict(a=a, b=b, value=k,
                              d_landmarks=dprime([r[k] for r in D[a]], [r[k] for r in D[b]]),
                              d_blendshapes=dprime([r[bk] for r in D[a]], [r[bk] for r in D[b]])
                              if bk in D[a][0] else None,
                              delta_landmarks=_mean(D[b], k) - _mean(D[a], k),
                              delta_blendshapes=(_mean(D[b], bk) - _mean(D[a], bk)) if bk in D[a][0] else None))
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
            wink[s] = {k: _mean(rows, k) for k in ("L_close", "R_close", "L_blink", "R_blink")}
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
    return dict(steps=steps, pairs=pairs, blink=blink, wink=wink, sweeps=sweeps,
                **quality(D, D_sep, events or []))


METHOD = {"": "landmarks", "bs_": "blendshapes"}


def quality(D, D_sep, events):
    """The validation metrics beyond separability: neutral noise and drift, repeatability, per-eye assignment,
    lid/vertical coupling, blink spikes, head turns, response to a jumping target. Landmarks and blendshapes alike."""
    out = {}
    # 1. Neutral: noise per frame and drift between the neutral steps (start, middle, end).
    neutral = {}
    first = D_sep.get("center", [])
    for s in NEUTRAL_STEPS:
        rows = D_sep.get(s, [])
        if not rows:
            continue
        neutral[s] = {}
        for k in ("gaze_x", "gaze_y", "L_side", "R_side", "L_height", "R_height"):
            for src in ("", "bs_"):
                kk = src + k
                if kk not in rows[0]:
                    continue
                m0 = _mean(first, kk)
                neutral[s][kk] = dict(jitter=_jitter(rows, kk), std=float(np.std([r[kk] for r in rows])),
                                      drift=(_mean(rows, kk) - m0) if m0 is not None else None)
    out["neutral"] = neutral
    # 2. Repeatability: the same movement twice, difference of the means as % of the half range of that method
    # (half the left<->right or up<->down distance), so landmarks and blendshapes compare on one scale.
    half = {}
    for src in ("", "bs_"):
        for k, (a, b) in (("gaze_x", ("left", "right")), ("gaze_y", ("up", "down"))):
            ma, mb = _mean(D.get(a, []), src + k), _mean(D.get(b, []), src + k)
            half[src + k] = abs(ma - mb) / 2 if ma is not None and mb is not None else None
    repeat = {}
    for s in ("left", "right", "up", "down", "nose"):
        r1, r2 = D_sep.get(s, []), D_sep.get(s + "#2", [])
        if not r1 or not r2:
            continue
        k = "gaze_x" if s in ("left", "right") else ("gaze_y" if s in ("up", "down") else "gaze_x")
        repeat[s] = {}
        for src in ("", "bs_"):
            h = half.get(src + ("gaze_y" if s in ("up", "down") else "gaze_x"))
            d = _mean(r2, src + k) - _mean(r1, src + k)
            repeat[s][METHOD[src]] = dict(diff=d, pct_of_half_range=100 * abs(d) / h if h else None)
        if s == "nose":
            for src in ("", "bs_"):
                h = half.get(src + "gaze_x")
                d = _mean(r2, src + "nasal") - _mean(r1, src + "nasal")
                repeat[s][METHOD[src] + ":nasal"] = dict(diff=d, pct_of_half_range=100 * abs(d) / h
                                                                  if h else None)
    out["repeat"] = repeat
    # 3. Assignment and independence: each eye's side sign in left/right/nose looks, both methods.
    sides = {}
    for s, exp in EXPECTED_SIDES.items():
        rows = D.get(s, [])
        if not rows:
            continue
        c = D.get("center", [])
        sides[s] = {}
        for src in ("", "bs_"):
            got = {e: _mean(rows, f"{src}{e}_side") - (_mean(c, f"{src}{e}_side") or 0.0) for e in ("L", "R")}
            sides[s][METHOD[src]] = dict(L=got["L"], R=got["R"],
                                                ok=all(np.sign(got[e]) == exp[e] for e in ("L", "R")))
    out["sides"] = sides
    # Wink cross-talk: closure of the open eye / closure of the closed eye (0 = independent, 1 = both close).
    wink = {}
    for s, closed, open_ in (("wink_left", "R", "L"), ("wink_right", "L", "R")):
        rows = D.get(s, [])
        c = D.get("center", [])
        if not rows or not c:
            continue
        wink[s] = {}
        for src, k in (("landmarks", "{}_close"), ("blendshapes", "{}_blink")):
            cl = _mean(rows, k.format(closed)) - _mean(c, k.format(closed))
            op = _mean(rows, k.format(open_)) - _mean(c, k.format(open_))
            wink[s][src] = dict(closed_eye=cl, open_eye=op, crosstalk=op / cl if cl and cl > 0.05 else None)
        # does the open eye's gaze move while the other one closes? (calibrated units)
        wink[s]["open_eye_side_shift"] = _mean(rows, f"{open_}_side") - _mean(c, f"{open_}_side")
        wink[s]["open_eye_height_shift"] = _mean(rows, f"{open_}_height") - _mean(c, f"{open_}_height")
    out["wink_independence"] = wink
    # 4. Vertical gaze vs eyelid: does closing the lids halfway read as looking down?
    lid = {}
    c = D.get("center", [])
    for s in ("up", "down", "half_closed", "squint", "wide", "closed"):
        rows = D.get(s, [])
        if rows and c:
            lid[s] = {k: (_mean(rows, k) - _mean(c, k)) if _mean(rows, k) is not None else None
                      for k in ("gaze_y", "bs_gaze_y", "L_close", "R_close", "L_blink", "R_blink")}
            lid[s]["valid_rate"] = sum(r["valid"] for r in rows) / len(rows)
    for src in ("", "bs_"):
        if "half_closed" in lid and "down" in lid and lid["down"][src + "gaze_y"]:
            lid[f"fake_down_ratio:{src or 'landmarks'}"] = lid["half_closed"][src + "gaze_y"] / lid["down"][src +
                                                                                                         "gaze_y"]
    out["lid_vs_vertical"] = lid
    # 5. Blink stability: gaze spikes during blinks in the blink step (frames with closure or eyeBlink > 0.5).
    rows = D.get("blink3", [])
    if len(rows) > 6:
        blink = {}
        for src, ck in (("landmarks", "close"), ("blendshapes", "blink")):
            is_b = np.array([max(r[f"L_{ck}"], r[f"R_{ck}"]) > 0.5 for r in rows])
            near = is_b | np.roll(is_b, 1) | np.roll(is_b, -1)
            for k in ("gaze_x", "gaze_y"):
                kk = ("" if src == "landmarks" else "bs_") + k
                v = np.array([r[kk] for r in rows])
                med = np.median(v[~near]) if (~near).sum() > 2 else np.median(v)
                quiet = np.abs(v[~near] - med)
                blink[f"{src}:{k}"] = dict(blink_frames=int(is_b.sum()),
                                           spike_max=float(np.abs(v[near] - med).max()) if near.any() else None,
                                           quiet_p95=float(np.percentile(quiet, 95)) if len(quiet) > 2 else None)
        blink["valid_rate"] = sum(r["valid"] for r in rows) / len(rows)
        out["blink_stability"] = blink
    # 6. Head turned 15 deg, eyes on the camera: eye-in-head must turn against the head; how much gaze per degree?
    head = {}
    for s in ("head_left_look_center", "head_right_look_center"):
        rows = D.get(s, [])
        if rows and c and _mean(rows, "yaw") is not None and _mean(c, "yaw") is not None:
            dy = _mean(rows, "yaw") - _mean(c, "yaw")
            head[s] = dict(head_yaw_change=dy, gaze_x_change=_mean(rows, "gaze_x") - _mean(c, "gaze_x"),
                           bs_gaze_x_change=_mean(rows, "bs_gaze_x") - _mean(c, "bs_gaze_x"),
                           gaze_y_change=_mean(rows, "gaze_y") - _mean(c, "gaze_y"))
    out["head_turn"] = head
    # 7. Tracking loss over the whole protocol.
    allrows = [r for rows in D.values() for r in rows]
    out["validity"] = dict(frames_with_face=len(allrows),
                           valid_rate=sum(r["valid"] for r in allrows) / len(allrows) if allrows else None)
    # 8. Response to the jumping target.
    if events:
        rows = sorted(D.get("saccade", []), key=lambda r: r["t"])
        sac = {}
        for src in ("", "bs_"):
            js = saccade_delays(rows, events, src + "gaze_x")
            d = [j["delay_ms"] for j in js if j["delay_ms"] is not None]
            sac[METHOD[src]] = dict(jumps=js, delay_ms=common.stats(d),
                                           frame_interval_ms=float(np.median(np.diff([r["t"] for r in rows])) * 1000)
                                           if len(rows) > 3 else None)
        out["saccade"] = sac
    return out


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


def degrees_per_unit(sac: dict, geometry: dict):
    """With the screen width and eye distance measured: how many degrees one calibrated gaze unit is (from the
    target jumps). The dots sit at 5 % and 95 % of the screen width, i.e. +-45 % of it from the middle."""
    if not geometry or not sac:
        return None
    half_angle = np.degrees(np.arctan(0.45 * geometry["screen_cm"] / geometry["distance_cm"]))
    out = dict(target_half_angle_deg=float(half_angle))
    for src, v in sac.items():
        j = [abs(x["jump"]) for x in v["jumps"]]
        if j:
            out[src] = float(2 * half_angle / np.median(j))
    return out


def f2(x, d=2, sign=True):
    return "-" if x is None else (f"{x:+.{d}f}" if sign else f"{x:.{d}f}")


def markdown(header, res_results, calib_json, meta):
    out = [f"# Eye test {header['time']}", "",
           f"**Machine:** {header.get('cpu_name', header['processor'])}, Python {header['python']}, "
           f"mediapipe {header.get('mediapipe')}", f"**Source:** {meta.get('source')}; "
           f"{'offline re-analysis, every recorded frame' if meta.get('offline') else 'live'}; "
           f"recorded {meta.get('recorded_fps', 0):.1f} frames/s.", ""]
    if not common.is_reference_pc(header):
        out += ["**NOT the reference PC (Q9550).**", ""]
    out += ["d' = distance of the two step means in units of their frame-to-frame spread (per frame, no "
            "smoothing). Rough reading: < 1 not separable, 1-2 weak, 2-4 usable, > 4 clear. Landmark values are "
            "calibrated (-1..+1 = the person's own extremes); blendshape values are MediaPipe scores.", ""]
    for res, r in res_results.items():
        A = r["analysis"]
        out += [f"## {res}", "", f"Eye width {r['eye_px']:.1f} px (mean, center step); analysed "
                f"{r['fps']:.1f} frames/s; gaze valid in {f2(100 * (A['validity']['valid_rate'] or 0), 0, False)} % of "
                f"the frames with a face (eye >= {export.MIN_EYE_WIDTH_PX:.0f} px, lids open).", "",
                "| pair | value | d' landmarks | d' blendshapes | delta landmarks | delta blendshapes |",
                "|---|---|---|---|---|---|"]
        for p in A["pairs"]:
            out.append(f"| {p['a']} -> {p['b']} | {p['value']} | {f2(p['d_landmarks'], 1, False)} | "
                       f"{f2(p['d_blendshapes'], 1, False)} | {f2(p['delta_landmarks'])} | "
                       f"{f2(p['delta_blendshapes'])} |")
        out += ["", "| step | n | face | gaze ok | gaze_x | gaze_y | L/R closure | bs gaze_x | bs gaze_y "
                    "| L/R blink (bs) | head yaw/pitch |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for s, v in A["steps"].items():
            g = lambda k: "-" if not v.get(k) else f"{v[k]['mean']:+.2f}±{v[k]['std']:.2f}"  # noqa: E731
            m = lambda k: "-" if not v.get(k) else f"{v[k]['mean']:.2f}"  # noqa: E731
            out.append(f"| {s} | {v['n']} | {100 * v['face_rate']:.0f}% | {100 * v['valid_rate']:.0f}% | "
                       f"{g('gaze_x')} | {g('gaze_y')} | {m('L_close')}/{m('R_close')} | {g('bs_gaze_x')} | "
                       f"{g('bs_gaze_y')} | {m('L_blink')}/{m('R_blink')} | {m('yaw')}/{m('pitch')} |")
        b = A["blink"]
        out += ["", f"Blinks counted (expected 3): blendshape {b['bs_count']}, landmarks {b['landmark_count']}.",
                f"Wink check: {json.dumps(r['wink_verdict'])}", ""]
        out += ["**Neutral (still eye):** jitter = median frame-to-frame change, drift = mean minus the first "
                "center step.", "", "| step | value | jitter | std | drift |", "|---|---|---|---|---|"]
        for s, vals in A["neutral"].items():
            for k in ("gaze_x", "bs_gaze_x", "gaze_y", "bs_gaze_y", "L_side", "R_side"):
                if k in vals:
                    v = vals[k]
                    out.append(f"| {s} | {k} | {f2(v['jitter'], 3, False)} | {f2(v['std'], 3, False)} | "
                               f"{f2(v['drift'], 3)} |")
        if A["repeat"]:
            out += ["", "**Repeatability** (2nd minus 1st run, % of half the left-right / up-down range):", "",
                    "| step | landmarks | blendshapes |", "|---|---|---|"]
            for s, v in A["repeat"].items():
                for suffix in ("", ":nasal"):
                    lm, bs = v.get("landmarks" + suffix), v.get("blendshapes" + suffix)
                    if lm:
                        out.append(f"| {s}{suffix} | {f2(lm['diff'])} ({f2(lm['pct_of_half_range'], 0, False)} %) "
                                   f"| {f2(bs['diff']) if bs else '-'} "
                                   f"({f2(bs['pct_of_half_range'], 0, False) if bs else '-'} %) |")
        if A["sides"]:
            out += ["", "**Per eye side** (change from center; expected signs: left L- R+, right L+ R-, nose L- R-):",
                    "", "| step | landmarks L / R | ok | blendshapes L / R | ok |", "|---|---|---|---|---|"]
            for s, v in A["sides"].items():
                lm, bs = v["landmarks"], v["blendshapes"]
                out.append(f"| {s} | {f2(lm['L'])} / {f2(lm['R'])} | {'ja' if lm['ok'] else 'NEIN'} | "
                           f"{f2(bs['L'])} / {f2(bs['R'])} | {'ja' if bs['ok'] else 'NEIN'} |")
        if A["wink_independence"]:
            out += ["", "**Wink independence** (closure rise of closed / open eye; crosstalk = open / closed):", "",
                    "| step | landmarks closed / open (crosstalk) | blendshapes closed / open (crosstalk) "
                    "| open eye side / height shift |", "|---|---|---|---|"]
            for s, v in A["wink_independence"].items():
                lm, bs = v["landmarks"], v["blendshapes"]
                out.append(f"| {s} | {f2(lm['closed_eye'])} / {f2(lm['open_eye'])} ({f2(lm['crosstalk'], 2, False)}) "
                           f"| {f2(bs['closed_eye'])} / {f2(bs['open_eye'])} ({f2(bs['crosstalk'], 2, False)}) | "
                           f"{f2(v['open_eye_side_shift'])} / {f2(v['open_eye_height_shift'])} |")
        lid = A["lid_vs_vertical"]
        if lid:
            out += ["", "**Vertical gaze vs lids** (change from center):", "",
                    "| step | gaze_y | bs gaze_y | L/R closure | L/R blink | gaze ok |", "|---|---|---|---|---|---|"]
            for s, v in lid.items():
                if isinstance(v, dict):
                    out.append(f"| {s} | {f2(v['gaze_y'])} | {f2(v['bs_gaze_y'])} | {f2(v['L_close'])}/"
                               f"{f2(v['R_close'])} | {f2(v['L_blink'])}/{f2(v['R_blink'])} | "
                               f"{100 * v['valid_rate']:.0f}% |")
            out.append(f"Half-closed lids read as this fraction of a real down look: landmarks "
                       f"{f2(lid.get('fake_down_ratio:landmarks'), 2, False)}, blendshapes "
                       f"{f2(lid.get('fake_down_ratio:blendshapes'), 2, False)} (0 = lids do not fake a down look).")
        if A.get("blink_stability"):
            bsb = A["blink_stability"]
            out += ["", "**Blink stability** (gaze spike around blinks vs p95 of quiet frames):", "",
                    "| value | blink frames | spike max | quiet p95 |", "|---|---|---|---|"]
            for k, v in bsb.items():
                if isinstance(v, dict):
                    out.append(f"| {k} | {v['blink_frames']} | {f2(v['spike_max'], 3, False)} | "
                               f"{f2(v['quiet_p95'], 3, False)} |")
        if A["sweeps"] or A["head_turn"]:
            out += ["", "| head sweep (eyes on camera) | head range deg | gaze per head deg | R² | residual std |",
                    "|---|---|---|---|---|"]
            for k, s in A["sweeps"].items():
                out.append(f"| {k} | {s['head_range_deg']:.1f} | {s['slope_per_deg']:+.4f} | {s['r2']:.2f} | "
                           f"{s['resid_std']:.3f} |")
            for k, s in A["head_turn"].items():
                dy = s["head_yaw_change"]
                per = (lambda g: f"{g / dy:+.4f}") if abs(dy) >= 3.0 else (lambda g: "-")  # noqa: E731
                out.append(f"| {k} (static) | {dy:+.1f} | {per(s['gaze_x_change'])} "
                           f"(bs {per(s['bs_gaze_x_change'])}) | - | gaze_y {s['gaze_y_change']:+.2f} |")
        if A.get("saccade"):
            out += ["", "**Jumping target** (dot appears -> gaze half-way; includes the human reaction):", "",
                    "| method | jumps | delay p50 / p95 ms | jump size (median) | frame interval ms |",
                    "|---|---|---|---|---|"]
            for src, v in A["saccade"].items():
                d = v["delay_ms"]
                js = [abs(j["jump"]) for j in v["jumps"]]
                out.append(f"| {src} | {len(v['jumps'])} | {f2(d.get('p50'), 0, False)} / "
                           f"{f2(d.get('p95'), 0, False)} | {f2(float(np.median(js)) if js else None, 2, False)} | "
                           f"{f2(v['frame_interval_ms'], 0, False)} |")
            if r.get("degrees_per_unit"):
                out.append(f"Degrees per gaze unit (from the measured screen): {json.dumps(r['degrees_per_unit'])}")
        out.append("")
    out += ["## Calibration", "", "```json", calib_json, "```", ""]
    return "\n".join(out)


def _tones(seq):
    """Tones in a background thread (Windows only): [(Hz, ms, pause ms), ...]."""
    if sys.platform.startswith("win"):
        import threading
        import winsound

        def run():
            for f, ms, pause in seq:
                winsound.Beep(f, ms)
                time.sleep(pause / 1000.0)
        threading.Thread(target=run, daemon=True).start()


def beep_start():
    """One high tone: recording starts now (the eyes are already where they should be)."""
    _tones([(1000, 180, 0)])


def beep_end():
    """Two low tones: recording done, look at the screen again for the next instruction."""
    _tones([(500, 120, 80), (500, 120, 0)])


def focus_window(name):
    """Bring an OpenCV window to the front so the space bar reaches it (Windows; elsewhere nothing)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            h = ctypes.windll.user32.FindWindowW(None, name)
            if h:
                ctypes.windll.user32.ShowWindow(h, 9)  # SW_RESTORE
                ctypes.windll.user32.SetForegroundWindow(h)
        except Exception:  # noqa: BLE001 - focus is a convenience
            pass


def wrap(text, width):
    lines, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def instruction_view(frame, scale, key, text, phase, i_step, n_steps, to_rec, to_end, can_redo):
    """Mirrored preview with the instruction in large type under it. While a step waits, nothing happens until
    the space bar: the person reads at their own pace, then does the movement and listens for the tones."""
    disp = cv2.flip(frame, 1)  # mirror: easier to follow instructions; data stay unmirrored
    if scale != 1.0:
        disp = cv2.resize(disp, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    W = max(900, disp.shape[1])
    lines = wrap(text, 50)
    panel_h = 70 + 40 * len(lines) + 110
    disp = cv2.copyMakeBorder(disp, 0, panel_h, (W - disp.shape[1]) // 2, W - disp.shape[1] - (W - disp.shape[1]) // 2,
                              cv2.BORDER_CONSTANT, value=(30, 30, 30))
    y = disp.shape[0] - panel_h + 45
    white, yellow, red, grey = (245, 245, 245), (60, 220, 230), (80, 80, 255), (170, 170, 170)
    cv2.putText(disp, f"Schritt {i_step + 1} von {n_steps}", (20, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, grey, 1,
                cv2.LINE_AA)
    y += 45
    for ln in lines:
        cv2.putText(disp, ln, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 0.95, white, 2, cv2.LINE_AA)
        y += 40
    y += 25
    if phase == "wait":
        cv2.putText(disp, "LEERTASTE = los.  Dann: hoher Ton = Aufnahme laeuft,", (20, y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.75, yellow, 2, cv2.LINE_AA)
        cv2.putText(disp, "zwei tiefe Toene = fertig, wieder hierher schauen.", (20, y + 32), cv2.FONT_HERSHEY_SIMPLEX,
                    0.75, yellow, 2, cv2.LINE_AA)
        hint = "W = letzten Schritt wiederholen   Q = Abbruch" if can_redo else "Q = Abbruch"
        cv2.putText(disp, hint, (20, y + 64), cv2.FONT_HERSHEY_SIMPLEX, 0.6, grey, 1, cv2.LINE_AA)
    elif phase == "prep":
        cv2.putText(disp, f"jetzt ausfuehren ... Aufnahme in {max(to_rec, 0):.1f} s", (20, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, yellow, 2, cv2.LINE_AA)
    else:
        cv2.putText(disp, f"AUFNAHME  {max(to_end, 0):.1f} s", (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0, red, 2,
                    cv2.LINE_AA)
    if phase != "wait":
        cv2.circle(disp, (disp.shape[1] // 2, 16), 10, red if phase == "rec" else (0, 200, 255), -1)
    return disp


def make_plan(steps):
    plan, t = [], 0.0
    for key, text, prep, rec in steps:
        plan.append((key, text, t, t + prep, t + prep + rec))
        t += prep + rec
    return plan, t


class Target:
    """The jumping dot of the "saccade" step: a full-screen black window, white dot at 5 % / 95 % of the width,
    jumping at irregular intervals (1.0-1.6 s, nothing to anticipate). Records when each jump was on screen."""

    WIN = "Augen-Ziel"

    def __init__(self, t0, events: list):
        import random
        self.t0 = t0
        self.rng = random.Random(7)
        self.events = events  # shared list: the jumps survive the window
        self.side = 0
        self.next_jump = None
        cv2.namedWindow(self.WIN, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(self.WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        self.size = None

    def _draw(self, x_frac):
        try:
            _, _, w, h = cv2.getWindowImageRect(self.WIN)
        except cv2.error:
            w, h = 1280, 720
        w, h = max(w, 320), max(h, 240)
        img = np.zeros((h, w, 3), np.uint8)
        cv2.circle(img, (int(x_frac * w), h // 2), max(8, w // 90), (255, 255, 255), -1)
        cv2.imshow(self.WIN, img)
        cv2.waitKey(1)

    def update(self, recording: bool):
        now = time.perf_counter()
        if not recording:
            if self.side == 0:
                self._draw(0.5)
                self.side = 2  # centre dot shown
            return
        if self.next_jump is None or now >= self.next_jump:
            self.side = -1 if self.side != -1 else 1
            self._draw(0.05 if self.side < 0 else 0.95)
            # dot on the viewer's left of the screen = the person looks to their own right = gaze_x -
            self.events.append((time.perf_counter() - self.t0, -self.side))
            self.next_jump = time.perf_counter() + self.rng.uniform(1.0, 1.6)

    def close(self):
        try:
            cv2.destroyWindow(self.WIN)
        except cv2.error:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    ap.add_argument("--video", default=None, help="re-analyse a recorded protocol video (eye_test_*.avi), every frame")
    ap.add_argument("--res", default="640x480", choices=["640x480", "1280x720"], help="webcam size")
    ap.add_argument("--no-multi-res", action="store_true", help="webcam/re-analysis: only the main size")
    ap.add_argument("--multi-res", action="store_true",
                    help="phone live run: also 480x360 / 320x240 live (slower; the re-analysis does it anyway)")
    ap.add_argument("--no-save-video", action="store_true")
    ap.add_argument("--screen-cm", type=float, default=0.0, help="visible screen width in cm (optional: degrees)")
    ap.add_argument("--distance-cm", type=float, default=0.0, help="eyes to screen in cm (optional: degrees)")
    ap.add_argument("--skip-to", default="", help=argparse.SUPPRESS)  # testing: start the protocol at this step
    phone_source.add_phone_args(ap)
    a = ap.parse_args()
    if a.phone_start:
        a.phone = True
    if a.phone and a.video:
        ap.error("--phone und --video schliessen sich aus")

    header = common.machine_header()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    geometry = dict(screen_cm=a.screen_cm, distance_cm=a.distance_cm) if a.screen_cm and a.distance_cm else None
    if a.video:
        return reanalyse(a, header, stamp, geometry)

    session = None
    if a.phone:
        session, src = phone_source.open_phone(a, ap)
        read_fn = phone_source.phone_reader(src, session)
        source_name = "phone (Darts capture service)"
        multi = a.multi_res
    else:
        size = common.RESOLUTIONS[a.res]
        cap, _native = common.open_camera(a.camera, *size, backend=a.backend)

        def read_fn():
            ok, fr = cap.read()
            if not ok:
                return None, dict(end=True)
            if (fr.shape[1], fr.shape[0]) != size:
                fr = cv2.resize(fr, size, interpolation=cv2.INTER_AREA)
            return fr, {}
        source_name = f"camera {a.camera}"
        multi = not a.no_multi_res

    # Recording at the source's full rate (grabber thread): the re-analysis then sees every frame.
    rec = dict(t0=None, active=False, writer=None, t=[], capture_ms=[], seq=[], path=None)
    os.makedirs(common.RECORDINGS_DIR, exist_ok=True)

    def on_frame(fr, info):
        if rec["t0"] is None or not rec["active"] or a.no_save_video:
            return
        if rec["writer"] is None:
            rec["path"] = os.path.join(common.RECORDINGS_DIR, f"eye_test_{stamp}.avi")
            rec["size"] = (fr.shape[1], fr.shape[0])
            rec["writer"] = cv2.VideoWriter(rec["path"], cv2.VideoWriter_fourcc(*"MJPG"), 30, rec["size"])
        if (fr.shape[1], fr.shape[0]) != rec["size"]:
            fr = cv2.resize(fr, rec["size"])
        rec["writer"].write(fr)
        rec["t"].append(round(info["recv"] - rec["t0"], 4))
        rec["capture_ms"].append(info.get("capture_ms"))
        rec["seq"].append(info.get("seq"))

    grabber = common.FrameGrabber(read_fn, on_frame).start()
    first, _, n_seen = grabber.newest(0, timeout=20.0)
    if first is None:
        grabber.stop()
        if session:
            session.close()
        raise SystemExit("Keine Bilder von der Quelle (20 s).")
    main_size = (first.shape[1], first.shape[0])
    main_key = f"{main_size[0]}x{main_size[1]}"
    extra = {}
    if multi:
        for k in ("480x360", "320x240"):
            sz = common.oriented(common.RESOLUTIONS[k], first.shape)
            if sz[0] < main_size[0]:
                extra[f"{sz[0]}x{sz[1]}"] = sz
    pipes = {main_key: FacePipeline("video")}
    for k in extra:
        pipes[k] = FacePipeline("video")
    steps = STEPS
    if a.skip_to:
        steps = STEPS[[s[0] for s in STEPS].index(a.skip_to):]
    data = {k: {} for k in pipes}
    win = "Augen-Test"
    t0 = time.perf_counter()
    rec["t0"] = t0
    target = None
    events = []
    plan = []  # steps actually done: (key, text, t_start, t_rec, t_end), seconds since t0; a redone step replaces its entry
    n_frames, t_proc = 0, 0.0
    i_step, phase, t_rec, t_end = 0, "wait", 0.0, 0.0
    disp_scale = 480.0 / max(main_size[1], 1)
    focused = False
    aborted = False
    try:
        while i_step < len(steps):
            key, text, prep, rec_s = steps[i_step]
            frame, info, n = grabber.newest(n_seen, timeout=0.5)
            if frame is None:
                if not grabber.running:
                    break
                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    aborted = True
                    break
                continue
            n_seen = n
            now = info["recv"] - t0
            if now < 0:
                continue
            if phase == "prep" and now >= t_rec:
                phase = "rec"
                beep_start()
            if phase == "rec" and now >= t_end:
                beep_end()
                plan.append((key, text, round(t_rec - prep, 4), round(t_rec, 4), round(t_end, 4)))
                rec["active"] = False
                if target is not None:
                    target.close()
                    target = None
                    focus_window(win)
                phase, i_step = "wait", i_step + 1
                continue
            recording = phase == "rec"
            if key == "saccade" and phase != "wait":
                if target is None:
                    target = Target(t0, events)
                target.update(recording)
            if phase != "wait":  # MediaPipe only while a step runs; while reading, only the preview
                ts = info.get("capture_ms", now * 1000.0)
                tp0 = time.perf_counter()
                for res_key, pipe in pipes.items():
                    img = frame if res_key == main_key else cv2.resize(frame, extra[res_key],
                                                                       interpolation=cv2.INTER_AREA)
                    r = pipe.process(img, ts)
                    if recording:
                        data[res_key].setdefault(key, []).append(frame_record(r["values"], now, info))
                t_proc += time.perf_counter() - tp0
                n_frames += 1
            cv2.imshow(win, instruction_view(frame, disp_scale, key, text, phase, i_step, len(steps),
                                             t_rec - now, t_end - now, bool(plan)))
            if not focused:
                focus_window(win)
                focused = True
            k = cv2.waitKey(1) & 0xFF
            if k in (ord("q"), 27):
                print("abgebrochen")
                aborted = True
                break
            if phase == "wait" and k == 32:  # space: go. The eyes have `prep` s to get there, then the start tone.
                t_start = time.perf_counter() - t0
                t_rec, t_end = t_start + prep, t_start + prep + rec_s
                phase = "prep"
                rec["active"] = True
            elif phase == "wait" and k in (ord("w"), ord("r"), 8) and plan:  # redo the last step
                old = plan.pop()
                for d in data.values():
                    d.pop(old[0], None)
                if old[0] == "saccade":
                    events[:] = [e for e in events if e[0] < old[2]]
                i_step -= 1
                print(f"Schritt '{old[0]}' wird wiederholt")
    finally:
        rec["active"] = False
        rec["t0"] = None  # stop writing
        grabber.stop()
        if target is not None:
            target.close()
        if rec["writer"] is not None:
            rec["writer"].release()
        if not a.phone:
            cap.release()
        else:
            src.release()
        if session:
            session.close()
        cv2.destroyAllWindows()
        for p in pipes.values():
            p.close()
    if aborted or not plan:
        print("Kein vollstaendiger Lauf - nichts ausgewertet." if not plan else
              f"Abgebrochen nach {len(plan)} von {len(steps)} Schritten - wird trotzdem ausgewertet.")
    if not plan:
        return 1
    active_s = sum(p[4] - p[2] for p in plan)  # the video only holds the running steps (not the reading pauses)
    meta = dict(source=source_name, offline=False, frame_size=list(main_size),
                recorded_frames=len(rec["t"]), recorded_fps=len(rec["t"]) / active_s if active_s else 0.0,
                analysed_frames=n_frames, unused_frames=grabber.unused, events=events,
                geometry=geometry, steps=[list(s) for s in steps], plan=[list(p) for p in plan],
                phone=dict(skipped_by_service=src.skipped, timeouts=src.timeouts,
                           session=session.describe() if session else None) if a.phone else None)
    if rec["path"]:
        with open(os.path.splitext(rec["path"])[0] + ".times.json", "w", encoding="utf-8") as fh:
            json.dump(dict(version=3, t=rec["t"], capture_ms=rec["capture_ms"], seq=rec["seq"], events=events,
                           steps=meta["steps"], plan=meta["plan"], source=source_name, geometry=geometry), fh)
    fps = n_frames / active_s if active_s else 0.0
    finish(a, header, stamp, data, main_key, fps, meta, events, geometry)
    if rec["path"]:
        print("Protokoll-Video:", rec["path"])
        print(f"Nachauswertung jedes Bildes: python eye_test.py --video {rec['path']}")
    return 0


def reanalyse(a, header, stamp, geometry) -> int:
    """Every frame of a recorded protocol, at all sizes, offline (no time pressure)."""
    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened():
        raise SystemExit(f"Kann {a.video} nicht oeffnen")
    fps_src = cap.get(cv2.CAP_PROP_FPS) or 15.0
    tpath = os.path.splitext(a.video)[0] + ".times.json"
    times, cap_ms, events, steps, source, real_plan = None, None, [], STEPS, a.video, None
    if os.path.exists(tpath):  # the live run's real frame times (the AVI's nominal fps is only a label)
        with open(tpath, encoding="utf-8") as fh:
            tj = json.load(fh)
        if isinstance(tj, list):
            times, steps = tj, STEPS_V1
        else:
            times, cap_ms, events = tj["t"], tj.get("capture_ms"), [tuple(e) for e in tj.get("events", [])]
            steps = [tuple(s) for s in tj.get("steps") or STEPS]
            source = tj.get("source", source)
            geometry = geometry or tj.get("geometry")
            real_plan = tj.get("plan")  # version 3: self-paced, each step's real times
    if real_plan:
        plan, total = [tuple(p) for p in real_plan], max(p[4] for p in real_plan)
    else:
        plan, total = make_plan(steps)
    pipes, extra, main_key = None, {}, None
    data = {}
    i = 0
    t_proc0 = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            now = times[i] if times and i < len(times) else i / fps_src
            ts = cap_ms[i] if cap_ms and i < len(cap_ms) and cap_ms[i] is not None else now * 1000.0
            i += 1
            if pipes is None:
                main_key = f"{frame.shape[1]}x{frame.shape[0]}"
                pipes = {main_key: FacePipeline("video")}
                if not a.no_multi_res:
                    for k in ("640x480", "480x360", "320x240"):  # a 1280x720 recording also yields 640x480
                        sz = common.oriented(common.RESOLUTIONS[k], frame.shape)
                        if sz[0] < frame.shape[1]:
                            extra[f"{sz[0]}x{sz[1]}"] = sz
                            pipes[f"{sz[0]}x{sz[1]}"] = FacePipeline("video")
                data = {k: {} for k in pipes}
            if now >= total:
                break
            sp = next((sp for sp in plan if sp[2] <= now < sp[4]), None)
            if sp is None:
                continue
            key, _, _, t_rec, _ = sp
            for res_key, pipe in pipes.items():
                img = frame if res_key == main_key else cv2.resize(frame, extra[res_key], interpolation=cv2.INTER_AREA)
                r = pipe.process(img, ts)
                if now >= t_rec:
                    data[res_key].setdefault(key, []).append(frame_record(r["values"], now))
    finally:
        cap.release()
        for p in (pipes or {}).values():
            p.close()
    wall = time.perf_counter() - t_proc0
    if real_plan:  # self-paced: the video holds only the running steps, not the reading pauses
        active_s = sum(p[4] - p[2] for p in plan)
        rec_fps = i / active_s if active_s else fps_src
    else:
        rec_fps = (i / times[min(i, len(times)) - 1]) if times and i > 1 else fps_src
    meta = dict(source=source + " (re-analysis of " + os.path.basename(a.video) + ")", offline=True,
                recorded_frames=i, recorded_fps=rec_fps, analysed_frames=i, events=events, geometry=geometry,
                steps=[list(s) for s in steps], plan=[list(p) for p in plan], processing_s=wall)
    finish(a, header, stamp, data, main_key, i / wall if wall else 0.0, meta, events, geometry)
    return 0


def finish(a, header, stamp, data, main_key, fps, meta, events, geometry):
    calib = calibrate(data[main_key])
    calib_json = calib.to_json()
    res_results = {}
    for res_key, d in data.items():
        # One calibration per resolution (each from its own neutral/extremes), as a user would calibrate.
        c = calibrate(d)
        A = analyse(d, c, "subject", events)
        eye = A["steps"].get("center", {}).get("eye_px")
        res_results[res_key] = dict(analysis=A, wink_verdict=wink_verdict(A["wink"]), calibration=c.__dict__,
                                    eye_px=eye["mean"] if eye else float("nan"), fps=fps,
                                    degrees_per_unit=degrees_per_unit(A.get("saccade"), geometry))
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    base = os.path.join(common.RESULTS_DIR, f"eye_test_{'offline_' if meta.get('offline') else ''}{stamp}")
    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump(dict(header=header, args=vars(a), meta=meta, results=res_results,
                       raw={k: v for k, v in data.items()}), fh, indent=1)
    md = markdown(header, res_results, calib_json, meta)
    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    cpath = os.path.join(common.RESULTS_DIR, f"calibration_{stamp}.json")
    if not meta.get("offline"):
        with open(cpath, "w", encoding="utf-8") as fh:
            fh.write(calib_json)
    print(md)
    print("Gespeichert:", base + ".json/.md" + ("" if meta.get("offline") else ", " + cpath))


if __name__ == "__main__":
    sys.exit(main())
