"""**Archived 2026-12-28 (AD-053 §13 slice 3, P-10 decided 2026-12-26): superseded by the import inside Mirai**
(Animation area, section „Aufnahme“: a take becomes a capture layer of the scene's animation, no scene copy). Its
gaze and lid mappings were promoted to ``src/mirai/capture/importer.py`` (same constants); the jaw there comes from
the performer solve's jaw angle, the expressions from the performer set. This file stays frozen for scene copies made
with it and for its regression tests (``tests/test_track_to_keys.py``); no new features.

Praxistest 1 (offline, route B): a face track (``mirai-face-track/0`` CSV from ``analyze_video.py``) becomes keys
in a saved Mirai scene - the gaze pad (yaw, optional pitch), the blink of each eye's lid control and the jaw
control's „Öffnen“. Nothing in
``src/`` changes: the keys are the Core's own ``Animation`` (AD-046), written through ``core.serialization``.

    python experiments/face_tracking_mediapipe/track_to_keys.py scenes/Gollum_Head_09_rigging_02.mirai.json \
        experiments/face_tracking_mediapipe/recordings/session.csv
    ... --pitch                 # also the vertical gaze (less reliable, report §12.8)
    ... --gain 35 --gain-y 20   # degrees per calibrated gaze unit (±1 = the person's own extremes)
    ... --every-frame           # a key on every frame instead of the reduced curve
    ... --jaw chin|lips|off     # jaw source (default: MediaPipe's jawOpen blendshape)
    ... --morph-map my_map.json                 # also key existing morph targets from track columns
    ... --morph-map my_map.json --morph-variants  # 3 scene copies side by side: morph keys off / on / gain x1.5

Run it with Mirai's own Python (it imports ``src/``; no MediaPipe, no OpenCV). Writes ``<scene>_tracked.mirai.json``
(or ``--out``) beside the scene; the original stays untouched. Then in Mirai: open the new scene, load the same video in
the camera's backdrop (panel "Kamera" -> "Video laden ..."), play.

Mapping (report §12.4, ``PROVISIONAL``):
- **Gaze:** ``yaw = gain · gaze_x``, ``pitch = gain_y · gaze_y`` (both + = viewer's right / up, the pad's convention),
  clamped to the pad (``PAD_DEGREES``). The landmark gaze is the eye in the head: a head turn with the eyes on the
  camera reads as the eyes turning against the head, as on the real head - the head itself is not keyed.
  Frames where a lid is closed (``--hold-closure``), the eye is narrower than ``--min-eye-px`` (10: the export's own
  18 px gate proved too strict, §12.8) or no face was found **hold** the last good
  gaze (a blink throws the vertical value by a full unit, §12.8), with ``--hold-pad`` frames on each side.
  Then a centred moving average over ``--smooth`` frames.
- **Lids:** per eye ``blink % = 100 · clamp((closure − open) / (closed − open))`` from the landmarks (or
  ``--lids blendshapes``). Export "L" = the viewer's left eye = the eye bone with the left side token (``_Links`` /
  ``_L`` / ``_Left``, Manu 2026-12-17). The performer's right eye drives the character's right eye. An eye without a
  lid control gets no lid key (set one up in the Bone panel and save first).
- **Jaw** (Praxistest 2): ``open % = 100 · clamp((v − closed) / (open − closed))`` on every jaw control of the rig.
  ``--jaw blendshape`` (default): MediaPipe's ``jawOpen`` score, ``--jaw-bs-closed`` / ``--jaw-bs-open``.
  ``--jaw chin``: the landmark distance chin - nose bridge (``jaw_lm``), the jaw itself, whatever the lips do.
  ``--jaw lips``: the inner lip gap (``lips_lm``) - 0 with closed lips even when the jaw drops. ``chin`` and ``lips``
  are raw ratios that differ per face: by default closed = the take's 5th percentile, open = its 99th (the take
  should contain a closed mouth and one wide opening); ``--jaw-closed`` / ``--jaw-open`` fix them, and the tool prints
  the values it used. Frames without a face hold the last value; ``--jaw-smooth`` averages (default off).
  ``chin`` / ``lips`` need a CSV from this version of ``analyze_video.py`` (columns ``jaw_lm``, ``lips_lm``).
- **Morph** (``--morph-map``, Praxistest combined with jaw/lids/gaze, report §11.3): a small JSON mapping file
  (``morph_map.example.json``) lists ``{"column": <a column of this CSV>, "target": <an existing morph target's
  name>, "object": <its object's name, only needed when two objects share that target name>, "gain": <percent per
  unit, default 100>, "offset": <percent, default 0>}``. ``weight % = offset + gain · column value``, clamped to the
  morph's own range (−100…200, AD-046 `morph` channel) and rounded like the other channels. A target not named in the
  mapping is untouched (its track, if any, stays as it is); a mapping entry whose target does not exist in the scene
  is skipped with a message. ``column`` is any of this CSV's columns (``export.COLUMNS``): the full MediaPipe
  blendshape set (``export.ARKIT_BLENDSHAPES``, 52 raw scores - ``browInnerUp``, ``mouthSmileLeft``,
  ``cheekSquintLeft``, ... - **subject-relative**, ARKit's own convention, unlike this schema's viewer-relative
  ``L_*`` / ``R_*`` columns), the derived blendshape columns (``jaw_open``, ``L_blink``/``R_blink``,
  ``L_squint``/``R_squint``, ``L_wide``/``R_wide``) and the landmark ones (``L_closure``/``R_closure``, ``jaw_lm``,
  ``lips_lm``, ``head_yaw``/``head_pitch``/``head_roll``) - independently of the jaw/lid channels those same columns
  may also drive. A CSV from before the blendshape columns existed (or recorded with ``--no-blendshapes``) just has
  them empty; re-analyse the original recording with the current ``analyze_video.py`` / ``tracker.py`` for them, no
  new take needed (§11.3). Hold (no face / column empty, 0 frames pad) and smoothing (``--morph-smooth``) as the
  jaw; key reduction at ``--tol-pct`` as the lids. ``--morph-variants`` writes three scene copies beside each other
  instead of one - ``_off`` (no morph keys), ``_on`` (the mapping's own gain), ``_x1.5`` (every mapped gain × 1.5) -
  gaze/lid/jaw keys identical in all three, to judge the morph gain alone.
- **Time:** each scene frame ``f`` samples the track at ``(f − start) / fps`` seconds (+ ``--offset-ms``), between the
  two nearest tracked frames by their real times (VFR). The scene's fps and start are kept when it already has an
  animation; otherwise ``--fps`` (default 30) from frame ``--start`` (default 1: animation frames count from 1, the
  video bar from 0, so at equal fps animation frame N+1 = video frame N). ``end`` grows to the last tracked frame.
  Mirai plays the video and the animation separately (AD-047 §15): compare by stepping both, or play them side by
  side; a working copy at the same fps (``prepare_reference.py --fps 30``) keeps the frame numbers aligned.
- **Keys:** linear; by default only the keys a straight line between its neighbours cannot reproduce within
  ``--tol-deg`` / ``--tol-pct`` are kept (``--every-frame`` keeps all). Other tracks of the scene stay as they are;
  gaze, blink and jaw tracks this tool writes replace earlier ones on the same channel.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(REPO, "src"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import export  # noqa: E402  (this folder: the CSV reader, stdlib only)
from core.animation import Animation, Channel, Key, Track  # noqa: E402
from core.serialization import ANIMATION_FORMAT_VERSION, scene_from_dict  # noqa: E402

GAZE, LID, YAW, PITCH, BLINK, JAW_OPEN, MORPH = (
    "gaze", "lid", "yaw", "pitch", "blink", "jaw.open", "morph")  # mirai.animation.channels
JAW_COLUMNS = {"blendshape": "jaw_open", "chin": "jaw_lm", "lips": "lips_lm"}


def pad_degrees():
    try:
        from mirai.eye_gaze import PAD_DEGREES
        return tuple(PAD_DEGREES)
    except Exception:  # noqa: BLE001 - the clamp is a safety net, the pad clamps again
        return (45.0, 35.0)


def morph_weight_range():
    try:
        from mirai.morph_targets import MIN_WEIGHT, MAX_WEIGHT
        return MIN_WEIGHT, MAX_WEIGHT
    except Exception:  # noqa: BLE001 - the clamp is a safety net, the setter clamps again
        return -100, 200


def side_sign(rig, eye) -> float:
    """-1 for the viewer's-left token, +1 right, 0 none (``mirai.lid_controls.name_side_sign``)."""
    from mirai.lid_controls import name_side_sign
    return name_side_sign(rig, eye)


