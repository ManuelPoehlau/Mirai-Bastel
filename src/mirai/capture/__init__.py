"""Performance capture in the scene (AD-053 §13 slice 3): a solved take as a capture layer of the animation.

`source` (the layer's provenance JSON), `track_csv` (the take's eye columns), `importer` (take -> sampled tracks, the
promoted `track_to_keys` mappings), `compose` (the document changes: import, re-solve, re-take, binding), `regions`
(region mute) and `sync` (video ↔ timeline). Orchestration: `controllers.capture`.
"""
