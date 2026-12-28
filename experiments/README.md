# Experiments

Kleine technische Experimente und Praxistests. Experimente dürfen bewusst isoliert, minimal und nicht production-ready sein.
Die Production-App (`src/main.py`) ist das Produkt; ein Lab gibt es nur für eine konkrete, offene Frage (AGENTS.md §7a).

## Arbeitsregel für Agenten

Beim Arbeiten in einem Experiment zuerst dessen lokale `README.md` lesen. Experimentcode und Experimentdokumentation sind
**keine automatische Produktionsspezifikation**. Erst eine bewusst getroffene Architekturentscheidung kann eine Erkenntnis
in `src/` überführen. Welche Tests wann laufen: AGENTS.md §8a.

## Aktiv

| Ordner | Zweck | Tests |
|---|---|---|
| [`morph_lab/`](morph_lab/README.md) | Morph-Ziel neben der Basis formen, Gewicht mischen (WP-MORPH-LAB-01). Seit 2026-10-27 hat die App selbst ein Ziel pro Mesh (AD-025 Phase 3); das Lab bleibt für Kiefer-Pose, relativ ↔ absolut und Neues, die App schickt mit `M` eine Kopie (`src/morph_bridge.py`). Nicht Artist-validiert | Standardlauf |
| [`mehlsack_lab/`](mehlsack_lab/README.md) | Box per Mausrad, Loop/Ring direkt ziehen, signierte Einflusskurve (WP-MEHLSACK-LAB-01). Geparkt (Manu, 2026-10-29): Code bleibt, kein offener Test in ATELIER | nur gezielt |
| [`goz_probe/`](goz_probe/README.md) | E1: GoZ-Handshake ZBrush 2022.0.8 ↔ Python (Registrierung als GoZ-App, Rückmeldung, Achsen, Reihenfolge) für die [ZBrush-Brücke](../docs/future_ideas/ZBRUSH_BRIDGE_AUDIT.md). Am 2026-11-05 auf dem Referenz-PC gelaufen: Handshake funktioniert (Ergebnis README §11); Grundlage für P1 | nur gezielt |
| [`drag_cost/`](drag_cost/README.md) | GL-Kostensonden für W-Drag, Navigation, Hover und Picking (WP-VIEW-PATCH-01, WP-VIEW-PERF-01); Messwerkzeug für die offene Viewport-Performance | nur gezielt |
| [`lookdev_gpu_probe/`](lookdev_gpu_probe/README.md) | Lookdev Schritt 1 (2026-11-13): GL-Fähigkeiten für den Augen-Test (Cubemaps RGBA16F / RGBA8, `textureLod`, Filterung, Nähte an den Würfelkanten) und Pixelkosten einer bildfüllenden Großaufnahme (Worklight über `drag_cost/probe_shading_gpu.py`), vor P1 aus dem [Lookdev-P0-Audit](../docs/research/LOOKDEV_P0_CODEBASE_AUDIT_2026-11-13.md) §10. Eigenes Fenster, importiert nichts aus `src/`. Auf dem Referenz-PC gelaufen (2026-11-13): Cubemaps ok, Nähte nur an den Würfelecken, Worklight-Großaufnahme 16 / 27 ms ([Ergebnis](lookdev_gpu_probe/RESULTS_REFERENCE_PC_2026-11-13.md)) | nur gezielt |
| [`lookdev_eye_lab/`](lookdev_eye_lab/README.md) | Lookdev P1, Augen-Test (2026-11-14): künstliches Auge (Lederhaut, Iris mit Pupille, Hornhaut) und Referenzkugeln im berechneten Studio; Techniken T-A (Worklight heute) bis T-D und Hornhaut C1–C3 aus dem [Lookdev-P0-Audit](../docs/research/LOOKDEV_P0_CODEBASE_AUDIT_2026-11-13.md) §5. Zeichnet über den Produktions-`Viewport` mit `EyeLabStore(GLRenderStore)`; kein Eingriff in `src/`. Referenz-PC (2026-11-14): sechsmal PASS, keine Würfelnähte, T-C 1–3 ms pro Bild ([Ergebnis](lookdev_eye_lab/RESULTS_REFERENCE_PC_2026-11-14.md)); Artist-Urteil offen | nur gezielt |
| [`lookdev_diffuse_area/`](lookdev_diffuse_area/README.md) | LookDev: diffuses Flächenlicht am Terminator (2026-11-24): Varianten des diffusen Key-Terms (heute, Horizont-Spline, exakte Kugel, N Richtungen) werden nur im eigenen Prozess in den Haut-Shader gepatcht und durch den echten LookDev-Pass gegen eine Mehrfach-Render-Referenz verglichen (Formen, Gollum); `bench.py` für den Referenz-PC (offen). Bewertung: [LOOKDEV_DIFFUSE_AREA_LIGHT_TERMINATOR_ASSESSMENT_2026-11-24.md](../docs/research/LOOKDEV_DIFFUSE_AREA_LIGHT_TERMINATOR_ASSESSMENT_2026-11-24.md) | nur gezielt |
| [`lookdev_pcss/`](lookdev_pcss/README.md) | LookDev: Halbschatten des Key abhängig vom Abstand (PCSS, 2026-11-24): Varianten der Schatten-Abfrage (Blocker-Suche + PCF mit variablem Radius, volle Auflösung) werden nur im eigenen Prozess in den Haut-Shader gepatcht und gegen 32 harte Keys über die Lichtscheibe verglichen (Gollum in Manus Einstellung, Formen); `bench.py` für den Referenz-PC (gemessen). Seit 2026-11-24 Production als S9 „Weicher Schatten“ (AD-039 §24). Bewertung: [LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md](../docs/research/LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md) | nur gezielt |
| [`lookdev_progressive/`](lookdev_progressive/README.md) | LookDev: Stufe 0 der progressiven Verfeinerung (2026-11-30): gespeichertes Standbild (Farbe + Tiefe, Einblenden statt Neurechnen), Akkumulator in linearem Licht (RGBA16 / RGBA16F), Kamera-Jitter und wandernder Key (nur die Karte / der ganze Key) nur im eigenen Prozess; `probe.py` E-1 bis E-4 für den Referenz-PC (gelaufen 2026-12-01: alle Schwellen erreicht, [Ergebnis](lookdev_progressive/RESULTS_REFERENCE_PC_2026-12-01.md)), `images.py` E-5 gegen die 32-Key-Referenz der PCSS-Studie (Container gelaufen). Bewertung: [LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md](../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) §10.1 | nur gezielt |
| [`lookdev_occlusion/`](lookdev_occlusion/README.md) | LookDev: Verdeckung für Fill, Rim und Umgebung (2026-12-02, Bildexperiment zu Q-PR-6): Licht je Term zerlegt (Key mit Anhebung, Fill, Rim, Umgebung, Backscatter) je Region auf Gollum_Head_08, OCC_REF aus 768 harten Tiefenkarten, Kandidaten pro Vertex und SSAO; nur im eigenen Prozess. Ergebnis: in Manus Einstellung dominiert der Key (seine Anhebung), bei den Presets zählt Verdeckung, pro Vertex trifft, SSAO nicht. Bewertung §8.3.1 der [Neubewertung](../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) | nur gezielt |
| [`lookdev_skin_specular/`](lookdev_skin_specular/README.md) | LookDev: Hautglanz in Stufe 3 (2026-12-15, Audit zu AD-040 §15.13 / Q-LD3B-4): warum der wandernde Key auf glatter, glänzender Haut Glanzflecken zeigt (zu wenige Punkte für eine schmale Keule, keine Energiefrage) und vier Abhilfen (A mehr Proben, B Glanz getrennt im Shader, C analytisch, D Verbreitern) gegen eine 256/512-Punkt-Referenz auf Gollum_Head_08; Shader-Patch nur im eigenen Prozess. Empfehlung B, Entscheidung Manu | nur gezielt |
| [`lookdev_area_spec/`](lookdev_area_spec/README.md) | LookDev: Glanz als Lichtfläche (LTC) und gefilterter Würfel (2026-12-17, AD-049): Genauigkeit gegen das Scheiben-Integral, Vorfilter gegen 4096 Proben, Vergleichsbilder, Messlauf für den Referenz-PC |
| [`surface_slide/`](surface_slide/README.md) | Surface Slide, Algorithmus-Forschung (2026-11-13): Kandidaten für das Gleiten von Vertices auf einer Referenzfläche (Closest Point, Ray, lokale Projektion, Geodäten inkrementell / absolut / mit Tempolimit) auf Kugel, Zylinder, U-Form und beiden Gollum-Meshes, mit Symmetrie und Soft Selection; nur NumPy, kein Fenster, liest `src/` nur zum Laden der Gollum-Szene. Kein Production-Code; Ergebnis und Empfehlung: [SURFACE_SLIDE_ALGORITHM_RESEARCH_2026-11-13.md](../docs/research/SURFACE_SLIDE_ALGORITHM_RESEARCH_2026-11-13.md); Production-Readiness-Audit mit Proben (`audit_2026-11-14/`): [SURFACE_SLIDE_PRODUCTION_READINESS_AUDIT_2026-11-14.md](../docs/research/SURFACE_SLIDE_PRODUCTION_READINESS_AUDIT_2026-11-14.md) | nur gezielt |
| [`video_reference_spike/`](video_reference_spike/README.md) | Video als AD-042-Hintergrund (2026-12-09): libmpv-Render-API in ein eigenes FBO, Testclips mit Bildnummer, Genauigkeit / Latenz von Schritt, Sprung und Scrubben, Szenarien A–J im echten Viewport, Viewer; importiert `src/` nur lesend in `bench_mirai.py`. Container gelaufen, Referenz-PC offen. Bericht: [VIDEO_REFERENCE_SPIKE_2026-12-09.md](../docs/research/VIDEO_REFERENCE_SPIKE_2026-12-09.md) | nur gezielt |
| [`face_tracking_mediapipe/`](face_tracking_mediapipe/README.md) | MediaPipe Face Landmarker als optionale Gesichts-/Augenreferenz (2026-12-17): eigenes venv, Starttest, Live-Tracker, Augen-Testprotokoll, Benchmark, Video-Analyse, Export `mirai-face-track/0` (CSV + JSON), Replay ohne MediaPipe; importiert nichts aus `src/`. Container gelaufen, Referenz-PC offen. `track_to_keys.py` ist seit 2026-12-28 archiviert (AD-053 Slice 3: der Import in Mirai, Abschnitt „Aufnahme“, ersetzt den Skript-Weg). Bericht: [MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md](../docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md) | nur gezielt |
| [`face_retargeting_spike/`](face_retargeting_spike/README.md) | MediaPipe-Gesichtsverformung auf Gollums eigenes Netz (2026-12-19): Marker/Konturen, Registrierung, RBF / dichte Kopie / Deformation Transfer / Hybrid mit Kiefer-Rig, Augapfel-Schutz, Morph-Targets in eine Szenen**kopie**; liest Szenen über Mirais Reader, ändert nichts in `src/`. Synthetisch gelaufen; erster Lauf mit Manus Aufnahme 2026-12-20, Kiefer-Aufteilung danach korrigiert, neuer Lauf offen. Bericht: [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](../docs/research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md) | nur gezielt |
| [`gui_framework_spike/`](gui_framework_spike/README.md) | nur noch das Messskript `bench.py` (Frame-Zeit, Speicher, GL-Zustand mit/ohne Panel); der Spike ist seit 2026-11-07 nach `src/gui/` übernommen ([AD-030](../docs/architecture/AD-030-GUI-FRAMEWORK.md)) | nur gezielt |