# -- sampling -------------------------------------------------------------------------------------------------------


def sample(times, values, t):
    """Linear in time between the two tracked frames around ``t`` (seconds); None where a neighbour is None; held at
    the ends."""
    if not times:
        return None
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    lo, hi = 0, len(times) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid
        else:
            hi = mid
    a, b = values[lo], values[hi]
    if a is None or b is None:
        return a if t - times[lo] <= times[hi] - t else b
    w = (t - times[lo]) / (times[hi] - times[lo]) if times[hi] > times[lo] else 0.0
    return a + w * (b - a)


def held(values, bad, pad):
    """``values`` with every frame in ``bad`` (widened by ``pad`` frames each side) replaced by the last good value
    (the first good one before any good value)."""
    n = len(values)
    mask = [False] * n
    for i, b in enumerate(bad):
        if b:
            for j in range(max(0, i - pad), min(n, i + pad + 1)):
                mask[j] = True
    good = [v for v, m in zip(values, mask) if not m and v is not None]
    last = good[0] if good else 0.0
    out = []
    for v, m in zip(values, mask):
        if not m and v is not None:
            last = v
        out.append(last)
    return out


def smooth(values, width):
    if width <= 1:
        return list(values)
    h = width // 2
    out = []
    for i in range(len(values)):
        win = values[max(0, i - h):i + h + 1]
        out.append(sum(win) / len(win))
    return out


