"""AD-033 §4: the parametric eye's data - `core.EyeSpec` (value, validation), `SceneObject.eye` (default None), scene
file v9 (round trip, written only with an eye, older versions load without one, an invalid eye refused), the optional
look `core.EyeLook` with scene file v10 (Eye LookDev phase 3) - and the shell builder / fit reader of
`mirai.eye_object` (headless)."""

from __future__ import annotations

import dataclasses
import json
import math

import pytest

import tests._bootstrap  # noqa: F401

from core import EyeLook, EyeSpec, Mesh, Scene, SceneObject
from core.ids import ObjectId
from core.serialization import (EYE_FORMAT_VERSION, EYE_LOOK_FORMAT_VERSION, GROUP_FORMAT_VERSION,
                                scene_from_dict, scene_to_dict)
from mirai.eye_object import (DEFAULT_EYE, DEFAULT_LOOK, EYE_SCALE_CM, eye_transform, look_value, read_fit_sidecar,
                              shape_changed, shell_mesh, with_changes)
from viewport.eye_optics import EyeGeometry


def test_default_eye_is_the_labs_eye():
    g = EyeGeometry.from_values(DEFAULT_EYE)
    assert (DEFAULT_EYE.cornea_radius, DEFAULT_EYE.limbus_radius, DEFAULT_EYE.pupil_radius) == (0.65, 0.49, 0.16)
    assert g.limbus_z == pytest.approx(math.sqrt(1 - 0.49 ** 2))
    assert g.iris_radius == pytest.approx(0.5980, abs=1e-4)  # the lab's IRIS_RADIUS
    assert g.angle[0] == pytest.approx(0.466, abs=0.002)  # the chamber angle (P1b: r 5.59 mm)
    assert DEFAULT_EYE.limbus_level == 0 and DEFAULT_EYE.fit_pupil is None and not DEFAULT_EYE.asymmetry


def test_chamber_angle_is_computed_once_per_anatomy_and_stays_the_bisections_value():
    """The eye pass asks for the angle for every eye on every frame (the 80-step bisection was most of its CPU time,
    reference PC 2026-11-16): one computation per anatomy, the same numbers."""
    from viewport import eye_optics as eo

    spec = with_changes(DEFAULT_EYE, pupil_radius=0.1234, iris_concavity=0.0271)  # an anatomy no other test uses
    g = EyeGeometry.from_values(spec)
    lo, hi = 0.0, eo.POSTERIOR_RADIUS
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if float(g.posterior_z(mid)) > float(g.iris_z(mid)) else (lo, mid)
    before = eo._chamber_angle.cache_info()
    first = g.angle
    again = EyeGeometry.from_values(spec).angle  # another instance of the same anatomy
    after = eo._chamber_angle.cache_info()
    assert first == again == (lo, float(g.iris_z(lo)))
    assert after.misses == before.misses + 1 and after.hits == before.hits + 1


@pytest.mark.parametrize("changes", [
    dict(limbus_radius=1.0), dict(limbus_radius=0.0), dict(cornea_radius=0.4), dict(iris_root_z=0.9),
    dict(iris_root_z=0.0), dict(pupil_radius=0.5), dict(pupil_radius=0.0), dict(iris_concavity=-0.01),
    dict(fit_pupil=0.2), dict(fit_pupil=0.5, fit_limbus=0.4), dict(fit_pupil=0.2, fit_limbus=1.2),
    dict(hold_outer_color=1), dict(limbus_level=4), dict(limbus_level=True), dict(colour_source="paint"),
    dict(limbal_colour=(1.2, 0.0, 0.0)), dict(band_mm=0.0), dict(strength=1.1), dict(falloff=0.0),
    dict(overlap_mm=-0.1), dict(normal_mm=math.nan), dict(asymmetry="yes"), dict(cornea_radius=True),
])
def test_invalid_eye_values_are_refused(changes):
    with pytest.raises(ValueError):
        dataclasses.replace(DEFAULT_EYE, **changes)


def test_eye_is_a_frozen_value_and_defaults_to_none_at_the_object():
    with pytest.raises(dataclasses.FrozenInstanceError):
        DEFAULT_EYE.pupil_radius = 0.2
    scene = Scene()
    obj = scene.add_object(Mesh())
    assert obj.eye is None
    obj.eye = DEFAULT_EYE
    with pytest.raises(TypeError):
        SceneObject(ObjectId(9), Mesh(), eye={"pupil_radius": 0.16})


def _scene_with_eye():
    scene = Scene()
    eye = scene.add_object(shell_mesh(DEFAULT_EYE), name="eye")
    eye.eye = dataclasses.replace(DEFAULT_EYE, fit_pupil=0.22, fit_limbus=0.88, hold_outer_color=True,
                                  limbus_level=2, overlap_mm=0.3, asymmetry=True)
    eye.transform = eye_transform((3.0, 1.0, 0.0))
    return scene, eye


