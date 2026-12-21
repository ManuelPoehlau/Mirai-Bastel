"""The proposer (AD-051 §9, design §5.4): anatomical markers on the target head found by geometric rules. The room
shows them as automatic proposals (origin ``auto``); the artist moves, disables or replaces them.

Promoted unchanged from `experiments/face_retargeting_spike/features.py` (A-1, Manu 2026-12-20). The only addition:
the ordered lid rings and the lip line are kept (``contours[...]["ring"]``, ``contours["lips"]["line"]``), so the
contour halves can be split again at corners the artist moved (`register.split_contours`); with the proposed corners
the split is the same as here.

- **Outer skin** = vertices seen from some frontal direction (a small z-buffer, eyeballs included as occluders): the
  mouth bag, nostrils, the eye sockets behind the eyeballs and the inner lid surfaces are not outer skin.
- **Lid margins** = outer vertices next to non-outer ones, close to an eyeball; **lip line** = the same at the mouth.
- **Midline profile** (x = 0, Gollum is declared symmetric) -> nose tip, nasion, subnasale, lip centres, chin, menton.
- **Brow crest**, **ala**, **cheek** by local extremes of depth on short slices.

Everything is in the target's object space. Each rule returns a vertex row; contours return ordered polylines.
"""

from __future__ import annotations

import numpy as np

FRONTAL_VIEWS = ((0, 0), (25, 0), (-25, 0), (50, 0), (-50, 0), (0, 25), (0, -30), (30, -20), (-30, -20))


def _rot(yaw, pitch):
    y, p = np.radians(yaw), np.radians(pitch)
    ry = np.array([[np.cos(y), 0, -np.sin(y)], [0, 1, 0], [np.sin(y), 0, np.cos(y)]])
    rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    return rx @ ry


def zbuffer(P: np.ndarray, T: np.ndarray, R: np.ndarray, res: int, box):
    """Orthographic z-buffer (larger z = nearer) of triangles P[T] seen through rotation R. Returns (zbuf, to_pixel)."""
    Q = P @ R.T
    (x0, y0), size = box
    px = (Q[:, :2] - [x0, y0]) / size * (res - 1)
    zb = np.full((res, res), -np.inf)
    tri = px[T]
    zt = Q[T, 2]
    lo = np.floor(tri.min(1)).astype(int).clip(0, res - 1)
    hi = np.ceil(tri.max(1)).astype(int).clip(0, res - 1)
    # The spike's per-triangle loop, vectorised over chunks of triangles (the worker held the GIL ~4 s per proposal
    # with it, the main tick dropped to ~11 fps): the same elementwise arithmetic per pixel, and the z-buffer is the
    # maximum per pixel, which does not depend on the order - bit-identical to the loop (equivalence test).
    ax, ay, bx, by, cx, cy = (tri[:, i, j] for i in range(3) for j in range(2))
    det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    w = hi[:, 0] - lo[:, 0] + 1
    h = hi[:, 1] - lo[:, 1] + 1
    live = np.nonzero(~(np.abs(det) < 1e-12))[0]
    flat = zb.reshape(-1)
    chunk_px = 1 << 20
    counts = (w * h)[live]
    ends = np.cumsum(counts)
    start = 0
    while start < len(live):
        stop = int(np.searchsorted(ends, (ends[start - 1] if start else 0) + chunk_px, side="right"))
        stop = max(stop, start + 1)
        ks = live[start:stop]
        n = (w * h)[ks]
        k = np.repeat(ks, n)
        i = np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)  # the pixel's index inside its box
        X = lo[k, 0] + i % w[k]
        Y = lo[k, 1] + i // w[k]
        d = det[k]
        l1 = ((by[k] - cy[k]) * (X - cx[k]) + (cx[k] - bx[k]) * (Y - cy[k])) / d
        l2 = ((cy[k] - ay[k]) * (X - cx[k]) + (ax[k] - cx[k]) * (Y - cy[k])) / d
        l3 = 1 - l1 - l2
        m = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        z = l1 * zt[k, 0] + l2 * zt[k, 1] + l3 * zt[k, 2]
        np.maximum.at(flat, Y[m] * res + X[m], z[m])
        start = stop
    return zb, (lambda pts: ((pts @ R.T)[:, :2] - [x0, y0]) / size * (res - 1)), Q


