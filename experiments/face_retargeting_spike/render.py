"""Pictures for the spike: flat-shaded meshes with wire, displacement heat maps, markers (matplotlib, painter's
algorithm). Only for figures - nothing in the method depends on it.

Views look at the object from the front (+Z toward the viewer, Y up, Mirai's convention AD-033), from the character's
left side and from three-quarter. All views are orthographic.
"""

from __future__ import annotations

import numpy as np

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402

VIEWS = {
    "front": (0.0, 0.0),
    "three_quarter": (35.0, 0.0),
    "side": (90.0, 0.0),
}


def view_matrix(yaw_deg: float, pitch_deg: float) -> np.ndarray:
    y, p = np.radians(yaw_deg), np.radians(pitch_deg)
    ry = np.array([[np.cos(y), 0, -np.sin(y)], [0, 1, 0], [np.sin(y), 0, np.cos(y)]])
    rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    return rx @ ry


def _shade(P, T, R, base_rgb, values=None, vmax=None, cmap="magma", light=(0.35, 0.45, 1.0)):
    Q = P @ R.T
    tri = Q[T]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-30
    L = np.asarray(light) / np.linalg.norm(light)
    lam = np.abs(n @ L)  # two-sided (open meshes)
    shade = 0.25 + 0.75 * lam
    if values is None:
        rgb = np.asarray(base_rgb)[None] * shade[:, None]
    else:
        vt = values[T].mean(1)
        vm = vmax if vmax else (np.percentile(np.abs(vt), 99.5) + 1e-30)
        c = plt.get_cmap(cmap)(np.clip(vt / vm, 0, 1))[:, :3]
        rgb = c * (0.45 + 0.55 * shade[:, None])
    depth = tri[:, :, 2].mean(1)
    order = np.argsort(depth)
    return tri[order, :, :2], np.clip(rgb[order], 0, 1)


def draw(ax, P, T, R, color=(0.78, 0.74, 0.68), values=None, vmax=None, wire=True, cmap="magma", alpha=1.0,
         lw=0.15, edge=(0.15, 0.15, 0.15)):
    polys, rgb = _shade(P, T, R, color, values, vmax, cmap)
    pc = PolyCollection(polys, facecolors=rgb, edgecolors=edge if wire else rgb, linewidths=lw if wire else 0.05,
                        alpha=alpha)
    ax.add_collection(pc)


def points(ax, P, R, color="#00b4ff", s=8, labels=None, fs=5):
    Q = P @ R.T
    ax.scatter(Q[:, 0], Q[:, 1], s=s, c=color, zorder=10, edgecolors="k", linewidths=0.3)
    if labels:
        for (x, y, _), lab in zip(Q, labels):
            ax.text(x, y, lab, fontsize=fs, color="k", zorder=11)


def frame(ax, P, R, pad=0.05):
    Q = P @ R.T
    lo, hi = Q.min(0), Q.max(0)
    c = (lo + hi) / 2
    r = (hi - lo)[:2].max() / 2 * (1 + pad)
    ax.set_xlim(c[0] - r, c[0] + r)
    ax.set_ylim(c[1] - r, c[1] + r)
    ax.set_aspect("equal")
    ax.axis("off")


def figure(cols: int, rows: int = 1, size: float = 3.2):
    fig, axes = plt.subplots(rows, cols, figsize=(size * cols, size * rows), squeeze=False)
    return fig, axes


def save(fig, path, title=None, dpi=170):
    if title:
        fig.suptitle(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def colorbar(fig, ax, vmax, label, cmap="magma"):
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, vmax))
    cb = fig.colorbar(sm, ax=ax, fraction=0.035, pad=0.01)
    cb.ax.tick_params(labelsize=6)
    cb.set_label(label, fontsize=6)


SKIN = (0.80, 0.74, 0.66)
EYE = (0.93, 0.93, 0.95)
TEETH = (0.95, 0.93, 0.85)


def heat_cmap():
    """Light grey at 0 (the shape stays readable) to deep red at the maximum."""
    from matplotlib.colors import LinearSegmentedColormap

    return LinearSegmentedColormap.from_list("disp", [(0.82, 0.80, 0.77), (0.98, 0.80, 0.35), (0.85, 0.25, 0.10),
                                                      (0.45, 0.0, 0.15)])


def draw_parts(ax, parts, R, light=(0.35, 0.45, 1.0)):
    """Several meshes depth-sorted together (painter's algorithm across objects). parts: dicts with P, T and either
    `color` or `values` (+ `vmax`, `cmap`); `wire` (bool), `lw`."""
    polys, rgbs, depths, edges, widths = [], [], [], [], []
    zb = None
    if any(p.get("cull") for p in parts):  # hidden companions (teeth behind lips) must not leak through the sort
        import features as ft

        occ = [p for p in parts if p.get("occluder")]
        Pocc = np.vstack([p["P"] for p in occ])
        Tocc = np.vstack([p["T"] + sum(len(q["P"]) for q in occ[:i]) for i, p in enumerate(occ)])
        Qa = np.vstack([p["P"] for p in parts]) @ R.T
        lo, hi = Qa[:, :2].min(0), Qa[:, :2].max(0)
        size = float((hi - lo).max()) * 1.02
        res = 360
        zb, to_px, _ = ft.zbuffer(Pocc, Tocc, R, res, (lo - 0.01 * size, size))
        tol = 0.004 * size
    for p in parts:
        P, T = p["P"], p["T"]
        Q = P @ R.T
        if zb is not None and p.get("cull"):
            cen = Q[T].mean(1)
            px = np.clip(np.round(to_px(P[T].mean(1))).astype(int), 0, zb.shape[0] - 1)
            front = cen[:, 2] >= zb[px[:, 1], px[:, 0]] - tol
            T = T[front]
            if not len(T):
                continue
        tri = Q[T]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-30
        L = np.asarray(light) / np.linalg.norm(light)
        shade = 0.28 + 0.72 * np.abs(n @ L)
        if p.get("values") is None:
            rgb = np.asarray(p.get("color", SKIN))[None] * shade[:, None]
        else:
            cm = p.get("cmap") or heat_cmap()
            cm = plt.get_cmap(cm) if isinstance(cm, str) else cm
            vt = p["values"][T].mean(1)
            c = cm(np.clip(vt / (p.get("vmax") or (np.abs(vt).max() + 1e-30)), 0, 1))[:, :3]
            rgb = c * (0.35 + 0.65 * shade[:, None])
        polys.append(tri[:, :, :2])
        rgbs.append(np.clip(rgb, 0, 1))
        depths.append(tri[:, :, 2].mean(1))
        wire = p.get("wire", False)
        edges.append(np.repeat(np.array([[0.12, 0.12, 0.12, 0.55 if wire else 0.0]]), len(T), axis=0))
        widths.append(np.full(len(T), p.get("lw", 0.12) if wire else 0.0))
    polys, rgbs, depths = np.concatenate(polys), np.concatenate(rgbs), np.concatenate(depths)
    edges, widths = np.concatenate(edges), np.concatenate(widths)
    o = np.argsort(depths)
    fc = np.concatenate([rgbs[o], np.ones((len(o), 1))], 1)
    ec = np.where(edges[o, 3:4] > 0, edges[o], fc)
    pc = PolyCollection(polys[o], facecolors=fc, edgecolors=ec, linewidths=np.maximum(widths[o], 0.08))
    ax.add_collection(pc)
