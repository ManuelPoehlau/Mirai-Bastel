"""What a painted object shows (AD-037 §6, §8 Phase 2: the live texture wired to `PaintStore.take_changed`).

One `PaintDisplay` per app. For every painted object it keeps the **composite** - the base (the object's own texture at
the stack size, or its base colour; P-4) with the visible layers over it (`PaintStore.composite`) - as a `(h, w, 4)`
uint8 array and a `viewport.live_texture.LiveTexture` over it, which the viewport draws in place of the texture path
(`ObjectsController._shown_texture`). Each frame `update()` re-composites only the tiles the store reports as changed
(`take_changed`) and marks them on the live texture, which uploads only those boxes; a changed stack value (a layer's
opacity or visibility, a stack added by Undo / Redo) re-composites the tiles the old or the new stack has paint in
(Phase 3: layer changes over a large image), another base or size the whole image.

An object without paint shows its texture path exactly as before (P-E: nothing is allocated until an object is painted),
except the Paint Room's object while the room is open (`prepare`): its composite (= the base) is read and shown when the
room opens, so the first dab only re-composites its tiles (Manu 2026-11-18: "Erster Tupfer dauert ca 7 Sekunden").

**Mipmaps** per frame (`MIPMAPS` "frame"; Manu 2026-11-18: with "deferred" the stroke showed less the steeper the surface
was seen - the minified levels were the old image until the release). Only frames that uploaded a box regenerate them.
Data flows store -> composite -> GPU only.

**Channels** (AD-037 §15, Phase 5): an entry per (object, channel). The colour entry is the one described above; a grey
channel's entry (`texture(obj, "roughness")`, ...) composites that channel's layers over its base
(`channels.read_base`: a loaded map, else neutral grey) and is shown by the LookDev material as a map, or by the Paint
Room's "Kanal" view as the object's texture. A channel without layers shows nothing (the loaded map, if any, is drawn
as before) unless the room prepared it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core import SceneObject
from viewport.live_texture import LiveTexture

from . import channels as channels_api
from . import files
from .store import TILE, PaintStore, blend_into, occupied, tile_box, tile_view, tiles_in

#: The live texture's mip policy (`viewport.live_texture.MIP_POLICIES`; see the module docstring). P-B on the reference PC:
#: "frame" 4.7 ms against "deferred" 4.0 ms per frame at 3 % (2048²).
MIPMAPS = "frame"


def base_composite(base, width: int, height: int) -> np.ndarray:
    """`PaintStore.composite` of a stack without paint: the base as uint8 RGBA, alpha 255 (the same arithmetic)."""
    out = np.empty((height, width, 4), dtype=np.uint8)
    if isinstance(base, np.ndarray):
        out[..., :3] = np.clip(np.rint(base[..., :3].astype(np.float32)), 0, 255).astype(np.uint8)
    else:
        out[..., :3] = np.clip(np.rint(np.asarray(base, dtype=np.float32)[:3] * 255.0), 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


@dataclass
class _Entry:
    obj: SceneObject
    channel: str
    key: tuple
    base: object
    composite: np.ndarray
    live: LiveTexture
    #: (tiles down, across) bool: where the composite may differ from the base (a superset) - a change of the layers'
    #: values or order re-composites only these and the tiles the new stack has paint in
    nonbase: np.ndarray | None = None
    #: the held layer slider's cache (`_one_layer`): what lies beneath the layer and its pixels in its tiles
    preview: tuple | None = None


def _grid(height: int, width: int) -> np.ndarray:
    return np.zeros((-(-height // TILE), -(-width // TILE)), dtype=bool)


def _mark_runs(live: LiveTexture, grid: np.ndarray) -> None:
    """Marks the true tiles of `grid`, one box per run of neighbouring tiles in a tile row (one upload call per run,
    not per tile)."""
    height, width = live.height, live.width
    for ty in np.flatnonzero(grid.any(axis=1)).tolist():
        row = np.r_[False, grid[ty], False]
        edges = np.flatnonzero(row[1:] != row[:-1])
        for a, b in zip(edges[0::2].tolist(), edges[1::2].tolist()):
            live.mark(a * TILE, ty * TILE, min(b * TILE, width), min((ty + 1) * TILE, height))


def _one_layer(old, new) -> int | None:
    """The index of the one layer whose opacity, visibility or blend is all that differs between two channel stacks
    (`_stack_part`), else None."""
    if old is None or new is None or old[:2] != new[:2] or len(old[2]) != len(new[2]):
        return None
    diff = [i for i, (a, b) in enumerate(zip(old[2], new[2])) if a != b]
    if len(diff) != 1:
        return None
    a, b = old[2][diff[0]], new[2][diff[0]]
    return diff[0] if (a.name, a.image) == (b.name, b.image) else None


def _stack_part(obj: SceneObject, channel: str):
    """(width, height, the channel's layers) of `obj`'s stack; None when the channel has no layers (no paint there)."""
    stack = obj.paint
    if stack is None:
        return None
    layers = stack.channel_layers(channel)
    return (stack.width, stack.height, layers) if layers else None


class PaintDisplay:
    def __init__(self, store: PaintStore, read_base=files.read_base, read_channel_base=channels_api.read_base) -> None:
        self.store = store
        self._read_colour_base = read_base
        self._read_channel_base = read_channel_base
        self._entries: dict[tuple[int, str], _Entry] = {}
        #: (object, channel) shown through their composite although the channel has no paint yet (the Paint Room's)
        self._prepared: dict[tuple[int, str], SceneObject] = {}
        #: AD-037 §15: {id(obj): channel} - the Paint Room's "Kanal" view shows that channel's composite on the
        #: Worklight in place of the colour (`shown_texture`)
        self.view_channel: dict[int, str] = {}
        #: whole-image composites made (tests, the probe)
        self.full_composites = 0
        #: seconds the last `prepare` took to read the base image and to make the composite (the room's status line)
        self.last_prepare: tuple[float, float] | None = None

    def _read_base(self, obj: SceneObject, channel: str, width: int, height: int):
        if channel == "color":
            return self._read_colour_base(obj, width, height)
        return self._read_channel_base(obj, channel, width, height)

    def _painted(self, obj: SceneObject, channel: str = "color") -> np.ndarray:
        """The tiles the visible layers of `obj`'s `channel` have paint in."""
        stack = obj.paint
        grid = _grid(stack.height, stack.width)
        for spec in stack.channel_layers(channel):
            if spec.visible and spec.opacity > 0.0:
                grid |= occupied(self.store.pixels(obj, spec.name))
        return grid

    def _recomposite(self, entry: _Entry, grid: np.ndarray) -> int:
        """Re-composites the true tiles of `grid` (tile by tile: each layer cropped to where it has paint - measured
        faster than one gathered pass over many tiles) and marks them in runs (one upload per run)."""
        obj, stack = entry.obj, entry.obj.paint
        tiles = tiles_in(grid)
        for tile in tiles:
            x0, y0, x1, y1 = tile_box(tile, stack.width, stack.height)
            entry.composite[y0:y1, x0:x1] = self.store.composite(obj, entry.base, (x0, y0, x1, y1), entry.channel)
        _mark_runs(entry.live, grid)
        return len(tiles)

    @staticmethod
    def _gather_base(entry: _Entry, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
        """The base in the tiles (ys, xs) as float32 RGB (n, TILE, TILE, 3) - the composite's start."""
        if isinstance(entry.base, np.ndarray):
            return tile_view(np.ascontiguousarray(entry.base))[ys, :, xs, :, :3].astype(np.float32)
        block = np.empty((ys.size, TILE, TILE, 3), dtype=np.float32)
        block[...] = np.asarray(entry.base, dtype=np.float32)[:3] * 255.0
        return block

    def _one_layer_preview(self, entry: _Entry, i: int) -> None:
        """One layer's value changed (a held opacity slider): only its tiles change. What lies beneath it there is kept
        between frames (`entry.preview`), so a frame blends this layer and those above it only."""
        obj = entry.obj
        layers = obj.paint.channel_layers(entry.channel)
        spec = layers[i]
        key = (spec.name, layers[:i], layers[i + 1:])
        cache = entry.preview
        if cache is None or cache[0] != key:
            pixels = self.store.pixels(obj, spec.name)
            grid = occupied(pixels)
            ys, xs = np.nonzero(grid)
            under = self._gather_base(entry, ys, xs)
            for lower in layers[:i]:
                if lower.visible and lower.opacity > 0.0:
                    blend_into(under, tile_view(self.store.pixels(obj, lower.name))[ys, :, xs], lower.opacity,
                               lower.blend)
            above = [(tile_view(self.store.pixels(obj, upper.name))[ys, :, xs], upper)
                     for upper in layers[i + 1:] if upper.visible and upper.opacity > 0.0]
            own = tile_view(pixels)[ys, :, xs]
            cache = entry.preview = (key, grid, ys, xs, under, own[..., 3:4].astype(np.float32),
                                     own[..., :3].astype(np.float32), above)
        _, grid, ys, xs, under, own_alpha, own_colour, above = cache
        if ys.size == 0:
            return
        block = under.copy()
        if spec.visible and spec.opacity > 0.0:  # `blend_into` with the layer's floats kept: the same arithmetic
            alpha = own_alpha * (spec.opacity / 255.0)
            colour = own_colour * (block * (1.0 / 255.0)) if spec.blend == "multiply" else own_colour
            block += (colour - block) * alpha
        for pixels, upper in above:
            blend_into(block, pixels, upper.opacity, upper.blend)
        tile_view(entry.composite)[ys, :, xs] = _to_rgba(block)
        _mark_runs(entry.live, grid)
        entry.nonbase |= grid

    def prepare(self, obj: SceneObject, width: int, height: int, channel: str = "color") -> None:
        """Show `obj`'s `channel` through a composite of `width` x `height` from now on, painted or not (the Paint Room
        opens, or switches to that channel)."""
        import time

        slot = (id(obj), channel)
        self._prepared[slot] = obj
        entry = self._entries.get(slot)
        if entry is not None and entry.obj is obj and entry.composite.shape[:2] == (height, width):
            self.last_prepare = (0.0, 0.0)
            return
        started = time.perf_counter()
        base = self._read_base(obj, channel, width, height)
        read = time.perf_counter() - started
        painted = _stack_part(obj, channel) is not None and (obj.paint.width, obj.paint.height) == (width, height)
        composite = np.ascontiguousarray(self.store.composite(obj, base, None, channel)) if painted else \
            base_composite(base, width, height)
        if painted:
            self.store.take_changed(obj, channel)
        if entry is not None:
            _release(entry.live)
        nonbase = self._painted(obj, channel) if painted else _grid(height, width)
        self._entries[slot] = _Entry(obj, channel, self._key(obj, channel), base, composite,
                                     LiveTexture(composite, mipmaps=MIPMAPS), nonbase)
        self.full_composites += 1
        self.last_prepare = (read, time.perf_counter() - started - read)

    def unprepare(self, obj: SceneObject, channel: str | None = None) -> None:
        """The room closed (every channel; or `channel` left the room's view): an object without paint there shows its
        texture path / loaded map again."""
        for ch in (channels_api.CHANNELS if channel is None else (channel,)):
            slot = (id(obj), ch)
            self._prepared.pop(slot, None)
            entry = self._entries.get(slot)
            if entry is not None and entry.obj is obj and _stack_part(obj, ch) is None:
                _release(entry.live)
                del self._entries[slot]

    def shows(self, obj: SceneObject, channel: str = "color") -> bool:
        """True when `obj`'s `channel` is drawn through its composite (it has layers there, or the Paint Room prepared
        it). A stack with grey layers only shows its colour through the texture path as before."""
        return self._prepared.get((id(obj), channel)) is obj or _stack_part(obj, channel) is not None

    @staticmethod
    def _key(obj: SceneObject, channel: str) -> tuple:
        if channel == "color":
            return (_stack_part(obj, channel), obj.texture, obj.material)
        return (_stack_part(obj, channel), channels_api.loaded_map(obj, channel))

    def texture(self, obj: SceneObject, channel: str = "color") -> LiveTexture | None:
        """The live texture of `obj`'s `channel` (None when it shows none: no paint there and not prepared)."""
        if not self.shows(obj, channel):
            return None
        slot = (id(obj), channel)
        entry = self._entries.get(slot)
        key = self._key(obj, channel)
        if entry is not None and entry.obj is obj and entry.key == key:
            return entry.live
        part = key[0]
        if part is None:  # prepared, the paint went (an Undo of the first stroke): the base again
            if entry is None or entry.obj is not obj:
                return None
            entry.composite[...] = base_composite(entry.base, entry.composite.shape[1], entry.composite.shape[0])
            entry.key = key
            entry.nonbase = _grid(*entry.composite.shape[:2])
            entry.live.mark_all()
            return entry.live
        width, height = part[0], part[1]
        if (entry is not None and entry.obj is obj and entry.key[0] is None and entry.key[1:] == key[1:]
                and entry.composite.shape[:2] == (height, width)):
            # the stack came (the first stroke, its Redo): the composite is the base, and every pixel written since is in
            # a tile the store reports as changed - `update` composites those
            entry.key = key
            return entry.live
        if (entry is not None and entry.obj is obj and entry.key[0] is not None and entry.key[1:] == key[1:]
                and entry.composite.shape[:2] == (height, width) and entry.nonbase is not None):
            # another stack of the same size over the same base (a layer's opacity, visibility, blend, order; a layer
            # added, deleted, merged): every tile outside the old and the new paint is the base on both sides
            old, entry.key = entry.key[0], key
            changed_tiles = self.store.take_changed(obj, channel)
            one = _one_layer(old, part)
            if one is not None and not changed_tiles and tile_view(entry.composite) is not None:
                self._one_layer_preview(entry, one)  # only the pixels of that layer can show differently
                return entry.live
            entry.preview = None
            painted = self._painted(obj, channel)
            changed = _grid(height, width)
            for tx, ty in changed_tiles:
                changed[ty, tx] = True
            self._recomposite(entry, entry.nonbase | painted | changed)
            entry.nonbase = painted | changed
            return entry.live
        base = entry.base if (entry is not None and entry.obj is obj and entry.key[1:] == key[1:]
                              and entry.composite.shape[:2] == (height, width)) else None
        if base is None:
            base = self._read_base(obj, channel, width, height)
        composite = np.ascontiguousarray(self.store.composite(obj, base, None, channel))
        self.full_composites += 1
        self.store.take_changed(obj, channel)  # the whole image is new
        painted = self._painted(obj, channel)
        if entry is not None and entry.obj is obj and entry.composite.shape == composite.shape:
            entry.composite[...] = composite  # the same array: the viewport keeps its texture, everything is re-sent
            entry.key, entry.base, entry.nonbase = key, base, painted
            entry.live.mark_all()
            return entry.live
        if entry is not None:
            _release(entry.live)  # another size: a new texture (the viewport takes it with the next view sync)
        live = LiveTexture(composite, mipmaps=MIPMAPS)
        self._entries[slot] = _Entry(obj, channel, key, base, composite, live, painted)
        return live

    def shown_texture(self, obj: SceneObject) -> LiveTexture | None:
        """What the Worklight draws for `obj`: the channel the room's view names (prepared or painted), else the
        colour composite when it shows one, else None (the texture path as before)."""
        channel = self.view_channel.get(id(obj))
        if channel is not None and self.shows(obj, channel):
            return self.texture(obj, channel)
        return self.texture(obj) if self.shows(obj) else None

    def update(self) -> int:
        """Re-composites the changed tiles of every shown painted object; returns how many tiles."""
        done = 0
        for entry in list(self._entries.values()):
            obj, channel = entry.obj, entry.channel
            if _stack_part(obj, channel) is None:
                if entry.key[0] is not None and self.shows(obj, channel):
                    self.texture(obj, channel)  # the channel's last layer went: the base again (or dropped)
                continue  # kept: an Undo can bring the stack back with these pixels
            if self._key(obj, channel) != entry.key:
                self.texture(obj, channel)
                continue
            tiles = self.store.take_changed(obj, channel)
            if not tiles:
                continue
            entry.preview = None  # pixels changed under a held slider's cache
            grid = _grid(obj.paint.height, obj.paint.width)
            for tx, ty in tiles:
                grid[ty, tx] = True
            done += self._recomposite(entry, grid)
            if entry.nonbase is not None:
                entry.nonbase |= grid
        return done

    def finish(self, obj: SceneObject) -> None:
        """A stroke ended on `obj`: its mipmaps follow (policy "deferred", AD-037 §7 P-B)."""
        for (oid, _), entry in self._entries.items():
            if oid == id(obj) and entry.obj is obj:
                entry.live.finish()

    def colour_at(self, obj: SceneObject, texel: int, channel: str = "color") -> tuple[float, float, float] | None:
        """The `channel` composite's colour (0-1) at a flat texel index (the eyedropper: the albedo, or the channel's
        grey value - not the lit frame colour). None when the channel shows nothing."""
        if obj.paint is None or self.texture(obj, channel) is None:
            return None
        self.update()
        entry = self._entries[(id(obj), channel)]
        pixel = entry.composite.reshape(-1, 4)[int(texel)]
        return tuple(float(c) / 255.0 for c in pixel[:3])

    def clear(self) -> None:
        """A scene reset: every live texture goes (its GL name with it when a context is current)."""
        self.view_channel.clear()
        for entry in self._entries.values():
            _release(entry.live)
        self._entries.clear()


def _to_rgba(block: np.ndarray) -> np.ndarray:
    """float32 RGB 0-255 -> uint8 RGBA with alpha 255 (`PaintStore.composite`'s rounding)."""
    out = np.empty((*block.shape[:-1], 4), dtype=np.uint8)
    out[..., :3] = np.clip(np.rint(block), 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def _release(live: LiveTexture) -> None:
    try:
        live.release()
    except Exception:  # noqa: BLE001 - no GL context (headless, shutdown): nothing to free
        pass