def outer_skin(V, T, occluders=(), res=420, tol_frac=0.004) -> np.ndarray:
    """Bool per vertex: seen from at least one of FRONTAL_VIEWS (the eyeballs etc. as extra occluding triangles)."""
    allP = [V] + [o[0] for o in occluders]
    allT, off = [T], len(V)
    for P, TT in occluders:
        allT.append(TT + off)
        off += len(P)
    PP, TT = np.vstack(allP), np.vstack(allT)
    seen = np.zeros(len(V), bool)
    ext = np.linalg.norm(V.max(0) - V.min(0))
    for yaw, pitch in FRONTAL_VIEWS:
        R = _rot(yaw, pitch)
        Q = PP @ R.T
        lo, hi = Q[:, :2].min(0), Q[:, :2].max(0)
        size = (hi - lo).max() * 1.02
        zb, to_px, QV = zbuffer(PP, TT, R, res, (lo - 0.01 * size, size))
        px = np.rint(to_px(V)).astype(int).clip(0, res - 1)
        z = (V @ R.T)[:, 2]
        best = np.full(len(V), -np.inf)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                best = np.maximum(best, zb[(px[:, 1] + dy).clip(0, res - 1), (px[:, 0] + dx).clip(0, res - 1)])
        seen |= z >= best - tol_frac * ext
    return seen


def edges_of(faces) -> np.ndarray:
    E = set()
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            E.add((min(a, b), max(a, b)))
    return np.array(sorted(E), dtype=np.int64)


def border_of(mask: np.ndarray, E: np.ndarray) -> np.ndarray:
    """Bool: vertices in `mask` with an edge to a vertex outside it."""
    out = np.zeros(len(mask), bool)
    cut = mask[E[:, 0]] != mask[E[:, 1]]
    a, b = E[cut, 0], E[cut, 1]
    out[a[mask[a]]] = True
    out[b[mask[b]]] = True
    return out


def components(mask: np.ndarray, E: np.ndarray) -> np.ndarray:
    """Connected-component label per vertex of the subgraph `mask` (-1 outside)."""
    n = len(mask)
    parent = np.arange(n)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in E[mask[E[:, 0]] & mask[E[:, 1]]]:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    lab = np.array([find(i) if mask[i] else -1 for i in range(n)])
    return lab


def _touches(mask: np.ndarray, E: np.ndarray) -> np.ndarray:
    """Bool: vertices with an edge to a vertex in `mask` (or in it)."""
    out = mask.copy()
    out[E[mask[E[:, 1]], 0]] = True
    out[E[mask[E[:, 0]], 1]] = True
    return out


def order_ring(V, rows, centre, axis=(0, 1)):
    """Rows sorted by angle about `centre` in the plane of `axis` (front view)."""
    d = V[rows][:, list(axis)] - np.asarray(centre)[list(axis)]
    ang = np.arctan2(d[:, 1], d[:, 0])
    return np.asarray(rows)[np.argsort(ang)]


def resample(poly: np.ndarray, n: int) -> np.ndarray:
    """n points equally spaced by arc length on an open polyline (ends included)."""
    seg = np.linalg.norm(np.diff(poly, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, poly[:, k]) for k in range(3)], 1)


def angular_extreme(V, ring, centre, angle_deg):
    d = V[ring][:, :2] - centre[:2]
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    diff = np.abs((a - angle_deg + 180) % 360 - 180)
    return int(ring[np.argmin(diff)])


