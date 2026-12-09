"""Markdown tables from the JSON of `bench_video.py` (and optionally `bench_mirai.py`), for a RESULTS_*.md file.

Usage:
    python experiments/video_reference_spike/summarize.py results_<host>_<date>.json [results_mirai_<host>_<date>.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def ms(s: dict | None, key: str = "p50") -> str:
    if not s or not s.get("n"):
        return "–"
    return f"{s[key]:.0f}"


def trio(s: dict | None) -> str:
    if not s or not s.get("n"):
        return "–"
    return f"{s['p50']:.0f} / {s['p95']:.0f} / {s['max']:.0f}"


def ok(d: dict | None) -> str:
    if not d:
        return "–"
    if d.get("unsupported"):
        return "n/a"
    w = d.get("wrong", 0)
    return "0" if not w else f"**{w}**"


def video_tables(data: dict) -> str:
    out = ["Header:", "", "```", *data["header"], "```", ""]
    out += ["| Clip | MB/min* | first frame ms | +1 `frame-step` p50/p95/max | wrong | -1 `frame-back-step` p50/p95/max | wrong "
            "| +1 by pts | -1 by pts | wrong | exact seek p50/p95/max | wrong | keyframe seek: ms p50, off by (frames) p95 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    clips = data["clips"]
    for c in clips:
        if "error" in c:
            out.append(f"| {c['file']} | – | **failed**: {c['error'][:60]} |" + " |" * 10)
            continue
        sp, sb = c.get("step_fwd_by_pts"), c.get("step_back_by_pts")
        kf = c.get("seek_keyframes", {})
        wrong_pts = (sp or {}).get("wrong", 0) + (sb or {}).get("wrong", 0)
        out.append(
            f"| {c['file']} | {c.get('mb_per_min', '')} | {c.get('load_first_frame_ms')} "
            f"| {trio(c.get('fwd_step', {}).get('latency'))} | {ok(c.get('fwd_step'))} "
            f"| {trio(c.get('back_step', {}).get('latency'))} | {ok(c.get('back_step'))} "
            f"| {trio((sp or {}).get('latency'))} | {trio((sb or {}).get('latency'))} | {wrong_pts or 0} "
            f"| {trio(c.get('seek_exact', {}).get('latency'))} | {ok(c.get('seek_exact'))} "
            f"| {ms(kf.get('latency'))} ms, {ms(kf.get('offset_frames'), 'p95')} |")
    out += ["", "\\* from the manifest (not in the JSON of a `--file` run).", ""]
    out += ["| Clip | resume: paused at / +1 / -1 | drag keyframes: shown/s, lag p50/p95 fr, release ms | drag exact | drag exact-coalesced |",
            "|---|---|---|---|---|"]
    for c in clips:
        if "error" in c or "drag" not in c:
            continue
        r = c.get("resume", {})
        cells = []
        for d in c["drag"]:
            lag = d["lag_frames"]
            cells.append(f"{d['frames_shown_per_s']:.0f}/s, {lag.get('p50', '–')}/{lag.get('p95', '–')}, "
                         f"{d['release_ms']} {'ok' if d['release_ok'] else '**wrong**'}")
        out.append(f"| {c['file']} | {r.get('paused_at')} / {'ok' if r.get('step_fwd_ok') else '**wrong**'} / "
                   f"{'ok' if r.get('step_back_ok') else '**wrong**'} | " + " | ".join(cells) + " |")
    out += ["", "| Clip | video fps drawn | drops vo/dec | seq. repeats/skipped | tick p50/p95/max ms | mpv render wall p50/p95/max "
            "| mpv render GPU p50/p95/max | CPU process / main / other (cores) | RSS +MB with video | after release |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for c in clips:
        p = c.get("play")
        if not p:
            continue
        seq = p.get("sequence", {})
        out.append(f"| {c['file']} | {p['video_fps']} | {p['vo_drops']}/{p['decoder_drops']} | "
                   f"{seq.get('repeats', '–')}/{seq.get('skipped_frames', '–')} | {trio(p['tick'])} | {trio(p['mpv_render_wall'])} | "
                   f"{trio(p.get('mpv_render_gpu'))} | {p['cpu']['process_cores']} / {p['cpu']['main_thread_cores']} / "
                   f"{p['cpu']['other_threads_cores']} | {c.get('rss_with_video_mb')} | {c.get('rss_after_release_mb')} |")
    vfr = [c for c in clips if "vfr" in c]
    if vfr:
        out += ["", "VFR: " + "; ".join(f"{c['file']}: mpv `estimated-frame-number` wrong {c['vfr']['estimated_frame_number_wrong']}"
                                        for c in vfr)]
    return "\n".join(out)


def mirai_table(data: dict) -> str:
    out = ["```", *data["header"], "```", "",
           "| Row | frame p50/p95/max ms | Δ p95 vs A | viewport GPU p50/p95 ms | mpv render p50/p95/max ms (frames) | CPU process (other threads) |",
           "|---|---|---|---|---|---|"]
    names = {"A": "A no video", "A2": "A2 still photo behind", "B": "B 720p paused", "C": "C 720p playing",
             "D": "D 1080p playing", "E": "E fwd step every 4th frame", "F": "F back step every 4th frame",
             "G": "G scrub (exact, coalesced)", "H0": "H0 orbit, no video", "H": "H 720p playing + orbit",
             "I0": "I0 stroke, no video", "I": "I 720p playing + stroke", "J": "J video closed"}
    base = data["A"]["frame"]["p95"]
    for k, label in names.items():
        r = data.get(k)
        if not r:
            continue
        f, g = r["frame"], r["view_gpu"]
        m = r.get("mpv_render")
        mt = f"{trio(m)} ({r.get('video_frames')})" if m and m.get("n") else "–"
        out.append(f"| {label} | {trio(f)} | {f['p95'] - base:+.1f} | {g['p50']:.1f} / {g['p95']:.1f} | {mt} | "
                   f"{r['cpu']['process_cores']} ({r['cpu']['other_threads_cores']}) |")
    mem = data.get("memory", {})
    out += ["", f"Memory: {json.dumps(mem)}", f"Orientation through BackdropPass: {data.get('orientation')}",
            f"Open 720p: {data.get('open_720_ms')} ms; release 720p {data.get('release_720_ms')} ms, 1080p {data.get('release_1080_ms')} ms"]
    return "\n".join(out)


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 1
    manifest = Path(__file__).resolve().parent / "clips" / "manifest.json"
    mf = json.loads(manifest.read_text())["clips"] if manifest.exists() else {}
    for path in argv:
        data = json.loads(Path(path).read_text())
        if "clips" in data:
            for c in data["clips"]:
                if c["file"] in mf:
                    c["mb_per_min"] = mf[c["file"]]["mb_per_min"]
            print(video_tables(data))
        else:
            print(mirai_table(data))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
