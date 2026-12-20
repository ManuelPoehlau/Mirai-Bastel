"""MediaPipe -> character face retargeting, the hybrid of the 2026-12-19 spike promoted for the Face Mapping room
(AD-051 §9, A-1 Manu 2026-12-20). NumPy only; imports nothing from `mirai.controllers`, `viewport`, `gui`, `core` or
`experiments` (`tests/test_face_retarget_boundary.py`). The spike (`experiments/face_retargeting_spike/`) is the
equivalence oracle and keeps working unchanged.

Modules: `geometry` (kernels), `source` (MediaPipe side), `canonical` (the vendored canonical face), `proposer` (rule
markers), `register` (fit, correspondence), `transfer` (DT + anchors, eye guard), `jaw` (the jaw split), `groups`
(target side of the semantic groups), `target` (the head as arrays), `take` (a face-mesh take as source shapes),
`retargeter` (the contract), `worker` (the background build).
"""