def _best(rows: np.ndarray, score: np.ndarray, rule: str, lowest: bool = False) -> int:
    """`rows[argmax(score)]` (`lowest`: argmin) of a rule's candidates; a rule that finds no candidate on this head
    raises `NoCandidate` (a `ValueError`) naming the rule (the build reports it instead of numpy's "argmax of an empty sequence")."""
    if len(rows) == 0:
        raise NoCandidate(f"Vorschlag: Regel „{rule}“ findet keinen Kandidaten auf diesem Kopf")
    return rows[np.argmin(score) if lowest else np.argmax(score)]


def gollum_markers(V, faces, T, eyes, eye_meshes) -> dict:
    """Markers on a Gollum-like head (object space). `eyes`: [(name, centre, radius)] with the eye on -x first;
    `eye_meshes`: [(P, T)] occluders in object space. Returns dict(points={name: xyz}, rows={name: row},
    contours={eye_R/eye_L/lips: dict(upper=poly, lower=poly)}, outer=bool mask)."""
    E = edges_of(faces)
    outer = outer_skin(V, T, eye_meshes)
    rim = border_of(outer, E)
    ext = np.linalg.norm(V.max(0) - V.min(0))
    # The midline rules take the vertices on x = 0. A head sculpted without symmetry (or brought back from elsewhere)
    # has its middle column a little off x = 0 (Manu 2026-12-21: "argmax of an empty sequence"): the rules run again
    # with a wider midline band. A symmetric head succeeds at the first band, bit-identical to the spike.
    error = None
    for band in MIDLINE_BANDS:
        try:
            return _rules(V, E, outer, rim, eyes, ext, band * ext)
        except NoCandidate as exc:
            error = exc
    raise error


#: the midline band as a fraction of the head's bounding diagonal, tried in order (the first = the spike's 1e-4)
MIDLINE_BANDS = (1e-4, 1e-3, 3e-3, 1e-2)


class NoCandidate(ValueError):
    """A marker rule found no vertex on this head."""


