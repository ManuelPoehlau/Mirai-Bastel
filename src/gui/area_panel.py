"""The work areas (AD-030 §16, `PROVISIONAL`): the area row in place of the chip row and the right zone's sections.

Every section draws a part of an existing panel (`bone_panel`, `morph_panel`, `eye_panel`, `likeness_panel` ...); this module
holds no document state and adds no command. The logic is `gui.area_model`. No keys.
"""

from __future__ import annotations

from mirai import head_controls

from . import area_model as am
from . import bone_model, brush_model, eye_model, face_map_model, face_steps, lookdev_model, paint_model, theme, weight_model
from . import key_diamond
from . import likeness_model as lm
from . import morph_model as mm
from . import timeline_model as tm
from .capture_model import latin1
from .eye_panel import draw_gaze
from .menus import ATTACH_ENTRIES, UV_CHECK_ENTRY, WELD_ENTRY, BRIDGE_LABEL, DETACH_LABEL

PIN_MAX_FRACTION = 0.5  # the pinned controls get at most this share of the zone; the rest scrolls inside
_HEAD_TIPS = {
    head_controls.YAW: "Nach links und rechts drehen (+ = im Bild nach rechts)",
    head_controls.PITCH: "Nach oben und unten (+ = nach oben)",
    head_controls.ROLL: "Zur Schulter neigen (+ = im Bild gegen den Uhrzeigersinn)",
}


class AreaPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.state = layer.areas
        self._pin_height = 160.0
        self._bone_state = None  # `bone_model.state` of this frame, read by the first section that needs it

    @property
    def _bones(self):
        if self._bone_state is None:
            self._bone_state = bone_model.state(self.app)
        return self._bone_state

    # -- rooms -------------------------------------------------------------------------------------------------------
    def open_rooms(self) -> list[str]:
        app = self.app
        flags = {"brush": app.brush_mode_open, "weight": app.weight_room_open, "face_map": app.face_map_open,
                 "performer": app.performer_open, "paint": app.paint_room_open, "eye_lab": app.eye_lab_open,
                 "lookdev": app.lookdev_open}
        return [k for k, on in flags.items() if on]

    def go(self, area: str) -> None:
        """A click on an area. Rooms and tools whose panel goes out of sight end first (each by its own close path); one that
        refuses keeps the area. Pose, selection, morph weights and the LookDev light stay."""
        app, st = self.app, self.state
        if area == st.area:
            return
        if app.bone_chain_active:
            app.end_bone_chain()
        if app.likeness_marks_tool is not None:
            app.end_likeness_marks()
        for room in am.rooms_to_close(area, self.open_rooms()):
            self.layer._close_entry(room)
        if am.rooms_to_close(area, self.open_rooms()):
            self.layer.last_note = app.status_message
            return
        st.area = area

    # -- the row -----------------------------------------------------------------------------------------------------
    def row(self) -> None:
        imgui, st, layer = self.imgui, self.state, self.layer
        for area in am.AREAS:
            on = st.area == area
            if on:
                imgui.push_style_color(imgui.Col_.button, imgui.ImVec4(*theme.CHIP_ON_RGBA))
            if imgui.button(am.AREA_LABELS[area]):
                self.go(area)
            if on:
                imgui.pop_style_color()
            layer._remember("area", area)
            imgui.same_line()
        imgui.dummy(imgui.ImVec2(12, 1))
        self._chip("Outliner", layer.open_panel, "outliner", lambda: setattr(layer, "open_panel", not layer.open_panel))
        self._chip("Zeitleiste", st.timeline_open, "timeline", st.toggle_timeline)
        self._chip("Properties", layer.zone.open, "properties", lambda: setattr(layer.zone, "open", not layer.zone.open))
        if self.app.lookdev_open and st.area != am.LOOKDEV:
            imgui.same_line()
            if imgui.small_button("LookDev-Licht aus"):
                self.app.close_lookdev()
            layer._remember("area_lookdev_off", 0)
        imgui.same_line()
        if imgui.small_button("Alte Anordnung"):
            layer.set_areas(False)
        layer._remember("area_mode", 0)

    def _chip(self, label: str, on: bool, key: str, action) -> None:
        self.imgui.same_line()
        if self.imgui.small_button(f"{label} {'[-]' if on else '[+]'}"):
            action()
        self.layer._remember("toggle", key)

    # -- the right zone ----------------------------------------------------------------------------------------------
    def draw(self) -> None:
        imgui, st, layer = self.imgui, self.state, self.layer
        self._bone_state = None
        imgui.text_colored(imgui.ImVec4(*theme.HEADING_RGBA), am.AREA_LABELS[st.area])
        imgui.same_line(imgui.get_window_width() - 36.0)
        if imgui.small_button("[-]##right"):
            layer.zone.open = False
        layer._remember("zone_fold", "right")
        imgui.separator()
        pinned = st.pinned_sections()
        if pinned:
            height = min(self._pin_height, imgui.get_content_region_avail().y * PIN_MAX_FRACTION)
            if imgui.begin_child("##area_pins", imgui.ImVec2(0, height), 0, layer._CHILD_FLAGS):
                for section in pinned:
                    self._section(section)
                self._pin_height = imgui.get_cursor_pos_y() + imgui.get_style().window_padding.y
            imgui.end_child()
            imgui.separator()
        area = st.area
        # the face workflow never scrolls sideways (Manu 2026-12-29): its texts wrap, `tests/test_gui_areas_window.py`
        # checks that its rows fit
        fits = area == am.ANIMATION
        flags = layer._CHILD_FLAGS & ~imgui.WindowFlags_.horizontal_scrollbar if fits else layer._CHILD_FLAGS
        if imgui.begin_child(f"##area_{area}", imgui.ImVec2(0, 0), 0, flags):
            if fits:
                imgui.push_text_wrap_pos(0.0)
            steps = face_steps.steps(self.app) if area == am.ANIMATION else {}
            if steps:
                self._next_step(steps)
            group = ""
            for section in st.sections():
                if section.group and section.group != group:
                    imgui.separator_text(section.group)
                elif group and not section.group:
                    imgui.separator()
                group = section.group
                self._section(section, steps.get(section.key))
            if fits:
                imgui.pop_text_wrap_pos()
        imgui.end_child()

    def _next_step(self, steps: dict) -> None:
        """One line on top of the face workflow: what to do next, and the button that shows where."""
        imgui, st, layer = self.imgui, self.state, self.layer
        key, text = face_steps.next_step(steps)
        imgui.text_wrapped(f"Als Nächstes: {text}")
        if key is None:
            return
        if imgui.small_button("Dorthin##step"):
            st.show(key)
        layer._remember("step_go", key)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Klappt den Schritt auf, in dem es weitergeht")

    def _section(self, section: am.Section, step=None) -> None:
        imgui, st, layer = self.imgui, self.state, self.layer
        imgui.push_id(f"area_{section.key}")
        if section.key in st.unfold:
            st.unfold.discard(section.key)
            imgui.set_next_item_open(True)
        else:
            imgui.set_next_item_open(section.open, imgui.Cond_.once)
        pinnable = section.key in am.PINNABLE
        flags = imgui.TreeNodeFlags_.allow_overlap if pinnable else 0
        title = f"{section.step}  {section.title}" if section.step else section.title
        right = imgui.get_cursor_pos_x() + imgui.get_content_region_avail().x
        opened = imgui.collapsing_header(title, flags)
        layer._remember("area_section", section.key)
        if st.scroll_to == section.key:
            st.scroll_to = None
            imgui.set_scroll_here_y(0.0)
        if step is not None:
            if imgui.is_item_hovered():
                imgui.set_tooltip(step.tip)
            imgui.same_line(right - imgui.calc_text_size(step.text).x - 8.0)
            imgui.text_colored(imgui.ImVec4(*step.rgba), step.text)
        if pinnable:
            label = "Lösen" if section.key in st.pinned else "Anheften"
            imgui.same_line(imgui.get_window_width() - 90.0)
            if imgui.small_button(label):
                st.toggle_pin(section.key)
            layer._remember("area_pin", section.key)
            if imgui.is_item_hovered():
                imgui.set_tooltip("Angeheftet bleibt dieser Abschnitt in jedem Bereich oben stehen")
        if opened:
            imgui.push_id("body")  # a button inside may carry the header's words („Gewichte malen“): a header opens no ID scope
            getattr(self, f"_{section.key}")()
            imgui.pop_id()
            imgui.spacing()
        imgui.pop_id()

    def _toggle_button(self, label: str | None, toggle, key: str) -> None:
        """The room's SPACE row as a button; None = not possible on this object."""
        imgui, layer = self.imgui, self.layer
        if label is None:
            imgui.text_disabled("Für dieses Objekt nicht verfügbar")
            return
        if imgui.button(label):
            toggle(self.app)
            layer.last_note = self.app.status_message
        layer._remember("area_room", key)

    # -- Modelling ---------------------------------------------------------------------------------------------------
    def _brush(self) -> None:
        if self.app.brush_mode_open:
            self.layer._entry("brush")
        else:
            self._toggle_button(brush_model.menu_label(self.app), brush_model.toggle, "brush")

    def _morph_shape(self) -> None:
        self.layer.morph.draw(rows="morph_weights" not in self.state.pinned, follow=False)

    def _photo(self) -> None:
        st = lm.state(self.app)
        if not st.has_camera:
            self.imgui.text_disabled("Erst unter „Kameras“ eine Kamera anlegen")
            return
        panel = self.layer.likeness
        panel._photo(st)
        panel._check(st)
        panel._marks(lm.marks_state(self.app))
        panel.draw_more()

    def _mesh(self) -> None:
        imgui, app, menus = self.imgui, self.app, self.layer.menus
        if menus is not None:
            for label, take_look in ATTACH_ENTRIES:
                if imgui.button(label):
                    menus.attach(take_look)
            for label, action in ((DETACH_LABEL, menus.detach), (WELD_ENTRY, menus.open_weld), (BRIDGE_LABEL, menus.bridge)):
                if imgui.button(label):
                    action()
                imgui.same_line()
            imgui.new_line()
        if app.scene.mesh.has_face_uvs() or app.uv_check_on:
            changed, _ = imgui.checkbox(UV_CHECK_ENTRY, app.uv_check_on)
            if changed:
                app.toggle_uv_check()

    def _goz(self) -> None:
        if self.layer.goz is None:
            self.imgui.text_disabled("GoZ ist hier nicht verfügbar")
        else:
            self.layer._entry("goz")

    # -- Rigging -----------------------------------------------------------------------------------------------------
    def _chain(self) -> None:
        self.layer.bone._chain(self._bones)

    def _bone(self) -> None:
        if self._bones.has_bones:
            self.layer.bone._bone(self._bones)
        else:
            self.imgui.text_disabled("Noch kein Knochen: „Kette starten“ und im Viewport klicken")

    def _lid_setup(self) -> None:
        if self._bones.lids is None:
            self.imgui.text_disabled("Braucht ein Auge und Knochen in der Szene")
        else:
            self.layer.bone.lid_setup(self._bones.lids)

    def _jaw_setup(self) -> None:
        if self._bones.jaw is None:
            self.imgui.text_disabled("Braucht Knochen in der Szene")
        else:
            self.layer.bone.jaw_setup(self._bones.jaw)

    def _follow(self) -> None:
        self.layer.morph.draw_follow()

    # -- Skinning ----------------------------------------------------------------------------------------------------
    def _weight(self) -> None:
        if self.app.weight_room_open:
            self.layer._entry("weight")
        else:
            self._toggle_button(weight_model.menu_label(self.app), weight_model.toggle, "weight")

    def _skin(self) -> None:
        self.layer.bone._skin(self._bones, room_button=False)

    # -- Animation (and pinned) --------------------------------------------------------------------------------------
    def _head(self) -> None:
        """The head's turn, nod and tilt (AD-053 §23.3): a diamond and a slider each."""
        imgui, app, layer = self.imgui, self.app, self.layer
        if app.head_bone() is None:
            imgui.text_disabled("Noch kein Kopf-Knochen: Rigging > Kiefer oder Lider einrichten")
            return
        if not app.head_ready():
            imgui.text_wrapped("Der Schädel hängt noch an keinem Knochen: beim Drehen würde das Gesicht reißen.")
            if imgui.button("Kopf vorbereiten"):
                app.prepare_head()
                layer.last_note = app.status_message
            layer._remember("head_prepare", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip("Gibt dem Kopf-Knochen die Gewichte, die noch kein anderer Knochen hat, zum Hals hin\n"
                                  "auslaufend, und hängt lose Teile wie die oberen Zähne an ihn. Danach unter Skinning\n"
                                  "nachmalbar. Strg+Z nimmt es zurück")
            return
        values, busy = app.head_values, app.jaw_value_blocker
        for axis in head_controls.AXES:
            imgui.push_id(f"head_{axis}")
            imgui.begin_disabled(busy is not None)
            channel = app.head_channel(axis)
            if key_diamond.draw(imgui, "hkey", app.animation_key_state(channel)):
                tm.channel_click(app, channel, imgui.get_io().key_shift)
                layer.last_note = app.status_message
            layer._remember("head_key", axis)
            imgui.same_line()
            imgui.set_next_item_width(160.0)
            limit = head_controls.MAX_DEGREES
            changed, value = imgui.slider_float(head_controls.LABELS[axis], values.get(axis), -limit, limit, "%.1f°",
                                                imgui.SliderFlags_.always_clamp)
            layer._remember("head_slider", axis)
            if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
                imgui.set_tooltip(latin1(busy) if busy else _HEAD_TIPS[axis])
            if changed:
                app.set_head_value(axis, value, quiet=True)
            if imgui.is_item_deactivated_after_edit():
                app.set_head_value(axis, app.head_values.get(axis))
                layer.last_note = app.status_message
            imgui.end_disabled()
            imgui.pop_id()
        imgui.begin_disabled(values.is_zero or busy is not None)
        if imgui.button("Kopf auf 0"):
            app.reset_head()
            layer.last_note = app.status_message
        imgui.end_disabled()
        layer._remember("head_zero", 0)

    def _jaw(self) -> None:
        if self._bones.jaw is None or not self._bones.jaw.jaws:
            self.imgui.text_disabled("Noch kein Kiefer: Rigging > „Kiefer einrichten“")
        else:
            self.layer.bone.jaw_values(self._bones.jaw)

    def _lids(self) -> None:
        if self._bones.lids is None or not self._bones.lids.eyes:
            self.imgui.text_disabled("Noch keine Lider: Rigging > „Lider einrichten“")
        else:
            self.layer.bone.lid_values(self._bones.lids)

    def _gaze(self) -> None:
        eye = self.layer.eye
        draw_gaze(self.imgui, self.app, eye_model.state(self.app), eye.PAD_SIZE, self.layer)

    def _morph_weights(self) -> None:
        self.layer.morph.draw_weights()

    def _face_map(self) -> None:
        if self.app.face_map_open:
            self.layer._entry("face_map")
        else:
            self._toggle_button(face_map_model.menu_label(self.app), face_map_model.toggle, "face_map")

    def _performer(self) -> None:
        if self.layer.performer is None:
            self.imgui.text_disabled("Darsteller ist hier nicht verfügbar")
        elif self.app.performer_open:
            self.layer._entry("performer")
        else:
            self.layer.performer.draw()  # closed: its open button

    def _capture(self) -> None:
        if self.layer.capture is None:
            self.imgui.text_disabled("Aufnahme ist hier nicht verfügbar")
        else:
            self.layer.capture.draw()  # AD-053 slice 3: no room, always drawn

    def _live(self) -> None:
        self.layer.live.draw()

    def _strain(self) -> None:
        self.layer.strain.draw()

    def _video(self) -> None:
        panel = self.layer.likeness
        if lm.state(self.app).has_camera:
            panel._video(lm.video_state(self.app))
        else:
            self.imgui.text_disabled("Video: erst unter „Kameras“ eine Kamera anlegen")
        panel._face_mesh(lm.face_mesh_state(self.app))

    # -- LookDev -----------------------------------------------------------------------------------------------------
    def _lookdev(self) -> None:
        self._toggle_button(lookdev_model.menu_label(self.app), lookdev_model.toggle, "lookdev")
        if self.app.lookdev_open:
            self.layer._entry("lookdev")

    def _eye_look(self) -> None:
        self.layer.eye.draw_look_part()
        if self.app.eye_lab_open:
            self.imgui.separator_text("Eye Lab")
            self.imgui.push_id("eye_lab")  # it has a „Pupille“ slider too
            self.layer._entry("eye_lab")
            self.imgui.pop_id()

    def _paint(self) -> None:
        if self.app.paint_room_open:
            self.layer._entry("paint")
        else:
            self._toggle_button(paint_model.menu_label(self.app), paint_model.toggle, "paint")

    def _lens(self) -> None:
        st = lm.state(self.app)
        if not st.has_camera:
            self.imgui.text_disabled("Erst unter „Kameras“ eine Kamera anlegen")
            return
        self.layer.likeness._lens(st)
        self.layer.likeness.draw_more()

    # -- everywhere --------------------------------------------------------------------------------------------------
    def _cameras(self) -> None:
        st = lm.state(self.app)
        self.layer.likeness._cameras(st)
        if st.has_camera:
            self.layer.likeness._view(st)
