"""AD-039 §26 (A1, S8 on the eye): the controlled comparison on Gollum - how much of the eye / face mismatch is the
soft light, how much the skin's wrap (Q-EYE-1). Renders `scenes/Gollum_Head_08.mirai.json` in LookDev (eyes shown,
Dramatic, shadow + eye shadow + dual lobe on), the key diagonal and from the side at size 0.45, in five states:

- `S8 off`              - „Weiches Licht“ off (skin wrap as the material has it);
- `S8 skin only`        - on for the skin, the eye drawn without it (the state before §26);
- `S8 + eye (A1)`       - on for skin and eye (§26);
- `S8 + eye, wrap 0`    - as before with the head's wrap set to 0 (the controlled comparison);
- `S8 off, wrap 0`;
- `S8 + eye (A1), S9`   - with „Weicher Schatten“ as well (the key's map at full resolution).

Writes one sheet per key (`out/eye_parity_<key>.png`: the face crop, rows = states) and prints the eye's / the skin's
mean change between the states. The analytic decomposition (terminator widths of `ld_area_wrap`) is printed first.

    xvfb-run -a python experiments/lookdev_diffuse_area/eye_parity_compare.py [--out DIR]

Nothing in `src/` changes; the "skin only" state wraps `EyePass.draw` in this process (and drops the stored frame,
whose signature cannot see that switch).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", REPO / "experiments", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402

import run_compare as rc  # noqa: E402

SCENE = REPO / "scenes" / "Gollum_Head_08.mirai.json"
SIZE = (720, 540)
KEYS = {"diagonal": (45.0, 20.0), "side": (90.0, 12.0)}
KEY_SIZE = 0.45
WRAP = 0.43  # Gollum_Head_08's Creature Skin as saved (AD-039 §25)
STATES = ("S8 off", "S8 skin only", "S8 + eye (A1)", "S8 + eye, wrap 0", "S8 off, wrap 0", "S8 + eye (A1), S9")


def widths() -> None:
    """The 10-90 % width of the diffuse transition (degrees of n.l) for wrap / size, `ld_area_wrap` (the twin)."""
    from viewport.lookdev_optics import ld_area_wrap

    x = np.linspace(-1.0, 1.0, 200001)

    def width(w, s):
        y = ld_area_wrap(x, w, s)[:, 0]
        ref = y[np.argmin(np.abs(x - 0.5))]
        lo, hi = x[np.argmax(y > 0.1 * ref)], x[np.argmax(y > 0.9 * ref)]
        return math.degrees(math.acos(max(-1.0, lo)) - math.acos(min(1.0, hi)))

    print("terminator 10-90 % width (deg): eye = wrap 0, skin = the material's wrap")
    for size in (0.0, 0.16, 0.45, 1.0):
        eye_before, eye_a1 = width(0.0, 0.0), width(0.0, size)
        for w in (0.3, WRAP):
            skin = width(w, size)
            print(f"  size {size:4.2f} wrap {w:4.2f}: skin {skin:5.1f} | eye before §26 {eye_before:5.1f} "
                  f"(gap {skin - eye_before:5.1f}) | eye with §26 {eye_a1:5.1f} (gap {skin - eye_a1:5.1f}; "
                  f"of it the wrap {skin - width(0.0, size):5.1f})")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(HERE / "out"))
    args = parser.parse_args(argv)
    out = Path(args.out)
    widths()

    from drag_cost.probe_lookdev import set_view
    from viewport.eye_pass import EyePass

    window, app = rc.build_app(SCENE, SIZE)
    capture = rc.Capture(SIZE)
    app.set_eyes_shown(True)
    app.set_lookdev_wire(False)
    if app.toggle_symmetry_display():  # it was hidden: hide it again
        app.toggle_symmetry_display()
    app.open_lookdev()
    for _ in range(20):
        if not app.lookdev.preparing:
            break
        capture.render(window, app)
    app.set_lookdev_studio_preset(rc.STUDIO)
    app.set_lookdev_studio(rotation=0.0, follow_camera=False, exposure=0.0, tone_curve="reinhard")
    app.set_lookdev_light("rim", on=False)
    set_view(app, "face")
    original = EyePass.draw
    skin_only = {"on": False}

    def draw(self, *a, **kw):
        if skin_only["on"]:
            kw["area_diffuse"] = False
        return original(self, *a, **kw)

    EyePass.draw = draw
    from core import ObjectState

    heads = [oid for oid, obj in app.scene.objects.items()
             if obj.eye is None and obj.state is ObjectState.NORMAL and not obj.hidden]

    def set_wrap(w):
        app.select_objects(heads)
        app.set_lookdev_material_values(wrap=w)
        app.select_objects([])

    for key_name, (az, el) in KEYS.items():
        app.set_lookdev_light("key", azimuth=az, elevation=el, size=KEY_SIZE)
        rows, images = [], {}
        for state in STATES:
            area = not state.startswith("S8 off")
            for name in ("shadow", "eye_shadow", "dual_lobe", "area_diffuse", "soft_shadow"):
                app.set_lookdev_effect(name, {"area_diffuse": area, "soft_shadow": state.endswith("S9")}.get(name, True))
            skin_only["on"] = state == "S8 skin only"
            set_wrap(0.0 if "wrap 0" in state else WRAP)
            rc.settle(window, app, capture)
            # the in-process switch of the eye is not in the frame signature: drop the stored frame (AD-040 §15.2)
            passes = app.viewport._lookdev_pass
            for resource in (getattr(passes, "stored", None), getattr(passes, "accum", None)):
                if resource is not None and hasattr(resource, "invalidate"):
                    resource.invalidate()
            img, mask = capture.render(window, app)
            images[state] = (img, mask)
            rows.append(rc.display(img, mask))
        # the eyes' pixels: an eyes-only render
        app.set_eyes_shown(False)
        rc.settle(window, app, capture)
        _img, head_mask = capture.render(window, app)
        app.set_eyes_shown(True)
        rc.settle(window, app, capture)
        eyes = images["S8 off"][1] & ~head_mask
        skin = head_mask
        luma = lambda a: a @ np.array([0.2126, 0.7152, 0.0722])  # noqa: E731
        print(f"key {key_name} (az {az:.0f}°, el {el:.0f}°, size {KEY_SIZE}): eye pixels {eyes.sum()}, "
              f"mean linear luminance change against „S8 off“")
        base = luma(images["S8 off"][0])
        for state in STATES[1:]:
            d = luma(images[state][0]) - base
            print(f"  {state:18s}: skin {d[skin].mean():+.4f}  eyes {d[eyes].mean():+.4f}")
        box = rc.crop_box(eyes, pad=90)
        sheet = rc.sheet([[rc.crop(r, box)] for r in rows])
        rc.write_png(out / f"eye_parity_{key_name}.png", sheet)
        print(f"  sheet: {out / f'eye_parity_{key_name}.png'} (rows: {', '.join(STATES)})")
    EyePass.draw = original
    return 0


if __name__ == "__main__":
    sys.exit(main())