def _rules(V, E, outer, rim, eyes, ext, tol) -> dict:
    pts, rows, contours = {}, {}, {}

    # eyes: lid margin = rim vertices near the eyeball, in front of its centre
    for side, (name, c, r) in zip("RL", sorted(eyes, key=lambda e: e[1][0])):
        d = np.linalg.norm(V - c, axis=1)
        ring = np.where(rim & (d < 1.35 * r) & (V[:, 2] > c[2]))[0]
        ring = order_ring(V, ring, c)
        sx = -1.0 if side == "R" else 1.0
        inner = angular_extreme(V, ring, c, 0.0 if sx < 0 else 180.0)
        outer_c = angular_extreme(V, ring, c, 180.0 if sx < 0 else 0.0)
        up = angular_extreme(V, ring, c, 90.0)
        lo = angular_extreme(V, ring, c, -90.0)
        for nm, rw in (("eye_in", inner), ("eye_out", outer_c), ("lid_up", up), ("lid_lo", lo)):
            rows[f"{nm}_{side}"] = rw
        ring_l = list(ring)
        i, j = ring_l.index(inner), ring_l.index(outer_c)
        n = len(ring_l)
        a = [ring_l[(i + k) % n] for k in range((j - i) % n + 1)]
        b = [ring_l[(i - k) % n] for k in range((i - j) % n + 1)]
        upper, lower = (a, b) if V[a, 1].mean() > V[b, 1].mean() else (b, a)
        contours[f"eye_{side}"] = dict(upper=V[upper], lower=V[lower], centre=c, radius=r, ring=np.asarray(ring_l))

    eye_y = float(np.mean([e[1][1] for e in eyes]))
    eye_r = float(np.mean([e[2] for e in eyes]))
    # midline profile (outer, front-facing)
    mid = np.where(outer & (np.abs(V[:, 0]) < tol) & (V[:, 2] > 0))[0]
    mid = mid[np.argsort(-V[mid, 1])]
    my, mz = V[mid, 1], V[mid, 2]
    below_eyes = my < eye_y - 0.2 * eye_r
    tip = _best(mid[below_eyes], mz[below_eyes], "nose_tip (Mittellinie unter den Augen)")
    rows["nose_tip"] = int(tip)
    seg = (my > V[tip, 1]) & (my < eye_y + 0.8 * eye_r)
    rows["nasion"] = int(_best(mid[seg], mz[seg], "nasion (Mittellinie)", lowest=True))
    # mouth: the mouth bag = the non-outer component behind the lips; the lip line = outer vertices next to it
    comp = components(~outer, E)
    probe = np.where((~outer) & (np.abs(V[:, 0]) < tol) & (V[:, 1] < V[tip, 1] - 0.4 * eye_r)
                     & (V[:, 1] > V[tip, 1] - 3.0 * eye_r))[0]
    bag_id = comp[_best(probe, V[probe, 2], "Mundsack (Mittellinie hinter den Lippen)")]
    bag = comp == bag_id
    lip = np.where(outer & _touches(bag, E))[0]
    lip_mid = lip[np.abs(V[lip, 0]) < tol]
    rows["stomion_up"] = int(_best(lip_mid, V[lip_mid, 1], "stomion (Lippenlinie auf der Mittellinie)"))
    stomion_y = float(V[lip_mid, 1].mean())
    rows["stomion_lo"] = int(_best(lip_mid, V[lip_mid, 1], "stomion (Lippenlinie auf der Mittellinie)", lowest=True))
    seg = (my < V[tip, 1]) & (my > stomion_y)
    sub = _best(mid[seg], mz[seg], "subnasale (Mittellinie)", lowest=True)
    rows["subnasale"] = int(sub)
    seg = (my < V[sub, 1]) & (my > stomion_y)
    rows["lip_up_out"] = int(_best(mid[seg], mz[seg], "lip_up_out (Mittellinie)"))
    seg = (my < stomion_y) & (my > stomion_y - 1.2 * eye_r)
    lo_out = _best(mid[seg], mz[seg], "lip_lo_out (Mittellinie)")
    rows["lip_lo_out"] = int(lo_out)
    # menton: the profile point below the lower lip furthest down-and-forward (direction (0, -0.8, 0.6); on
    # MediaPipe's canonical face this rule picks landmark 152)
    below = mid[my < V[lo_out, 1]]
    men = int(_best(below, -0.8 * V[below, 1] + 0.6 * V[below, 2], "menton (Mittellinie)"))
    rows["menton"] = men
    # chin front: on the profile at MediaPipe's proportion (175 lies 84 % of the way from lip 17 down to menton 152)
    y_cf = V[lo_out, 1] + 0.84 * (V[men, 1] - V[lo_out, 1])
    seg = (my <= V[lo_out, 1]) & (my >= V[men, 1])
    rows["chin_front"] = int(_best(mid[seg], np.abs(my[seg] - y_cf), "chin_front (Mittellinie)", lowest=True))
    # mouth corners: lateral extremes of the lip line; the lip line split into upper / lower by stomion height
    for side, sx in (("R", -1.0), ("L", 1.0)):
        half = lip[(sx * V[lip, 0]) > -1e-9]
        rows[f"mouth_{side}"] = int(_best(half, sx * V[half, 0], f"mouth_{side} (Lippenlinie)"))
    corner_R, corner_L = V[rows["mouth_R"]], V[rows["mouth_L"]]
    upper = lip[V[lip, 1] >= np.interp(V[lip, 0], [corner_R[0], 0, corner_L[0]],
                                       [corner_R[1], stomion_y, corner_L[1]]) - 1e-9]
    lower = lip[V[lip, 1] <= np.interp(V[lip, 0], [corner_R[0], 0, corner_L[0]],
                                       [corner_R[1], stomion_y, corner_L[1]]) + 1e-9]
    contours["lips"] = dict(upper=V[upper[np.argsort(V[upper, 0])]], lower=V[lower[np.argsort(V[lower, 0])]],
                            line=np.asarray(lip), stomion_y=stomion_y)
    # brow crest: on vertical slices at MediaPipe's brow positions relative to the eye corners (107 / 105 / 46 lie at
    # -0.18 / 0.82 / 1.31 of the inner->outer corner width), the most forward outer vertex a little above the lid
    for side, sx in (("R", -1.0), ("L", 1.0)):
        ce = contours[f"eye_{side}"]["centre"]
        x_in, x_out = V[rows[f"eye_in_{side}"], 0], V[rows[f"eye_out_{side}"], 0]
        y_lid = V[rows[f"lid_up_{side}"], 1]
        for nm, fx in (("brow_in", -0.18), ("brow_mid", 0.82), ("brow_out", 1.31)):
            x = x_in + fx * (x_out - x_in)
            y_lo, y_hi = y_lid + 0.35 * eye_r, y_lid + 1.2 * eye_r
            if nm == "brow_out":  # the tail: not above the brow's middle, above the outer corner
                y_lo, y_hi = V[rows[f"eye_out_{side}"], 1] + 0.3 * eye_r, V[rows[f"brow_mid_{side}"], 1] + 0.05 * eye_r
            cand = np.where(outer & (np.abs(V[:, 0] - x) < 0.3 * eye_r) & (V[:, 1] > y_lo) & (V[:, 1] < y_hi))[0]
            rows[f"{nm}_{side}"] = int(_best(cand, V[cand, 2] - 1.5 * np.abs(V[cand, 0] - x), f"{nm}_{side}"))
        # ala: slice at the subnasale height + a bit, the first depth minimum outward from the midline (alar groove)
        ys = V[rows["subnasale"], 1] + 0.25 * eye_r
        cand = np.where(outer & (np.abs(V[:, 1] - ys) < 0.12 * eye_r) & (sx * V[:, 0] > 0.05 * eye_r)
                        & (sx * V[:, 0] < 1.6 * eye_r) & (V[:, 2] > V[tip, 2] - 2.0 * eye_r))[0]
        cand = cand[np.argsort(sx * V[cand, 0])]
        if len(cand) == 0:
            raise NoCandidate(f"Vorschlag: Regel „ala_{side}“ findet keinen Kandidaten auf diesem Kopf")
        zc = V[cand, 2]
        k = next((i for i in range(1, len(cand) - 1) if zc[i] <= zc[i - 1] and zc[i] <= zc[i + 1]), int(np.argmin(zc)))
        rows[f"ala_{side}"] = int(cand[k])
        # cheek apex: below the lower lid, most forward outer vertex on a short window
        lo_lid = V[rows[f"lid_lo_{side}"]]
        cand = np.where(outer & (np.abs(V[:, 0] - (lo_lid[0] + sx * 0.1 * eye_r)) < 0.35 * eye_r)
                        & (V[:, 1] < lo_lid[1] - 0.55 * eye_r) & (V[:, 1] > lo_lid[1] - 1.1 * eye_r))[0]
        rows[f"cheek_{side}"] = int(_best(cand, V[cand, 2], f"cheek_{side}"))
    for k, r in rows.items():
        pts[k] = V[r].copy()
    return dict(points=pts, rows=rows, contours=contours, outer=outer, rim=rim)


#: Gollum marker name -> MediaPipe landmark (the same anatomical point on the human face)
MARKER_MAP = {
    "nose_tip": 1, "nasion": 168, "subnasale": 2, "lip_up_out": 0, "lip_lo_out": 17, "stomion_up": 13,
    "stomion_lo": 14, "chin_front": 175, "menton": 152,
    "eye_in_R": 133, "eye_out_R": 33, "lid_up_R": 159, "lid_lo_R": 145,
    "eye_in_L": 362, "eye_out_L": 263, "lid_up_L": 386, "lid_lo_L": 374,
    "mouth_R": 78, "mouth_L": 308,
    "brow_in_R": 107, "brow_mid_R": 105, "brow_out_R": 46, "brow_in_L": 336, "brow_mid_L": 334, "brow_out_L": 276,
    "ala_R": 129, "ala_L": 358, "cheek_R": 50, "cheek_L": 280,
}