def reduce_keys(frames, values, tol):
    """Keep the first and last key and every key whose value a straight line between the kept neighbour before and
    the next original key misses by more than ``tol`` (greedy, error bounded per key)."""
    if len(frames) <= 2:
        return list(zip(frames, values))
    kept = [0]
    for i in range(1, len(frames) - 1):
        a = kept[-1]
        # would dropping i keep every key between a and i+1 within tol?
        ok = True
        fa, va, fb, vb = frames[a], values[a], frames[i + 1], values[i + 1]
        for j in range(a + 1, i + 1):
            line = va + (vb - va) * (frames[j] - fa) / (fb - fa)
            if abs(values[j] - line) > tol:
                ok = False
                break
        if not ok:
            kept.append(i)
    kept.append(len(frames) - 1)
    return [(frames[i], values[i]) for i in kept]


# -- main -----------------------------------------------------------------------------------------------------------


def time_grid(rows, fps, start, a):
    """``rows`` already filtered to a ``t_ms`` and sorted by it. -> ``(times, frames, ts)``: the real-time grid every
    channel (gaze/lid/jaw and morph alike) samples onto, so they land on the same frames."""
    t0 = rows[0]["t_ms"] if a.from_first_row else 0.0
    times = [(r["t_ms"] - t0 + a.offset_ms) / 1000.0 for r in rows]
    n_frames = int(math.floor(times[-1] * fps)) + 1
    frames = [start + i for i in range(n_frames)]
    ts = [i / fps for i in range(n_frames)]
    return times, frames, ts


def percentile(values, q):
    v = sorted(values)
    if not v:
        return None
    i = (len(v) - 1) * q / 100.0
    lo = int(math.floor(i))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def jaw_range(rows, a, log=print):
    """-> (column, closed, open) or None when the CSV has no such values."""
    name = JAW_COLUMNS[a.jaw]
    vals = [r[name] for r in rows if r.get(name) is not None and (r.get("face") or 0.0) >= 0.5]
    if not vals:
        log(f"  Kiefer: die Spur hat keine Werte in {name!r}"
            + (" - mit dieser Version von analyze_video.py neu herausziehen" if a.jaw != "blendshape" else ""))
        return None
    if a.jaw == "blendshape":
        lo = a.jaw_bs_closed if a.jaw_closed is None else a.jaw_closed
        hi = a.jaw_bs_open if a.jaw_open is None else a.jaw_open
    else:
        lo = percentile(vals, 5) if a.jaw_closed is None else a.jaw_closed
        hi = percentile(vals, 99) if a.jaw_open is None else a.jaw_open
    log(f"  Kiefer ({a.jaw}, Spalte {name}): zu = {lo:.4f}, offen = {hi:.4f}; Spur {min(vals):.4f} .. {max(vals):.4f}, "
        f"Median {percentile(vals, 50):.4f}")
    if hi - lo < 1e-6:
        log("  ACHTUNG: zu und offen sind gleich - der Mund ist in der Aufnahme kaum aufgegangen; keine Kiefer-Keys.")
        return None
    return name, lo, hi


