# ARTools/mouse_magic.py
import os
import bpy

from PySide6 import QtWidgets, QtGui, QtCore
IS_PYSIDE2 = False

from . import main
from . import api
from .blender_host import selected_object_names, object_by_name, get_property, set_property
from .preferences import Prefs


def inject_events(ui, shapes):
    """
    Dynamically injects uncompiled Mouse, Keyboard, and Context Menu events 
    into the compiled UI and Shape classes to prevent Cython recursion crashes.
    """

    # =====================================================================
    # 1. UI MODULE EVENTS
    # =====================================================================

    def character_tab_show_tab_menu(self, pos):
        global_pos = QtGui.QCursor.pos()
        local_pos = self.sub_tabs.tabBar().mapFromGlobal(global_pos)
        idx = self.sub_tabs.tabBar().tabAt(local_pos)

        menu = Prefs.create_styled_menu(self)
        
        # --- 1. GLOBAL ACTION (Always Visible) ---
        add_act = menu.addAction("Add New Tab")
        
        # --- 2. SUB-TAB ACTIONS (Only visible if you actually clicked a tab) ---
        rename_act = delete_act = act_sel = act_cust = act_clear = None
        sub_tab = None
        
        if idx >= 0:
            rename_act = menu.addAction("Rename Tab")
            delete_act = menu.addAction("Delete Tab")
            menu.addSeparator()
            
            sub_tab = self.sub_tabs.widget(idx)
            current_ns = getattr(sub_tab, 'custom_namespace', '')
            title_act = menu.addAction(f"Current Namespace: {current_ns}" if current_ns else "Current Namespace: [None]")
            title_act.setEnabled(False) # Disabled, just for info
            
            act_sel = menu.addAction("➕ Set Selected Namespace")
            act_cust = menu.addAction("➕ Set Custom Namespace")
            act_clear = menu.addAction("➖ Clear Namespace (Use Absolute)")
            
        action = getattr(menu, "exec", menu.exec_)(global_pos)
        if not action: return
        
        def _process_action():
            if action == add_act:
                text, ok = QtWidgets.QInputDialog.getText(self, "New Tab", "Tab Name:")
                if ok and text:
                    new_tab = self.add_sub_tab(text)
                    self.sub_tabs.setCurrentWidget(new_tab)
                    
            elif action == rename_act and idx >= 0:
                old_name = getattr(sub_tab, "name", self.sub_tabs.tabText(idx))
                text, ok = QtWidgets.QInputDialog.getText(self, "Rename Tab", "New Name:", text=old_name)
                if ok and text:
                    sub_tab.name = text
                    self.sub_tabs.setTabText(idx, text) # NO NAMESPACE BRACKETS
                    
            elif action == delete_act and idx >= 0:
                self.sub_tabs.removeTab(idx)
            
            elif action == act_sel and sub_tab:
                from .blender_host import selected_object_names
                sel = selected_object_names()
                ns = ""

                for name in sel:
                    if ":" in name:
                        ns = name.rsplit(":", 1)[0]
                        break

                if ns:
                    sub_tab.custom_namespace = ns
                    if self.window(): self.window().namespace_changed.emit(ns)
                    print(f"Namespace set to: {ns}")
                else:
                    print("[ARTools] Selected object has no namespace.")
            
            elif action == act_cust and sub_tab:
                text, ok = QtWidgets.QInputDialog.getText(self, "Custom Namespace", "Enter Namespace:", text=getattr(sub_tab, "custom_namespace", ""))
                if ok:
                    ns = text.strip()
                    sub_tab.custom_namespace = ns
                    if self.window(): self.window().namespace_changed.emit(ns)
            
            elif action == act_clear and sub_tab:
                sub_tab.custom_namespace = ""
                if self.window(): self.window().namespace_changed.emit("")

        QtCore.QTimer.singleShot(10, _process_action)

    def picker_window_show_main_tab_menu(self, pos):
        menu = Prefs.create_styled_menu(self)

        open_act = None
        templates_act = None
        if self.main_tabs.count() == 0:
            open_act = menu.addAction("📂 Open...")
            templates_act = menu.addAction("🖼️ Templates Browser")
            menu.addSeparator()
        
        add_act = menu.addAction("➕ Add Character Tab")
        
        tab_bar = self.main_tabs.tabBar()
        mapped_pos = tab_bar.mapFrom(self.main_tabs, pos)
        idx = tab_bar.tabAt(mapped_pos)
        
        rename_act = delete_act = None
        if idx >= 0:
            menu.addSeparator()
            rename_act = menu.addAction("Rename Tab")
            delete_act = menu.addAction("Delete Tab")
            
        action = getattr(menu, "exec", menu.exec_)(self.main_tabs.mapToGlobal(pos))
        if not action: return
        
        def _process_action():
            if action == open_act:
                self.menu_action_requested.emit("open") 
            elif action == templates_act:
                self.menu_action_requested.emit("open_templates")
            elif action == add_act:
                text, ok = QtWidgets.QInputDialog.getText(self, "New Character", "Character Name:")
                if ok and text.strip():
                    char_tab = self.add_character_tab(text.strip(), "")
                    char_tab.add_sub_tab("Main")
            elif action == rename_act:
                text, ok = QtWidgets.QInputDialog.getText(self, "Rename Character", "New Name:", text=self.main_tabs.tabText(idx))
                if ok and text.strip():
                    self.main_tabs.setTabText(idx, text.strip())
                    self.main_tabs.widget(idx).name = text.strip()
                    self.menu_action_requested.emit("sync_title")
            elif action == delete_act:
                confirm = QtWidgets.QMessageBox.question(self, "Delete Character", "Delete this Character Tab and all its Sub-Tabs?", QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
                if confirm == QtWidgets.QMessageBox.Yes: self.main_tabs.removeTab(idx)
                
        QtCore.QTimer.singleShot(10, _process_action)

    def canvas_wheelEvent(self, event):
        self._suspend_screen_sync = True
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        self.scale(factor, factor)

        exclusive = getattr(self, "_exclusive_poly", None)
        if exclusive and hasattr(exclusive, "_calculate_rect"):
            exclusive._calculate_rect()
        
        self._suspend_screen_sync = False
        self.update_screen_items()
        event.accept()

    def canvas_mousePressEvent(self, event):
        if event.modifiers() == QtCore.Qt.AltModifier and event.button() in [QtCore.Qt.LeftButton, QtCore.Qt.RightButton]:
            self._is_alt_zooming = True
            self._zoom_start_pos = event.pos()
            self._zoom_anchor_pos = event.pos() 
            self.setCursor(QtCore.Qt.SizeBDiagCursor)
            event.accept()
            return
        
        if event.button() == QtCore.Qt.MiddleButton:
            self._is_panning = True
            self._pan_start_pos = event.pos()
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            event.accept()
            return

        if getattr(self, "_add_multi_mode", False) and event.button() == QtCore.Qt.LeftButton:
            self._add_multi_start = event.pos()
            self._add_multi_end = event.pos()
            event.accept()
            return

        exclusive = getattr(self, "_exclusive_poly", None)
        if exclusive:
            if event.button() == QtCore.Qt.RightButton:
                QtWidgets.QGraphicsView.mousePressEvent(self, event)
                return
                
            # Check if we clicked exactly on a point handle
            local_pos = exclusive.mapFromScene(self.mapToScene(event.pos()))
            clicked_handle = exclusive._get_handle_at(local_pos)
            
            if clicked_handle:
                # If we clicked a point, let the item drag it!
                QtWidgets.QGraphicsView.mousePressEvent(self, event)
            else:
                # If we clicked ANYTHING ELSE (empty space or polygon fill), ALWAYS start Rubber Band!
                self._rb_active = True
                self._rb_origin_scene = self.mapToScene(event.pos())
                self._rb_origin_vp = event.pos()
                self._rb_visual_rect = QtCore.QRectF(self._rb_origin_scene, self._rb_origin_scene)
                
                mods = event.modifiers()
                if not (mods & (QtCore.Qt.ShiftModifier | QtCore.Qt.ControlModifier)):
                    if hasattr(exclusive, "selected_points"): exclusive.selected_points.clear()
                    exclusive.update()
            
            event.accept()
            return

        is_edit = getattr(self, "is_edit_mode", False)
        
        if is_edit:
            self._undo_drag_pos = {itm.item_id: itm.pos() for itm in self.scene().items() if hasattr(itm, "item_id")}
        
        item = self.itemAt(event.pos())
        
        if item and getattr(item, "shape_name", "") in ["Image", "Line"]:
            win = self.window()
            if win and getattr(win, "bg_locked", False):
                item = None 
        
        is_shape = bool(item and hasattr(item, "shape_name"))
        
        mods = event.modifiers()
        is_shift = bool(mods & QtCore.Qt.ShiftModifier)
        is_ctrl = bool(mods & QtCore.Qt.ControlModifier)
        click_type = "left" if event.button() == QtCore.Qt.LeftButton else "right"

        if getattr(self, "_hier_mode", None) and is_shape and click_type == "left":
            self._hier_drag_source = item
            self._hier_drag_pos = self.mapToScene(event.pos())
            event.accept()
            return

        if is_shape:
            if is_edit:
                if click_type == "left":
                    if is_shift:
                        item.setSelected(True)
                        self._update_editor_ui()
                        event.accept()
                        return
                    elif is_ctrl:
                        item.setSelected(False)
                        self._update_editor_ui()
                        event.accept()
                        return
                    else:
                        if not item.isSelected():
                            self.scene().clearSelection()
                            item.setSelected(True)
                
                QtWidgets.QGraphicsView.mousePressEvent(self, event)
                self._update_editor_ui()
                return
            else:
                self.item_interacted.emit(item, click_type, mods)
                if click_type == "left":
                    self._pressed_item = item  
                    self._shape_press_pos = event.pos()
                    
                    if getattr(item, "shape_name", "") in ["Slider", "Pose", "Checkbox", "Dropdown"]:
                        item._visual_state = "press"
                        item.update()
                    
                    if getattr(item, "shape_name", "") in ["Slider", "Pose", "Checkbox", "Dropdown"]:
                        if item.shape_name == "Slider":
                            item.update_from_drag(self.mapToScene(event.pos()))
                            self.slider_moved.emit(item, item.value)
                            event.accept()
                            return
                        elif item.shape_name == "Pose":
                            scene_pt = self.mapToScene(event.pos())
                            item._drag_start_x = item.mapFromScene(scene_pt).x()
                            item._drag_pct = 0.0 
                            self.window().pose_drag_started.emit(item)
                            event.accept()
                            return
                        elif item.shape_name in ["Checkbox", "Dropdown"]:
                            event.accept()
                            return
                    else:
                        self._rb_active = True
                        self._rb_origin_scene = self.mapToScene(event.pos())
                        self._rb_origin_vp = event.pos()
                        self._rb_visual_rect = QtCore.QRectF(self._rb_origin_scene, self._rb_origin_scene)
                        self._pre_drag_sel = self.scene().selectedItems()
                        event.accept()
                        return
                
                elif click_type == "right":
                    event.accept()
                    return

        else:
            if click_type == "left":
                self._rb_active = True
                self._rb_origin_scene = self.mapToScene(event.pos())
                self._rb_origin_vp = event.pos()
                self._rb_visual_rect = QtCore.QRectF(self._rb_origin_scene, self._rb_origin_scene)
                self._pre_drag_sel = self.scene().selectedItems()
                
                if not (is_shift or is_ctrl):
                    self.scene().clearSelection()
                    if not is_edit:
                        self.item_selected.emit([], "replace") 
                        
                self.viewport().update()
                event.accept()
                return
            elif click_type == "right":
                event.accept()
                return

        QtWidgets.QGraphicsView.mousePressEvent(self, event)

    def canvas_keyPressEvent(self, event):
        from .preferences import PrefManager
        prefs = PrefManager()
        
        k = event.key()
        k_int = k.value if hasattr(k, "value") else int(k)
        mods = event.modifiers()
        mods_int = mods.value if hasattr(mods, "value") else int(mods)
        
        key_int = k_int | mods_int
        is_edit = getattr(self, "is_edit_mode", False)
        
        key_z_int = QtCore.Qt.Key_Z.value if hasattr(QtCore.Qt.Key_Z, "value") else int(QtCore.Qt.Key_Z)
        if is_edit and k_int == key_z_int and (mods & QtCore.Qt.ControlModifier):
            if (mods & QtCore.Qt.ShiftModifier):
                self.window().menu_action_requested.emit("redo")
            else:
                self.window().menu_action_requested.emit("undo")
            event.accept()
            return
        
        def match(key_name):
            seq = QtGui.QKeySequence(prefs.get(key_name))
            pressed_seq = QtGui.QKeySequence(key_int)
            return seq.matches(pressed_seq) == QtGui.QKeySequence.ExactMatch
        
        if match("hk_hier_add") and not event.isAutoRepeat():
            self._hier_mode = "add"
            self.setCursor(QtCore.Qt.CrossCursor)
            event.accept(); return
        
        if match("hk_hier_rem") and not event.isAutoRepeat():
            self._hier_mode = "rem"
            self.setCursor(QtCore.Qt.ForbiddenCursor)
            event.accept(); return
        
        if match("hk_prefs"):
            self.window().prefs_requested.emit()
            event.accept(); return
        
        if match("hk_pose"):
            self.window().btn_edit.setChecked(False)
            self.window()._on_edit_toggled(False)
            event.accept(); return
        
        if match("hk_edit"):
            self.window().btn_edit.setChecked(True)
            self.window()._on_edit_toggled(True)
            event.accept(); return
        
        if match("hk_animbar"):
            self.window().menu_action_requested.emit("open_anim_bar")
            event.accept(); return
        
        if match("hk_library"):
            self.window().menu_action_requested.emit("open_library")
            event.accept(); return
        
        if match("hk_editor"):
            is_edit = getattr(self, "is_edit_mode", False) or getattr(self.window(), "is_edit_mode", False)
            if is_edit:
                sel = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
                if sel: self.edit_shape_properties(sel)
            event.accept(); return

        if match("hk_focus"):
            # 1. Grab selection, or fallback to all visible shapes
            raw_targets = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
            if not raw_targets: 
                raw_targets = [
                    i for i in self.scene().items() 
                    if hasattr(i, "shape_name") 
                    and i.isVisible() 
                    and getattr(i, "shape_name", "") not in ["Image", "HierarchyLayer", "none"]
                ]
            
            # 2. CRITICAL FIX: Completely ignore ANY shape set to "Screen" mode!
            target_items = [i for i in raw_targets if getattr(i, "placement_mode", "world") != "screen"]

            if target_items:
                br = QtCore.QRectF()
                for i in target_items:
                    item_scene_rect = i.mapToScene(i.box_rect()).boundingRect()
                    br = item_scene_rect if br.isEmpty() else br.united(item_scene_rect)
                
                if not br.isNull():
                    # --- Reduced padding from 10% to 2% for a much tighter focus! ---
                    pad_x = max(br.width() * 0.02, 5.0) 
                    pad_y = max(br.height() * 0.02, 5.0)
                    self._suspend_screen_sync = True
                    self.fitInView(br.adjusted(-pad_x, -pad_y, pad_x, pad_y), QtCore.Qt.KeepAspectRatio)
                    self._suspend_screen_sync = False
                    self.update_screen_items()
            
            event.accept(); return
        
        if match("hk_reset"):
            self._suspend_screen_sync = True
            self.resetTransform()
            self.centerOn(0, 0)
            self._suspend_screen_sync = False
            self.update_screen_items()
            event.accept(); return
        
        if is_edit and event.key() == QtCore.Qt.Key_Delete:
            exclusive = getattr(self, "_exclusive_poly", None)
            if exclusive and getattr(exclusive, "is_editing_points", False):
                selected_pts = getattr(exclusive, "selected_points", set())
                if selected_pts:
                    outer_idxs = sorted([idx for is_in, idx in selected_pts if not is_in], reverse=True)
                    inner_idxs = sorted([idx for is_in, idx in selected_pts if is_in], reverse=True)
                    deleted = False

                    for idx in outer_idxs:
                        if len(exclusive.path_points) > 3 and 0 <= idx < len(exclusive.path_points):
                            exclusive.path_points.pop(idx)
                            deleted = True

                    for idx in inner_idxs:
                        if len(exclusive.inner_path_points) > 3 and 0 <= idx < len(exclusive.inner_path_points):
                            exclusive.inner_path_points.pop(idx)
                            deleted = True

                    if deleted:
                        exclusive.selected_points.clear()
                        exclusive.active_handle = None
                        exclusive.hovered_handle = None
                        exclusive._calculate_rect()
                        exclusive.update()
                        self.window().menu_action_requested.emit("push_undo")
                event.accept()
                return

            sel_items = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
            for t in sel_items: self.scene().removeItem(t)
            self._update_editor_ui()
            self.window().menu_action_requested.emit("push_undo")
            event.accept()
            return
        
        if is_edit and event.key() in (QtCore.Qt.Key_Left, QtCore.Qt.Key_Right, QtCore.Qt.Key_Up, QtCore.Qt.Key_Down):
            dx, dy = 0, 0
            step = 10 if event.modifiers() & QtCore.Qt.ShiftModifier else 1
            if event.key() == QtCore.Qt.Key_Left: dx = -step
            elif event.key() == QtCore.Qt.Key_Right: dx = step
            elif event.key() == QtCore.Qt.Key_Up: dy = -step
            elif event.key() == QtCore.Qt.Key_Down: dy = step
            
            exclusive = getattr(self, "_exclusive_poly", None)
            if exclusive and getattr(exclusive, "is_editing_points", False):
                selected_pts = getattr(exclusive, "selected_points", set())
                if selected_pts:
                    for is_inner, idx in selected_pts:
                        arr = exclusive.inner_path_points if is_inner else exclusive.path_points
                        pt = arr[idx]
                        pt["p"] = pt["p"] + QtCore.QPointF(dx, dy)
                    exclusive._calculate_rect()
                    exclusive.update()
                    self._arrow_nudged = True
                    event.accept()
                    return
            
            sel_items = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
            if sel_items:
                has_screen = False
                for item in sel_items:
                    if getattr(item, "placement_mode", "world") == "screen":
                        off = list(getattr(item, "screen_offset_px", [0.0, 0.0]))
                        item.screen_offset_px = [float(off[0]) + dx, float(off[1]) + dy]
                        has_screen = True
                    else:
                        item.setPos(item.x() + dx, item.y() + dy)
                        if hasattr(item, "prepareGeometryChange"): item.prepareGeometryChange()
                if has_screen:
                    self.update_screen_items()
                self._update_editor_ui()
                self._arrow_nudged = True
                event.accept() 
                return
        
        if is_edit and event.key() == QtCore.Qt.Key_C and (event.modifiers() & QtCore.Qt.ControlModifier):
            sel_items = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
            if sel_items: self.window().copy_requested.emit(sel_items)
            event.accept()
            return
            
        if is_edit and event.key() == QtCore.Qt.Key_V and (event.modifiers() & QtCore.Qt.ControlModifier):
            self.window().paste_requested.emit(self)
            event.accept()
            return
        
        QtWidgets.QGraphicsView.keyPressEvent(self, event)

    def canvas_keyReleaseEvent(self, event):
        if not event.isAutoRepeat():
            if getattr(self, "_hier_mode", None):
                self._hier_mode = None
                self.setCursor(QtCore.Qt.ArrowCursor)
            if getattr(self, "_arrow_nudged", False):
                self.window().menu_action_requested.emit("push_undo")
                self._arrow_nudged = False
        QtWidgets.QGraphicsView.keyReleaseEvent(self, event)

    def canvas_mouseMoveEvent(self, event):
        if getattr(self, "_hier_drag_source", None):
            self._hier_drag_pos = self.mapToScene(event.pos())
            self.viewport().update()
            event.accept()
            return

        if getattr(self, "_is_alt_zooming", False):
            self._suspend_screen_sync = True
            delta = event.pos() - self._zoom_start_pos
            import math
            factor = math.pow(1.005, delta.x() - delta.y())
            old_scene_pos = self.mapToScene(self._zoom_anchor_pos)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.NoAnchor)
            self.scale(factor, factor)
            new_scene_pos = self.mapToScene(self._zoom_anchor_pos)
            
            delta_scene = new_scene_pos - old_scene_pos
            self.translate(delta_scene.x(), delta_scene.y())
            
            self._zoom_start_pos = event.pos()

            exclusive = getattr(self, "_exclusive_poly", None)
            if exclusive and hasattr(exclusive, "_calculate_rect"):
                exclusive._calculate_rect()
            
            self._suspend_screen_sync = False
            self.update_screen_items()
            event.accept()
            return
        
        if getattr(self, "_is_panning", False):
            self._suspend_screen_sync = True
            delta = event.pos() - self._pan_start_pos
            h_bar = self.horizontalScrollBar()
            v_bar = self.verticalScrollBar()
            h_bar.setValue(h_bar.value() - delta.x())
            v_bar.setValue(v_bar.value() - delta.y())
            self._pan_start_pos = event.pos()
            self._suspend_screen_sync = False
            self.update_screen_items()
            event.accept()
            return
        
        if getattr(self, "_add_multi_start", None) is not None:
            self._add_multi_end = event.pos()
            self.viewport().update()
            event.accept()
            return

        if getattr(self, "_rb_active", False):
            origin_vp = getattr(self, "_rb_origin_vp", event.pos())
            if (event.pos() - origin_vp).manhattanLength() < 4:
                event.accept()
                return
            cur = self.mapToScene(event.pos())
            self._rb_visual_rect = QtCore.QRectF(self._rb_origin_scene, cur).normalized()
            self.viewport().update()
            event.accept()
            return
        
        is_edit = getattr(self, "is_edit_mode", False)
        if not is_edit and getattr(self, "_pressed_item", None):
            if self._pressed_item.shape_name == "Slider":
                self._pressed_item.update_from_drag(self.mapToScene(event.pos()))
                self.slider_moved.emit(self._pressed_item, self._pressed_item.value)
                window = self.window()
                if hasattr(window, "editor_panel_ui") and window.editor_panel_ui:
                    if window.editor_panel_ui.target_items == [self._pressed_item]:
                        window.editor_panel_ui.sl_val.blockSignals(True)
                        window.editor_panel_ui.sl_val.setValue(self._pressed_item.value)
                        window.editor_panel_ui.sl_val.blockSignals(False)
                event.accept()
                return
            elif self._pressed_item.shape_name == "Pose":
                pct = self._pressed_item.update_from_drag(self.mapToScene(event.pos()))
                self.window().pose_dragged.emit(self._pressed_item, pct)
                event.accept()
                return
        
        QtWidgets.QGraphicsView.mouseMoveEvent(self, event)

    def canvas_mouseReleaseEvent(self, event):
        if getattr(self, "_add_multi_start", None) is not None and event.button() == QtCore.Qt.LeftButton:
            start_scene = self.mapToScene(self._add_multi_start)
            end_scene = self.mapToScene(self._add_multi_end)
            
            ctrls = getattr(self, "_add_multi_ctrls", [])
            shape_type = getattr(self, "_add_multi_shape", "Rectangle")
            
            self._add_multi_mode = False
            self._add_multi_start = None
            self._add_multi_end = None
            self.setCursor(QtCore.Qt.ArrowCursor)
            self.viewport().update()
            
            if ctrls:
                
                ns_engine = getattr(api, "get_namespace", None)
                active_ns = ns_engine() if ns_engine else ""
                
                count = len(ctrls)
                dx = end_scene.x() - start_scene.x()
                dy = end_scene.y() - start_scene.y()
                
                new_items = []
                item_map = {}
                
                for i, ctrl in enumerate(ctrls):
                    if count > 1:
                        px = start_scene.x() + (dx * (i / float(count - 1)))
                        py = start_scene.y() + (dy * (i / float(count - 1)))
                    else:
                        px, py = start_scene.x(), start_scene.y()
                    
                    core_inst = main._app_instance.core if hasattr(main, "_app_instance") and main._app_instance else None
                    short_ctrl = core_inst.strip_namespace_for_save(ctrl, active_ns) if core_inst else ctrl
                    
                    data = {
                        "type": shape_type, "label": short_ctrl.split("_")[-1] if "_" in short_ctrl else short_ctrl, 
                        "pos": [px, py], "controls": [short_ctrl],
                        "width": 50 if shape_type == "Circle" else 60,
                        "height": 50 if shape_type == "Circle" else 30
                    }
                    
                    before = set(self.scene().items())
                    self.build_items_from_data([data])
                    after = set(self.scene().items())
                    diff = list(after - before)
                    if diff:
                        new_items.append(diff[0])
                        item_map[ctrl] = diff[0]
                
                # Intelligent internal hierarchy bridging
                for ctrl_name, item in item_map.items():
                    b_obj = object_by_name(ctrl_name)
                    if b_obj and b_obj.parent:
                        prefix = ctrl_name.rsplit(":", 1)[0] + ":" if ":" in ctrl_name else ""
                        cur_parent = prefix + b_obj.parent.name if hasattr(b_obj, "bone") else b_obj.parent.name
                        
                        while cur_parent:
                            if cur_parent in item_map:
                                p_item = item_map[cur_parent]
                                if p_item.item_id not in item.parent_links:
                                    item.parent_links.append(p_item.item_id)
                                if item.item_id not in p_item.child_links:
                                    p_item.child_links.append(item.item_id)
                                break
                            
                            p_obj = object_by_name(cur_parent)
                            if p_obj and p_obj.parent:
                                cur_parent = prefix + p_obj.parent.name if hasattr(p_obj, "bone") else p_obj.parent.name
                            else:
                                cur_parent = None
                                
                for item in new_items: item.update()
                self.scene().clearSelection()
                for item in new_items: item.setSelected(True)
                
                window = self.window()
                if hasattr(window, "editor_panel_ui") and window.editor_panel_ui:
                    window.editor_panel_ui.set_target_items(new_items)
                if hasattr(window, "menu_action_requested"):
                    window.menu_action_requested.emit("push_undo")
            
            event.accept()
            return

        is_edit = getattr(self, "is_edit_mode", False) or getattr(self.window(), "is_edit_mode", False)
        
        if is_edit and getattr(self, "_undo_drag_pos", None):
            moved = False
            for itm in self.scene().items():
                if hasattr(itm, "item_id") and itm.item_id in self._undo_drag_pos:
                    if itm.pos() != self._undo_drag_pos[itm.item_id]:
                        moved = True
                        if getattr(itm, "placement_mode", "world") == "screen" and hasattr(self, "sync_screen_item_offset"):
                            self.sync_screen_item_offset(itm)
            if moved:
                self.window().menu_action_requested.emit("push_undo")
            self._undo_drag_pos = None
        
        if getattr(self, "_hier_drag_source", None):
            target_item = self.itemAt(event.pos())
            if target_item and getattr(target_item, "shape_name", "") == "Image":
                win = self.window()
                if win and getattr(win, "bg_locked", False): target_item = None 
                
            if target_item and hasattr(target_item, "shape_name") and target_item != self._hier_drag_source:
                source = self._hier_drag_source
                mode = getattr(self, "_hier_mode", "add")
                
                if mode == "add":
                    if target_item.item_id not in source.child_links: source.child_links.append(target_item.item_id)
                    if source.item_id not in target_item.parent_links: target_item.parent_links.append(source.item_id)
                elif mode == "rem":
                    if target_item.item_id in source.child_links: source.child_links.remove(target_item.item_id)
                    if source.item_id in target_item.parent_links: target_item.parent_links.remove(source.item_id)
                
                self._update_editor_ui() 
                self.window().menu_action_requested.emit("push_undo")
                
            self._hier_drag_source = None
            self._hier_drag_pos = None
            self.viewport().update()
            event.accept()
            return

        if getattr(self, "_is_alt_zooming", False):
            self._is_alt_zooming = False
            self.setCursor(QtCore.Qt.ArrowCursor)
            if event.button() == QtCore.Qt.RightButton:
                self._ignore_next_context_menu = True
            event.accept()
            return

        if event.button() == QtCore.Qt.MiddleButton:
            self._is_panning = False
            self.setCursor(QtCore.Qt.ArrowCursor)
            event.accept()
            return

        mods = event.modifiers()
        is_shift = bool(mods & QtCore.Qt.ShiftModifier)
        is_ctrl = bool(mods & QtCore.Qt.ControlModifier)
        is_alt = bool(mods & QtCore.Qt.AltModifier)

        if not is_edit and getattr(self, "_pressed_item", None):
            item = self._pressed_item
            item._visual_state = "hover" if item.isUnderMouse() else "normal"
            item.update()
            
            dist = (event.pos() - getattr(self, "_shape_press_pos", event.pos())).manhattanLength()
            is_pure_click = dist < 5
            
            if is_pure_click:
                self._rb_active = False 
                is_selectable = getattr(item, "selectable_pose", True)
                
                if is_selectable and item.shape_name not in ["Pose", "Slider", "Checkbox", "Dropdown"]:
                    if is_shift: mode = "add"
                    elif is_ctrl: mode = "deselect"
                    elif is_alt: mode = "mirror"
                    else: mode = "replace"
                    self.item_selected.emit(item.controls, mode)

                elif item.shape_name == "Pose":
                    if is_selectable:
                        self.window().pose_dragged.emit(item, 1.0)
                    item._drag_pct = None
                    self.window().pose_drag_ended.emit(item)
                
                elif item.shape_name == "Checkbox":
                    if is_selectable:
                        item.is_checked = not getattr(item, "is_checked", False)
                    item.update()
                    self.window().checkbox_toggled.emit(item)
                    self.window().menu_action_requested.emit("smart_sync")
                    
                    state_key = "ON" if item.is_checked else "OFF"
                    cmd = item.cb_data.get(state_key, {}).get("command", "")
                    cmd_type = item.cb_data.get(state_key, {}).get("cmd_type", "python")
                    if cmd:
                        if cmd_type == "mel":
                            print(f"[ARTools] MEL scripts are not supported in Blender. Checkbox [{state_key}] bypassed.")
                        else:
                            env = globals().copy()
                            env["bpy"] = bpy
                            exec(cmd, env)
                    
                    self.window().menu_action_requested.emit("smart_sync")
                
                if hasattr(item, "scripts") and item.scripts:
                    for scr in item.scripts:
                        if scr.get("trigger") == "Left Click (Action)":
                            self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"))
                    
                    left_menus = [s for s in item.scripts if s.get("trigger") == "Left Click (Menu)"]
                    if left_menus:
                        
                        current_ns = api.get_namespace()
                        core_inst = main._app_instance.core if hasattr(main, "_app_instance") and main._app_instance else None
                        
                        l_menu = Prefs.create_styled_menu(self)
                        custom_acts = {}
                        for scr in left_menus:
                            if scr.get("is_separator"):
                                l_menu.addSeparator()
                            else:
                                act = l_menu.addAction(scr.get("label", "Script"))
                                if scr.get("is_checkable"):
                                    act.setCheckable(True)
                                    linked_attr = scr.get("linked_attr", "").strip()
                                    is_checked = False
                                    read_success = False
                                    plug_cache = ""
                                    
                                    if linked_attr:
                                        node_attr = ""
                                        if getattr(item, "controls", []) and core_inst:
                                            resolved = core_inst.resolve_control_names(item.controls, current_ns)
                                            if resolved:
                                                clean_attr = linked_attr.split(".")[-1] if "." in linked_attr else linked_attr
                                                node_attr = f"{resolved[0]}.{clean_attr}"
                                        else:
                                            if current_ns and ":" not in linked_attr:
                                                if "." in linked_attr:
                                                    parts = linked_attr.split(".", 1)
                                                    node_attr = f"{current_ns}:{parts[0]}.{parts[1]}"
                                                else:
                                                    node_attr = f"{current_ns}:{linked_attr}"
                                            else:
                                                node_attr = linked_attr
                                                
                                        if node_attr and "." in node_attr:
                                            node_name, attr_name = node_attr.split(".", 1)
                                            b_obj = object_by_name(node_name)
                                            if b_obj:
                                                val = get_property(b_obj, attr_name, None)
                                                if val is not None:
                                                    is_checked = bool(val)
                                                    read_success = True
                                                    plug_cache = node_attr
                                            
                                    if not read_success:
                                        cache = getattr(self, "_menu_check_states", {})
                                        is_checked = cache.get(scr.get("label"), False)
                                        
                                    act.setChecked(is_checked)
                                    scr["_resolved_plug"] = plug_cache
                                    
                                custom_acts[act] = scr
                        
                        def _show_left_menu():
                            sel_act = getattr(l_menu, "exec", l_menu.exec_)(QtGui.QCursor.pos())
                            if sel_act in custom_acts:
                                scr = custom_acts[sel_act]
                                is_checked = False
                                if scr.get("is_checkable"):
                                    if not hasattr(self, "_menu_check_states"): self._menu_check_states = {}
                                    is_checked = sel_act.isChecked()
                                    self._menu_check_states[scr.get("label")] = is_checked
                                    
                                    plug = scr.get("_resolved_plug", "")
                                    if plug and "." in plug:
                                        
                                        node_name, attr_name = plug.split(".", 1)
                                        b_obj = object_by_name(node_name)
                                        if b_obj:
                                            autokey = bpy.context.scene.tool_settings.use_keyframe_insert_auto
                                            
                                            is_animated = False
                                            anim_host = b_obj.id_data if hasattr(b_obj, "id_data") else b_obj
                                            if getattr(anim_host, "animation_data", None) and getattr(anim_host.animation_data, "action", None):
                                                is_animated = True
                                                
                                            if autokey:
                                                bpy.context.scene.tool_settings.use_keyframe_insert_auto = False
                                                
                                            set_property(b_obj, attr_name, is_checked, keyframe=False)
                                            
                                            if autokey:
                                                if is_animated:
                                                    set_property(b_obj, attr_name, is_checked, keyframe=True)
                                                bpy.context.scene.tool_settings.use_keyframe_insert_auto = True
                                                
                                            for window in bpy.context.window_manager.windows:
                                                for area in window.screen.areas:
                                                    if area.type == 'VIEW_3D':
                                                        with bpy.context.temp_override(window=window, area=area):
                                                            bpy.ops.ed.undo_push(message="ARTools_MenuToggle")
                                                        break
                                        
                                self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"), is_checked)
                        
                        QtCore.QTimer.singleShot(10, _show_left_menu)
                
                self._pressed_item = None
                event.accept()
                return
            else:
                if item.shape_name == "Pose":
                    item._drag_pct = None
                    self.window().pose_drag_ended.emit(item)
                    self._pressed_item = None
                    event.accept()
                    return
                elif item.shape_name in ["Slider", "Checkbox", "Dropdown"]:
                    self._pressed_item = None
                    event.accept()
                    return
                else:
                    self._pressed_item = None

        if getattr(self, "_rb_active", False):
            self._rb_active = False
            origin_vp = getattr(self, "_rb_origin_vp", event.pos())
            is_click = (event.pos() - origin_vp).manhattanLength() < 5
            
            exclusive = getattr(self, "_exclusive_poly", None)
            if not is_click and exclusive and exclusive.is_editing_points:
                rect = self._rb_visual_rect
                if not (is_shift or is_ctrl): exclusive.selected_points.clear()
                
                def _check_pts(is_inner, pts):
                    for i, pt in enumerate(pts):
                        if rect.contains(exclusive.mapToScene(pt["p"])):
                            t = (is_inner, i)
                            if is_ctrl and t in exclusive.selected_points: exclusive.selected_points.remove(t)
                            else: exclusive.selected_points.add(t)
                            
                _check_pts(False, exclusive.path_points)
                if getattr(exclusive, "has_hole", False) and getattr(exclusive, "hole_separate", False):
                    _check_pts(True, getattr(exclusive, "inner_path_points", []))
                        
                exclusive.update()
                self._rb_visual_rect = QtCore.QRectF()
                self.viewport().update()
                event.accept()
                return

            if is_click and not is_edit:
                canvas_scripts = getattr(self, "canvas_scripts", [])
                if canvas_scripts:
                    for scr in canvas_scripts:
                        if scr.get("trigger") == "Left Click (Action)":
                            self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"))
                    
                    left_menus = [s for s in canvas_scripts if s.get("trigger") == "Left Click (Menu)"]
                    if left_menus:
                        
                        current_ns = api.get_namespace()
                        
                        l_menu = Prefs.create_styled_menu(self)
                        custom_acts = {}
                        for scr in left_menus:
                            if scr.get("is_separator"):
                                l_menu.addSeparator()
                            else:
                                act = l_menu.addAction(scr.get("label", "Script"))
                                if scr.get("is_checkable"):
                                    act.setCheckable(True)
                                    linked_attr = scr.get("linked_attr", "").strip()
                                    is_checked = False
                                    read_success = False
                                    plug_cache = ""
                                    
                                    if linked_attr:
                                        node_attr = ""
                                        if current_ns and ":" not in linked_attr:
                                            if "." in linked_attr:
                                                parts = linked_attr.split(".", 1)
                                                node_attr = f"{current_ns}:{parts[0]}.{parts[1]}"
                                            else:
                                                node_attr = f"{current_ns}:{linked_attr}"
                                        else:
                                            node_attr = linked_attr
                                            
                                        if node_attr and "." in node_attr:
                                            node_name, attr_name = node_attr.split(".", 1)
                                            b_obj = object_by_name(node_name)
                                            if b_obj:
                                                val = get_property(b_obj, attr_name, None)
                                                if val is not None:
                                                    is_checked = bool(val)
                                                    read_success = True
                                                    plug_cache = node_attr
                                            
                                    if not read_success:
                                        cache = getattr(self, "_menu_check_states", {})
                                        is_checked = cache.get(scr.get("label"), False)
                                        
                                    act.setChecked(is_checked)
                                    scr["_resolved_plug"] = plug_cache
                                    
                                custom_acts[act] = scr

                        def _show_left_menu():
                            sel_act = getattr(l_menu, "exec", l_menu.exec_)(QtGui.QCursor.pos())
                            if sel_act in custom_acts:
                                scr = custom_acts[sel_act]
                                is_checked = False
                                if scr.get("is_checkable"):
                                    if not hasattr(item, "_menu_check_states"): item._menu_check_states = {}
                                    is_checked = sel_act.isChecked()
                                    item._menu_check_states[scr.get("label")] = is_checked
                                    
                                    plug = scr.get("_resolved_plug", "")
                                    if plug and "." in plug:
                                        
                                        node_name, attr_name = plug.split(".", 1)
                                        b_obj = object_by_name(node_name)
                                        if b_obj:
                                            autokey = bpy.context.scene.tool_settings.use_keyframe_insert_auto
                                            
                                            is_animated = False
                                            anim_host = b_obj.id_data if hasattr(b_obj, "id_data") else b_obj
                                            if getattr(anim_host, "animation_data", None) and getattr(anim_host.animation_data, "action", None):
                                                is_animated = True
                                                
                                            if autokey:
                                                bpy.context.scene.tool_settings.use_keyframe_insert_auto = False
                                                
                                            set_property(b_obj, attr_name, is_checked, keyframe=False)
                                            
                                            if autokey:
                                                if is_animated:
                                                    set_property(b_obj, attr_name, is_checked, keyframe=True)
                                                bpy.context.scene.tool_settings.use_keyframe_insert_auto = True
                                                
                                            for window in bpy.context.window_manager.windows:
                                                for area in window.screen.areas:
                                                    if area.type == 'VIEW_3D':
                                                        with bpy.context.temp_override(window=window, area=area):
                                                            bpy.ops.ed.undo_push(message="ARTools_MenuToggle")
                                                        break
                                
                                self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"), is_checked)
                        
                        QtCore.QTimer.singleShot(10, _show_left_menu)
                
                if not (is_shift or is_ctrl):
                    self.scene().clearSelection()
                    self.item_selected.emit([], "replace")
            else:
                vp_rect = QtCore.QRect(origin_vp, event.pos()).normalized()
                items_in_band = self.items(vp_rect, QtCore.Qt.IntersectsItemShape)

                if not is_edit:
                    rubber_sel = set(i for i in items_in_band if hasattr(i, "shape_name") and i.shape_name not in ["Image", "Text", "Pose", "Checkbox", "Slider", "Dropdown"] and getattr(i, "selectable_pose", True))
                    band_controls = []
                    for it in rubber_sel:
                        band_controls.extend(getattr(it, "controls", []))
                        
                    if is_shift: mode = "add"
                    elif is_ctrl: mode = "deselect"
                    elif is_alt: mode = "mirror"
                    else: mode = "replace"
                    
                    self.item_selected.emit(band_controls, mode)
                else:
                    rubber_sel = set(i for i in items_in_band if hasattr(i, "shape_name"))
                    pre_sel = set(i for i in getattr(self, "_pre_drag_sel", []) if hasattr(i, "shape_name"))

                    if is_shift:
                        final_sel = pre_sel.union(rubber_sel)
                    elif is_ctrl:
                        final_sel = pre_sel - rubber_sel
                    else:
                        final_sel = rubber_sel

                    self.scene().clearSelection()
                    for it in final_sel:
                        it.setSelected(True)

                    window = self.window()
                    if hasattr(window, "editor_panel_ui") and window.editor_panel_ui:
                        sel_shapes = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
                        window.editor_panel_ui.set_target_items(sel_shapes)

                if not is_edit:
                    window = self.window()
                    if hasattr(window, "editor_panel_ui") and window.editor_panel_ui:
                        sel_shapes = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
                        window.editor_panel_ui.set_target_items(sel_shapes)

            self._rb_visual_rect = QtCore.QRectF()
            self.viewport().update()
            event.accept()
            return

        QtWidgets.QGraphicsView.mouseReleaseEvent(self, event)

    def canvas_mouseDoubleClickEvent(self, event):
        is_edit = getattr(self, "is_edit_mode", False)
        item = self.itemAt(event.pos())
        
        if item and hasattr(item, "shape_name") and not is_edit:
            if not getattr(item, "selectable_pose", True):
                event.accept()
                return
            all_shapes = {i.item_id: i for i in self.scene().items() if hasattr(i, "item_id")}
            to_select = set([item])
            
            def get_children(shape):
                for cid in getattr(shape, "child_links", []):
                    child = all_shapes.get(cid)
                    if child and child not in to_select:
                        to_select.add(child)
                        get_children(child)
                        
            get_children(item)
            
            mods = event.modifiers()
            is_shift = bool(mods & QtCore.Qt.ShiftModifier)
            is_ctrl = bool(mods & QtCore.Qt.ControlModifier)
            is_alt = bool(mods & QtCore.Qt.AltModifier)
            
            hier_controls = []
            for s in to_select:
                hier_controls.extend(getattr(s, "controls", []))
                
            if is_shift: mode = "add"
            elif is_ctrl: mode = "deselect"
            elif is_alt: mode = "mirror"
            else: mode = "replace"
            
            self.item_selected.emit(hier_controls, mode)
            event.accept()
            return
        
        QtWidgets.QGraphicsView.mouseDoubleClickEvent(self, event)

    def canvas_contextMenuEvent(self, event):
        if getattr(self, "_ignore_next_context_menu", False):
            self._ignore_next_context_menu = False
            event.accept()
            return
            
        if event.modifiers() & QtCore.Qt.AltModifier:
            event.accept()
            return

        menu = Prefs.create_styled_menu(self)
        
        item = self.itemAt(event.pos())
        
        if item and getattr(item, "shape_name", "") in ["Image", "Line"]:
            win = self.window()
            if win and getattr(win, "bg_locked", False):
                item = None 

        exclusive = getattr(self, "_exclusive_poly", None)
        if exclusive:
            item = exclusive
            
        self._custom_scr_acts = {}

        script_list = item.scripts if item and hasattr(item, "scripts") else getattr(self, "canvas_scripts", [])

        if script_list:
            right_actions = [s for s in script_list if s.get("trigger") == "Right Click (Action)"]
            if right_actions:
                for scr in right_actions:
                    self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"))
                event.accept()
                return 
            
            right_menus = [s for s in script_list if s.get("trigger") == "Right Click (Menu)"]
            if right_menus:
                
                current_ns = api.get_namespace()
                core_inst = main._app_instance.core if hasattr(main, "_app_instance") and main._app_instance else None
                
                for scr in right_menus:
                    if scr.get("is_separator"):
                        menu.addSeparator()
                    else:
                        act = menu.addAction(scr.get("label", "Script"))
                        if scr.get("is_checkable"):
                            act.setCheckable(True)
                            
                            linked_attr = scr.get("linked_attr", "").strip()
                            is_checked = False
                            read_success = False
                            plug_cache = ""
                            
                            if linked_attr:
                                node_attr = ""
                                if item and getattr(item, "controls", []) and core_inst:
                                    resolved = core_inst.resolve_control_names(item.controls, current_ns)
                                    if resolved:
                                        clean_attr = linked_attr.split(".")[-1] if "." in linked_attr else linked_attr
                                        node_attr = f"{resolved[0]}.{clean_attr}"
                                else:
                                    if current_ns and ":" not in linked_attr:
                                        if "." in linked_attr:
                                            parts = linked_attr.split(".", 1)
                                            node_attr = f"{current_ns}:{parts[0]}.{parts[1]}"
                                        else:
                                            node_attr = f"{current_ns}:{linked_attr}"
                                    else:
                                        node_attr = linked_attr
                                        
                                if node_attr and "." in node_attr:
                                    node_name, attr_name = node_attr.split(".", 1)
                                    b_obj = object_by_name(node_name)
                                    if b_obj:
                                        val = get_property(b_obj, attr_name, None)
                                        if val is not None:
                                            is_checked = bool(val)
                                            read_success = True
                                            plug_cache = node_attr
                            
                            if not read_success:
                                cache = getattr(self, "_menu_check_states", {})
                                is_checked = cache.get(scr.get("label"), False)
                            
                            act.setChecked(is_checked)
                            scr["_resolved_plug"] = plug_cache
                        
                        self._custom_scr_acts[act] = scr
                menu.addSeparator()
        
        is_edit = getattr(self, "is_edit_mode", False)
        
        selected_items = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
        targets = [item] if item and hasattr(item, "shape_name") else []
        
        def _add_sub_menu(parent_menu, title):
            sub = Prefs.create_styled_menu(self)
            sub.setTitle(title)
            parent_menu.addMenu(sub)
            return sub

        action_add_ctrl = action_rep_ctrl = None
        act_add_attr = act_rep_attr = act_clr_attr = None
        act_pose_sel_ctrl = None 
        act_pose_set = act_pose_upd = act_pose_add_attr = act_pose_rem_attr = act_pose_cap = act_pose_load = None
        act_pt_left = act_pt_right = act_pt_top = act_pt_bottom = act_pt_cx = act_pt_cy = None

        allow_standard_menu = True
        if not is_edit and targets:
            if not all(getattr(t, "selectable_pose", True) for t in targets):
                allow_standard_menu = False

        if targets and allow_standard_menu:
            if all(t.shape_name in ["Slider", "Dropdown"] for t in targets):
                act_add_attr = menu.addAction("➕ Add Attribute")
                act_rep_attr = menu.addAction("🔄 Replace Attribute")
                act_clr_attr = menu.addAction("❌ Clear")
            elif all(t.shape_name == "Pose" for t in targets):
                act_pose_sel_ctrl = menu.addAction("🎯 Select Controls")
                if len(targets) == 1:
                    menu.addSeparator()
                    act_pose_set = menu.addAction("📸 Set Pose (Merge Selection)")
                    act_pose_upd = menu.addAction("🔄 Update Pose (Replace All)")
                    act_pose_add_attr = menu.addAction("➕ Add Selected Attributes")
                    act_pose_rem_attr = menu.addAction("➖ Remove Selected Attributes")
                    menu.addSeparator()
                    act_pose_cap = menu.addAction("🖥️ Capture Image")
                    act_pose_load = menu.addAction("📂 Load Image")
            elif all(t.shape_name == "Checkbox" for t in targets):
                pass
            else:
                action_add_ctrl = menu.addAction("➕ Add Selection")
                action_rep_ctrl = menu.addAction("🔄 Replace Selection")
            menu.addSeparator()

        align_actions = {}
        action_edit = action_front = action_back = action_delete = action_load = None
        add_actions = {}
        act_toggle_grid = act_color_grid = act_bg_color = None
        act_poly_edit = act_poly_hole = act_poly_add = act_poly_rem = act_poly_smth = None
        act_mir_lr = act_mir_ud = act_mir_cp_lr = act_mir_cp_ud = act_mir_canvas = None

        if is_edit:
            if len(selected_items) > 1:
                align_menu = _add_sub_menu(menu, "Align Selected")
                align_actions["left"] = align_menu.addAction("Align Left")
                align_actions["center_x"] = align_menu.addAction("Align Center X")
                align_actions["right"] = align_menu.addAction("Align Right")
                align_menu.addSeparator()
                align_actions["top"] = align_menu.addAction("Align Top")
                align_actions["center_y"] = align_menu.addAction("Align Center Y")
                align_actions["bottom"] = align_menu.addAction("Align Bottom")
                align_menu.addSeparator()
                align_actions["distribute_x"] = align_menu.addAction("Distribute Horizontally")
                align_actions["distribute_y"] = align_menu.addAction("Distribute Vertically")
                menu.addSeparator()

            if targets:
                if len(targets) == 1 and targets[0].shape_name == "Polygon":
                    poly = targets[0]
                    act_poly_edit = menu.addAction("✏️ Edit Polygon")
                    act_poly_edit.setCheckable(True)
                    act_poly_edit.setChecked(poly.is_editing_points)
                    
                    act_poly_hole = menu.addAction("⭕ Toggle Hole")
                    act_poly_hole.setCheckable(True)
                    act_poly_hole.setChecked(getattr(poly, "has_hole", False))
                    
                    if poly.is_editing_points:
                        act_poly_add = menu.addAction("➕ Add Point")
                        act_poly_rem = menu.addAction("➖ Remove Point")
                        act_poly_smth = menu.addAction("〰️ Toggle Smooth")
                        
                        menu.addSeparator()
                        align_pts_menu = _add_sub_menu(menu, "📏 Align Selected Points")
                        act_pt_left = align_pts_menu.addAction("Align Left")
                        act_pt_cx = align_pts_menu.addAction("Align Center X")
                        act_pt_right = align_pts_menu.addAction("Align Right")
                        align_pts_menu.addSeparator()
                        act_pt_top = align_pts_menu.addAction("Align Top")
                        act_pt_cy = align_pts_menu.addAction("Align Center Y")
                        act_pt_bottom = align_pts_menu.addAction("Align Bottom")
                    menu.addSeparator()

                import os
                from .preferences import PrefManager
                icon_folder = PrefManager().get("path_icons")
                icon_lr = os.path.join(icon_folder, "mirror_lr.svg")
                icon_ud = os.path.join(icon_folder, "mirror_ud.svg")
                
                mir_menu = _add_sub_menu(menu, "🪞 Mirror Shapes")
                act_mir_lr = mir_menu.addAction(QtGui.QIcon(icon_lr) if os.path.exists(icon_lr) else QtGui.QIcon(), "Mirror Left / Right")
                act_mir_ud = mir_menu.addAction(QtGui.QIcon(icon_ud) if os.path.exists(icon_ud) else QtGui.QIcon(), "Mirror Up / Down")
                mir_menu.addSeparator()
                act_mir_cp_lr = mir_menu.addAction(QtGui.QIcon(icon_lr) if os.path.exists(icon_lr) else QtGui.QIcon(), "Copy && Mirror Left / Right")
                act_mir_cp_ud = mir_menu.addAction(QtGui.QIcon(icon_ud) if os.path.exists(icon_ud) else QtGui.QIcon(), "Copy && Mirror Up / Down")
                mir_menu.addSeparator()
                
                act_mir_canvas = mir_menu.addAction("Use Canvas Center")
                act_mir_canvas.setCheckable(True)
                act_mir_canvas.setChecked(PrefManager().get("mirror_use_canvas"))
                menu.addSeparator()
                
                action_edit = menu.addAction("Edit Properties")
                action_front = menu.addAction("Bring to Front")
                action_back = menu.addAction("Send to Back")
                menu.addSeparator()
                action_delete = menu.addAction("Delete Selected")
                if len(targets) == 1 and targets[0].shape_name == "Image":
                    action_load = menu.addAction("Change Image")
            else:
                import os 
                add_menu = _add_sub_menu(menu, "Add Shape")
                
                shape_defs = [
                    ("Rectangle", "rectangle.svg"), 
                    ("Round Rectangle", "round_rectangle.svg"), 
                    ("Circle", "circle.svg"), 
                    ("Polygon", "polygon.svg"), 
                    ("Text", "text.svg"), 
                    ("Slider", "slider.svg"), 
                    ("Pose", "pose.svg"), 
                    ("Checkbox", "checkbox.svg"),
                    ("Line", "line.svg"),
                    ("Image", "image.svg"),
                    ("Dropdown", "dropdown.svg")
                ]
                
                from .preferences import PrefManager
                icon_folder = PrefManager().get("path_icons")
                
                for shape_name, icon_file in shape_defs:
                    act = None
                    if icon_file:
                        icon_path = os.path.join(icon_folder, icon_file)
                        if os.path.exists(icon_path):
                            act = add_menu.addAction(QtGui.QIcon(icon_path), shape_name)
                    if act is None:
                        act = add_menu.addAction(shape_name)
                    add_actions[act] = shape_name
                
                add_menu.addSeparator()
                act_add_multi = add_menu.addAction("Add Multiple")
                
                grid_menu = _add_sub_menu(menu, "Grid")
                act_toggle_grid = grid_menu.addAction("Toggle Visibility")
                act_toggle_grid.setCheckable(True)
                act_toggle_grid.setChecked(getattr(self, "grid_visible", False))
                
                scale_widget = QtWidgets.QWidget()
                sl_lay = QtWidgets.QHBoxLayout(scale_widget)
                sl_lay.setContentsMargins(4,2,4,2)
                sl_lay.addWidget(QtWidgets.QLabel("Scale:"))
                slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
                slider.setRange(10, 200)
                slider.setValue(getattr(self, "grid_scale", 50))
                spin = QtWidgets.QSpinBox()
                spin.setRange(10, 200)
                spin.setValue(getattr(self, "grid_scale", 50))
                
                slider.valueChanged.connect(spin.setValue)
                spin.valueChanged.connect(slider.setValue)
                slider.valueChanged.connect(lambda v: setattr(self, "grid_scale", v) or self.viewport().update())
                
                sl_lay.addWidget(slider)
                sl_lay.addWidget(spin)
                
                scale_act = QtWidgets.QWidgetAction(menu)
                scale_act.setDefaultWidget(scale_widget)
                grid_menu.addAction(scale_act)
                act_color_grid = grid_menu.addAction("Color...")

                act_bg_color = menu.addAction("🎨 Set Canvas Color")

        action = getattr(menu, "exec", menu.exec_)(event.globalPos())
        event.accept()
        if not action: return

        if hasattr(self, "_custom_scr_acts") and action in self._custom_scr_acts:
            scr = self._custom_scr_acts[action]
            is_checked = False
            if scr.get("is_checkable"):
                target_cache = item if (item and hasattr(item, "scripts") and scr in item.scripts) else self
                if not hasattr(target_cache, "_menu_check_states"): target_cache._menu_check_states = {}
                is_checked = action.isChecked()
                target_cache._menu_check_states[scr.get("label")] = is_checked
                
                plug = scr.get("_resolved_plug", "")
                if plug and "." in plug:
                    
                    node_name, attr_name = plug.split(".", 1)
                    b_obj = object_by_name(node_name)
                    if b_obj:
                        autokey = bpy.context.scene.tool_settings.use_keyframe_insert_auto
                        
                        is_animated = False
                        anim_host = b_obj.id_data if hasattr(b_obj, "id_data") else b_obj
                        if getattr(anim_host, "animation_data", None) and getattr(anim_host.animation_data, "action", None):
                            is_animated = True
                            
                        if autokey:
                            bpy.context.scene.tool_settings.use_keyframe_insert_auto = False
                            
                        set_property(b_obj, attr_name, is_checked, keyframe=False)
                        
                        if autokey:
                            if is_animated:
                                set_property(b_obj, attr_name, is_checked, keyframe=True)
                            bpy.context.scene.tool_settings.use_keyframe_insert_auto = True
                            
                        for window in bpy.context.window_manager.windows:
                            for area in window.screen.areas:
                                if area.type == 'VIEW_3D':
                                    with bpy.context.temp_override(window=window, area=area):
                                        bpy.ops.ed.undo_push(message="ARTools_MenuToggle")
                                    break
            
            self.execute_custom_script(scr.get("command", ""), scr.get("type", "python"), is_checked)
            return

        if action == act_add_attr: self.window().attribute_modified_requested.emit(targets, "add")
        elif action == act_rep_attr: self.window().attribute_modified_requested.emit(targets, "replace")
        elif action == act_clr_attr: self.window().attribute_modified_requested.emit(targets, "clear")
        
        elif action == act_pose_sel_ctrl: self.window().pose_action_requested.emit(targets, "select_controls")
        elif action == act_pose_set: self.window().pose_action_requested.emit(targets, "set_pose")
        elif action == act_pose_upd: self.window().pose_action_requested.emit(targets, "update_pose")
        elif action == act_pose_add_attr: self.window().pose_action_requested.emit(targets, "add_attrs")
        elif action == act_pose_rem_attr: self.window().pose_action_requested.emit(targets, "rem_attrs")
        elif action == act_pose_cap: self.window().pose_action_requested.emit(targets, "capture_image")
        elif action == act_pose_load: self.window().pose_action_requested.emit(targets, "load_image")

        elif action == action_add_ctrl: self.window().controls_modified_requested.emit(targets, "add")
        elif action == action_rep_ctrl: self.window().controls_modified_requested.emit(targets, "replace")

        elif is_edit:
            group_targets = selected_items if (item in selected_items) else targets

            if action == act_mir_lr: self.window().mirror_requested.emit(group_targets, "left_right", False)
            elif action == act_mir_ud: self.window().mirror_requested.emit(group_targets, "up_down", False)
            elif action == act_mir_cp_lr: self.window().mirror_requested.emit(group_targets, "left_right", True)
            elif action == act_mir_cp_ud: self.window().mirror_requested.emit(group_targets, "up_down", True)
            elif action == act_mir_canvas: 
                from .preferences import PrefManager
                prefs = PrefManager()
                new_state = not prefs.get("mirror_use_canvas")
                prefs.set("mirror_use_canvas", new_state)
                self._mirror_use_canvas = new_state

            elif action == act_toggle_grid:
                self.grid_visible = not self.grid_visible
                self.viewport().update()
            elif action == act_color_grid:
                col = QtWidgets.QColorDialog.getColor(self.grid_color, self, "Grid Color", QtWidgets.QColorDialog.ShowAlphaChannel)
                if col.isValid():
                    self.grid_color = col
                    self.viewport().update()
            elif action == act_bg_color:
                col = QtWidgets.QColorDialog.getColor(self.background_color, self, "Canvas Background Color", QtWidgets.QColorDialog.ShowAlphaChannel)
                if col.isValid():
                    self.background_color = col
                    self.viewport().update()
            
            elif action == act_poly_edit: 
                target_id = targets[0].item_id
                valid = [i for i in self.scene().items() if hasattr(i, "item_id") and i.item_id == target_id]
                if valid:
                    valid[0].toggle_edit_mode()
            elif action == act_poly_hole:
                targets[0].has_hole = not targets[0].has_hole
                targets[0]._calculate_rect()
                targets[0].update()
                self.window().menu_action_requested.emit("push_undo")
            elif action == act_poly_add:
                targets[0].context_add_point(self.mapToScene(event.pos()))
                self.window().menu_action_requested.emit("push_undo")
            elif action == act_poly_rem:
                targets[0].context_remove_point(self.mapToScene(event.pos()))
                self.window().menu_action_requested.emit("push_undo")
            elif action == act_poly_smth:
                targets[0].context_toggle_smooth(self.mapToScene(event.pos()))
                self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_left: targets[0].align_selected_points("left"); self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_right: targets[0].align_selected_points("right"); self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_top: targets[0].align_selected_points("top"); self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_bottom: targets[0].align_selected_points("bottom"); self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_cx: targets[0].align_selected_points("center_x"); self.window().menu_action_requested.emit("push_undo")
            elif action == act_pt_cy: targets[0].align_selected_points("center_y"); self.window().menu_action_requested.emit("push_undo")
            
            # --- APPLY GROUP TARGETS TO ALL LAYOUT ACTIONS ---
            elif action == action_edit: self.edit_shape_properties(group_targets)
            elif action == action_front: self.change_z_depth(group_targets, "front")
            elif action == action_back: self.change_z_depth(group_targets, "back")
            elif action == action_delete:
                for t in group_targets: self.scene().removeItem(t)
                self._update_editor_ui()
                self.window().menu_action_requested.emit("push_undo")
            elif action == action_load: 
                self.window().image_action_requested.emit(group_targets, "load_image")
            elif not targets:
                if action == act_add_multi:
                    sel = selected_object_names() or []
                    if not sel:
                        print("[ARTools] Please select multiple controls in Blender first.")
                        return
                    
                    shape_type, ok = QtWidgets.QInputDialog.getItem(
                        self.window(), "Shape Style", "Select Shape:", 
                        ["Rectangle", "Round Rectangle", "Circle"], 0, False)
                    if ok and shape_type:
                        self._add_multi_mode = True
                        self._add_multi_shape = shape_type
                        self._add_multi_ctrls = sel
                        self.setCursor(QtCore.Qt.CrossCursor)
                        print("[ARTools] Drag a line on the canvas to distribute buttons.")
                    return

                for act, shape_name in add_actions.items():
                    if action == act:
                        new_item = self.add_new_shape(shape_name, self.mapToScene(event.pos()))
                        if shape_name == "Image" and new_item: 
                            self.window().image_action_requested.emit([new_item], "load_image")
                        self.window().menu_action_requested.emit("push_undo")
                        return
            else:
                for key, act in align_actions.items():
                    if action == act:
                        self.alignment_requested.emit(key, selected_items)
                        return

    # Assign methods to ui.py
    ui.CharacterTab.show_tab_menu = character_tab_show_tab_menu
    ui.PickerWindow.show_main_tab_menu = picker_window_show_main_tab_menu
    ui.PickerCanvas.wheelEvent = canvas_wheelEvent
    ui.PickerCanvas.mousePressEvent = canvas_mousePressEvent
    ui.PickerCanvas.keyPressEvent = canvas_keyPressEvent
    ui.PickerCanvas.keyReleaseEvent = canvas_keyReleaseEvent
    ui.PickerCanvas.mouseMoveEvent = canvas_mouseMoveEvent
    ui.PickerCanvas.mouseReleaseEvent = canvas_mouseReleaseEvent
    ui.PickerCanvas.mouseDoubleClickEvent = canvas_mouseDoubleClickEvent
    ui.PickerCanvas.contextMenuEvent = canvas_contextMenuEvent


    # =====================================================================
    # 2. PICKER_SHAPES MODULE EVENTS
    # =====================================================================

    def base_hoverEnterEvent(self, event):
        scene = self.scene()
        if scene and scene.views() and not getattr(scene.views()[0], "is_edit_mode", False):
            self._visual_state = "hover"
            self.update()
        QtWidgets.QGraphicsObject.hoverEnterEvent(self, event)

    def base_hoverLeaveEvent(self, event):
        self._visual_state = "normal"
        self.update()
        QtWidgets.QGraphicsObject.hoverLeaveEvent(self, event)

    def base_mousePressEvent(self, event):
        scene = self.scene()
        is_edit = getattr(scene.views()[0], "is_edit_mode", False) if scene and scene.views() else False
        
        # NEVER make the shape movable if we are currently editing its points!
        is_poly_editing = getattr(self, "is_editing_points", False)
        
        if is_edit and not self.locked_edit and not is_poly_editing: 
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, True)
        else: 
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, False)

        if not is_edit:
            self._visual_state = "press"
            self.update()
        QtWidgets.QGraphicsObject.mousePressEvent(self, event)

    def base_mouseReleaseEvent(self, event):
        self._visual_state = "hover" if self.isUnderMouse() else "normal"
        self.update()
        QtWidgets.QGraphicsObject.mouseReleaseEvent(self, event)

    def poly_hoverMoveEvent(self, event):
        if self.is_editing_points:
            h = self._get_handle_at(event.pos())
            if h != self.hovered_handle:
                self.hovered_handle = h
                self.update()
        shapes.PickerBaseShape.hoverMoveEvent(self, event)

    def poly_mousePressEvent(self, event):
        if self.is_editing_points and event.button() == QtCore.Qt.LeftButton:
            self.active_handle = self._get_handle_at(event.pos())
            if self.active_handle:
                is_inner, idx, htype = self.active_handle
                pt_tuple = (is_inner, idx)
                
                if not hasattr(self, "selected_points"): self.selected_points = set()
                
                if htype == 'p':
                    if event.modifiers() & QtCore.Qt.ShiftModifier:
                        if pt_tuple in self.selected_points: self.selected_points.remove(pt_tuple)
                        else: self.selected_points.add(pt_tuple)
                    else:
                        if pt_tuple not in self.selected_points: self.selected_points = {pt_tuple}
                        
                self._poly_drag_start_pos = event.pos()
                self._poly_drag_start_pts = {}
                for t in self.selected_points:
                    arr = self.inner_path_points if t[0] else self.path_points
                    self._poly_drag_start_pts[t] = QtCore.QPointF(arr[t[1]]["p"])
                    
                self.update()
                event.accept()
                return
            else:
                if hasattr(self, "selected_points"): self.selected_points.clear()
                self.update()
        shapes.PickerBaseShape.mousePressEvent(self, event)

    def poly_mouseMoveEvent(self, event):
        if self.is_editing_points and self.active_handle:
            is_inner, idx, htype = self.active_handle
            arr = self.inner_path_points if is_inner else self.path_points
            pt = arr[idx]
            
            if event.modifiers() & QtCore.Qt.ShiftModifier and htype != 'p':
                pt["s"] = False
            
            if htype == 'p':
                pt_tuple = (is_inner, idx)
                if getattr(self, "selected_points", None) and pt_tuple in self.selected_points:
                    delta = event.pos() - getattr(self, "_poly_drag_start_pos", event.pos())
                    for t in self.selected_points:
                        if t in getattr(self, "_poly_drag_start_pts", {}):
                            t_arr = self.inner_path_points if t[0] else self.path_points
                            t_arr[t[1]]["p"] = self._poly_drag_start_pts[t] + delta
                else:
                    pt["p"] = event.pos()
            elif htype == 'in':
                pt["in"] = event.pos() - pt["p"]
                if pt["s"]: pt["out"] = -pt["in"]
            elif htype == 'out':
                pt["out"] = event.pos() - pt["p"]
                if pt["s"]: pt["in"] = -pt["out"]
            
            self._calculate_rect()
            self.update()
            event.accept()
            return
            
        shapes.PickerBaseShape.mouseMoveEvent(self, event)

    def poly_mouseReleaseEvent(self, event):
        if self.is_editing_points and self.active_handle:
            self.active_handle = None
            scene = self.scene()
            if scene and scene.views() and hasattr(scene.views()[0].window(), "menu_action_requested"):
                scene.views()[0].window().menu_action_requested.emit("push_undo")
            event.accept()
            return
        shapes.PickerBaseShape.mouseReleaseEvent(self, event)

    def poly_mouseDoubleClickEvent(self, event):
        if self.is_editing_points and event.button() == QtCore.Qt.LeftButton:
            h = self._get_handle_at(event.pos())
            if h and h[2] == 'p':
                is_inner, idx, _ = h
                arr = self.inner_path_points if is_inner else self.path_points
                pt = arr[idx]
                pt["s"] = not pt["s"]
                if pt["s"]:
                    if not pt["in"].isNull(): pt["out"] = -pt["in"]
                    elif not pt["out"].isNull(): pt["in"] = -pt["out"]
                self.update()
                scene = self.scene()
                if scene and scene.views() and hasattr(scene.views()[0].window(), "menu_action_requested"):
                    scene.views()[0].window().menu_action_requested.emit("push_undo")
                event.accept(); return
            else:
                is_inner, idx = self._get_closest_segment(event.pos())
                if idx is not None:
                    self.context_add_point(self.mapToScene(event.pos()))
                    event.accept()
                    return
        
        shapes.PickerBaseShape.mouseDoubleClickEvent(self, event)

    # Assign methods to picker_shapes.py
    shapes.PickerBaseShape.hoverEnterEvent = base_hoverEnterEvent
    shapes.PickerBaseShape.hoverLeaveEvent = base_hoverLeaveEvent
    shapes.PickerBaseShape.mousePressEvent = base_mousePressEvent
    shapes.PickerBaseShape.mouseReleaseEvent = base_mouseReleaseEvent

    shapes.PickerPolygonItem.hoverMoveEvent = poly_hoverMoveEvent
    shapes.PickerPolygonItem.mousePressEvent = poly_mousePressEvent
    shapes.PickerPolygonItem.mouseMoveEvent = poly_mouseMoveEvent
    shapes.PickerPolygonItem.mouseReleaseEvent = poly_mouseReleaseEvent
    shapes.PickerPolygonItem.mouseDoubleClickEvent = poly_mouseDoubleClickEvent