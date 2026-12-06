"""The material channels of the Paint Room (AD-037 §15, Phase 5; Manu 2026-12-06: "Dasselbe + Durchscheinen", "Ebene
gehört einem Kanal", "LookDev-Licht im Raum").

Every paint layer belongs to one channel (`core.scene.PaintLayer.channel`, Mari's model): "color" is the albedo as
before; "roughness", "specular", "relief" and "translucency" are **grey** channels the LookDev material reads as maps
(`controllers.lookdev_room.LookdevRoom.look_draw`). A grey layer is an RGBA layer like a colour one (R = G = B = the
value, alpha = coverage), so strokes, Undo, layer steps, the UV transfer and saving need no second code path; its
channel's composite (`PaintStore.composite(..., channel)`) is the channel's base with the channel's visible layers over
it (Normal / Multiply as for colour).

**Values.** One byte per texel; **128 is neutral** on every grey channel (`NEUTRAL`), so the artist paints in both
directions from a grey base:

- roughness / specular / translucency: a **factor** on the material's value, `byte / 128` (0 = none, 128 = the
  material, 255 = ≈ 2x). The shader reads a painted composite with `PAINTED_MAP_SCALE` = 255 / 128 (a loaded map
  with 1: its white is the material, AD-039 §20);
- relief: a **height**, `(byte - 128) / 127` in [-1, 1] (0 flat, + raised); the shader turns its UV gradient into a
  tangent-space normal over the loaded normal map (`viewport.lookdev_shaders`, `RELIEF_MAP`).

**The base** of a grey channel: a loaded roughness / translucency map (`LookMaterial.maps`) at the stack size, its value
halved into the painted scale (`round(texel x 128 / 255)`), else `NEUTRAL` everywhere. The loaded map itself is never
written (P-4 holds for every channel).
"""

from __future__ import annotations

import numpy as np

from core import SceneObject
from core.scene import PAINT_CHANNELS

CHANNELS = PAINT_CHANNELS
GREY_CHANNELS = tuple(c for c in CHANNELS if c != "color")
#: The panel's labels (`PROVISIONAL`).
LABELS = {"color": "Farbe", "roughness": "Rauheit", "specular": "Specular", "relief": "Relief",
          "translucency": "Durchscheinen"}
#: The stem of a new layer's name per channel ("Ebene 1", "Rauheit 1", ...; names stay unique in the whole stack).
NAME_STEMS = {"color": "Ebene", "roughness": "Rauheit", "specular": "Specular", "relief": "Relief",
              "translucency": "Durchscheinen"}
#: The byte that changes nothing (factor 1, height 0).
NEUTRAL = 128
#: The shader's scale of a painted composite: `byte / 128` = `texel x PAINTED_MAP_SCALE` (texel = byte / 255).
PAINTED_MAP_SCALE = 255.0 / 128.0
#: The loaded map a channel's base starts from (`core.LookMaps` field), where there is one.
LOADED_MAP = {"roughness": "roughness", "translucency": "translucency"}
#: The brush value of a new room per grey channel (factor, or height for relief; `PROVISIONAL`): wetter / glossier,
#: more reflective, raised, more light through.
DEFAULT_VALUES = {"roughness": 0.5, "specular": 1.5, "relief": 0.6, "translucency": 1.5}
#: The panel's value range per grey channel.
VALUE_RANGES = {"roughness": (0.0, 2.0), "specular": (0.0, 2.0), "relief": (-1.0, 1.0), "translucency": (0.0, 2.0)}
#: What the value means (the panel's hint line, `PROVISIONAL`).
HINTS = {"roughness": "1 = Material, kleiner = glatter / nasser, größer = matter",
         "specular": "1 = Material, kleiner = weniger Glanz, größer = mehr",
         "relief": "0 = flach, + = erhaben, - = vertieft",
         "translucency": "1 = Material, kleiner = weniger Licht durch, größer = mehr"}


def is_grey(channel: str) -> bool:
    return channel != "color"


def value_to_byte(channel: str, value: float) -> int:
    """The panel value of a grey channel as the byte a stroke paints."""
    if channel == "relief":
        return int(np.clip(round(NEUTRAL + float(value) * 127.0), 1, 255))
    return int(np.clip(round(float(value) * NEUTRAL), 0, 255))


def byte_to_value(channel: str, byte: int) -> float:
    if channel == "relief":
        return (int(byte) - NEUTRAL) / 127.0
    return int(byte) / NEUTRAL


def value_colour(channel: str, value: float) -> tuple[float, float, float]:
    """The brush colour (0-1 RGB) that paints `value` on a grey channel."""
    g = value_to_byte(channel, value) / 255.0
    return (g, g, g)


def value_text(channel: str, value: float) -> str:
    return f"{value:+.2f}" if channel == "relief" else f"x{value:.2f}"


def loaded_map(obj: SceneObject, channel: str) -> str | None:
    """The loaded map path a grey channel's base starts from (None: none, or not drawable)."""
    field = LOADED_MAP.get(channel)
    look = obj.look
    if field is None or look is None or look.maps is None:
        return None
    from .. import look_maps

    return look_maps.drawable(getattr(look.maps, field))


def read_base(obj: SceneObject, channel: str, width: int, height: int, read_image=None):
    """The base under a grey channel's layers (module docstring): (h, w, 4) uint8 with row 0 = v = 0, or the neutral
    colour (an RGB tuple 0-1) when there is no loaded map or it cannot be read."""
    neutral = (NEUTRAL / 255.0,) * 3
    path = loaded_map(obj, channel)
    if path is None:
        return neutral
    if read_image is None:
        from .files import read_image
    try:
        image = read_image(path)[::-1]
    except (OSError, ValueError):
        return neutral
    h, w = image.shape[:2]
    if (w, h) != (width, height):
        ys = (np.arange(height) * h) // height
        xs = (np.arange(width) * w) // width
        image = image[ys][:, xs]
    grey = np.rint(image[..., 0].astype(np.float32) * (NEUTRAL / 255.0)).astype(np.uint8)
    out = np.empty((height, width, 4), dtype=np.uint8)
    out[..., :3] = grey[..., None]
    out[..., 3] = 255
    return out