def build_tracks(rows, rig, fps, start, a, log=print):
    """-> (end frame, {Channel: [(frame, value)]}, {Channel: label})."""
    rows = [r for r in rows if r.get("t_ms") is not None]
    rows.sort(key=lambda r: r["t_ms"])
    if not rows:
        raise SystemExit("Die Spur hat keine Zeilen.")
    times, frames, ts = time_grid(rows, fps, start, a)
    col = lambda name: [r.get(name) for r in rows]  # noqa: E731

    face = [sample(times, [r.get("face") or 0.0 for r in rows], t) for t in ts]
    out, labels = {}, {}
    yaw_max, pitch_max = pad_degrees()

    # gaze
    # Own validity instead of the export's `gaze_valid`: its 18 px eye-width gate is too strict (report §12.8 #1).
    no_face = [(r.get("face") or 0.0) < 0.5 or r.get("gaze_x") is None for r in rows]
    closed = [max(r.get("L_closure") or 0.0, r.get("R_closure") or 0.0) > a.hold_closure for r in rows]
    small = [r.get("eye_width_px") is not None and r["eye_width_px"] < a.min_eye_px for r in rows]
    bad_src = [x or y or z for x, y, z in zip(no_face, closed, small)]
    n = len(rows)
    widths = sorted(r["eye_width_px"] for r in rows if r.get("eye_width_px") is not None)
    log(f"  Blick gehalten in {sum(bad_src)} von {n} Bildern: kein Gesicht/Blick {sum(no_face)}, Lid zu "
        f"{sum(closed)}, Auge < {a.min_eye_px:g} px {sum(small)}"
        + (f" (Augenbreite Median {widths[len(widths) // 2]:.1f} px)" if widths else ""))
    if n and sum(bad_src) > 0.5 * n:
        log("  ACHTUNG: mehr als die Hälfte gehalten - Blick-Keys sind kaum brauchbar (siehe Zahlen oben).")
    for name, key, gain, limit, on in (("gaze_x", YAW, a.gain, yaw_max, True),
                                       ("gaze_y", PITCH, a.gain_y, pitch_max, a.pitch)):
        if not on:
            continue
        src = held(col(name), bad_src, 0)  # hold in the tracked frames first, then sample, then widen
        v = [sample(times, src, t) for t in ts]
        bad = [sample(times, [1.0 if b else 0.0 for b in bad_src], t) > 0.0 for t in ts]
        v = held(v, bad, a.hold_pad)
        v = smooth(v, a.smooth)
        ch = Channel(GAZE, (key,))
        out[ch] = [(f, max(-limit, min(limit, gain * x))) for f, x in zip(frames, v)]
        labels[ch] = f"Blick {key}"

    # lids
    eyes = []
    if rig is not None:
        for control in rig.lid_controls:
            s = side_sign(rig, control.eye)
            if s == 0:
                log(f"  Lid-Regler an {rig.bone(control.eye).name!r}: kein Seiten-Token (_L/_R, _Links/_Rechts) - "
                    "ohne Lid-Keys")
                continue
            eyes.append(("L" if s < 0 else "R", control.eye))
    if not eyes:
        log("  Keine Lid-Regler mit Seite in der Szene: nur Blick-Keys (Lider im Bone-Panel zuweisen, speichern).")
    for side, eye in eyes:
        name = f"{side}_closure" if a.lids == "landmarks" else f"{side}_blink"
        lo, hi = (a.lid_open, a.lid_closed) if a.lids == "landmarks" else (a.bs_open, a.bs_closed)
        src = [x if x is not None else 0.0 for x in col(name)]
        v = [sample(times, src, t) for t in ts]
        pct = [int(round(100.0 * max(0.0, min(1.0, (x - lo) / (hi - lo))))) if fc and fc > 0.5 else 0
               for x, fc in zip(v, face)]
        ch = Channel(LID, (int(eye), BLINK))
        out[ch] = list(zip(frames, pct))
        labels[ch] = f"Lid {rig.bone(eye).name}"

    # jaw
    jaws = list(rig.jaw_controls) if rig is not None else []
    if a.jaw != "off" and not jaws:
        log("  Kein Kiefer-Regler in der Szene: keine Kiefer-Keys (Bone-Panel, Abschnitt „Kiefer“, speichern).")
    rng = jaw_range(rows, a, log) if a.jaw != "off" and jaws else None
    if rng is not None:
        name, lo, hi = rng
        src = held(col(name), [(r.get("face") or 0.0) < 0.5 or r.get(name) is None for r in rows], 0)
        v = smooth([sample(times, src, t) for t in ts], a.jaw_smooth)
        pct = [int(round(100.0 * max(0.0, min(1.0, (x - lo) / (hi - lo))))) for x in v]
        for control in jaws:
            if control.open_rotation is None:
                log(f"  Kiefer {rig.bone(control.bone).name!r}: noch keine Stellung „Offen übernehmen“ - die Keys "
                    "stehen drin, bewegen aber erst nach dem Übernehmen etwas.")
            ch = Channel(JAW_OPEN, (int(control.bone),))
            out[ch] = list(zip(frames, pct))
            labels[ch] = f"Kiefer {rig.bone(control.bone).name}"
    return frames[-1], out, labels


