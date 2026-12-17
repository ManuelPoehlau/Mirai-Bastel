# LookDev: Glanz als Flächenlicht (LTC) und gefilterter Cube-Prefilter (2026-12-17)

**Status:** Mess- und Bildwerkzeuge zu AD-049 ([`docs/architecture/AD-049-LOOKDEV-AREA-LIGHT-HIGHLIGHT-LTC.md`](../../docs/architecture/AD-049-LOOKDEV-AREA-LIGHT-HIGHLIGHT-LTC.md)).
Der Production-Code liegt in `src/viewport/` (`lookdev_shaders.LD_LTC_SRC`, `lookdev_optics` Zwillinge, `lookdev_pass.ltc_texture`);
dieser Ordner enthält nur die Skripte, die ihn gegen die Referenz messen, und die Vergleichsbilder.

## Kurzfassung (Deutsch)

- **Glanz:** Key, Fill und Rim werfen auf der Haut jetzt einen Glanz, der analytisch über die ganze Lichtscheibe
  integriert ist (GGX-LTC, eigene Tabelle, `tools/lookdev_ltc_fit.py`). Im Arbeitsbild und nach „Fertig“ ist es dieselbe
  Formel: keine Punkte, kein Sprung. Gegenüber der Referenz (4096 Richtungen über die Scheibe) liegt der Fehler bei
  Rauheit ≤ 0.35 unter 0.5 % (Key ≤ 0.45) bzw. 1.5 % (Key 1).
- **Haltepunkt erreicht:** An streifenden Winkeln (Silhouette, Schattengrenze des Keys) weicht der LTC-Glanz sichtbar ab:
  bei Rauheit 0.6 bis +30 % der Spitze an der Silhouette, bei Key 1 / Rauheit 0.1–0.2 schwache Bögen ≤ 10 %. Nicht
  getunt, siehe `images/ltc_residual.png` und AD-049 §6.
- **Cube:** Jede Prefilter-Probe liest das Studio mit einer Keule so breit wie ihr Anteil an der Kugel. Softboxen
  erscheinen einmal und weich statt mehrfach scharf; Fehler gegen 4096 Proben bei Dramatic 19–109 % → 5–16 % (64 Proben).
- **Offen:** Lauf auf dem Referenz-PC (`probe_reference_pc.py`), Praxistest (AD-049 §10).

## Files

| file | what |
|---|---|
| `accuracy.py` | RMSE / max error / energy / peak of LTC and the old widened lobe vs the brute-force disc integral, sphere head-on, sizes × roughness (`--dual` for the two-lobe skin) |
| `prefilter.py` | cube prefilter old (sharp studio) vs new (filtered) vs 4096 samples, per preset and level (`--k`, `--stride`, `--presets`) |
| `compare_images.py` | writes `images/` (below) |
| `probe_reference_pc.py` | reference-PC run: interactive Hoch framed / close (LTC and the point path), time to „Fertig“, cube build ms |
| `images/highlight_size_{0.00,0.25,0.45,1.00}.png` | vorher Arbeitsbild / vorher Fertig (128 Punkte) / neu (LTC) / Referenz / Differenz × 4, Rauheit 0.1 / 0.2 / 0.35 / 0.6 |
| `images/ltc_residual.png` | where the LTC differs from the reference (the stop point, AD-049 §6) |
| `images/cube_portrait.png`, `images/cube_dramatic.png` | mirror sphere at three roughnesses: vorher 64 / neu 64 / neu 256 / Referenz 4096 |

## Commands

```bash
python experiments/lookdev_area_spec/accuracy.py [--res 96] [--count 4096] [--key 35,25] [--dual]
python experiments/lookdev_area_spec/prefilter.py [--k 1.25] [--stride 4] [--presets Portrait,Dramatic]
python experiments/lookdev_area_spec/compare_images.py [--res 96] [--count 4096] [--out DIR] [--skip-cube]
xvfb-run -a python experiments/lookdev_area_spec/probe_reference_pc.py --help   # GL; on the reference PC see AD-049 §9
```

The table itself: `python tools/lookdev_ltc_fit.py` (about 5 min, writes `src/viewport/data/lookdev_ltc.npz`),
`python tools/lookdev_ltc_fit.py --check` (verifies the stored table against fresh fits of six cells).

## Results

AD-049 §5 (prefilter), §6 (accuracy, stop point), §7 (images). Container cost proxy (llvmpipe, SubD 1): LTC +14 %
framed / +27 % close CPU wall over the point path; the GPU gate is the reference-PC run.