def test_v9_round_trip_and_only_written_with_an_eye():
    scene = Scene()
    assert scene_to_dict(scene)["version"] < EYE_FORMAT_VERSION
    scene, eye = _scene_with_eye()
    data = json.loads(json.dumps(scene_to_dict(scene)))
    assert data["version"] == EYE_FORMAT_VERSION == GROUP_FORMAT_VERSION + 1
    raw = next(o for o in data["objects"] if o["name"] == "eye")
    assert raw["eye"]["limbus_level"] == 2 and raw["eye"]["fit_limbus"] == 0.88
    assert all("eye" not in o for o in data["objects"] if o["name"] != "eye")
    loaded = scene_from_dict(data)
    back = next(o for o in loaded.objects.values() if o.name == "eye")
    assert back.eye == eye.eye and back.transform.scale == EYE_SCALE_CM
    assert next(o for o in loaded.objects.values() if o.name != "eye").eye is None


def test_older_versions_load_without_eyes_and_an_invalid_eye_is_refused():
    scene, _eye = _scene_with_eye()
    data = scene_to_dict(scene)
    for raw in data["objects"]:
        raw.pop("eye", None)
    data["version"] = 8
    assert all(o.eye is None for o in scene_from_dict(data).objects.values())
    data = scene_to_dict(scene)
    raw = next(o for o in data["objects"] if "eye" in o)
    raw["eye"]["pupil_radius"] = 0.9
    with pytest.raises(ValueError):
        scene_from_dict(data)
    raw["eye"] = {"pupil_radius": 0.16}  # missing fields
    with pytest.raises(ValueError):
        scene_from_dict(data)


# -- the look (Eye LookDev phase 3, Manu I-5 2026-11-16: "Core Change erlaubt", format v10) --------------------------

LOOK = dataclasses.replace(DEFAULT_LOOK, wet_sclera=0.6, irregularity_deg=0.5, seed=7, highlight_softness=0.4,
                           lid_shadow=0.3, lid_band=0.7)


@pytest.mark.parametrize("changes", [
    dict(wet_sclera=1.1), dict(wet_sclera=-0.1), dict(sclera_roughness=0.0), dict(sclera_roughness=1.5),
    dict(irregularity_deg=-0.1), dict(irregularity_deg=11.0), dict(irregularity_mm=0.0), dict(seed=-1),
    dict(seed=1.5), dict(seed=True), dict(seed=2 ** 31), dict(highlight_softness=2.0), dict(lid_shadow=math.inf),
    dict(lid_shadow_mm=0.0), dict(lid_band=-0.5), dict(lid_upper=1.0), dict(lid_lower=-1.0),
    dict(lid_upper=0.1, lid_lower=0.2), dict(lid_band=None),
])
def test_invalid_look_values_are_refused(changes):
    with pytest.raises(ValueError):
        dataclasses.replace(DEFAULT_LOOK, **changes)


def test_look_is_optional_and_typed():
    assert DEFAULT_EYE.look is None
    assert dataclasses.replace(DEFAULT_EYE, look=LOOK).look == LOOK
    with pytest.raises(ValueError):
        dataclasses.replace(DEFAULT_EYE, look=LOOK.to_dict())
    assert all(getattr(DEFAULT_LOOK, name) == 0.0
               for name in ("wet_sclera", "irregularity_deg", "highlight_softness", "lid_shadow", "lid_band"))


def test_with_changes_sets_one_look_value_and_keeps_the_others():
    first = with_changes(DEFAULT_EYE, **{"look.wet_sclera": 0.5})
    assert first.look == dataclasses.replace(DEFAULT_LOOK, wet_sclera=0.5)
    second = with_changes(first, **{"look.lid_band": 0.4, "pupil_radius": 0.2})
    assert second.look == dataclasses.replace(DEFAULT_LOOK, wet_sclera=0.5, lid_band=0.4) and second.pupil_radius == 0.2
    assert with_changes(second, look=None).look is None
    assert look_value(DEFAULT_EYE, "lid_upper") == DEFAULT_LOOK.lid_upper and look_value(second, "lid_band") == 0.4
    with pytest.raises(ValueError):
        with_changes(first, **{"look.lid_upper": -0.6})  # below the lower lid


def test_v10_only_with_a_look_round_trips_and_v9_eyes_stay_as_they_were():
    scene, eye = _scene_with_eye()
    v9 = json.loads(json.dumps(scene_to_dict(scene)))
    assert v9["version"] == EYE_FORMAT_VERSION and "look" not in next(o for o in v9["objects"] if "eye" in o)["eye"]
    eye.eye = dataclasses.replace(eye.eye, look=LOOK)
    data = json.loads(json.dumps(scene_to_dict(scene)))
    assert data["version"] == EYE_LOOK_FORMAT_VERSION == EYE_FORMAT_VERSION + 1
    raw = next(o for o in data["objects"] if "eye" in o)
    assert raw["eye"]["look"]["seed"] == 7 and raw["eye"]["look"]["lid_band"] == 0.7
    back = next(o for o in scene_from_dict(data).objects.values() if o.eye is not None)
    assert back.eye == eye.eye and back.eye.look == LOOK
    eye.eye = dataclasses.replace(eye.eye, look=None)  # the look removed: v9 again, the same file as before
    assert json.loads(json.dumps(scene_to_dict(scene))) == v9


