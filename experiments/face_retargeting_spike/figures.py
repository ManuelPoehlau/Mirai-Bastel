"""The spike's pictures (research doc §8). Painter's-algorithm renders of Gollum's actual mesh, with his own eyeballs
and teeth (the lower teeth follow the jaw bone as in Mirai, AD-036)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

import features as ft
import mediapipe_face as mf
import mirai_io as io
import render as rd

VIEWS3 = (("vorne", 0.0, 0.0), ("drei Viertel", 35.0, -5.0), ("Seite", 90.0, 0.0))


def _parts(ch, X, f=0.0, values=None, vmax=None, wire=True, teeth=True):
    parts = [dict(P=X, T=ch.tm.T, color=rd.SKIN, values=values, vmax=vmax, wire=wire, lw=0.08, occluder=True)]
    for name, P, T, kind in ch._comp.get(round(f, 4)) or _companions(ch, f):
        if kind == "teeth" and not teeth:
            continue
        parts.append(dict(P=P, T=T, color=rd.EYE if kind == "eye" else rd.TEETH, wire=False, occluder=kind == "eye",
                          cull=kind == "teeth"))
    return parts


def _companions(ch, f):
    comp = io.companions(ch.info, ch.tm, f)
    eyes = [(n, io.sphere(c, r * 1.0, 28, 16), "eye") for n, c, r in ch.eyes]
    out = [(n, P, T, "eye") for n, (P, T), _ in eyes]
    out += [c for c in comp if c[3] == "teeth"]
    ch._comp[round(f, 4)] = out
    return out


def _frame(ax, ch, R, zoom=None):
    P = ch.tm.V[ch.mk["outer"]] if zoom is None else zoom
    rd.frame(ax, P, R, pad=0.04)


def make_all(ch, C, states, shapes, results, out: Path):
    ch._comp = {}
    out.mkdir(parents=True, exist_ok=True)
    r = ch.r
    fK = results["methods"]["compressed/hybrid"]["jaw_fraction"]
    fS = results["methods"]["stretched/hybrid"]["jaw_fraction"]
    face = ch.tm.V[ch.corr.v_weight > 0.05]

    # 1 target + markers, MediaPipe landmarks
    fig, axes = rd.figure(3, 1, 5.0)
    names = list(ch.mk["points"])
    for ax, (title, yaw, pitch) in zip(axes[0][:2], VIEWS3[:2]):
        R = rd.view_matrix(yaw, pitch)
        rd.draw_parts(ax, _parts(ch, ch.tm.V, teeth=False), R)
        rd.points(ax, np.array([ch.mk["points"][n] for n in names]), R, labels=names, s=9, fs=3.6)
        for c in ch.mk["contours"].values():
            for half, col in (("upper", "#00c000"), ("lower", "#d000d0")):
                Q = c[half] @ R.T
                ax.plot(Q[:, 0], Q[:, 1], "-", color=col, lw=0.8, zorder=12)
        _frame(ax, ch, R)
        ax.set_title(f"Gollum ({title}): Marker PROVISIONAL", fontsize=7)
    ax = axes[0][2]
    R = rd.view_matrix(0, 0)
    rd.draw_parts(ax, [dict(P=C, T=ch.Tm, color=(0.85, 0.8, 0.75), wire=True, lw=0.12)], R)
    rd.points(ax, C[list(ft.MARKER_MAP.values())], R, labels=list(ft.MARKER_MAP), s=9, fs=3.6)
    rd.frame(ax, C, R)
    ax.set_title("MediaPipe canonical face: dieselben Marker", fontsize=7)
    rd.save(fig, out / "fig01_markers.png")

    # 2 fit + coverage
    from matplotlib.collections import LineCollection

    E = np.unique(np.sort(np.concatenate([ch.Tm[:, [0, 1]], ch.Tm[:, [1, 2]], ch.Tm[:, [2, 0]]]), 1), axis=0)
    fig, axes = rd.figure(3, 2, 4.2)
    for col, (title, yaw, pitch) in enumerate(VIEWS3):
        R = rd.view_matrix(yaw, pitch)
        ax = axes[0][col]
        rd.draw_parts(ax, _parts(ch, ch.tm.V, wire=False, teeth=False), R)
        Q = ch.fit.S_fit @ R.T
        ax.add_collection(LineCollection(Q[E][:, :, :2], colors="#ff7a00", linewidths=0.35, zorder=20))
        _frame(ax, ch, R)
        ax.set_title(f"MediaPipe-Fläche auf Gollum ({title})", fontsize=7)
        ax = axes[1][col]
        rd.draw_parts(ax, [dict(P=ch.tm.V, T=ch.tm.T, values=ch.corr.v_weight, vmax=1.0, cmap="viridis", wire=True,
                                lw=0.06)], R)
        _frame(ax, ch, R)
        ax.set_title("Abdeckung 0 (dunkel) .. 1 (gelb)", fontsize=7)
    rd.save(fig, out / "fig02_fit_coverage.png")

    # 3 source
    N, K, S = states["neutral"], states["compressed"], states["stretched"]
    fig, axes = rd.figure(3, 2, 3.6)
    for row, yaw in enumerate((0.0, 90.0)):
        R = rd.view_matrix(yaw, 0)
        for col, (title, P) in enumerate((("Compressed", K), ("Neutral", N), ("Stretched", S))):
            d = np.linalg.norm(P - N, axis=1)
            ax = axes[row][col]
            rd.draw_parts(ax, [dict(P=P, T=ch.Tm, values=d, vmax=1.5, wire=True, lw=0.12)], R)
            rd.frame(ax, np.vstack([N, K, S]), R)
            ax.set_title(f"Quelle {title} (Verschiebung, 1,5 cm = dunkelrot)", fontsize=6.5)
    rd.save(fig, out / "fig03_source.png")

    # 4/5 methods
    labels = dict(rbf="A' Marker-RBF", dense="B dichte Verschiebung", dt="C Deformation Transfer",
                  dt_local="C' DT, lokaler Rahmen", hybrid="D Hybrid (DT lokal + Marker + Kiefer-Rig)")
    for name, f in (("stretched", fS), ("compressed", fK)):
        vmax = (1.2 if name == "stretched" else 0.35) * r
        fig, axes = rd.figure(4, 5, 3.0)
        for row, m in enumerate(("rbf", "dense", "dt", "dt_local", "hybrid")):
            X = shapes[(name, m)]
            ff = f if m == "hybrid" else 0.0
            d = np.linalg.norm(X - ch.tm.V, axis=1)
            for col, (title, yaw, pitch) in enumerate(VIEWS3):
                R = rd.view_matrix(yaw, pitch)
                ax = axes[row][col]
                rd.draw_parts(ax, _parts(ch, X, ff, wire=True), R)
                _frame(ax, ch, R)
                ax.set_title(f"{labels[m]} – {title}", fontsize=6)
            ax = axes[row][3]
            R = rd.view_matrix(20, 0)
            rd.draw_parts(ax, [dict(P=X, T=ch.tm.T, values=d, vmax=vmax, wire=True, lw=0.05)], R)
            _frame(ax, ch, R)
            ax.set_title(f"Verschiebung (dunkelrot = {vmax / r:.2f} r)", fontsize=6)
        rd.save(fig, out / f"fig0{4 if name == 'stretched' else 5}_methods_{name}.png",
                title=f"Synthetisch {name}: Methoden auf Gollums eigenem Netz (r = Augapfel-Radius)")

    # 6 the result: Compressed / Neutral / Stretched on Gollum (hybrid)
    fig, axes = rd.figure(3, 3, 4.2)
    cols = (("Compressed (Hybrid)", shapes[("compressed", "hybrid")], fK), ("Gollum neutral", ch.tm.V, 0.0),
            (f"Stretched (Hybrid, Kiefer {round(100 * fS)} %)", shapes[("stretched", "hybrid")], fS))
    for row, (title, yaw, pitch) in enumerate(VIEWS3):
        R = rd.view_matrix(yaw, pitch)
        for col, (ct, X, f) in enumerate(cols):
            ax = axes[row][col]
            rd.draw_parts(ax, _parts(ch, X, f, wire=True), R)
            _frame(ax, ch, R)
            ax.set_title(f"{ct} – {title}", fontsize=7)
    rd.save(fig, out / "fig06_gollum_compressed_neutral_stretched.png")

    # 7 exaggeration
    for name, f in (("stretched", fS), ("compressed", fK)):
        ws = (-1.0, -0.5, 0.0, 1.0, 1.5, 2.0)
        fig, axes = rd.figure(len(ws), 2, 2.8)
        for col, w in enumerate(ws):
            X = ch.tm.V if w == 0 else shapes[(name, "hybrid")] if w == 1 else shapes[(name, f"hybrid_{w:+.1f}")]
            ff = min(max(w * f, 0.0), 1.0)
            for row, (yaw, pitch) in enumerate(((0.0, 0.0), (60.0, -5.0))):
                R = rd.view_matrix(yaw, pitch)
                ax = axes[row][col]
                rd.draw_parts(ax, _parts(ch, X, ff, wire=True), R)
                _frame(ax, ch, R, zoom=face)
                ax.set_title(f"{name} {int(w * 100)} % (Kiefer {round(100 * ff)} %)", fontsize=6)
        rd.save(fig, out / f"fig07_exaggeration_{name}.png")

    # 8 jaw: double application vs hybrid
    fig, axes = rd.figure(3, 1, 4.2)
    R = rd.view_matrix(90, 0)
    below = ch.mk["outer"] & (ch.tm.V[:, 1] < ch.mk["points"]["nose_tip"][1]) & (ch.tm.V[:, 2] > 0.0)
    low = np.vstack([shapes[("stretched", m)][below] for m in ("dense", "double", "hybrid")])
    for ax, (title, X, f) in zip(axes[0], (("B dicht, ohne Kiefer-Rig", shapes[("stretched", "dense")], 0.0),
                                           ("B dicht + Kiefer-Rig = doppelt", shapes[("stretched", "double")], fS),
                                           ("D Hybrid: Rig dreht, Transfer formt", shapes[("stretched", "hybrid")],
                                            fS))):
        rd.draw_parts(ax, _parts(ch, X, f, wire=True), R)
        _frame(ax, ch, R, zoom=low)
        ax.set_title(title, fontsize=7)
    rd.save(fig, out / "fig08_jaw_double.png")

    # 9 no neutral
    fig, axes = rd.figure(4, 1, 3.6)
    R = rd.view_matrix(25, -5)
    for ax, (title, X, f) in zip(axes[0], (
            ("Stretched mit echtem Neutral", shapes[("stretched", "hybrid")], fS),
            ("Stretched, Mittelwert als Neutral", shapes[("stretched", "pseudo")], fS),
            ("ein Morph C→S bei +50 %", shapes[("cs", "+0.5")], 0.5 * results["no_neutral"]["bipolar"]["jaw_fraction"]),
            ("ein Morph C→S bei −50 %", shapes[("cs", "-0.5")], 0.0))):
        rd.draw_parts(ax, _parts(ch, X, f, wire=True), R)
        _frame(ax, ch, R, zoom=face)
        ax.set_title(title, fontsize=7)
    rd.save(fig, out / "fig09_no_neutral.png")

    # 10 close-ups: eye and mouth
    eye = ch.eyes[1]
    zoom_eye = ch.tm.V[np.linalg.norm(ch.tm.V - eye[1], axis=1) < 2.0 * eye[2]]
    mouth_c = 0.5 * (ch.mk["points"]["mouth_R"] + ch.mk["points"]["mouth_L"])
    zoom_mouth = ch.tm.V[(np.linalg.norm(ch.tm.V - mouth_c, axis=1) < 2.6 * r) & ch.mk["outer"]]
    fig, axes = rd.figure(3, 2, 4.0)
    for row, (zt, zoom, yaw) in enumerate((("Auge", zoom_eye, 15.0), ("Mund", zoom_mouth, 30.0))):
        R = rd.view_matrix(yaw, -5)
        for col, (ct, X, f) in enumerate(cols):
            ax = axes[row][col]
            rd.draw_parts(ax, _parts(ch, X, f, wire=True), R)
            _frame(ax, ch, R, zoom=zoom)
            ax.set_title(f"{zt}: {ct}", fontsize=7)
    rd.save(fig, out / "fig10_closeups.png")
