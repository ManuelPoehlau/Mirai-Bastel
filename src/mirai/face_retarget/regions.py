"""Mapping regions (AD-052 §4.1, §5; E-8, E-9): a fixed label per MediaPipe canonical triangle, its transfer to the
character's faces through the correspondence, and the per-vertex influence field the regional strength and the locks
become. NumPy only, arrays in and out (the intent - gains, locks, the artist's overrides - lives in
`mirai.face_mapping.RegionIntent`; the room turns it into the arrays below).

**The source table (E-12).** Built once from MediaPipe's published landmark sets (`FaceLandmarksConnections` of the
Face Landmarker: lips, eyes, eyebrows, face oval, nose; vendored below, Apache-2.0, ``data/NOTICE``) and the semantic
landmarks of `source` (cheek, cheekbone, ala, nose tip, chin, forehead, eye and mouth corners), by one deterministic rule
(`build_table`): seed vertices per region -> every other vertex takes the region of its nearest seed along the mesh
edges (multi-source Dijkstra) -> per triangle the majority of its three corners (a three-way tie: `PRIORITY`). Seeds
are defined for the subject's right side and mirrored (MediaPipe's canonical face is exactly mirror-symmetric), so the
table is L/R-consistent by construction. Stored as ``data/mediapipe_canonical_regions.npz`` (`load_table` checks
`TABLE_SHA256`); `tests/test_face_regions.py` rebuilds it and compares. Labels `PROVISIONAL`.

**The target labels** (`label_target`): per target triangle the label of its correspondence triangle (`t_tri`), per
face the label with the largest triangle area; zero coverage weight or a face that is not outer skin -> none.

**The influence field** (`influence`): per vertex the area-weighted mean gain of its labelled faces, unlabelled
vertices filled from their neighbours, then `SMOOTH_STEPS` uniform smoothing steps over the triangle edges (design §6.2,
measured: a hard mask makes a seam 2-4x the interior); vertices of locked faces held at exactly 0 in every step, so the
ramp lies outside the lock and nothing leaks in. All gains 1 and no lock -> exactly 1 everywhere (the caller then skips
the multiplication: Phase 1 bit for bit).
"""

from __future__ import annotations

import hashlib
import heapq
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import geometry as G
from . import source as mf

TABLE = "mediapipe-face-regions"
TABLE_VERSION = 1
DATA = Path(__file__).resolve().parent / "data" / "mediapipe_canonical_regions.npz"
#: sha256 of the stored labels (int8, 852) + the names (utf-8, "\n"-joined) - `load_table` refuses anything else
TABLE_SHA256 = "f0d736d3ee9aec7a7d7a1329d831133e85f8976c494d99270bca77238226e95e"
NONE = "none"
NONE_CODE = -1
SMOOTH_STEPS = 5  # PROVISIONAL (design §6.2, the measured setting)

#: the regions (R = subject's right = -x, as `source`), the table's code is the index
NAMES = ("forehead", "brow_R", "brow_L", "lid_upper_R", "lid_upper_L", "lid_lower_R", "lid_lower_L",
         "eye_surround_R", "eye_surround_L", "nose", "nostril_R", "nostril_L", "cheek_R", "cheek_L",
         "lip_upper", "lip_lower", "mouth_corner_R", "mouth_corner_L", "chin", "jaw_R", "jaw_L")
CODE = {name: i for i, name in enumerate(NAMES)}
#: a three-way tie on a triangle goes to the first of these (the small, articulated regions first)
#: how far (cm on the canonical face, along the mesh) a region may grow from its seeds; the four large regions without
#: a limit fill the rest (`PROVISIONAL`, set by looking at the table's picture: without a limit the sparse published
#: sets let the nostrils and mouth corners run into the cheeks)
REACH = {"lid_upper": 0.3, "lid_lower": 0.3, "eye_surround": 1.0, "brow": 0.8, "nose": 1.0, "nostril": 0.6,
         "lip_upper": 1.0, "lip_lower": 1.0, "mouth_corner": 0.8}
PRIORITY = ("lid_upper", "lid_lower", "lip_upper", "lip_lower", "mouth_corner", "nostril", "nose", "brow",
            "eye_surround", "chin", "jaw", "cheek", "forehead")