@pytest.mark.parametrize("corrupt", [
    lambda look: look.update(lid_band=3.0), lambda look: look.pop("seed"), lambda look: look.update(gloss=1.0),
])
def test_an_invalid_look_makes_the_file_invalid(corrupt):
    scene, eye = _scene_with_eye()
    eye.eye = dataclasses.replace(eye.eye, look=LOOK)
    data = json.loads(json.dumps(scene_to_dict(scene)))
    corrupt(next(o for o in data["objects"] if "eye" in o)["eye"]["look"])
    with pytest.raises(ValueError):
        scene_from_dict(data)


def test_shell_is_closed_and_shares_the_limbus_ring():
    mesh = shell_mesh(DEFAULT_EYE)
    v, e, f = len(mesh.all_vertex_ids()), len(mesh.all_edge_ids()), len(mesh.all_face_ids())
    assert v - e + f == 2  # a closed sphere
    g = EyeGeometry.from_values(DEFAULT_EYE)
    ring = [mesh.vertex_position(vid) for vid in mesh.all_vertex_ids()
            if abs(mesh.vertex_position(vid)[2] - g.limbus_z) < 1e-9]
    assert len(ring) == 64 and all(math.hypot(p[0], p[1]) == pytest.approx(0.49) for p in ring)
    apex = max(mesh.vertex_position(vid)[2] for vid in mesh.all_vertex_ids())
    assert apex == pytest.approx(g.apex_z)
    for vid in mesh.all_vertex_ids():  # every vertex on the sclera sphere or the cornea sphere
        x, y, z = mesh.vertex_position(vid)
        on_sclera = abs(math.sqrt(x * x + y * y + z * z) - 1.0) < 1e-9
        on_cornea = abs(math.sqrt(x * x + y * y + (z - g.anterior_centre_z) ** 2) - g.cornea_radius) < 1e-9
        assert on_sclera or on_cornea


def test_shape_changed_only_for_the_shell_values():
    assert shape_changed(DEFAULT_EYE, dataclasses.replace(DEFAULT_EYE, cornea_radius=0.7))
    assert not shape_changed(DEFAULT_EYE, dataclasses.replace(DEFAULT_EYE, pupil_radius=0.2, limbus_level=3))


@pytest.mark.parametrize("content, expected, reason", [
    ('{"pupil": 0.22, "limbus": 0.88, "hold_outer_color": true}', (0.22, 0.88, True), ""),
    ('{"pupil": 0.22, "limbus": 0.9}', (0.22, 0.9, False), ""),
    ('{"pupil": 0.5, "limbus": 0.4}', None, "0 < pupil < limbus"),
    ('{"pupil": 0.2, "limbus": 0.9, "hold": true}', None, "unknown key 'hold'"),
    ('{not json', None, "cannot be read"),
])
def test_fit_sidecar_reader(tmp_path, content, expected, reason):
    image = tmp_path / "iris.png"
    image.write_bytes(b"png")
    assert read_fit_sidecar(image) == (None, "")
    (tmp_path / "iris.json").write_bytes(content.encode("utf-8-sig"))  # a BOM, as Windows writes
    fit, note = read_fit_sidecar(image)
    if expected is None:
        assert fit is None and reason in note
    else:
        assert note == "" and (fit["fit_pupil"], fit["fit_limbus"], fit["hold_outer_color"]) == expected


# -- the eye's own wrap (AD-039 §29, Manu 2027-01-02, format v26) -----------------------------------------------------

def test_v26_only_with_a_set_wrap_and_an_unset_one_stays_unwritten():
    from viewport.eye_optics import EYE_WRAP_START, eye_wrap

    scene, eye = _scene_with_eye()
    eye.eye = dataclasses.replace(eye.eye, look=LOOK)
    before = scene_to_dict(scene)
    assert before["version"] == EYE_LOOK_FORMAT_VERSION and "wrap" not in _raw_look(before)
    assert look_value(eye.eye, "wrap") == EYE_WRAP_START == eye_wrap(None)[0]  # unset: the app's start value
    eye.eye = with_changes(eye.eye, **{"look.wrap": 0.0})  # a set 0 is a decision, not "unset"
    data = scene_to_dict(scene)
    assert data["version"] == 26 and _raw_look(data)["wrap"] == 0.0 and eye_wrap(eye.eye.look) == (0.0, 0.0, 0.0)
    back = next(o for o in scene_from_dict(data).objects.values() if o.eye is not None)
    assert back.eye == eye.eye
    data["version"] = 25
    with pytest.raises(ValueError, match="26"):
        scene_from_dict(data)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), "soft"])
def test_an_invalid_wrap_is_refused(value):
    with pytest.raises(ValueError):
        dataclasses.replace(LOOK, wrap=value)


def _raw_look(data: dict) -> dict:
    return next(o for o in data["objects"] if "eye" in o)["eye"]["look"]