def load_morph_map(path):
    """``path`` (JSON): a list of ``{"column", "target", "object"?, "gain"?, "offset"?}`` (or ``{"entries": [...]}``,
    any other top-level key ignored - room for a comment). -> the list, gain/offset defaulted and floated."""
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    entries = raw.get("entries", raw) if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise SystemExit(f"Mapping-Datei {path!r}: erwartet eine Liste von Einträgen (oder {{'entries': [...]}}).")
    out = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or "column" not in e or "target" not in e:
            raise SystemExit(f"Mapping-Eintrag {i}: braucht 'column' und 'target': {e!r}")
        out.append(dict(column=e["column"], target=e["target"], object=e.get("object"),
                         gain=float(e.get("gain", 100.0)), offset=float(e.get("offset", 0.0))))
    return out


def resolve_morph_entries(scene, entries, log=print):
    """``entries`` from ``load_morph_map`` -> the same, each with its ``object_id`` / ``layer_id`` / ``object_name``
    (the morph target found in ``scene``); an entry whose target is not in the scene is dropped (logged), one found
    on several objects without an ``object`` to pick raises (K1: no guessing which object Manu meant)."""
    from mirai.morph_targets import morph_target_ids, target_name

    out = []
    for i, e in enumerate(entries):
        object_name = e["object"]
        hits = []
        for oid, obj in scene.objects.items():
            if object_name is not None and obj.name != object_name:
                continue
            for lid in morph_target_ids(obj.mesh):
                if target_name(obj.mesh, lid) == e["target"]:
                    hits.append((oid, lid, obj.name))
        if not hits:
            log(f"  Mapping {i} ({e['column']} -> {e['target']!r}): kein solches Morph-Ziel in der Szene"
                + (f" auf {object_name!r}" if object_name else "") + " - übersprungen.")
            continue
        if len(hits) > 1:
            names = ", ".join(sorted({name for _, _, name in hits}))
            raise SystemExit(f"Mapping {i}: Morph-Ziel {e['target']!r} gibt es auf mehreren Objekten ({names}) - "
                             "'object' im Mapping angeben.")
        oid, lid, object_name = hits[0]
        out.append(dict(e, object_id=oid, layer_id=lid, object_name=object_name))
    return out


def build_morph_tracks(rows, entries, fps, start, a, gain_scale=1.0, log=print):
    """``entries`` from ``resolve_morph_entries``, sampled on the same real-time grid as ``build_tracks`` (hold on a
    missing face or column value, 0 frames pad, then ``--morph-smooth``). -> ({Channel: [(frame, value)]},
    {Channel: label}). ``gain_scale`` multiplies every entry's gain (the ``--morph-variants`` x1.5 copy)."""
    if not entries:
        return {}, {}
    lo, hi = morph_weight_range()
    rows = [r for r in rows if r.get("t_ms") is not None]
    rows.sort(key=lambda r: r["t_ms"])
    times, frames, ts = time_grid(rows, fps, start, a)
    out, labels = {}, {}
    for e in entries:
        name = e["column"]
        bad = [(r.get("face") or 0.0) < 0.5 or r.get(name) is None for r in rows]
        if all(bad):
            log(f"  Morph '{e['target']}' ({e['object_name']}) <- {name}: die Spur hat keine Werte in {name!r} - "
                "übersprungen.")
            continue
        src = held([r.get(name) for r in rows], bad, 0)
        v = smooth([sample(times, src, t) for t in ts], a.morph_smooth)
        gain = e["gain"] * gain_scale
        pct = [int(round(max(lo, min(hi, e["offset"] + gain * x)))) for x in v]
        ch = Channel(MORPH, (int(e["layer_id"]),), object=e["object_id"])
        out[ch] = list(zip(frames, pct))
        labels[ch] = f"Morph '{e['target']}' ({e['object_name']})"
        log(f"  Morph '{e['target']}' ({e['object_name']}) <- {name} (Gain {gain:g}, Offset {e['offset']:g}): "
            f"{len(pct)} Keys, Rohwert {min(v):.3f} .. {max(v):.3f}, Gewicht {min(pct):+d} .. {max(pct):+d} %")
    return out, labels