def partner(name: str) -> str:
    """The L/R partner (``brow_R`` <-> ``brow_L``); an unsided name is its own partner."""
    if name.endswith("_R"):
        return name[:-2] + "_L"
    if name.endswith("_L"):
        return name[:-2] + "_R"
    return name


def family(name: str) -> str:
    return name[:-2] if name.endswith(("_R", "_L")) else name


def sided(name: str) -> bool:
    return name.endswith(("_R", "_L"))


#: code -> partner code (none stays none)
PARTNER = np.array([CODE[partner(n)] for n in NAMES], dtype=np.int64)


# -- MediaPipe's published landmark sets (`FaceLandmarksConnections`, face_landmarker.py; Apache-2.0) ------------------
# the connection lists as the polylines they form; R = MediaPipe's "RIGHT" = the subject's right (-x)

LIPS_UPPER_OUTER = (61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291)
LIPS_LOWER_OUTER = (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291)
LIPS_UPPER_INNER = (78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308)
LIPS_LOWER_INNER = (78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308)
EYE_UPPER = {"R": (33, 246, 161, 160, 159, 158, 157, 173, 133), "L": (263, 466, 388, 387, 386, 385, 384, 398, 362)}
EYE_LOWER = {"R": (33, 7, 163, 144, 145, 153, 154, 155, 133), "L": (263, 249, 390, 373, 374, 380, 381, 382, 362)}
EYEBROW = {"R": ((46, 53, 52, 65, 55), (70, 63, 105, 66, 107)), "L": ((276, 283, 282, 295, 285), (300, 293, 334, 296, 336))}
FACE_OVAL = (10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
             149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109)
NOSE = ((168, 6, 197, 195, 5, 4, 1, 19, 94, 2),
        (98, 97, 2, 326, 327, 294, 278, 344, 440, 275, 4, 45, 220, 115, 48, 64, 98))


class RegionTableMissing(RuntimeError):
    """The vendored region table is missing or does not match its hash (AD-052 §11: „Regionen“ is refused)."""


# -- the canonical table ------------------------------------------------------------------------------------------------


def mirror_map(C: np.ndarray) -> np.ndarray:
    """Per canonical vertex its mirror image across x = 0 (MediaPipe's face is exactly symmetric: distance 0)."""
    M = C * np.array([-1.0, 1.0, 1.0])
    d = ((C[:, None, :] - M[None, :, :]) ** 2).sum(-1)
    return d.argmin(1)


def _adjacency(T: np.ndarray, n: int) -> list:
    adj = [[] for _ in range(n)]
    for a, b in G.edges_of_tris(T):
        adj[a].append(int(b))
        adj[b].append(int(a))
    return adj


def _rings(adj: list, start, depth: int) -> dict:
    dist = {int(v): 0 for v in start}
    front = list(dist)
    for k in range(1, depth + 1):
        nxt = []
        for v in front:
            for u in adj[v]:
                if u not in dist:
                    dist[u] = k
                    nxt.append(u)
        front = nxt
    return dist


