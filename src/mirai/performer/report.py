"""„Lücken-Bericht“: the whole-take gap analysis written out as a German text file, so a pattern can be read rather
than watched (Manu, Praxistest 2026-12-27: „einen skript o.Ä bauen, der rausschreibt, welche Bereiche wo und wann
grüne, gelbe oder rote Regionen erscheinen“).

Five views of the same `analysis.Result`: per region (how often green / yellow / red), per expression (when that
expression is strongly in the frame, how often the frame is red and where), the red stretches in time order (when,
which regions, which expressions were active, how far the head was turned), the red share per quarter of the take,
and the red share by how far the head was turned or tilted. Numbers only - no geometry of the face leaves Mirai this way; the file
goes to the git-ignored ``performers/reports/`` (AD-053 P-4, P-11).
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from . import gap
from .vocabulary import MOVEMENT_OF, side_of

STRONG = 0.5  # an expression counts as „im Bild“ above this weight
MIN_STRETCH_MS = 200.0  # shorter red flickers are not listed as stretches
JOIN_FRAMES = 2  # red stretches this close are one
MAX_STRETCHES = 60
REPORT_DIR = "reports"


def expression_label(name: str) -> str:
    side = side_of(name)
    label = MOVEMENT_OF[name].label
    return label if side is None else f"{label} ({'links' if side == 'L' else 'rechts'})"


def region_label(code: int) -> str:
    return gap.REGION_LABELS.get(gap.REGIONS[code], gap.REGIONS[code])


def _clock(t_ms: float) -> str:
    s = max(float(t_ms), 0.0) / 1000.0
    return f"{int(s // 60)}:{s % 60:04.1f}".replace(".", ",")


def _pct(x: float) -> str:
    return f"{round(100.0 * x)} %"


def _stretches(red: np.ndarray, t: np.ndarray) -> list[tuple[int, int]]:
    """(first, last) indices of the red stretches, joined across short breaks, at least `MIN_STRETCH_MS` long."""
    out: list[list[int]] = []
    for i in np.nonzero(red)[0]:
        if out and i - out[-1][1] <= JOIN_FRAMES + 1:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [(a, b) for a, b in out if t[b] - t[a] >= MIN_STRETCH_MS]


def head_angles(matrices: np.ndarray) -> np.ndarray:
    """(N, 2) turn (left/right) and tilt (up/down) of the head in degrees from MediaPipe's facial transformation
    matrices, about the take's median (signs as MediaPipe's axes; only the size is read)."""
    M = np.asarray(matrices, dtype=np.float64)[:, :3, :3]
    turn = np.degrees(np.arctan2(M[:, 0, 2], M[:, 2, 2]))
    tilt = np.degrees(np.arctan2(-M[:, 1, 2], np.hypot(M[:, 0, 2], M[:, 2, 2])))
    A = np.stack([turn, tilt], 1)
    return A - np.median(A, axis=0)


ANGLE_BINS = (3.0, 8.0)  # degrees: still / a little / clearly turned or tilted


def text(rows: np.ndarray, weights: np.ndarray, gaps: np.ndarray, names, t_ms: np.ndarray, frames: np.ndarray,
         header: list[str], angles: np.ndarray | None = None) -> str:
    """The report. `rows` (F,) take rows, `weights` (F, K) of `names`, `gaps` (F, 21), `t_ms` / `frames` per take row
    (time from the take's start, the take's own frame numbers), `header` lines at the top, `angles` (N, 2) per take
    row (`head_angles`) for the head-pose part."""
    rows = np.asarray(rows, dtype=np.int64)
    W = np.asarray(weights, dtype=np.float64)
    G = np.asarray(gaps, dtype=np.float64)
    t = np.asarray(t_ms, dtype=np.float64)[rows]
    t = t - (t[0] if len(t) else 0.0)
    fr = np.asarray(frames)[rows]
    B = gap.bins(G)  # (F, 21)
    worst = B[:, gap.COUNTED].max(1) if len(B) else np.zeros(0, dtype=np.int8)
    F = len(rows)
    L = list(header)
    L.append("")
    if not F:
        L.append("Keine Bilder mit Gesicht in dieser Aufnahme.")
        return "\n".join(L) + "\n"
    L.append(f"Bilder mit Gesicht: {F} ({_clock(t[-1])} min)")
    L.append("Ein Bild zählt als rot, wenn mindestens eine Region rot ist (schlechteste Region, wie der Streifen).")
    L.append("Die Lider zählen dabei nicht mit: Öffnen und Schließen machen die Lid-Regler, nicht die Ausdrücke.")
    L.append("Grün = unter 25 % der Bewegung fehlt, gelb = 25-50 %, rot = mehr als 50 %.")
    L.append(f"Ganze Aufnahme: grün {_pct((worst == gap.GREEN).mean())}, gelb {_pct((worst == gap.YELLOW).mean())}, "
             f"rot {_pct((worst == gap.RED).mean())}")

    L += ["", "== 1. Regionen (Anteil der Bilder; sortiert nach rot) =="]
    red_share = (B == gap.RED).mean(0)
    for c in np.argsort(-red_share, kind="stable"):
        col = B[:, c]
        lid = "   (Lid, zählt nicht)" if int(c) in gap.LID_REGIONS else ""
        L.append(f"  {region_label(int(c)):<20} grün {_pct((col == gap.GREEN).mean()):>5}   "
                 f"gelb {_pct((col == gap.YELLOW).mean()):>5}   rot {_pct((col == gap.RED).mean()):>5}   "
                 f"im Mittel fehlt {_pct(float(np.median(G[:, c])))}{lid}")

    L += ["", f"== 2. Ausdrücke: Bilder, in denen er stark drin ist (Gewicht über {_pct(STRONG)}) ==",
          "  (Rot bei einem Ausdruck kann auch heißen: der Nachbau nimmt ihn als Ersatz für einen fehlenden.)"]
    any_strong = False
    order = np.argsort(-(W > STRONG).sum(0), kind="stable")
    for k in order:
        on = W[:, k] > STRONG
        n = int(on.sum())
        if not n:
            continue
        any_strong = True
        reds = (B[on] == gap.RED) & gap.COUNTED
        per_region = reds.sum(0)
        top = [region_label(int(c)) for c in np.argsort(-per_region, kind="stable")[:3] if per_region[c]]
        where = f" - rot meist: {', '.join(top)}" if top else ""
        L.append(f"  {expression_label(names[k]):<44} {n:>5} Bilder, davon rot {_pct((worst[on] == gap.RED).mean()):>5}"
                 f"{where}")
    if not any_strong:
        L.append("  (kein Ausdruck kommt über diese Stärke)")

    stretches = _stretches(worst == gap.RED, t)
    secs = f"{MIN_STRETCH_MS / 1000:.1f}".replace(".", ",")
    L += ["", f"== 3. Rote Strecken (mindestens {secs} s, zeitlich) =="]
    if not stretches:
        L.append("  keine")
    for a, b in stretches[:MAX_STRETCHES]:
        seg = slice(a, b + 1)
        per_region = ((B[seg] == gap.RED) & gap.COUNTED).sum(0)
        top = [region_label(int(c)) for c in np.argsort(-per_region, kind="stable")[:3] if per_region[c]]
        mean_w = W[seg].mean(0) if W.shape[1] else np.zeros(0)
        active = [f"{expression_label(names[k])} {_pct(mean_w[k])}" for k in np.argsort(-mean_w, kind="stable")[:3]
                  if mean_w[k] >= 0.2]
        doing = ", ".join(active) if active else "kaum Ausdruck (nahe neutral)"
        head = ""
        if angles is not None:
            ang = np.asarray(angles, dtype=np.float64)[rows][seg]
            head = f"; Kopf gedreht bis {np.abs(ang[:, 0]).max():.0f} Grad, geneigt bis {np.abs(ang[:, 1]).max():.0f} Grad"
        L.append(f"  {_clock(t[a])}-{_clock(t[b])} (Bild {fr[a]}-{fr[b]}): rot {', '.join(top)}{head}")
        L.append(f"      dabei: {doing}")
    if len(stretches) > MAX_STRETCHES:
        L.append(f"  ... und {len(stretches) - MAX_STRETCHES} weitere")

    L += ["", "== 4. Wann im Verlauf (Anteil roter Bilder je Viertel der Aufnahme) =="]
    for q, part in enumerate(np.array_split(np.arange(F), 4)):
        if not len(part):
            continue
        per_region = ((B[part] == gap.RED) & gap.COUNTED).sum(0)
        top = [region_label(int(c)) for c in np.argsort(-per_region, kind="stable")[:3] if per_region[c]]
        L.append(f"  {q + 1}. Viertel {_clock(t[part[0]])}-{_clock(t[part[-1]])}: rot {_pct((worst[part] == gap.RED).mean()):>5}"
                 + (f" - meist {', '.join(top)}" if top else ""))

    if angles is not None:
        A = np.abs(np.asarray(angles, dtype=np.float64)[rows])
        L += ["", "== 5. Kopfhaltung (gegenüber der mittleren Haltung der Aufnahme) =="]
        lo, hi = ANGLE_BINS
        for j, what in ((0, "gedreht (links/rechts)"), (1, "geneigt (hoch/runter)")):
            L.append(f"  Kopf {what}:")
            for label, sel in ((f"unter {lo:g} Grad", A[:, j] < lo), (f"{lo:g}-{hi:g} Grad", (A[:, j] >= lo) & (A[:, j] < hi)),
                               (f"über {hi:g} Grad", A[:, j] >= hi)):
                n = int(sel.sum())
                share = f"rot {_pct((worst[sel] == gap.RED).mean()):>5}" if n else "-"
                L.append(f"    {label:<14} {n:>6} Bilder   {share}")
    return "\n".join(L) + "\n"


def write(folder: Path, take_name: str, content: str, what: str = "Luecken") -> Path:
    folder = Path(folder) / REPORT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in Path(take_name).name.split(".")[0])[:60]
    path = folder / f"{stem or 'Aufnahme'}_{what}_{time.strftime('%Y-%m-%d_%H-%M-%S')}.txt"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)
    return path