## Regressionsschutz

| Ordner | Zweck | Tests |
|---|---|---|
| [`knife_oracle/`](knife_oracle/README.md) | Eingefrorene Knife-Face-Lab-Engines; hält den Production-Knife und `Mesh.split_face` fest | Trigger-Liste, AGENTS.md §8a |

## Entfernt am 2026-10-24 (Konsolidierung, Manus Entscheidung)

Der letzte Stand liegt in Commit `61ebe77` (`git show 61ebe77:<pfad>`, `git checkout 61ebe77 -- <pfad>`).
READMEs, Findings und Ergebnisse liegen in [`docs/archive/experiments_2026-10/`](../docs/archive/experiments_2026-10/).

| Pfad | Warum entfernt | Ersatz / Verbleib |
|---|---|---|
| `playground/` | optionales Werkzeug seit AD-011-Addendum; entschiedene Ergebnisse in `src/` | Articulation (EX-A) und Schattenkarte: Notiz in `docs/future_ideas/MODELING.md` |
| `experiments/symmetry_lab/` | Symmetrie komplett in der App (AD-SYM-04 A1–A3) | `src/mirai/symmetry*`, Tests `tests/test_application_symmetric_tools.py` |
| `experiments/subdivision_lab/` | SubD in der App (KEEP 2026-10-23) | `src/mirai/subdivision/` |
| `experiments/viewport_shading_lab/` | Rig in der App, Werte editierbar (AD-024) | `src/viewport/light_rig.py` |
| `experiments/soft_selection/` | übernommen (AD-020) | `src/mirai/soft_selection/` |
| `experiments/gpu_picking_spike/` | übernommen (AD-022) | `src/viewport/gpu_picker.py` |
| `experiments/topology_sync_stage1/`, `topology_stage2_delete/` | abgelöst durch AD-023 §9 | Change Journal in `src/core` |
| `experiments/viewport_draw_binding_spike/`, `ad018_gl_render_store_verification/` | Ergebnis in AD-018 | `src/viewport/gl_render_store.py` |
| `experiments/stage_a_entry_point_verification/` | Evidenz zu Stage A | `src/main.py` |
| `experiments/architecture_audit_probes/` | einmaliges Audit 2026-10-20 | `docs/research/viewport/ARCHITECTURE_AUDIT_2026-10-20.md` |
| `experiments/mirai_bastel_viewport_V02/` | PROVEN, übernommen | `src/viewport/` |
| `experiments/mirai_bastel_core_V1/` | eingefrorener Core-Fork, nur vom Rigging-Experiment genutzt | `src/core` |
| `experiments/rigging-skinning-morphing/` | nur vom Playground genutzt | Forschung im Archiv; AD-005 in `docs/architecture/` |
| `experiments/head_topology_walkthrough/` | lief nur auf dem Playground | Findings, Tutorial-Entwurf, Screenshots im Archiv |
| `experiments/topology/` | Discovery-Probes, teils schon defekt | `src/mirai/topology/`; README und Plan im Archiv |

Früher entfernt: `mirai_bastel_viewport_V1/` (AD-006), `mirai_bastel_integration_lab/` (AD-008) — siehe Git-Historie.