def _seeds_right(C: np.ndarray, T: np.ndarray, adj: list) -> dict:
    """Region -> seed vertices for the subject's right side and the midline (module docstring)."""
    upper_lip = set(LIPS_UPPER_OUTER[1:-1]) | set(LIPS_UPPER_INNER[1:-1])
    lower_lip = set(LIPS_LOWER_OUTER[1:-1]) | set(LIPS_LOWER_INNER[1:-1])
    lips = upper_lip | lower_lip
    corners = {mf.MOUTH_OUT["R"], mf.MOUTH_IN["R"]}
    seeds = {"lip_upper": upper_lip, "lip_lower": lower_lip,
             "mouth_corner_R": corners | ({u for c in corners for u in adj[c]} - lips)}
    # lids: the margin halves (corners excluded) and the two rings around them, each ring vertex split by the half its
    # inner neighbours belong to (mixed: left to the growth); the third ring is the eye surround (the brow excepted)
    margin_up, margin_lo = set(EYE_UPPER["R"][1:-1]), set(EYE_LOWER["R"][1:-1])
    margin = set(EYE_UPPER["R"]) | set(EYE_LOWER["R"])
    rings = _rings(adj, margin, 3)
    up, lo = set(margin_up), set(margin_lo)
    for k in (1, 2):
        add_up, add_lo = set(), set()
        for v, kv in rings.items():
            if kv != k:
                continue
            inner = {u for u in adj[v] if rings.get(u) == k - 1}
            if inner and inner <= up:
                add_up.add(v)
            elif inner and inner <= lo:
                add_lo.add(v)
        up |= add_up
        lo |= add_lo
    seeds["lid_upper_R"], seeds["lid_lower_R"] = up, lo
    brow = {v for line in EYEBROW["R"] for v in line}
    seeds["eye_surround_R"] = {v for v, k in rings.items() if k == 3} - brow
    seeds["brow_R"] = brow
    # nose: the published nose set; off the midline, the part nearer the ala than the tip is the nostril
    tip, ala = C[mf.NOSE_TIP], C[mf.ALA["R"]]
    nose_set = {v for line in NOSE for v in line}
    midline = {v for v in nose_set if abs(C[v, 0]) < 1e-9}
    right = {v for v in nose_set if C[v, 0] < -1e-9}
    nostril = {v for v in right if np.linalg.norm(C[v] - ala) < np.linalg.norm(C[v] - tip)} | {mf.ALA["R"]}
    seeds["nose"] = midline | (right - nostril)
    seeds["nostril_R"] = nostril
    # the face oval by height: forehead above the brows, cheek between mouth and eye corner, jaw below the mouth
    # corner, chin at the menton; the temple (eye corner .. brow top) is left to the growth
    brow_top = max(C[v, 1] for v in seeds["brow_R"])
    y_mouth, y_eye = C[mf.MOUTH_OUT["R"], 1], C[mf.EYE_OUT["R"], 1]
    i = FACE_OVAL.index(mf.MENTON)
    chin = {mf.MENTON, FACE_OVAL[i - 1], FACE_OVAL[(i + 1) % len(FACE_OVAL)], mf.CHIN_FRONT}
    oval_r = [v for v in FACE_OVAL if C[v, 0] < -1e-9]
    seeds["chin"] = chin
    seeds["jaw_R"] = {v for v in oval_r if C[v, 1] < y_mouth} - chin
    seeds["cheek_R"] = {v for v in oval_r if y_mouth <= C[v, 1] < y_eye} | {mf.CHEEK["R"], mf.CHEEKBONE["R"]}
    # the forehead: everything above the highest brow landmark, and the midline above the nasion (the glabella)
    seeds["forehead"] = ({v for v in range(len(C)) if C[v, 1] > brow_top}
                         | {v for v in range(len(C)) if abs(C[v, 0]) < 1e-9 and C[v, 1] > C[mf.NASION, 1]})
    return seeds


def _grow(adj: list, C: np.ndarray, seeds: dict, n: int, limit: bool = True) -> np.ndarray:
    """Multi-source Dijkstra along the mesh edges: every vertex the code of its nearest seed (ties: lower code); a
    region stops at its `REACH`."""
    dist = np.full(n, np.inf)
    code = np.full(n, NONE_CODE, dtype=np.int64)
    heap = []
    for name, vs in seeds.items():
        for v in vs:
            heapq.heappush(heap, (0.0, CODE[name], int(v)))
    while heap:
        d, c, v = heapq.heappop(heap)
        if d > dist[v] or (d == dist[v] and code[v] != NONE_CODE and code[v] <= c):
            continue
        dist[v], code[v] = d, c
        reach = REACH.get(family(NAMES[c]), np.inf) if limit else np.inf
        for u in adj[v]:
            nd = d + float(np.linalg.norm(C[u] - C[v]))
            if nd > reach:
                continue
            if nd < dist[u] or (nd == dist[u] and (code[u] == NONE_CODE or c < code[u])):
                heapq.heappush(heap, (nd, c, u))
    return code


