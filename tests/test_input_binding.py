"""Input-Mapping-Foundation: Tests für `mirai.interaction.input`/`bindings`.

Migriert aus `experiments/mirai_bastel_viewport_V1/tests/test_input_binding.py`
in den Produktions-Kontext (src/mirai). Prüft die Schicht Input → Binding →
Command des INPUT_COMMAND_TOOL_CONTRACT.md-Vertrags:

- Default-Bindings (inkl. M/R/S-Toolaktivierung, Undo/Redo, Display, Maus)
- geänderte Bindings (User-Overlay) und deren Rücknahme
- mehrere Bindings für dasselbe Command
- `command_for`-Auflösung (Modifier-Diskriminierung)
- Context-Verhalten (topology gewinnt; GLOBAL_CONTEXT-Fallback)
- Serialisierung/Dict-Roundtrip (keymap.json-Format)

Gate 6 (Input Config) ergänzt:

- validiertes Laden der externen `keymap.json` (Pflicht-`schemaVersion`,
  kontrollierter `KeymapConfigError` bei ungültiger Konfiguration)
- Override von Default-Bindings über gültiges JSON
- explizites Unbind über `command: null` (unterdrückt die Default-Auflösung)
- Duplikate im selben Context: der spätere Eintrag gewinnt
- schemaVersion als Bestandteil des Dict/JSON-Roundtrips

Läuft bewusst OHNE pyglet/Fenster/GPU.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import tests._bootstrap  # noqa: F401

from mirai.interaction import commands as cmd
from mirai.interaction.bindings import build_default_bindings, load_keymap_overrides
from mirai.interaction.input import (
    KEYMAP_SCHEMA_VERSION,
    KeymapConfigError,
    BindingSet,
    GLOBAL_CONTEXT,
    Input,
    KNIFE_CONTEXT,
    TOPOLOGY_CONTEXT,
)


def _key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


def _mouse(value: str, *modifiers: str) -> Input:
    return Input("mouse", value, frozenset(modifiers))


def _drag(value: str, *modifiers: str) -> Input:
    return Input("drag", value, frozenset(modifiers))


def _wheel(direction: str) -> Input:
    return Input("wheel", direction)


def _entry(context: str, kind: str, value, modifiers, command) -> dict:
    """Ein keymap.json-Bindungs-Eintrag im Gate-6-Format."""
    return {
        "context": context,
        "input": {"kind": kind, "value": value, "modifiers": modifiers},
        "command": command,
    }


def _keymap(*entries: dict) -> dict:
    """Ein keymap.json-Dokument mit gültiger schemaVersion."""
    return {"schemaVersion": KEYMAP_SCHEMA_VERSION, "bindings": list(entries)}


class DefaultBindingsTests(unittest.TestCase):
    def setUp(self):
        self.bs = build_default_bindings()

    def test_tool_activation_keys(self):
        self.assertEqual(self.bs.command_for(_key("w"), GLOBAL_CONTEXT), cmd.MOVE)
        self.assertEqual(self.bs.command_for(_key("e"), GLOBAL_CONTEXT), cmd.ROTATE)
        self.assertEqual(self.bs.command_for(_key("r"), GLOBAL_CONTEXT), cmd.SCALE)

    def test_history_keys(self):
        self.assertEqual(self.bs.command_for(_key("z", "ctrl"), GLOBAL_CONTEXT), cmd.UNDO)
        self.assertEqual(self.bs.command_for(_key("y", "ctrl"), GLOBAL_CONTEXT), cmd.REDO)

    def test_cancel_and_clear_keys(self):
        self.assertEqual(self.bs.command_for(_key("ESCAPE"), GLOBAL_CONTEXT), cmd.CANCEL)
        self.assertEqual(
            self.bs.command_for(_key("a", "alt"), GLOBAL_CONTEXT), cmd.CLEAR_SELECTION
        )

    def test_selection_mode_keys(self):
        self.assertEqual(self.bs.command_for(_key("1")), cmd.SET_VERTEX_MODE)
        self.assertEqual(self.bs.command_for(_key("2")), cmd.SET_EDGE_MODE)
        self.assertEqual(self.bs.command_for(_key("3")), cmd.SET_FACE_MODE)

    def test_legacy_mode_keys_v_and_f_are_unbound(self):
        # WP-06 B5b (E47): Artist Input Truth kennt nur 1/2/3; F ist für
        # navigation.frame_selection reserviert.
        for value in ("v", "f"):
            self.assertIsNone(self.bs.command_for(_key(value)))

    def test_display_keys(self):
        # WP-06 B5a (E42): Artist Input Truth — D statt O.
        self.assertEqual(self.bs.command_for(_key("d")), cmd.CYCLE_DISPLAY_MODE)
        # O is not a display key (moved to D in B5a). Since WP-SOFT-01 S2a it is bound -
        # to Soft Selection, never to anything display-related.
        display = {cmd.CYCLE_DISPLAY_MODE, cmd.TOGGLE_WIREFRAME_OVERLAY, cmd.SET_SHADED,
                   cmd.SET_FLAT_SHADED, cmd.SET_WIREFRAME}
        self.assertNotIn(self.bs.command_for(_key("o")), display)
        self.assertEqual(self.bs.command_for(_key("o")), cmd.SOFT_TOGGLE)
        self.assertEqual(
            self.bs.command_for(_key("d", "shift")), cmd.TOGGLE_WIREFRAME_OVERLAY
        )

    def test_mouse_bindings(self):
        # WP-06 B2: click = Selection-Modifier-Variante, RMB/MMB ungebunden (E8).
        self.assertEqual(self.bs.command_for(_mouse("LEFT")), cmd.SELECT)
        self.assertEqual(self.bs.command_for(_mouse("LEFT", "shift")), cmd.SELECT_ADD)
        self.assertEqual(self.bs.command_for(_mouse("LEFT", "ctrl")), cmd.SELECT_REMOVE)
        self.assertEqual(self.bs.command_for(_mouse("LEFT", "alt")), cmd.SELECT_TOGGLE)
        self.assertIsNone(self.bs.command_for(_mouse("RIGHT")))
        self.assertIsNone(self.bs.command_for(_mouse("MIDDLE")))
        self.assertEqual(self.bs.command_for(_wheel("UP")), cmd.ZOOM)
        self.assertEqual(self.bs.command_for(_wheel("DOWN")), cmd.ZOOM)

    def test_drag_bindings(self):
        # WP-06 B2 (A6, AD-019): Navigation per Artist Truth.
        self.assertEqual(self.bs.command_for(_drag("LEFT", "alt")), cmd.ORBIT)
        self.assertEqual(self.bs.command_for(_drag("LEFT", "alt", "shift")), cmd.PAN)
        # 2026-10-15 (Playground tools promoted, Manu): Box/Paint; the Ctrl+LMB-drag Tweak is
        # removed 2026-10-28 (Manu A3).
        self.assertEqual(self.bs.command_for(_drag("LEFT")), cmd.SELECT_DRAG)
        self.assertEqual(self.bs.command_for(_drag("LEFT", "shift")), cmd.SELECT_DRAG_ADD)
        self.assertEqual(self.bs.command_for(_drag("LEFT", "ctrl")), cmd.SELECT_DRAG_REMOVE)
        self.assertIsNone(self.bs.command_for(_drag("RIGHT")))
        self.assertIsNone(self.bs.command_for(_drag("MIDDLE")))

    def test_click_and_drag_on_same_button_are_separate_bindings(self):
        self.assertEqual(self.bs.command_for(_mouse("LEFT", "alt")), cmd.SELECT_TOGGLE)
        self.assertEqual(self.bs.command_for(_drag("LEFT", "alt")), cmd.ORBIT)

    def test_unbound_input_resolves_to_none(self):
        # X ist seit WP-06 B4 ConstrainAxisX; J seit 2026-11-15 Surface Slide; 0 ist unbelegt.
        self.assertIsNone(self.bs.command_for(_key("0")))


class BindingOverrideTests(unittest.TestCase):
    def test_user_override_shadows_default(self):
        bs = build_default_bindings()
        bs.bind(_key("g"), cmd.MOVE)
        self.assertEqual(bs.command_for(_key("g")), cmd.MOVE)

    def test_unbind_restores_default(self):
        bs = build_default_bindings()
        bs.bind(_key("g"), cmd.MOVE)
        self.assertTrue(bs.unbind(_key("g")))
        # The default comes back (G = Loop Slide since 2026-10-15).
        self.assertEqual(bs.command_for(_key("g")), cmd.LOOP_SLIDE)

    def test_multiple_bindings_for_same_command(self):
        bs = BindingSet()
        bs.set_default(_key("m"), cmd.MOVE)
        bs.set_default(_key("g"), cmd.MOVE)
        self.assertEqual(bs.command_for(_key("m")), cmd.MOVE)
        self.assertEqual(bs.command_for(_key("g")), cmd.MOVE)

    def test_modifier_discrimination(self):
        bs = build_default_bindings()
        # 'z' ohne Modifier ist die Z-Constraint (WP-06 B4), Shift+Z die
        # XY-Ebene, Strg+Z bleibt Undo.
        self.assertEqual(bs.command_for(_key("z")), cmd.CONSTRAIN_AXIS_Z)
        self.assertEqual(bs.command_for(_key("z", "shift")), cmd.CONSTRAIN_PLANE_XY)
        self.assertEqual(bs.command_for(_key("z", "ctrl")), cmd.UNDO)


class ContextResolutionTests(unittest.TestCase):
    def test_topology_context_has_no_defaults_left(self):
        # AD-013 addendum 2026-10-28: the dead Topology Lab keys L/R are gone; the context falls back
        # to GLOBAL like any other (L = light drag, R = Scale).
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("l"), TOPOLOGY_CONTEXT), cmd.LIGHT_DRAG)
        self.assertEqual(bs.command_for(_key("r"), TOPOLOGY_CONTEXT), cmd.SCALE)
        self.assertFalse([key for key in bs._defaults if key[0] == TOPOLOGY_CONTEXT])

    def test_a_specific_context_wins_over_global(self):
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("e"), KNIFE_CONTEXT), cmd.KNIFE_LIFT)
        self.assertEqual(bs.command_for(_key("e")), cmd.ROTATE)

    def test_collapse_is_global_shift_c_and_the_dead_k_is_gone(self):
        # WP Toolbox Gaps B1 (Manu 2026-10-23): Shift+C everywhere, plain C stays Connect.
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("c", "shift"), GLOBAL_CONTEXT), cmd.COLLAPSE)
        self.assertEqual(bs.command_for(_key("c", "shift"), TOPOLOGY_CONTEXT), cmd.COLLAPSE)
        self.assertEqual(bs.command_for(_key("c"), GLOBAL_CONTEXT), cmd.CONNECT)
        # C1: K is now the global World/Normal toggle, so the topology context falls back to it.
        self.assertEqual(bs.command_for(_key("k"), TOPOLOGY_CONTEXT), cmd.TOGGLE_TRANSFORM_SPACE)

    def test_global_fallback_in_topology_context(self):
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("1"), TOPOLOGY_CONTEXT), cmd.SET_VERTEX_MODE)
        self.assertEqual(bs.command_for(_key("z", "ctrl"), TOPOLOGY_CONTEXT), cmd.UNDO)

    def test_global_scale_is_not_topology_split(self):
        # Im default/global context ist 'r' Scale (WP-06 B6, AD-017: 's'/SplitEdge und das alte
        # 'c'/Connect im TOPOLOGY_CONTEXT haben keinen Default mehr — ersetzt durch das globale,
        # kontextuelle 'C'; seit 2026-10-28 auch 'r'/EdgeRing nicht mehr).
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("r"), GLOBAL_CONTEXT), cmd.SCALE)
        # 's' is no topology SplitEdge; since C2 the topology context falls back to the global Smooth.
        self.assertEqual(bs.command_for(_key("s"), TOPOLOGY_CONTEXT), cmd.SMOOTH)

    def test_global_connect_is_contextual_c(self):
        # WP-06 B6 (AD-017): 'c' ist global, nicht topology-spezifisch —
        # Split/Edge Connect/Vertex Connect je nach Selection-Kontext
        # (Application._connect_command), nicht durch die Bindings entschieden.
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("c"), GLOBAL_CONTEXT), cmd.CONNECT)
        self.assertEqual(bs.command_for(_key("c"), TOPOLOGY_CONTEXT), cmd.CONNECT)

    def test_global_extrude_is_t_and_the_legacy_alt_e_is_gone(self):
        # WP-06 B9 (E10): 't' is global (Artist Input Truth `topology.extrude`,
        # PROVISIONAL); the Topology-Lab Alt+E default is superseded and removed,
        # exactly like 's'/'c' in B6 (and 'l'/'r' on 2026-10-28).
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("t"), GLOBAL_CONTEXT), cmd.EXTRUDE)
        self.assertEqual(bs.command_for(_key("t"), TOPOLOGY_CONTEXT), cmd.EXTRUDE)
        self.assertIsNone(bs.command_for(_key("e", "alt"), GLOBAL_CONTEXT))
        self.assertIsNone(bs.command_for(_key("e", "alt"), TOPOLOGY_CONTEXT))
        # E (Rotate) is untouched by the removal of Alt+E.
        self.assertEqual(bs.command_for(_key("e"), GLOBAL_CONTEXT), cmd.ROTATE)


class SerializationTests(unittest.TestCase):
    def test_dict_roundtrip_preserves_user_bindings(self):
        bs = build_default_bindings()
        bs.bind(_key("g"), cmd.REDO, context=TOPOLOGY_CONTEXT)
        bs.bind(_mouse("MIDDLE", "shift"), cmd.ORBIT)
        data = bs.to_dict()
        restored = BindingSet.from_dict(data)
        merged = build_default_bindings()
        merged.add_overrides(restored)
        self.assertEqual(merged.command_for(_key("g"), TOPOLOGY_CONTEXT), cmd.REDO)
        self.assertEqual(merged.command_for(_mouse("MIDDLE", "shift")), cmd.ORBIT)
        # Defaults unverändert.
        self.assertEqual(merged.command_for(_key("l", "shift")), cmd.EDGE_LOOP)
        self.assertEqual(merged.command_for(_key("1")), cmd.SET_VERTEX_MODE)

    def test_json_roundtrip(self):
        bs = BindingSet()
        bs.bind(_key("g"), cmd.MOVE)
        restored = BindingSet.from_dict(json.loads(bs.to_json()))
        self.assertEqual(restored.command_for(_key("g")), cmd.MOVE)

    def test_load_keymap_overrides_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keymap.json"
            path.write_text(
                json.dumps(
                    {
                        "schemaVersion": KEYMAP_SCHEMA_VERSION,
                        "bindings": [
                            {
                                "input": {"kind": "key", "value": "g", "modifiers": []},
                                "command": cmd.MOVE,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            bs = build_default_bindings()
            load_keymap_overrides(bs, path)
            self.assertEqual(bs.command_for(_key("g")), cmd.MOVE)

    def test_missing_keymap_file_is_noop(self):
        bs = build_default_bindings()
        before = bs.command_for(_key("g"))
        load_keymap_overrides(bs, Path("does-not-exist.json"))
        self.assertEqual(bs.command_for(_key("g")), before)

    def test_schema_version_in_to_dict(self):
        bs = BindingSet()
        self.assertEqual(bs.to_dict()["schemaVersion"], KEYMAP_SCHEMA_VERSION)

    def test_schema_version_roundtrip(self):
        bs = BindingSet()
        bs.bind(_key("g"), cmd.MOVE)
        restored = BindingSet.from_dict(json.loads(bs.to_json()))
        self.assertEqual(restored.to_dict()["schemaVersion"], KEYMAP_SCHEMA_VERSION)

    def test_dict_roundtrip_preserves_explicit_unbind(self):
        bs = BindingSet()
        bs.bind(_key("m"), None)
        restored = BindingSet.from_dict(bs.to_dict())
        self.assertIsNone(restored.command_for(_key("m")))
        self.assertEqual(restored.to_dict()["bindings"][0]["command"], None)


class KeymapOverrideTests(unittest.TestCase):
    """Gate 6: gültige keymap.json-Konfiguration überschreibt Defaults."""

    def test_keymap_overrides_default_binding(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(GLOBAL_CONTEXT, "key", "w", [], cmd.SCALE))
        )
        bs.add_overrides(overlay)
        self.assertEqual(bs.command_for(_key("w")), cmd.SCALE)

    def test_keymap_override_keeps_other_defaults(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(GLOBAL_CONTEXT, "key", "w", [], cmd.SCALE))
        )
        bs.add_overrides(overlay)
        self.assertEqual(bs.command_for(_key("z", "ctrl")), cmd.UNDO)
        self.assertEqual(bs.command_for(_key("1")), cmd.SET_VERTEX_MODE)

    def test_keymap_override_via_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keymap.json"
            path.write_text(
                json.dumps(_keymap(_entry(GLOBAL_CONTEXT, "key", "w", [], cmd.SCALE))),
                encoding="utf-8",
            )
            bs = build_default_bindings()
            load_keymap_overrides(bs, path)
            self.assertEqual(bs.command_for(_key("w")), cmd.SCALE)

    def test_default_bindings_unchanged_without_config(self):
        # Bestehende Defaults funktionieren unverändert, wenn keine Config da ist.
        bs = build_default_bindings()
        self.assertEqual(bs.command_for(_key("w")), cmd.MOVE)
        self.assertEqual(bs.command_for(_key("l", "shift")), cmd.EDGE_LOOP)


class ExplicitUnbindTests(unittest.TestCase):
    """Gate 6: `command: null` ist ein explizites Unbind (unterdrückt Defaults)."""

    def test_null_command_unbinds_default_binding(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(GLOBAL_CONTEXT, "key", "w", [], None))
        )
        bs.add_overrides(overlay)
        self.assertIsNone(bs.command_for(_key("w")))

    def test_bind_none_has_same_semantics(self):
        bs = build_default_bindings()
        bs.bind(_key("w"), None)
        self.assertIsNone(bs.command_for(_key("w")))

    def test_unbind_does_not_affect_other_defaults(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(GLOBAL_CONTEXT, "key", "w", [], None))
        )
        bs.add_overrides(overlay)
        self.assertEqual(bs.command_for(_key("z", "ctrl")), cmd.UNDO)
        self.assertEqual(bs.command_for(_key("1")), cmd.SET_VERTEX_MODE)

    def test_unbind_is_scoped_to_context(self):
        # topology: r → null (überschreibt den EdgeRing-Default); global:
        # r → Scale bleibt erhalten.
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(TOPOLOGY_CONTEXT, "key", "r", [], None))
        )
        bs.add_overrides(overlay)
        self.assertIsNone(bs.command_for(_key("r"), TOPOLOGY_CONTEXT))
        self.assertEqual(bs.command_for(_key("r"), GLOBAL_CONTEXT), cmd.SCALE)

    def test_unbind_survives_json_roundtrip(self):
        bs = BindingSet()
        bs.bind(_key("w"), None)
        restored = BindingSet.from_dict(json.loads(bs.to_json()))
        self.assertIsNone(restored.command_for(_key("w")))


class KeymapValidationTests(unittest.TestCase):
    """Gate 6: ungültige Konfiguration wird an der I/O-Grenze abgelehnt."""

    @staticmethod
    def _load(data):
        return BindingSet.from_dict(data)

    def test_invalid_json_syntax_raises_controlled_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keymap.json"
            path.write_text("{ \"kaputt\"", encoding="utf-8")
            with self.assertRaises(KeymapConfigError):
                BindingSet.from_json_file(path)

    def test_missing_schema_version_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load({"bindings": []})

    def test_wrong_schema_version_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load({"schemaVersion": 2, "bindings": []})

    def test_non_integer_schema_version_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load({"schemaVersion": "1", "bindings": []})

    def test_top_level_must_be_object(self):
        with self.assertRaises(KeymapConfigError):
            self._load(["kein", "objekt"])

    def test_bindings_must_be_sequence(self):
        with self.assertRaises(KeymapConfigError):
            self._load(
                {"schemaVersion": KEYMAP_SCHEMA_VERSION, "bindings": "keine-liste"}
            )

    def test_binding_must_be_object(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap("kein-objekt"))

    def test_missing_input_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap({"command": cmd.MOVE}))

    def test_missing_command_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(
                _keymap({"input": {"kind": "key", "value": "g", "modifiers": []}})
            )

    def test_invalid_kind_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry(GLOBAL_CONTEXT, "gesture", "g", [], cmd.MOVE)))

    def test_drag_kind_loads(self):
        # AD-019: "drag" ist ein gültiger input.kind in keymap.json.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keymap.json"
            path.write_text(
                json.dumps(_keymap(_entry(GLOBAL_CONTEXT, "drag", "MIDDLE", [], cmd.PAN))),
                encoding="utf-8",
            )
            merged = load_keymap_overrides(build_default_bindings(), path)
        self.assertEqual(merged.command_for(_drag("MIDDLE")), cmd.PAN)
        self.assertIsNone(merged.command_for(_mouse("MIDDLE")))

    def test_invalid_modifier_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry(GLOBAL_CONTEXT, "key", "g", ["super"], cmd.MOVE)))

    def test_non_list_modifiers_raise(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry(GLOBAL_CONTEXT, "key", "g", "ctrl", cmd.MOVE)))

    def test_invalid_value_type_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry(GLOBAL_CONTEXT, "key", 42, [], cmd.MOVE)))

    def test_invalid_command_type_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry(GLOBAL_CONTEXT, "key", "g", [], 42)))

    def test_unknown_context_raises(self):
        with self.assertRaises(KeymapConfigError):
            self._load(_keymap(_entry("editor", "key", "g", [], cmd.MOVE)))


class KeymapContextTests(unittest.TestCase):
    """Gate 6: bestehende Context-Auflösung gilt auch für keymap-Overrides."""

    def test_topology_override_wins_over_global_default(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(TOPOLOGY_CONTEXT, "key", "1", [], cmd.CLEAR_SELECTION))
        )
        bs.add_overrides(overlay)
        self.assertEqual(
            bs.command_for(_key("1"), TOPOLOGY_CONTEXT), cmd.CLEAR_SELECTION
        )
        self.assertEqual(bs.command_for(_key("1"), GLOBAL_CONTEXT), cmd.SET_VERTEX_MODE)

    def test_global_override_applies_in_topology_via_fallback(self):
        bs = build_default_bindings()
        overlay = BindingSet.from_dict(
            _keymap(_entry(GLOBAL_CONTEXT, "key", "g", [], cmd.MOVE))
        )
        bs.add_overrides(overlay)
        self.assertEqual(bs.command_for(_key("g"), TOPOLOGY_CONTEXT), cmd.MOVE)


class KeymapDuplicateTests(unittest.TestCase):
    """Gate 6: späterer identischer Eintrag gewinnt; Contexts bleiben getrennt."""

    def test_later_duplicate_wins(self):
        bs = BindingSet.from_dict(
            _keymap(
                _entry(GLOBAL_CONTEXT, "key", "m", [], cmd.MOVE),
                _entry(GLOBAL_CONTEXT, "key", "m", [], cmd.SCALE),
            )
        )
        self.assertEqual(bs.command_for(_key("m")), cmd.SCALE)

    def test_later_duplicate_null_wins(self):
        bs = BindingSet.from_dict(
            _keymap(
                _entry(GLOBAL_CONTEXT, "key", "m", [], cmd.MOVE),
                _entry(GLOBAL_CONTEXT, "key", "m", [], None),
            )
        )
        self.assertIsNone(bs.command_for(_key("m")))

    def test_later_binding_after_null_wins(self):
        bs = BindingSet.from_dict(
            _keymap(
                _entry(GLOBAL_CONTEXT, "key", "m", [], None),
                _entry(GLOBAL_CONTEXT, "key", "m", [], cmd.MOVE),
            )
        )
        self.assertEqual(bs.command_for(_key("m")), cmd.MOVE)

    def test_same_key_in_different_contexts_is_not_an_error(self):
        bs = BindingSet.from_dict(
            _keymap(
                _entry(GLOBAL_CONTEXT, "key", "m", [], cmd.MOVE),
                _entry(TOPOLOGY_CONTEXT, "key", "m", [], cmd.SCALE),
            )
        )
        self.assertEqual(bs.command_for(_key("m"), GLOBAL_CONTEXT), cmd.MOVE)
        self.assertEqual(bs.command_for(_key("m"), TOPOLOGY_CONTEXT), cmd.SCALE)


if __name__ == "__main__":
    unittest.main()