def variant_out_path(out, suffix):
    """``out`` with ``_<suffix>`` spliced in before its extension; ``out`` unchanged when ``suffix`` is None."""
    if suffix is None:
        return out
    if out.endswith(".mirai.json"):
        return out[: -len(".mirai.json")] + f"_{suffix}.mirai.json"
    root, ext = os.path.splitext(out)
    return f"{root}_{suffix}{ext}"


def compose_and_write(data, old, fps, start, end, channels, labels, a, out_path, log=print):
    """One scene copy: ``channels`` (gaze/lid/jaw, optionally plus morph) replace same-channel tracks of ``old``,
    reduced to keys like ``main`` always has, written as Mirai's own loader would read it back. -> (Animation,
    summary lines)."""
    tracks = [t for t in (old.tracks if old is not None else ()) if t.channel not in channels]
    summary = []
    for ch, keys in channels.items():
        if not a.every_frame:
            tol = a.tol_deg if ch.kind == GAZE else a.tol_pct
            keys = reduce_keys([k[0] for k in keys], [k[1] for k in keys], tol)
        tracks.append(Track(ch, tuple(Key(f, float(v), "linear") for f, v in keys)))
        vals = [v for _, v in keys]
        summary.append(f"  {labels[ch]}: {len(keys)} Keys, {min(vals):+.1f} .. {max(vals):+.1f}")
    anim = Animation(fps=fps, start=start, end=end, loop=old.loop if old is not None else False,
                     tracks=tuple(tracks))
    data["animation"] = anim.to_dict()
    data["version"] = max(int(data["version"]), ANIMATION_FORMAT_VERSION)
    scene_from_dict(data)  # the written file must load
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    return anim, summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", help="saved Mirai scene (.mirai.json)")
    ap.add_argument("track", nargs="?", default=os.path.join(HERE, "recordings", "session.csv"),
                    help="face track CSV (with its .meta.json) from analyze_video.py / tracker.py "
                         "(default recordings/session.csv)")
    ap.add_argument("--out", default=None, help="output scene (default <scene>_tracked.mirai.json)")
    ap.add_argument("--gain", type=float, default=35.0, help="yaw degrees per gaze unit (PROVISIONAL)")
    ap.add_argument("--pitch", action="store_true", help="also key the vertical gaze")
    ap.add_argument("--gain-y", type=float, default=20.0, help="pitch degrees per gaze unit (PROVISIONAL)")
    ap.add_argument("--hold-closure", type=float, default=0.35, help="hold the gaze while a lid closure is above")
    ap.add_argument("--min-eye-px", type=float, default=10.0,
                    help="hold the gaze where the eye is narrower (pixels in the analysed image)")
    ap.add_argument("--hold-pad", type=int, default=2, help="frames held before and after such a frame")
    ap.add_argument("--smooth", type=int, default=3, help="moving average width in frames (1 = off)")
    ap.add_argument("--lids", default="landmarks", choices=["landmarks", "blendshapes"])
    ap.add_argument("--lid-open", type=float, default=0.10, help="landmark closure that is 0 %%")
    ap.add_argument("--lid-closed", type=float, default=0.85, help="landmark closure that is 100 %%")
    ap.add_argument("--bs-open", type=float, default=0.10, help="eyeBlink score that is 0 %%")
    ap.add_argument("--bs-closed", type=float, default=0.65, help="eyeBlink score that is 100 %%")
    ap.add_argument("--jaw", default="blendshape", choices=["blendshape", "chin", "lips", "off"],
                    help="jaw source: MediaPipe jawOpen, chin landmark distance, inner lip gap, or no jaw keys")
    ap.add_argument("--jaw-bs-closed", type=float, default=0.05, help="jawOpen score that is 0 %% (PROVISIONAL)")
    ap.add_argument("--jaw-bs-open", type=float, default=0.60, help="jawOpen score that is 100 %% (PROVISIONAL)")
    ap.add_argument("--jaw-closed", type=float, default=None,
                    help="raw value that is 0 %% (chin/lips: default the take's 5th percentile)")
    ap.add_argument("--jaw-open", type=float, default=None,
                    help="raw value that is 100 %% (chin/lips: default the take's 99th percentile)")
    ap.add_argument("--jaw-smooth", type=int, default=1, help="jaw moving average width in frames (1 = off)")
    ap.add_argument("--fps", type=float, default=30.0, help="scene fps when the scene has no animation yet")
    ap.add_argument("--start", type=int, default=1,
                    help="frame of the video's time 0 when the scene has no animation yet (Mirai counts from 1)")
    ap.add_argument("--offset-ms", type=float, default=0.0, help="shift the track (+ = later in the scene)")
    ap.add_argument("--from-first-row", action="store_true",
                    help="start at the first tracked row instead of the video's time 0")
    ap.add_argument("--every-frame", action="store_true", help="a key on every frame")
    ap.add_argument("--tol-deg", type=float, default=0.3, help="key reduction tolerance for the gaze (degrees)")
    ap.add_argument("--tol-pct", type=float, default=2.0,
                    help="key reduction tolerance for the lids and the morph weights (percent)")
    ap.add_argument("--morph-map", default=None,
                    help="JSON mapping file: existing morph targets keyed from track columns "
                         "(morph_map.example.json shows the format); default off (no morph keys)")
    ap.add_argument("--morph-smooth", type=int, default=1, help="morph moving average width in frames (1 = off)")
    ap.add_argument("--morph-variants", action="store_true",
                    help="needs --morph-map: write 3 scene copies side by side (_off / _on / _x1.5 gain) instead "
                         "of one, gaze/lid/jaw keys identical in all three")
    a = ap.parse_args(argv)
    if a.morph_variants and not a.morph_map:
        raise SystemExit("--morph-variants braucht --morph-map.")

    with open(a.scene, encoding="utf-8") as fh:
        data = json.load(fh)
    scene = scene_from_dict(data)  # validates the input like Mirai's loader
    meta, rows = export.read_track(a.track)
    old = scene.animation
    fps = old.fps if old is not None else a.fps
    start = old.start if old is not None else a.start
    end, channels, labels = build_tracks(rows, scene.rig, fps, start, a)
    end = max(end, old.end if old is not None else end)

    morph_entries = resolve_morph_entries(scene, load_morph_map(a.morph_map)) if a.morph_map else []
    if a.morph_map and not morph_entries:
        print("  Mapping: kein Eintrag fand sein Ziel in der Szene - keine Morph-Keys.")

    out = a.out or (a.scene[:-len(".mirai.json")] if a.scene.endswith(".mirai.json")
                    else os.path.splitext(a.scene)[0]) + "_tracked.mirai.json"
    if os.path.abspath(out) == os.path.abspath(a.scene):
        raise SystemExit("--out darf nicht die Eingabe-Szene sein")

    src = meta.get("source", "?")
    variants = [("off", None), ("on", 1.0), ("x1.5", 1.5)] if a.morph_variants else [(None, 1.0)]
    written = []
    for suffix, gain_scale in variants:
        morph_channels, morph_labels = (build_morph_tracks(rows, morph_entries, fps, start, a, gain_scale)
                                        if gain_scale and morph_entries else ({}, {}))
        all_channels = {**channels, **morph_channels}
        all_labels = {**labels, **morph_labels}
        out_path = variant_out_path(out, suffix)
        anim, summary = compose_and_write(data, old, fps, start, end, all_channels, all_labels, a, out_path)
        tag = f" [{suffix}]" if suffix else ""
        print(f"Spur: {len(rows)} Zeilen ({src}); Szene: {fps:g} fps, Bild {start}..{anim.end}{tag}")
        print("\n".join(summary))
        print("Geschrieben:", out_path)
        written.append(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