def build_table(C: np.ndarray, T: np.ndarray) -> np.ndarray:
    """The label code of every canonical triangle (module docstring). Deterministic; raises when a seed lies in two
    regions (the sets would contradict each other)."""
    n = len(C)
    adj = _adjacency(T, n)
    mirror = mirror_map(C)
    right = _seeds_right(C, T, adj)
    seeds = {}
    for name, vs in right.items():
        seeds.setdefault(name, set()).update(int(v) for v in vs)
        seeds.setdefault(partner(name), set()).update(int(mirror[v]) for v in vs)
    owner = {}
    for name, vs in seeds.items():
        for v in vs:
            if owner.get(v, name) != name:
                raise AssertionError(f"landmark {v} seeds both {owner[v]} and {name}")
            owner[v] = name
    code = _grow(adj, C, seeds, n)
    if (code == NONE_CODE).any():  # pockets enclosed by limited regions: the nearest labelled vertex, no limit
        done = {NAMES[c]: set(np.flatnonzero(code == c).tolist()) for c in range(len(NAMES))}
        code = _grow(adj, C, {k: v for k, v in done.items() if v}, n, limit=False)
    if (code == NONE_CODE).any():
        raise AssertionError(f"{int((code == NONE_CODE).sum())} canonical vertices reached by no region")
    # the midline takes no side: a sided label there comes from the unsided seeds only
    on_mid = mirror == np.arange(n)
    if any(sided(NAMES[c]) for c in code[on_mid]):
        unsided = _grow(adj, C, {k: v for k, v in seeds.items() if not sided(k)}, n)
        bad = on_mid & np.array([sided(NAMES[c]) for c in code])
        code[bad] = unsided[bad]
    # exact L/R symmetry: the subject's right decides, the left is its mirror
    left_of = C[:, 0] < -1e-9
    code[mirror[left_of]] = PARTNER[code[left_of]]
    rank = {f: i for i, f in enumerate(PRIORITY)}
    out = np.empty(len(T), dtype=np.int8)
    for t, tri in enumerate(T):
        cs = [int(c) for c in code[tri]]
        best = max(set(cs), key=lambda c: (cs.count(c), -rank[family(NAMES[c])], -c))
        if cs.count(best) == 1 and int(PARTNER[best]) in cs and PARTNER[best] != best:
            # R and L of one region meet on a midline triangle: neither side, the third corner decides
            best = next(c for c in cs if c not in (best, int(PARTNER[best])))
        out[t] = best
    return out


def table_sha256(labels: np.ndarray, names=NAMES) -> str:
    return hashlib.sha256(np.ascontiguousarray(labels, dtype=np.int8).tobytes()
                          + "\n".join(names).encode("utf-8")).hexdigest()


def save_table(labels: np.ndarray, path: Path = DATA) -> None:
    """Write the asset (the maintenance step after `build_table` changed; the test then names the new hash)."""
    np.savez(path, labels=np.asarray(labels, dtype=np.int8), names=np.array(NAMES), table=np.array(TABLE),
             version=np.array(TABLE_VERSION))


@lru_cache(maxsize=1)
def load_table() -> np.ndarray:
    """The label code per canonical triangle (852,) int8, read-only. Raises `RegionTableMissing`."""
    try:
        with np.load(DATA, allow_pickle=False) as z:
            labels = np.asarray(z["labels"], dtype=np.int8)
            names = tuple(str(x) for x in z["names"])
    except (OSError, KeyError, ValueError) as exc:
        raise RegionTableMissing(f"Regionen-Tabelle fehlt ({DATA.name}: {exc})") from exc
    if names != NAMES or table_sha256(labels, names) != TABLE_SHA256:
        raise RegionTableMissing("Regionen-Tabelle fehlt (Prüfsumme weicht ab)")
    labels.flags.writeable = False
    return labels


def vertex_labels(T: np.ndarray, labels: np.ndarray, n: int) -> np.ndarray:
    """Per canonical vertex the most frequent label of its triangles (the inset's dot colour)."""
    counts = np.zeros((n, len(NAMES)), dtype=np.int64)
    for k in range(3):
        np.add.at(counts, (T[:, k], labels.astype(np.int64)), 1)
    return counts.argmax(1)


# -- the target ---------------------------------------------------------------------------------------------------------


