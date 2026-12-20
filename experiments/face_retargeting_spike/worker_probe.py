"""Measurement for AD-051 §9a (preflight 2026-12-20): does the full build (proposer, fit, correspondence,
factorisation) run in a background thread without stalling the main thread?

Input: MediaPipe's canonical face, Gollum_Head_09_angry_test object 9 (no person). Environment: whatever runs it (the
numbers in AD-051: cloud container, 4 cores, Python 3.13, NumPy 2.5). The main thread ticks at 60 Hz with a little NumPy
work, the worker runs the spike's stages; the gaps between ticks are reported per stage. Read-only; prints only.

    python experiments/face_retargeting_spike/worker_probe.py          # ~30 s
"""
import sys, time, threading
HERE = __import__("pathlib").Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np
import mediapipe_face as mf, features as ft, register as rg, transfer as tr, mirai_io as io
from run_spike import DEFAULT_SCENE, DEFAULT_OBJECT
C = mf.canonical(None)
info = io.load_scene(str(DEFAULT_SCENE)); tm = io.target_mesh(info, DEFAULT_OBJECT)
eyes = io.eye_spheres(info, tm); r = float(np.mean([e[2] for e in eyes])); Tm = mf.topology()
occ = [io.sphere(c, rr) for _, c, rr in eyes]
stages = {}
def work(stage_log):
    t=time.perf_counter(); mk = ft.gollum_markers(tm.V, tm.faces, tm.T, eyes, occ); stage_log.append(("proposer", time.perf_counter()-t)); t=time.perf_counter()
    f = rg.fit(C, Tm, tm.V, tm.T, mk["outer"], mk, r); stage_log.append(("fit", time.perf_counter()-t)); t=time.perf_counter()
    c = rg.correspond(f.S_fit, Tm, tm.V, tm.T, r); stage_log.append(("correspond", time.perf_counter()-t)); t=time.perf_counter()
    pts = np.array([k == "point" for k in f.kind]); rows = np.array([mk["rows"][n] for n in ft.MARKER_MAP])
    st = tr.TransferSetup(tm.V, tm.T, f.srt, f.S_sim, f.S_fit, Tm, c, mk["outer"], f.src_idx[pts], rows)
    st.solver(); st.anchored_solver(tr.ANCHOR_MU); stage_log.append(("factorise", time.perf_counter()-t))
# baseline alone
log=[]; t0=time.perf_counter(); work(log); print("alone", round(time.perf_counter()-t0,2), [(a,round(b,2)) for a,b in log])
# with a main-thread 60 Hz tick doing small numpy work
log=[]; th=threading.Thread(target=work,args=(log,)); gaps=[]; marks=[]
t0=time.perf_counter(); th.start(); last=time.perf_counter()
while th.is_alive():
    time.sleep(1/60); now=time.perf_counter(); gaps.append(now-last); marks.append(len(log)); last=now
    np.dot(np.ones((50,50)),np.ones((50,50)))
total=time.perf_counter()-t0
gaps=np.array(gaps)*1000; marks=np.array(marks)
print("threaded total", round(total,2), [(a,round(b,2)) for a,b in log])
names=["proposer","fit","correspond","factorise"]
for k,n in enumerate(names):
    g=gaps[marks==k]
    if len(g): print(f" during {n}: ticks {len(g)}, gap median {np.median(g):.1f} ms, p95 {np.percentile(g,95):.1f}, max {g.max():.1f}")
print("overall max gap ms", round(gaps.max(),1), "p95", round(np.percentile(gaps,95),1))