def label_target(t_tri: np.ndarray, t_weight: np.ndarray, tri_face: np.ndarray, tri_area: np.ndarray,
                 n_faces: int, outer_face: np.ndarray, table: np.ndarray) -> np.ndarray:
    """The proposed code per target face (module docstring): ``NONE_CODE`` where no covered triangle votes or the face
    is not outer skin."""
    tri_code = np.where(t_weight > 0.0, table[t_tri].astype(np.int64), NONE_CODE)
    votes = np.zeros((n_faces, len(NAMES)))
    ok = tri_code >= 0
    np.add.at(votes, (tri_face[ok], tri_code[ok]), np.maximum(tri_area[ok], 1e-300))
    out = np.where(votes.max(1) > 0.0, votes.argmax(1), NONE_CODE)
    out[~np.asarray(outer_face, dtype=bool)] = NONE_CODE
    return out.astype(np.int64)


def face_vertex_pairs(T: np.ndarray, tri_face: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(face, vertex row) once per corner of every face (from its triangles)."""
    pairs = np.unique(np.stack([np.repeat(tri_face, 3), T.ravel()], 1), axis=0)
    return pairs[:, 0], pairs[:, 1]


def topology(T: np.ndarray, tri_face: np.ndarray, n: int) -> tuple:
    """What `influence` reads of the head's topology (cache it per head): (face, row) pairs, edges, vertex degrees."""
    faces, rows = face_vertex_pairs(T, tri_face)
    E = G.edges_of_tris(T)
    return faces, rows, E, np.bincount(E.ravel(), minlength=n).astype(float)


def influence(n: int, T: np.ndarray, tri_face: np.ndarray, face_area: np.ndarray, face_code: np.ndarray,
              gains: np.ndarray, locked: np.ndarray, steps: int = SMOOTH_STEPS, topo: tuple | None = None) -> np.ndarray:
    """The per-vertex field f (n,) (module docstring). `face_code` per face (``NONE_CODE`` = unlabelled), `gains` and
    `locked` per code (len(NAMES)); `topo` = `topology(T, tri_face, n)` when cached."""
    faces, rows, E, deg = topo if topo is not None else topology(T, tri_face, n)
    code = face_code[faces]
    voted = code >= 0
    acc_g = np.zeros(n)
    acc_a = np.zeros(n)
    a = face_area[faces[voted]]
    np.add.at(acc_g, rows[voted], a * gains[code[voted]])
    np.add.at(acc_a, rows[voted], a)
    known = acc_a > 0.0
    f = np.ones(n)
    f[known] = acc_g[known] / acc_a[known]
    hold = np.zeros(n, dtype=bool)
    lock_face = voted.copy()
    lock_face[voted] = locked[code[voted]]
    hold[rows[lock_face]] = True
    # unlabelled vertices (mouth bag, sockets, back of the head): filled from their labelled neighbours
    todo = ~known
    while todo.any():
        acc = np.zeros(n)
        cnt = np.zeros(n)
        src = ~todo
        for a_, b_ in ((E[:, 0], E[:, 1]), (E[:, 1], E[:, 0])):
            m = src[b_]
            np.add.at(acc, a_[m], f[b_[m]])
            np.add.at(cnt, a_[m], 1.0)
        reach = todo & (cnt > 0)
        if not reach.any():
            break  # an island without any labelled face: gain 1
        f[reach] = acc[reach] / cnt[reach]
        todo &= ~reach
    f[hold] = 0.0
    for _ in range(steps):
        acc = np.zeros(n)
        np.add.at(acc, E[:, 0], f[E[:, 1]])
        np.add.at(acc, E[:, 1], f[E[:, 0]])
        f = 0.5 * f + 0.5 * acc / np.maximum(deg, 1)
        f[hold] = 0.0
    return f


def held_rows(T: np.ndarray, tri_face: np.ndarray, face_code: np.ndarray, locked: np.ndarray, n: int,
              topo: tuple | None = None) -> np.ndarray:
    """The vertex rows of locked faces (the eye guard's correction must not spread into them)."""
    faces, rows = topo[:2] if topo is not None else face_vertex_pairs(T, tri_face)
    code = face_code[faces]
    hold = np.zeros(n, dtype=bool)
    ok = code >= 0
    hold[rows[ok][locked[code[ok]]]] = True
    return hold
