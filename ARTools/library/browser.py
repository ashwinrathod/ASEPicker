# ARTools/library/browser.py
from PySide6 import QtWidgets, QtGui, QtCore
IS_PYSIDE2 = False

from maya import cmds
import os
import glob
import hashlib
import pickle
import json
from collections import OrderedDict
from functools import partial
from . import core
from ARTools.anim import logic_anim, clipboard

library_core = None 
_browser_instance = None
_property_instance = None
_last_paste_method = "Replace"

# -------------------------------------------------------------------------
# SATELLITE PROPERTY WINDOW
# -------------------------------------------------------------------------
class PropertySatellite(QtWidgets.QDialog):
    apply_triggered = QtCore.Signal(dict)

    def __init__(self, parent=None):
        super(PropertySatellite, self).__init__(parent)
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        
        self.scale = self.get_dpi_scale()
        s = self.scale

        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.frame = QtWidgets.QFrame()
        self.frame.setObjectName("PopupFrame")
        
        self.frame.setStyleSheet(f"""
            #PopupFrame {{ 
                background-color: #12171D; 
                border: 1px solid #29323B; 
                border-radius: {int(10*s)}px;
            }}
            QLabel {{ font-family: Segoe UI; }}
            #ThumbName {{ font-size: 12pt; font-weight: bold; color: #F1F5F7; margin-bottom: {int(6*s)}px; }}
            #StatLabel {{ font-size: 9pt; color: #8F9CA6; }}
            #StatValue {{ font-size: 9pt; font-weight: bold; color: #E7EDF1; }}
            
            QLineEdit#ScrollableText, QComboBox#ScrollableText {{
                background: #1A232B;
                color: #D9E2E8;
                border: 1px solid #2F3B45;
                border-radius: {int(4*s)}px;
                padding: {int(3*s)}px {int(6*s)}px;
                font-size: 9pt;
                selection-background-color: #4FB8A7;
                selection-color: #FFF;
            }}
            QLineEdit#ScrollableText:hover, QComboBox#ScrollableText:hover {{
                border: 1px solid #51616D;
            }}
            QLineEdit#ScrollableText:focus, QComboBox#ScrollableText:focus {{ border: 1px solid #4FB8A7; }}
            QComboBox#ScrollableText::drop-down {{ border: none; width: {int(18*s)}px; }}
            QComboBox#ScrollableText QAbstractItemView {{
                background: #1A232B;
                color: #D9E2E8;
                border: 1px solid #2F3B45;
                selection-background-color: #4FB8A7;
                selection-color: #FFF;
            }}

            QRadioButton {{ font-size: 9pt; color: #D6DDE2; spacing: {int(6*s)}px; }}
            QRadioButton::indicator {{ width: {int(12*s)}px; height: {int(12*s)}px; border-radius: {int(6*s)}px; border: 1px solid #55636E; background: #162028; }}
            
            QGroupBox#NSGroup {{ 
                border: 1px solid #2C6F84; 
                margin-top: {int(8*s)}px; 
                padding-top: {int(12*s)}px; 
                border-radius: {int(6*s)}px; 
                background-color: rgba(79, 184, 167, 0.06); 
            }}
            QGroupBox#NSGroup::title {{ subcontrol-origin: margin; left: {int(10*s)}px; padding: 0 {int(4*s)}px; color: #6CC7B7; font-weight: bold; font-size: 9pt; }}
            
            QRadioButton#NSRadio {{ color: #D4ECE7; }}
            QRadioButton#NSRadio::indicator:checked {{ background-color: #4FB8A7; border: 1px solid #4FB8A7; border-radius: {int(7*s)}px; }}
            
            #RangeLabel {{ font-size: 9pt; font-weight: bold; color: #E7A55A; }}
            #RangeLabel:disabled {{ color: #55636E; }}
            
            QSpinBox#RangeInput {{ 
                background: #211A15; 
                color: #F1BC7C; 
                border: 1px solid #B87C3D; 
                padding: {int(4*s)}px; 
                border-radius: {int(4*s)}px; 
                font-weight: bold; 
                min-height: {int(18*s)}px;
            }}
            QSpinBox#RangeInput:disabled {{
                background: #14191F;
                color: #55636E;
                border: 1px solid #262E36;
            }}
            
            #MethodLabel {{ font-size: 9pt; font-weight: bold; color: #69B7D0; }}
            #MethodLabel:disabled {{ color: #55636E; }}
            
            QComboBox#MethodInput {{ 
                background: #182129; 
                color: #D7E8EF; 
                border: 1px solid #345366; 
                padding: {int(4*s)}px; 
                border-radius: {int(4*s)}px; 
                font-weight: bold; 
                min-height: {int(18*s)}px;
            }}
            QComboBox#MethodInput:disabled {{
                background: #14191F;
                color: #55636E;
                border: 1px solid #262E36;
            }}
            QComboBox#MethodInput::drop-down {{ border: none; width: {int(18*s)}px; }}
            
            QRadioButton#BlueRadio {{ color: #B4DAE6; }}
            QRadioButton#BlueRadio:disabled {{ color: #55636E; }}
            QRadioButton#BlueRadio::indicator:checked {{ background-color: #69B7D0; border: 1px solid #69B7D0; border-radius: {int(7*s)}px; }}
            QRadioButton#BlueRadio::indicator:disabled {{ background-color: #14191F; border: 1px solid #38434D; }}
            
            QGroupBox#MirrorGroup {{ 
                border: 1px solid #82525F; 
                margin-top: {int(8*s)}px; 
                padding-top: {int(12*s)}px; 
                border-radius: {int(6*s)}px; 
                background-color: rgba(224, 114, 103, 0.05); 
            }}
            QGroupBox#MirrorGroup::title {{ subcontrol-origin: margin; left: {int(10*s)}px; padding: 0 {int(4*s)}px; color: #E08A7D; font-weight: bold; font-size: 9pt; }}
            QGroupBox#MirrorGroup::indicator {{
                width: {int(14*s)}px;
                height: {int(14*s)}px;
                border-radius: {int(4*s)}px;
                border: 1px solid #8E5B66;
                background-color: #161D24;
                margin-left: {int(2*s)}px;
            }}
            QGroupBox#MirrorGroup::indicator:unchecked {{
                background-color: #161D24;
                border: 1px solid #8E5B66;
            }}
            QGroupBox#MirrorGroup::indicator:checked {{
                background-color: #E07267;
                border: 1px solid #E07267;
            }}
            
            QRadioButton::indicator:checked {{ background-color: #E07267; border: 1px solid #E07267; border-radius: {int(7*s)}px; }}
            
            QPushButton {{ 
                background-color: #2E8C74; 
                color: white; 
                font-weight: bold; 
                font-size: 10pt; 
                border-radius: {int(6*s)}px; 
                border: none; 
            }}
            QPushButton:hover {{ background-color: #39A188; }}
            QPushButton#MiniBtn {{
                background-color: #1A232B;
                color: #D5E0E6;
                border: 1px solid #36505C;
                border-radius: {int(4*s)}px;
                font-size: 8pt;
                font-weight: bold;
                padding: 0 {int(8*s)}px;
                min-height: {int(24*s)}px;
            }}
            QPushButton#MiniBtn:hover {{ background-color: #22303A; }}
            
            QPlainTextEdit {{ background: #151D24; border: 1px solid #2F3B45; color: #B8C4CC; border-radius: {int(5*s)}px; font-size: 9pt; selection-background-color: #4FB8A7; }}
        """)
        
        self.inner_layout = QtWidgets.QVBoxLayout(self.frame)
        self.inner_layout.setContentsMargins(int(16*s), int(16*s), int(16*s), int(16*s))
        self.inner_layout.setSpacing(int(10*s))
        
        # 1. Thumbnail Name
        self.lbl_name = QtWidgets.QLabel("Name")
        self.lbl_name.setObjectName("ThumbName")
        self.inner_layout.addWidget(self.lbl_name)
        
        # 2. Stats Section
        stats_grid = QtWidgets.QGridLayout()
        stats_grid.setVerticalSpacing(int(2*s))
        stats_grid.setHorizontalSpacing(int(5*s))
        
        # Row 0: User
        self.lbl_user = QtWidgets.QLabel("User: -"); self.lbl_user.setObjectName("StatLabel")
        stats_grid.addWidget(self.lbl_user, 0, 0, 1, 2)
        
        # Row 1: Date
        self.lbl_date = QtWidgets.QLabel("Date: -"); self.lbl_date.setObjectName("StatLabel")
        stats_grid.addWidget(self.lbl_date, 1, 0, 1, 2)
        
        # Row 2: Source NS
        stats_grid.addWidget(QtWidgets.QLabel("Source NS:", objectName="StatLabel"), 2, 0)
        self.val_ns = QtWidgets.QLineEdit("-")
        self.val_ns.setObjectName("ScrollableText")
        self.val_ns.setReadOnly(True)
        stats_grid.addWidget(self.val_ns, 2, 1, 1, 3)

        # Row 3: FPS / Controls
        stats_grid.addWidget(QtWidgets.QLabel("FPS:", objectName="StatLabel"), 3, 0)
        self.val_fps = QtWidgets.QLabel("-", objectName="StatValue")
        stats_grid.addWidget(self.val_fps, 3, 1)
        
        stats_grid.addWidget(QtWidgets.QLabel("Controls:", objectName="StatLabel"), 3, 2)
        self.val_ctls = QtWidgets.QLabel("-", objectName="StatValue")
        stats_grid.addWidget(self.val_ctls, 3, 3)

        # Row 4: Method / Frames
        stats_grid.addWidget(QtWidgets.QLabel("Method:", objectName="StatLabel"), 4, 0)
        self.val_method = QtWidgets.QLabel("-", objectName="StatValue")
        stats_grid.addWidget(self.val_method, 4, 1)
        
        stats_grid.addWidget(QtWidgets.QLabel("Frames:", objectName="StatLabel"), 4, 2)
        self.val_frames = QtWidgets.QLabel("-", objectName="StatValue")
        stats_grid.addWidget(self.val_frames, 4, 3)

        # Row 5: Tag
        stats_grid.addWidget(QtWidgets.QLabel("Tag:", objectName="StatLabel"), 5, 0)
        tag_wrap = QtWidgets.QWidget()
        tag_lay = QtWidgets.QHBoxLayout(tag_wrap)
        tag_lay.setContentsMargins(0, 0, 0, 0)
        tag_lay.setSpacing(int(4*s))
        self.val_tag = QtWidgets.QComboBox()
        self.val_tag.setObjectName("ScrollableText")
        self.val_tag.setEditable(True)
        self.val_tag.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.val_tag.lineEdit().setPlaceholderText("Comma separated tags")
        self.val_tag.textActivated.connect(self.append_tag_choice)
        self.btn_save_tag = QtWidgets.QPushButton("Save")
        self.btn_save_tag.setObjectName("MiniBtn")
        self.btn_save_tag.clicked.connect(self.save_tags)
        tag_lay.addWidget(self.val_tag, 1)
        tag_lay.addWidget(self.btn_save_tag)
        stats_grid.addWidget(tag_wrap, 5, 1, 1, 3)

        # Row 6: Path
        stats_grid.addWidget(QtWidgets.QLabel("Path:", objectName="StatLabel"), 6, 0)
        self.val_path = QtWidgets.QLineEdit("-")
        self.val_path.setObjectName("ScrollableText")
        self.val_path.setReadOnly(True)
        stats_grid.addWidget(self.val_path, 6, 1, 1, 3)
        
        self.inner_layout.addLayout(stats_grid)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.HLine)
        line.setStyleSheet(f"background-color: #444; height: 1px; margin: {int(5*s)}px 0;")
        self.inner_layout.addWidget(line)
        
        # 3. Namespace Options
        self.grp_ns = QtWidgets.QGroupBox("Target Namespace")
        self.grp_ns.setObjectName("NSGroup")
        ns_lay = QtWidgets.QVBoxLayout(self.grp_ns)
        ns_lay.setSpacing(int(4*s))
        ns_lay.setContentsMargins(int(10*s), int(5*s), int(10*s), int(10*s))
        
        self.bg_ns = QtWidgets.QButtonGroup(self)
        self.rb_ns_picker = QtWidgets.QRadioButton("Picker Namespace (Active Tab)")
        self.rb_ns_picker.setObjectName("NSRadio")
        self.rb_ns_picker.setToolTip("Use the namespace from the currently active picker tab.")
        self.rb_ns_sel = QtWidgets.QRadioButton("Selection Namespace")
        self.rb_ns_sel.setObjectName("NSRadio")
        self.rb_ns_sel.setChecked(True)
        self.rb_ns_sel.setToolTip("Use the namespace from your current Maya selection.")
        self.rb_ns_file = QtWidgets.QRadioButton("File Namespace (Stored)")
        self.rb_ns_file.setObjectName("NSRadio")
        self.rb_ns_file.setToolTip("Use the namespace stored with this library item.")
        
        self.bg_ns.addButton(self.rb_ns_picker)
        self.bg_ns.addButton(self.rb_ns_sel)
        self.bg_ns.addButton(self.rb_ns_file)

        self.rb_ns_picker.toggled.connect(self._sync_mirror_snapshot_state)
        self.rb_ns_sel.toggled.connect(self._sync_mirror_snapshot_state)
        self.rb_ns_file.toggled.connect(self._sync_mirror_snapshot_state)
        
        ns_lay.addWidget(self.rb_ns_picker)
        ns_lay.addWidget(self.rb_ns_sel)
        ns_lay.addWidget(self.rb_ns_file)
        self.inner_layout.addWidget(self.grp_ns)
        
        # 4. Range
        self.lbl_range = QtWidgets.QLabel("Range (Start - End):", objectName="RangeLabel")
        self.inner_layout.addWidget(self.lbl_range)
        range_lay = QtWidgets.QHBoxLayout()
        self.spin_start = QtWidgets.QSpinBox(); self.spin_start.setRange(-9999, 9999); self.spin_start.setObjectName("RangeInput")
        self.spin_end = QtWidgets.QSpinBox(); self.spin_end.setRange(-9999, 9999); self.spin_end.setObjectName("RangeInput")
        self.lbl_range_dash = QtWidgets.QLabel("-", objectName="RangeLabel")
        range_lay.addWidget(self.spin_start)
        range_lay.addWidget(self.lbl_range_dash)
        range_lay.addWidget(self.spin_end)
        self.inner_layout.addLayout(range_lay)
        
        # 5. Paste Time
        self.lbl_paste_time = QtWidgets.QLabel("Paste Time:", objectName="MethodLabel")
        self.inner_layout.addWidget(self.lbl_paste_time)
        time_lay = QtWidgets.QHBoxLayout()
        self.bg_time = QtWidgets.QButtonGroup(self)
        
        self.rb_time_orig = QtWidgets.QRadioButton("Original Time")
        self.rb_time_orig.setObjectName("BlueRadio")
        self.rb_time_orig.setToolTip("Paste keys back to their saved frame positions.")
        self.rb_time_curr = QtWidgets.QRadioButton("Current Frame")
        self.rb_time_curr.setObjectName("BlueRadio")
        self.rb_time_curr.setToolTip("Offset the pasted animation so it starts at the current frame.")
        self.rb_time_orig.setChecked(True)
        
        self.bg_time.addButton(self.rb_time_orig)
        self.bg_time.addButton(self.rb_time_curr)
        
        time_lay.addWidget(self.rb_time_orig)
        time_lay.addWidget(self.rb_time_curr)
        self.inner_layout.addLayout(time_lay)

        # 6. Paste Method
        self.lbl_paste_method = QtWidgets.QLabel("Paste Method:", objectName="MethodLabel")
        self.inner_layout.addWidget(self.lbl_paste_method)
        self.combo_method = QtWidgets.QComboBox()
        self.combo_method.setObjectName("MethodInput")
        self.combo_method.addItems(["Replace", "Replace All", "Insert", "Merge"])
        self.combo_method.currentTextChanged.connect(self._remember_paste_method)
        self.combo_method.setToolTip("Choose how the pasted animation should affect existing keys.")
        self.inner_layout.addWidget(self.combo_method)
        
        # 7. Mirror Box
        self.grp_mirror = QtWidgets.QGroupBox("Mirror Paste")
        self.grp_mirror.setObjectName("MirrorGroup")
        self.grp_mirror.setCheckable(True)
        self.grp_mirror.setChecked(False)

        m_lay = QtWidgets.QVBoxLayout(self.grp_mirror)
        m_lay.setContentsMargins(int(10*s), int(5*s), int(10*s), int(10*s))
        
        self.bg_mirror = QtWidgets.QButtonGroup(self)
        self.rb_swap = QtWidgets.QRadioButton("Swap"); self.rb_swap.setChecked(True)
        self.rb_swap.setToolTip("Swap left and right animation between both sides.")
        self.rb_l2r = QtWidgets.QRadioButton("Left > Right")
        self.rb_l2r.setToolTip("Copy left-side animation onto the right side.")
        self.rb_r2l = QtWidgets.QRadioButton("Right > Left")
        self.rb_r2l.setToolTip("Copy right-side animation onto the left side.")
        
        self.bg_mirror.addButton(self.rb_swap)
        self.bg_mirror.addButton(self.rb_l2r)
        self.bg_mirror.addButton(self.rb_r2l)
        
        m_lay.addWidget(self.rb_swap); m_lay.addWidget(self.rb_l2r); m_lay.addWidget(self.rb_r2l)
        self.inner_layout.addWidget(self.grp_mirror)

        # 8. Note
        self.lbl_note = QtWidgets.QLabel("Note:")
        self.lbl_note.setStyleSheet("color: #90A0AA; font-size: 9pt; font-weight: bold;")
        self.inner_layout.addWidget(self.lbl_note)
        self.txt_note = QtWidgets.QPlainTextEdit()
        self.txt_note.setReadOnly(True)
        self.txt_note.setFixedHeight(int(52*s))
        self.inner_layout.addWidget(self.txt_note)
        
        # 9. APPLY Button
        self.btn_apply = QtWidgets.QPushButton("APPLY")
        self.btn_apply.setFixedHeight(int(42*s))
        self.btn_apply.setAutoDefault(True)
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self.emit_apply)
        self.inner_layout.addWidget(self.btn_apply)
        
        self.main_layout.addWidget(self.frame)

    def get_dpi_scale(self):
        screen = QtWidgets.QApplication.primaryScreen()
        if not screen: return 1.0
        dpi = screen.logicalDotsPerInch()
        # Base DPI is 96. If 4K, often 144 or 192 (150% or 200%)
        return max(1.0, dpi / 96.0)
    
    def _current_target_snapshot_state(self):
        from ARTools.anim import snapshot
        ns_mode = "selection"
        if self.rb_ns_picker.isChecked(): ns_mode = "picker"
        elif self.rb_ns_file.isChecked(): ns_mode = "file"
        
        parent = self.parent()
        meta_data = getattr(self, "meta", {})
        ns = parent.resolve_namespace(ns_mode, {"metadata": meta_data}) if hasattr(parent, "resolve_namespace") else ""
        
        has_snap = os.path.exists(snapshot.get_snapshot_path(ns))
        return has_snap, ns

    def _sync_mirror_snapshot_state(self, *args):
        has_snapshot, ns = self._current_target_snapshot_state()
        ns_text = ns if ns else "Root"
        self.grp_mirror.blockSignals(True)
        if not has_snapshot:
            self.grp_mirror.setChecked(False)
        self.grp_mirror.setEnabled(has_snapshot)
        self.rb_swap.setEnabled(has_snapshot)
        self.rb_l2r.setEnabled(has_snapshot)
        self.rb_r2l.setEnabled(has_snapshot)
        if has_snapshot:
            self.grp_mirror.setToolTip(f"Mirror paste is available for namespace: {ns_text}")
        else:
            self.grp_mirror.setToolTip(f"Mirror paste requires a snapshot for namespace: {ns_text}")
        self.grp_mirror.blockSignals(False)
    
    def populate(self, widget):
        import datetime
        from ARTools import preferences
        
        self.widget = widget
        name = widget.name
        meta = widget.meta
        path = widget.item_root
        
        # --- Kill Picker Radio Button if Picker is closed ---
        picker_open, _ = self.parent()._get_picker_info() if hasattr(self.parent(), "_get_picker_info") else (False, "")
        self.rb_ns_picker.setEnabled(picker_open)
        if not picker_open:
            self.rb_ns_picker.setStyleSheet("color: #55636E;") # Dead gray color
            self.rb_ns_picker.setToolTip("ARTools is not open. Option Disabled.")
            if self.rb_ns_picker.isChecked():
                self.rb_ns_sel.setChecked(True)
        else:
            self.rb_ns_picker.setStyleSheet("color: #D4ECE7;")
            self.rb_ns_picker.setToolTip("Use the namespace from the currently active picker tab.")
        
        self.lbl_name.setText(name)
        self.current_name = name
        self.current_path = path
        self._sync_mirror_snapshot_state()
        
        item_type = meta.get("type", "anim")
        is_pose = (item_type == "pose")
        
        user = meta.get('user', 'Unknown')
        raw_date = meta.get('created_date', meta.get('date', 'Unknown'))
        try:
            dt = datetime.datetime.strptime(raw_date, "%Y-%m-%d %H:%M:%S")
            date_str = dt.strftime("%d-%m-%Y %I:%M %p")
        except: date_str = raw_date
        
        method = meta.get('method', 'local').title()
        src_ns = meta.get('source_ns', '-')
        
        # --- Extract True Namespace from Data Payload ---
        try:
            anim_data, _ = library_core.load_item_data(widget.relative_path, widget.name, version=widget.current_version)
            if isinstance(anim_data, dict):
                true_ns = None
                if "__namespace__" in anim_data:
                    true_ns = anim_data["__namespace__"]
                elif "data" in anim_data and isinstance(anim_data["data"], dict) and "__namespace__" in anim_data["data"]:
                    true_ns = anim_data["data"]["__namespace__"]
                
                if true_ns is not None:
                    # --- FIX: Purge legacy corrupted namespace strings for UI ---
                    if true_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                        true_ns = meta.get('source_ns', '-')
                        if true_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                            true_ns = ""
                    src_ns = true_ns if true_ns else "Global (None)"
        except: pass
        
        self.lbl_user.setText(f"User: {user}")
        self.lbl_date.setText(f"Date: {date_str}")
        
        self.val_ns.setText(src_ns)
        self.val_ns.setCursorPosition(0)
        
        self.val_fps.setText(str(meta.get('fps', '24')))
        self.val_ctls.setText(str(meta.get('controls', 0)))
        
        # --- Accurately generate the ID without the V1 folder! ---
        tags = meta.get("tags", [])
        if not tags and library_core and getattr(self, "widget", None):
            item_id = os.path.join(self.widget.relative_path, self.widget.name).replace("\\", "/").strip("/")
            tags = library_core.get_global_tags().get(item_id, [])
            
        if isinstance(tags, str):
            tags = [tags] if tags else []
        self.populate_tag_options(tags)
        
        self.val_path.setText(path)
        self.val_path.setCursorPosition(0)
        
        self.val_method.setText(f"{method} ({item_type.upper()})")
        
        if is_pose:
            self.val_frames.setText("Pose")
            self.lbl_range.setEnabled(False)
            self.lbl_range_dash.setEnabled(False)
            self.spin_start.setEnabled(False)
            self.spin_end.setEnabled(False)
            self.lbl_paste_time.setEnabled(False)
            self.rb_time_orig.setEnabled(False)
            self.rb_time_curr.setChecked(True)
            self.rb_time_curr.setEnabled(False)
            self.lbl_paste_method.setEnabled(False)
            self.combo_method.setEnabled(False)
            self.btn_apply.setFocus()
        else:
            start = int(meta.get('start', 0))
            end = int(meta.get('end', 0))
            self.val_frames.setText(str(end - start + 1))
            self.lbl_range.setEnabled(True)
            self.lbl_range_dash.setEnabled(True)
            self.spin_start.setEnabled(True)
            self.spin_end.setEnabled(True)
            self.spin_start.setValue(start)
            self.spin_end.setValue(end)
            self.lbl_paste_time.setEnabled(True)
            self.rb_time_orig.setEnabled(True)
            self.rb_time_curr.setEnabled(True)
            self.lbl_paste_method.setEnabled(True)
            self.combo_method.setEnabled(True)
            method_idx = self.combo_method.findText(preferences.Prefs.library_last_paste_method())
            if method_idx >= 0:
                self.combo_method.setCurrentIndex(method_idx)
            self.combo_method.setFocus()

        note = meta.get('note', '')
        if note:
            self.txt_note.setPlainText(note)
            self.txt_note.setVisible(True)
            self.lbl_note.setVisible(True)
        else:
            self.txt_note.setVisible(False)
            self.lbl_note.setVisible(False)

    def populate_tag_options(self, selected_tags=None):
        selected_tags = selected_tags or []
        all_tags = set(selected_tags)
        if library_core:
            global_tags = library_core.get_global_tags()
            for item_id, tag_list in global_tags.items():
                if os.path.exists(os.path.join(library_core.data_root, item_id)):
                    all_tags.update(tag_list)
        text = ", ".join(selected_tags) if selected_tags else ""
        self.val_tag.blockSignals(True)
        self.val_tag.clear()
        for tag in sorted(all_tags):
            self.val_tag.addItem(tag)
        self.val_tag.setEditText(text)
        if self.val_tag.lineEdit():
            self.val_tag.lineEdit().setCursorPosition(0)
        self.val_tag.blockSignals(False)

    def append_tag_choice(self, tag):
        current = [t.strip() for t in self.val_tag.currentText().replace(";", ",").split(",") if t.strip()]
        if tag and tag not in current:
            current.append(tag)
        self.val_tag.setEditText(", ".join(current))
        if self.val_tag.lineEdit():
            self.val_tag.lineEdit().setCursorPosition(0)

    def save_tags(self):
        if not library_core or not getattr(self, "widget", None):
            return

        raw = self.val_tag.currentText().replace(";", ",")
        tags = [t.strip() for t in raw.split(",") if t.strip()]
        
        # --- Accurately generate the ID without the V1 folder! ---
        item_id = os.path.join(self.widget.relative_path, self.widget.name).replace("\\", "/").strip("/")
        meta_path = os.path.join(self.widget.item_root, "meta.json")
        
        meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, "r") as fh:
                meta = json.load(fh)
        meta["tags"] = tags
        with open(meta_path, "w") as fh:
            json.dump(meta, fh, indent=4)
            
        library_core.update_global_tags(item_id, tags)
        self.populate_tag_options(tags)
        
        parent = self.parent()
        if parent and hasattr(parent, "current_item") and parent.current_item == self.widget:
            parent.current_item.meta["tags"] = tags
        if parent and hasattr(parent, "populate_tag_filter"):
            parent.populate_tag_filter()

    def emit_apply(self):
        self._remember_paste_method(self.combo_method.currentText())
        ns_mode = "selection"
        if self.rb_ns_picker.isChecked(): ns_mode = "picker"
        elif self.rb_ns_file.isChecked(): ns_mode = "file"
        
        data = {
            "namespace_mode": ns_mode,
            "mirror": self.grp_mirror.isEnabled() and self.grp_mirror.isChecked(),
            "mirror_mode": "swap",
            "paste_method": self.combo_method.currentText(),
            "paste_time": "original" if self.rb_time_orig.isChecked() else "current",
            "start_frame": self.spin_start.value(),
            "end_frame": self.spin_end.value()
        }
        if self.rb_l2r.isChecked(): data["mirror_mode"] = "l2r"
        elif self.rb_r2l.isChecked(): data["mirror_mode"] = "r2l"
        
        self.apply_triggered.emit(data)
        self.close()

    def _remember_paste_method(self, method):
        global _last_paste_method
        from ARTools import preferences
        if method:
            _last_paste_method = method
            preferences.Prefs.set_library_last_paste_method(method)

    def set_namespace_mode_ui(self, mode):
        self.bg_ns.blockSignals(True)
        if mode == "picker":
            self.rb_ns_picker.setChecked(True)
        elif mode == "file":
            self.rb_ns_file.setChecked(True)
        else:
            self.rb_ns_sel.setChecked(True)
        self.bg_ns.blockSignals(False)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.old_pos = QtGui.QCursor.pos()

    def mouseMoveEvent(self, event):
        if getattr(self, 'old_pos', None) is not None:
            delta = QtGui.QCursor.pos() - self.old_pos
            self.move(self.pos() + delta)
            self.old_pos = QtGui.QCursor.pos()

    def mouseReleaseEvent(self, event):
        self.old_pos = None

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.emit_apply()
            event.accept()
            return
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super(PropertySatellite, self).keyPressEvent(event)

# -------------------------------------------------------------------------
# ICONS FOR LIBRARY FOLDERS
# -------------------------------------------------------------------------
class CodeIcon:
    """Generates standalone icons purely from code (built-in emojis, pasted emojis, or monograms)."""
    _cache = {}

    CATEGORIES = [
        ("Body", [
            ("Eye", "👁️"), ("Eyes / Darts", "👀"), ("Lips / LipSync", "👄"),
            ("Tongue", "👅"), ("Expressions", "😁"), ("Ear", "👂"),
            ("Nose", "👃"), ("Palm / Fingers", "🖐️"), ("Fist", "✊"),
            ("Hand Gestures", "✌️"), ("Thumbs Up", "👍"), ("Arm", "💪"),
            ("Leg", "🦵"), ("Foot", "🦶"), ("Rig / Bone", "🦴")
        ]),
        ("Actions", [
            ("Walk", "🚶"), ("Run", "🏃"), ("Jump / Parkour", "🤸"),
            ("Dance", "💃"), ("Fight / Combat", "🥊"), ("Weapons", "⚔️"),
            ("Archery", "🏹"), ("Sit / Idle", "🪑"), ("Sleep", "💤"),
            ("Dialogue / Acting", "🗣️")
        ]),
        ("Chars", [
            ("Full Human", "🧍"), ("Human Head", "👤"), ("Crowd / Group", "👥"),
            ("Hero", "🦸"), ("Robot / Mech", "🤖"), ("Creature / Monster", "👾"),
            ("Dragon", "🐉"), ("Full Animal", "🐕"), ("Quadruped / Cat", "🐈"),
            ("Horse", "🐎"), ("Animal Head", "🐶"), ("Bird", "🦅"),
            ("Bird Head", "🦜"), ("Aquatic", "🐟"), ("Insect", "🦋")
        ]),
        ("Props", [
            ("Prop", "📦"), ("Cloth / Outfit", "👕"), ("Hat / Hair", "🎩"),
            ("Camera / Layout", "🎥"), ("Shot / Sequence", "🎬"), ("Car", "🚗"),
            ("Bicycle", "🚲"), ("Air / Flight", "✈️"), ("Boat", "⛵"),
            ("Tree", "🌳"), ("Magic / Sparkle", "✨"), ("Wind / Overlap", "💨"),
            ("Fire", "🔥"), ("Audio", "🎵")
        ]),
        ("Status", [
            ("Folder", "📁"), ("Star", "⭐"), ("Approved", "✅"),
            ("WIP / Rigging", "🛠️"), ("Review", "🔍"), ("Pinned", "📌"),
            ("Lock", "🔒"), ("Layer", "📑"), ("Book", "📖"),
            ("Bulb", "💡"), ("Warning", "⚠️"), ("No Entry", "⛔"),
            ("Delete", "❌"), ("Dustbin", "🗑️")
        ])
    ]

    ICON_MAP = {k: v for _, pairs in CATEGORIES for k, v in pairs}

    @staticmethod
    def get(name):
        key = str(name or "Folder").strip()
        if not key:
            key = "Folder"
        if key in CodeIcon._cache:
            return CodeIcon._cache[key]

        pixmap = QtGui.QPixmap(64, 64)
        pixmap.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        if key in CodeIcon.ICON_MAP:
            symbol = CodeIcon.ICON_MAP[key]
            font = painter.font()
            font.setPixelSize(46)
            painter.setFont(font)
            painter.drawText(pixmap.rect(), QtCore.Qt.AlignCenter, symbol)
        else:
            custom_text = key[:3]
            is_emoji = any(ord(c) > 127 for c in custom_text)
            if is_emoji:
                font = painter.font()
                font.setPixelSize(46)
                painter.setFont(font)
                painter.drawText(pixmap.rect(), QtCore.Qt.AlignCenter, custom_text)
            else:
                painter.setBrush(QtGui.QColor("#265468"))
                painter.setPen(QtGui.QPen(QtGui.QColor("#4FB8A7"), 3))
                painter.drawRoundedRect(QtCore.QRectF(4, 4, 56, 56), 12, 12)
                font = painter.font()
                font.setBold(True)
                font.setPixelSize(34 if len(custom_text) <= 2 else 24)
                painter.setFont(font)
                painter.setPen(QtGui.QColor("#FFFFFF"))
                painter.drawText(pixmap.rect(), QtCore.Qt.AlignCenter, custom_text.upper())

        painter.end()
        icon = QtGui.QIcon(pixmap)
        CodeIcon._cache[key] = icon
        return icon

# -------------------------------------------------------------------------
# BREADCRUMB NAVIGATOR & VISUAL FOLDERS
# -------------------------------------------------------------------------
class BreadcrumbWidget(QtWidgets.QWidget):
    path_clicked = QtCore.Signal(str)

    def __init__(self, parent=None):
        super(BreadcrumbWidget, self).__init__(parent)
        
        screen = QtWidgets.QApplication.primaryScreen()
        self.scale = max(1.0, screen.logicalDotsPerInch() / 96.0) if screen else 1.0
        
        exact_height = int(26 * self.scale)
        self.setFixedHeight(exact_height)
        
        self.main_layout = QtWidgets.QHBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        
        # 1. The Single Box Button (Icon Only!)
        self.btn_current = QtWidgets.QPushButton(" ▼")
        self.btn_current.setCursor(QtCore.Qt.PointingHandCursor)
        
        # --- CRITICAL FIX: Fixed policy keeps the button tight and compact! ---
        self.btn_current.setFixedHeight(exact_height)
        self.btn_current.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        
        # Default CSS Style
        self.base_style = f"""
            QPushButton {{ 
                background: #1A232B;
                border: 1px solid #2F3B45;
                padding: 0px {int(6 * self.scale)}px;
                border-radius: {int(4 * self.scale)}px;
                font-size: 9pt;
                font-weight: bold;
                text-align: center;
            }}
            QPushButton:hover {{ 
                border: 1px solid #51616D;
                background: #202B34;
            }}
            QPushButton:pressed {{
                background: #12171D;
            }}
        """
        self.btn_current.setStyleSheet(self.base_style + "color: #5285a6;")
        self.btn_current.clicked.connect(self.show_full_tree)
        
        self.main_layout.addWidget(self.btn_current)
        self.main_layout.addStretch()

    def build(self, current_path):
        self.current_path = current_path
        
        if not current_path:
            self.btn_current.setText(" ▼")
            self.btn_current.setStyleSheet(self.base_style + "color: #5285a6;")
            self.btn_current.setIcon(CodeIcon.get("Folder"))
            self.btn_current.setToolTip("Library Root")
            return

        folder_name = current_path.replace("\\", "/").split("/")[-1]
        
        # --- CRITICAL FIX: Text removed. Full name securely stored in Tooltip! ---
        self.btn_current.setText(" ▼")
        self.btn_current.setToolTip(folder_name) 
        
        meta = library_core.get_folder_meta(current_path) if library_core else {}
        
        # --- CRITICAL FIX: Dynamically color the ENTIRE box if a color is assigned ---
        if meta.get("color"):
            col = meta["color"]
            colored_box_style = f"""
                QPushButton {{ 
                    background: {col};
                    border: 1px solid {col};
                    padding: 0px {int(6 * self.scale)}px;
                    border-radius: {int(4 * self.scale)}px;
                    font-size: 9pt;
                    font-weight: bold;
                    color: #FFFFFF;
                }}
                QPushButton:hover {{ 
                    background: {col};
                    border: 1px solid #FFFFFF;
                }}
                QPushButton:pressed {{
                    background: #12171D;
                }}
            """
            self.btn_current.setStyleSheet(colored_box_style)
        else:
            # Fallback to default dark box
            self.btn_current.setStyleSheet(self.base_style + "color: #5285a6;")
        
        if meta.get("icon"): self.btn_current.setIcon(CodeIcon.get(meta["icon"]))
        else: self.btn_current.setIcon(CodeIcon.get("Folder"))

    def show_full_tree(self):
        """Spawns the full library tree inside a popup menu."""
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet("QMenu { background: #1A2129; border: 1px solid #555; border-radius: 4px; }")
        
        tree = QtWidgets.QTreeWidget(menu)
        tree.setHeaderHidden(True)
        tree.setStyleSheet("QTreeWidget { background: transparent; border: none; color: #DDD; font-weight: bold; } QTreeWidget::item { padding: 4px; } QTreeWidget::item:hover { background: #265468; } QTreeWidget::item:selected { background: #5285a6; }")
        tree.setMinimumWidth(320)
        tree.setMinimumHeight(450)
        
        root_item = QtWidgets.QTreeWidgetItem(["Library Root"])
        root_item.setData(0, QtCore.Qt.UserRole, "")
        root_item.setIcon(0, CodeIcon.get("Folder"))
        tree.addTopLevelItem(root_item)
        
        struct = library_core.get_structure() if library_core else {}
        
        # Recursively build the FULL library tree
        def _build_tree(parent_item, current_struct, current_path):
            for key in sorted(current_struct.keys()):
                this_path = os.path.join(current_path, key).replace("\\", "/")
                item = QtWidgets.QTreeWidgetItem([key])
                item.setData(0, QtCore.Qt.UserRole, this_path)
                
                meta = library_core.get_folder_meta(this_path)
                if meta.get("color"): item.setForeground(0, QtGui.QColor(meta["color"]))
                
                if meta.get("icon"): item.setIcon(0, CodeIcon.get(meta["icon"]))
                else: item.setIcon(0, CodeIcon.get("Folder"))
                
                parent_item.addChild(item)
                _build_tree(item, current_struct[key], this_path)
        
        _build_tree(root_item, struct, "")
        
        # --- Smart Path Expansion & Highlighting ---
        target_item = root_item
        iterator = QtWidgets.QTreeWidgetItemIterator(tree)
        while iterator.value():
            item = iterator.value()
            if item.data(0, QtCore.Qt.UserRole) == (self.current_path or ""):
                target_item = item
                break
            iterator += 1
            
        # Expand ONLY the parents upward to reveal the target
        p = target_item
        while p:
            p.setExpanded(True)
            p = p.parent()
            
        tree.setCurrentItem(target_item)
        tree.scrollToItem(target_item, QtWidgets.QAbstractItemView.PositionAtCenter)
        
        # Connect clicking to navigate instantly
        def on_item_clicked(item, col):
            path = item.data(0, QtCore.Qt.UserRole)
            self.path_clicked.emit(path)
            menu.close()
            
        tree.itemClicked.connect(on_item_clicked)
        
        # Inject tree into menu and display
        action = QtWidgets.QWidgetAction(menu)
        action.setDefaultWidget(tree)
        menu.addAction(action)
        menu.exec_(self.btn_current.mapToGlobal(QtCore.QPoint(0, self.btn_current.height())))

class FolderCustomizerDialog(QtWidgets.QDialog):
    PALETTE_COLORS = [
        "#5285a6", "#2980b9", "#38BDF8", "#06B6D4", "#16a085", "#1abc9c",
        "#2ecc71", "#27ae60", "#84CC16", "#65A30D", "#6EE7B7", "#14B8A6",
        "#f1c40f", "#f39c12", "#e67e22", "#d35400", "#F97316", "#e74c3c",
        "#c0392b", "#E11D48", "#e84393", "#fd79a8", "#8e44ad", "#a855f7",
        "#6366F1", "#DDA0DD", "#87CEFA", "#bdc3c7", "#7f8c8d", "#34495e"
    ]

    QUICK_PRESETS = [
        ("Hands", "Palm / Fingers", "#F97316"),
        ("LipSync", "Lips / LipSync", "#e84393"),
        ("Cycles", "Run", "#2980b9"),
        ("Acting", "Dialogue / Acting", "#a855f7"),
        ("Props", "Prop", "#f39c12"),
        ("Approved", "Approved", "#27ae60")
    ]

    def __init__(self, current_meta, folder_name="Folder", parent=None):
        QtWidgets.QDialog.__init__(self, parent)
        self.setWindowTitle(f"Customize Folder — {folder_name}")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        self.resize(450, 640)
        self.setMinimumSize(430, 600)
        self.setStyleSheet("""
            QDialog { background-color: #12171D; color: #E8EEF2; }
            QLabel { color: #DCE5EA; }
            QLineEdit {
                background: #1A232B; color: #F1F5F7; border: 1px solid #2F3B45;
                border-radius: 5px; padding: 4px 8px; font-size: 9pt;
            }
            QLineEdit:focus { border: 1px solid #4FB8A7; }
            QTabWidget::pane {
                border: 1px solid #29323B; border-radius: 6px; background: #161D24;
            }
            QTabBar::tab {
                background: #1A232B; color: #9FB0BC; padding: 5px 10px;
                border-top-left-radius: 5px; border-top-right-radius: 5px;
                margin-right: 2px; font-weight: bold; font-size: 8pt;
            }
            QTabBar::tab:selected { background: #265468; color: #FFFFFF; }
            QScrollArea { background: transparent; border: none; }
            QCheckBox { color: #B8C6D0; spacing: 6px; font-size: 9pt; }
        """)

        self.folder_name = folder_name or "Folder"
        self.result_meta = {
            "color": current_meta.get("color", ""),
            "icon": current_meta.get("icon", "")
        }
        self.color_btns = []
        self.icon_btns = {}

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # --- 1. LIVE PREVIEW BANNER ---
        preview_box = QtWidgets.QFrame()
        preview_box.setStyleSheet("QFrame { background: #171E26; border: 1px solid #29323B; border-radius: 8px; }")
        prev_lay = QtWidgets.QHBoxLayout(preview_box)
        prev_lay.setContentsMargins(10, 6, 10, 6)
        prev_lay.addWidget(QtWidgets.QLabel("<b>Preview:</b>"))

        self.btn_preview_pill = QtWidgets.QPushButton(f"  {self.folder_name}  ▼")
        self.btn_preview_pill.setEnabled(False)
        self.btn_preview_pill.setIconSize(QtCore.QSize(20, 20))
        self.btn_preview_pill.setFixedHeight(30)
        prev_lay.addWidget(self.btn_preview_pill)
        prev_lay.addStretch()

        self.lbl_preview_tree = QtWidgets.QLabel(self.folder_name)
        self.lbl_preview_tree.setStyleSheet("font-weight: bold; font-size: 9pt;")
        prev_lay.addWidget(self.lbl_preview_tree)
        layout.addWidget(preview_box)

        # --- 2. ONE-CLICK STUDIO QUICK PRESETS ---
        preset_lay = QtWidgets.QHBoxLayout()
        preset_lay.setSpacing(4)
        for p_label, p_icon, p_col in self.QUICK_PRESETS:
            p_btn = QtWidgets.QPushButton(p_label)
            p_btn.setIcon(CodeIcon.get(p_icon))
            p_btn.setIconSize(QtCore.QSize(16, 16))
            p_btn.setFixedHeight(28)
            p_btn.setCursor(QtCore.Qt.PointingHandCursor)
            p_btn.setStyleSheet(f"""
                QPushButton {{
                    background: #1A232B; color: #E8EEF2; border: 1px solid {p_col};
                    border-radius: 5px; padding: 2px 6px; font-size: 8pt; font-weight: bold;
                }}
                QPushButton:hover {{ background: {p_col}; color: #FFFFFF; }}
            """)
            p_btn.clicked.connect(partial(self._apply_quick_preset, p_icon, p_col))
            preset_lay.addWidget(p_btn)
        layout.addLayout(preset_lay)

        # --- 3. COLOR PALETTE (5x6 CURATED + RESET + CUSTOM) ---
        col_head = QtWidgets.QHBoxLayout()
        col_head.addWidget(QtWidgets.QLabel("<b>Folder Color Tag:</b>"))
        col_head.addStretch()

        self.btn_col_reset = QtWidgets.QPushButton("✕ Default")
        self.btn_col_reset.setFixedHeight(22)
        self.btn_col_reset.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_col_reset.setStyleSheet("QPushButton { background: #1A232B; color: #B0BEC5; border: 1px solid #384652; border-radius: 4px; padding: 0 8px; font-size: 8pt; font-weight: bold; } QPushButton:hover { border-color: #FFFFFF; color: #FFFFFF; }")
        self.btn_col_reset.clicked.connect(partial(self.select_color, ""))
        col_head.addWidget(self.btn_col_reset)

        self.btn_col_custom = QtWidgets.QPushButton("🎨 Custom...")
        self.btn_col_custom.setFixedHeight(22)
        self.btn_col_custom.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_col_custom.clicked.connect(self._pick_custom_color)
        col_head.addWidget(self.btn_col_custom)
        layout.addLayout(col_head)

        color_grid = QtWidgets.QGridLayout()
        color_grid.setSpacing(4)
        for i, hex_col in enumerate(self.PALETTE_COLORS):
            btn = QtWidgets.QPushButton("")
            btn.setFixedHeight(24)
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.setToolTip(hex_col)
            btn.clicked.connect(partial(self.select_color, hex_col))
            color_grid.addWidget(btn, i // 6, i % 6)
            self.color_btns.append((hex_col, btn))
        layout.addLayout(color_grid)

        self.chk_apply_subfolders = QtWidgets.QCheckBox("Apply color to all subfolders (keeps each subfolder's icon)")
        layout.addWidget(self.chk_apply_subfolders)

        # --- 4. CATEGORIZED ICONS + INSTANT SEARCH ---
        icon_head = QtWidgets.QHBoxLayout()
        icon_head.addWidget(QtWidgets.QLabel("<b>Folder Icon:</b>"))
        icon_head.addStretch()
        self.inp_icon_search = QtWidgets.QLineEdit()
        self.inp_icon_search.setPlaceholderText("Search icon (e.g. eye, lips, palm)...")
        self.inp_icon_search.setFixedWidth(210)
        self.inp_icon_search.textChanged.connect(self._on_icon_search)
        icon_head.addWidget(self.inp_icon_search)

        self.btn_icon_reset = QtWidgets.QPushButton("✕ Default")
        self.btn_icon_reset.setFixedHeight(24)
        self.btn_icon_reset.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_icon_reset.setStyleSheet("QPushButton { background: #1A232B; color: #B0BEC5; border: 1px solid #384652; border-radius: 4px; padding: 0 8px; font-size: 8pt; font-weight: bold; } QPushButton:hover { border-color: #FFFFFF; color: #FFFFFF; }")
        self.btn_icon_reset.clicked.connect(partial(self.select_icon, ""))
        icon_head.addWidget(self.btn_icon_reset)
        layout.addLayout(icon_head)

        self.icon_stack = QtWidgets.QStackedWidget()
        self.icon_stack.setFixedHeight(175)

        self.icon_tabs = QtWidgets.QTabWidget()
        for cat_name, pairs in CodeIcon.CATEGORIES:
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            holder = QtWidgets.QWidget()
            holder.setStyleSheet("background: transparent;")
            grid = QtWidgets.QGridLayout(holder)
            grid.setContentsMargins(6, 6, 6, 6)
            grid.setSpacing(5)
            for idx, (iname, _) in enumerate(pairs):
                btn = self._make_icon_btn(iname)
                grid.addWidget(btn, idx // 6, idx % 6)
                self.icon_btns[iname] = btn
            grid.setRowStretch((len(pairs) // 6) + 1, 1)
            scroll.setWidget(holder)
            self.icon_tabs.addTab(scroll, cat_name)
        self.icon_stack.addWidget(self.icon_tabs)

        self.search_scroll = QtWidgets.QScrollArea()
        self.search_scroll.setWidgetResizable(True)
        self.search_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.search_scroll.setStyleSheet("QScrollArea { background: #161D24; border: 1px solid #29323B; border-radius: 6px; }")
        self.search_holder = QtWidgets.QWidget()
        self.search_holder.setStyleSheet("background: transparent;")
        self.search_grid = QtWidgets.QGridLayout(self.search_holder)
        self.search_grid.setContentsMargins(6, 6, 6, 6)
        self.search_grid.setSpacing(5)
        self.search_scroll.setWidget(self.search_holder)
        self.icon_stack.addWidget(self.search_scroll)

        layout.addWidget(self.icon_stack)

        # --- 5. CUSTOM EMOJI OR MONOGRAM ---
        custom_row = QtWidgets.QHBoxLayout()
        custom_row.addWidget(QtWidgets.QLabel("Custom Emoji / Tag:"))
        self.inp_custom_icon = QtWidgets.QLineEdit()
        self.inp_custom_icon.setMaxLength(4)
        self.inp_custom_icon.setPlaceholderText("e.g. FK, IK, L, R or paste emoji")
        self.inp_custom_icon.textEdited.connect(self._on_custom_icon_edited)
        custom_row.addWidget(self.inp_custom_icon, 1)
        layout.addLayout(custom_row)

        # --- 6. APPLY BUTTON ---
        btn_apply = QtWidgets.QPushButton("Apply Visuals")
        btn_apply.setFixedHeight(34)
        btn_apply.setCursor(QtCore.Qt.PointingHandCursor)
        btn_apply.setStyleSheet("QPushButton { background-color: #2E8C74; color: white; font-weight: bold; font-size: 10pt; border-radius: 6px; border: none; } QPushButton:hover { background-color: #39A188; }")
        btn_apply.clicked.connect(self.accept)
        layout.addWidget(btn_apply)

        init_icon = self.result_meta["icon"]
        if init_icon and init_icon not in CodeIcon.ICON_MAP:
            self.inp_custom_icon.setText(init_icon)
        self.select_color(self.result_meta["color"])
        self.select_icon(init_icon)

    def _make_icon_btn(self, iname):
        btn = QtWidgets.QPushButton("")
        btn.setFixedSize(52, 42)
        btn.setIcon(CodeIcon.get(iname))
        btn.setIconSize(QtCore.QSize(26, 26))
        btn.setToolTip(iname)
        btn.setCursor(QtCore.Qt.PointingHandCursor)
        btn.clicked.connect(partial(self.select_icon, iname))
        return btn

    def _style_color_btn(self, btn, hex_col, is_selected):
        border = "2px solid #FFFFFF" if is_selected else "1px solid #0E1318"
        btn.setStyleSheet(f"QPushButton {{ background-color: {hex_col}; border: {border}; border-radius: 4px; }} QPushButton:hover {{ border: 2px solid #DCE5EA; }}")

    def _style_icon_btn(self, btn, is_selected):
        if is_selected:
            btn.setStyleSheet("QPushButton { background-color: #265468; border: 2px solid #FFFFFF; border-radius: 6px; }")
        else:
            btn.setStyleSheet("QPushButton { background-color: #1F2933; border: 1px solid #2F3B45; border-radius: 6px; } QPushButton:hover { background-color: #283642; border-color: #4FB8A7; }")

    def _apply_quick_preset(self, icon_name, hex_col, *args):
        self.inp_custom_icon.blockSignals(True)
        self.inp_custom_icon.clear()
        self.inp_custom_icon.blockSignals(False)
        self.select_color(hex_col)
        self.select_icon(icon_name)

    def _pick_custom_color(self, *args):
        cur = self.result_meta.get("color", "")
        initial = QtGui.QColor(cur) if cur else QtGui.QColor("#5285a6")
        col = QtWidgets.QColorDialog.getColor(initial, self, "Pick Custom Folder Color")
        if col.isValid():
            self.select_color(col.name())

    def _on_icon_search(self, text):
        q = (text or "").strip().lower()
        if not q:
            self.icon_stack.setCurrentIndex(0)
            return

        while self.search_grid.count():
            item = self.search_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        matches = []
        for cat_name, pairs in CodeIcon.CATEGORIES:
            cat_l = cat_name.lower()
            for iname, _ in pairs:
                if q in iname.lower() or q in cat_l:
                    matches.append(iname)

        if not matches:
            lbl = QtWidgets.QLabel("No matching icons — type a custom emoji or tag below.")
            lbl.setStyleSheet("color: #8B98A4; font-size: 9pt; padding: 12px;")
            lbl.setAlignment(QtCore.Qt.AlignCenter)
            self.search_grid.addWidget(lbl, 0, 0, 1, 6)
        else:
            cur_icon = self.result_meta.get("icon", "")
            for idx, iname in enumerate(matches):
                btn = self._make_icon_btn(iname)
                self._style_icon_btn(btn, iname == cur_icon)
                self.search_grid.addWidget(btn, idx // 6, idx % 6)
            self.search_grid.setRowStretch((len(matches) // 6) + 1, 1)

        self.icon_stack.setCurrentIndex(1)

    def _on_custom_icon_edited(self, text):
        clean = (text or "").strip()
        self.select_icon(clean, from_custom=True)

    def _update_preview(self):
        col = self.result_meta.get("color", "")
        icon_name = self.result_meta.get("icon", "") or "Folder"
        self.btn_preview_pill.setIcon(CodeIcon.get(icon_name))
        if col:
            self.btn_preview_pill.setStyleSheet(f"QPushButton {{ background: {col}; border: 1px solid {col}; border-radius: 5px; padding: 0 10px; color: #FFFFFF; font-weight: bold; font-size: 9pt; }}")
            self.lbl_preview_tree.setStyleSheet(f"color: {col}; font-weight: bold; font-size: 9pt;")
        else:
            self.btn_preview_pill.setStyleSheet("QPushButton { background: #1A232B; border: 1px solid #2F3B45; border-radius: 5px; padding: 0 10px; color: #5285a6; font-weight: bold; font-size: 9pt; }")
            self.lbl_preview_tree.setStyleSheet("color: #DDDDDD; font-weight: bold; font-size: 9pt;")

    def select_color(self, hex_col, *args):
        self.result_meta["color"] = hex_col or ""
        matched_palette = False
        for c, b in self.color_btns:
            is_sel = (c.lower() == self.result_meta["color"].lower()) if self.result_meta["color"] else False
            if is_sel:
                matched_palette = True
            self._style_color_btn(b, c, is_sel)

        if self.result_meta["color"] and not matched_palette:
            self.btn_col_custom.setStyleSheet(f"QPushButton {{ background: {self.result_meta['color']}; color: #FFFFFF; border: 2px solid #FFFFFF; border-radius: 4px; padding: 0 8px; font-size: 8pt; font-weight: bold; }}")
        else:
            self.btn_col_custom.setStyleSheet("QPushButton { background: #1A232B; color: #DCE5EA; border: 1px solid #384652; border-radius: 4px; padding: 0 8px; font-size: 8pt; font-weight: bold; } QPushButton:hover { border-color: #4FB8A7; }")

        self._update_preview()

    def select_icon(self, icon_name, from_custom=False, *args):
        self.result_meta["icon"] = icon_name or ""
        if not from_custom:
            self.inp_custom_icon.blockSignals(True)
            self.inp_custom_icon.setText("" if (not icon_name or icon_name in CodeIcon.ICON_MAP) else icon_name)
            self.inp_custom_icon.blockSignals(False)

        for iname, btn in self.icon_btns.items():
            self._style_icon_btn(btn, iname == self.result_meta["icon"])

        if self.icon_stack.currentIndex() == 1:
            for i in range(self.search_grid.count()):
                w = self.search_grid.itemAt(i).widget()
                if isinstance(w, QtWidgets.QPushButton):
                    self._style_icon_btn(w, w.toolTip() == self.result_meta["icon"])

        self._update_preview()

class SidePanelSatellite(QtWidgets.QDialog):
    def __init__(self, browser_parent):
        super(SidePanelSatellite, self).__init__(browser_parent)
        self.browser = browser_parent
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        
        s = self.browser.scale
        self.setFixedWidth(int(220 * s))
        
        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.frame = QtWidgets.QFrame()
        self.frame.setStyleSheet(f"QFrame {{ background-color: #12171D; border: 1px solid #29323B; border-radius: {int(6*s)}px; }}")
        lay = QtWidgets.QVBoxLayout(self.frame)
        lay.setContentsMargins(int(8*s), int(8*s), int(8*s), int(8*s))
        lay.setSpacing(int(6*s))
        
        toggle_lay = QtWidgets.QHBoxLayout()
        toggle_lay.setSpacing(0)
        self.btn_tab_folders = QtWidgets.QPushButton("📁 Folders")
        self.btn_tab_sets = QtWidgets.QPushButton("🎯 Sets")
        self.btn_tab_folders.setCheckable(True); self.btn_tab_folders.setChecked(True)
        self.btn_tab_sets.setCheckable(True)
        
        style = "QPushButton { background: #1A2129; color: #888; border: 1px solid #333; padding: 6px; font-weight: bold; } QPushButton:checked { background: #265468; color: white; border-color: #265468; }"
        self.btn_tab_folders.setStyleSheet(style + f"border-top-left-radius: {int(4*s)}px; border-bottom-left-radius: {int(4*s)}px;")
        self.btn_tab_sets.setStyleSheet(style + f"border-top-right-radius: {int(4*s)}px; border-bottom-right-radius: {int(4*s)}px;")
        
        toggle_lay.addWidget(self.btn_tab_folders)
        toggle_lay.addWidget(self.btn_tab_sets)
        lay.addLayout(toggle_lay)
        
        self.stack = QtWidgets.QStackedWidget()
        lay.addWidget(self.stack)
        
        # --- FOLDERS PAGE ---
        self.page_folders = QtWidgets.QWidget()
        f_lay = QtWidgets.QVBoxLayout(self.page_folders)
        f_lay.setContentsMargins(0, 4, 0, 0)
        self.tree_folders = QtWidgets.QTreeWidget()
        self.tree_folders.setHeaderHidden(True)
        self.tree_folders.setStyleSheet(f"background: #1A2129; border: 1px solid #333; color: #DDD; border-radius: {int(4*s)}px; outline: none;")
        self.tree_folders.itemClicked.connect(self.on_folder_clicked)
        self.tree_folders.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.tree_folders.customContextMenuRequested.connect(self.show_folder_context)
        f_lay.addWidget(self.tree_folders)
        self.stack.addWidget(self.page_folders)
        
        # --- SETS PAGE ---
        self.page_sets = QtWidgets.QWidget()
        s_lay = QtWidgets.QVBoxLayout(self.page_sets)
        s_lay.setContentsMargins(0, 4, 0, 0)
        self.chk_inherit = QtWidgets.QCheckBox("Use Top Selection List")
        self.chk_inherit.setStyleSheet(f"color: #A0B0BA; font-size: {int(9*s)}px; border: none;")
        self.chk_inherit.toggled.connect(self.on_inherit_toggled)
        s_lay.addWidget(self.chk_inherit)
        
        self.list_sets = QtWidgets.QListWidget()
        self.list_sets.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
        self.list_sets.setToolTip("Click: Select Set\nShift+Click: Add to Selection\nCtrl+Click: Deselect from Selection")
        self.list_sets.setStyleSheet(f"background: #1A2129; border: 1px solid #333; color: #DDD; border-radius: {int(4*s)}px; outline: none;")
        self.list_sets.itemClicked.connect(self.on_set_clicked)
        self.list_sets.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list_sets.customContextMenuRequested.connect(self.show_set_context)
        s_lay.addWidget(self.list_sets)
        
        self.btn_add = QtWidgets.QPushButton("Add Selected")
        self.btn_add.setFixedHeight(int(26*s))
        self.btn_add.setStyleSheet(f"background-color: #265468; border-radius: {int(4*s)}px; font-weight: bold; color: white;")
        self.btn_add.clicked.connect(self.browser.add_selection_set)
        s_lay.addWidget(self.btn_add)
        self.stack.addWidget(self.page_sets)
        
        self.main_layout.addWidget(self.frame)
        
        self.btn_tab_folders.clicked.connect(lambda: self.switch_tab(0))
        self.btn_tab_sets.clicked.connect(lambda: self.switch_tab(1))

    def switch_tab(self, idx):
        self.btn_tab_folders.setChecked(idx == 0)
        self.btn_tab_sets.setChecked(idx == 1)
        self.stack.setCurrentIndex(idx)

    # -- FOLDERS LOGIC --
    def refresh_folders(self):
        self.tree_folders.clear()
        if not library_core: return
        struct = library_core.get_structure()
        pinned = library_core.get_global_pinned_folders()
        
        # --- CRITICAL UPDATE 1: Root Folder uses CodeIcon ---
        root_item = QtWidgets.QTreeWidgetItem(["Library Root"])
        root_item.setData(0, QtCore.Qt.UserRole, "")
        root_item.setIcon(0, CodeIcon.get("Folder")) 
        self.tree_folders.addTopLevelItem(root_item)
        
        if pinned:
            pin_root = QtWidgets.QTreeWidgetItem(["Pinned Folders"])
            pin_root.setForeground(0, QtGui.QColor("#F5B041"))
            pin_root.setData(0, QtCore.Qt.UserRole, "__pinned_header__")
            self.tree_folders.addTopLevelItem(pin_root)
            for p_path in pinned:
                name = p_path.split("/")[-1]
                p_item = QtWidgets.QTreeWidgetItem([name])
                p_item.setData(0, QtCore.Qt.UserRole, p_path)
                
                # --- CRITICAL UPDATE 2: Pinned items use CodeIcon Star ---
                p_item.setIcon(0, CodeIcon.get("Star"))
                
                meta = library_core.get_folder_meta(p_path)
                if meta.get("color"): p_item.setForeground(0, QtGui.QColor(meta["color"]))
                pin_root.addChild(p_item)

        def _build_tree(parent_item, current_struct, current_path):
            for key in sorted(current_struct.keys()):
                this_path = os.path.join(current_path, key).replace("\\", "/")
                item = QtWidgets.QTreeWidgetItem([key])
                item.setData(0, QtCore.Qt.UserRole, this_path)
                
                meta = library_core.get_folder_meta(this_path)
                if meta.get("color"): item.setForeground(0, QtGui.QColor(meta["color"]))
                
                # --- Process Maya's internal icons properly! ---
                if meta.get("icon"): item.setIcon(0, CodeIcon.get(meta["icon"]))
                else: item.setIcon(0, CodeIcon.get("Folder"))
                
                parent_item.addChild(item)
                _build_tree(item, current_struct[key], this_path)

        _build_tree(root_item, struct, "")
        root_item.setExpanded(True)
        if pinned: pin_root.setExpanded(True)

    def sync_folder_selection(self, rel_path):
        target_item = None
        iterator = QtWidgets.QTreeWidgetItemIterator(self.tree_folders)
        
        while iterator.value():
            item = iterator.value()
            # 1. Force collapse everything (except top headers) to keep UI clean
            if item.parent(): item.setExpanded(False)
            
            # 2. Find the active folder
            if item.data(0, QtCore.Qt.UserRole) == (rel_path or ""):
                target_item = item
            iterator += 1

        if target_item:
            # 3. Expand only the direct path to the active folder
            p = target_item
            while p:
                p.setExpanded(True)
                p = p.parent()
            
            # 4. Highlight it beautifully and scroll to it!
            self.tree_folders.setCurrentItem(target_item)
            self.tree_folders.scrollToItem(target_item, QtWidgets.QAbstractItemView.PositionAtCenter)

    def on_folder_clicked(self, item, col):
        path = item.data(0, QtCore.Qt.UserRole)
        if path == "__pinned_header__": return
        self.browser.set_current_path(path)

    def show_folder_context(self, pos):
        item = self.tree_folders.itemAt(pos)
        if not item: return
        rel_path = item.data(0, QtCore.Qt.UserRole)
        if rel_path == "__pinned_header__": return

        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet("QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; } QMenu::item:selected { background: #4CAF50; }")
        
        if rel_path != "":
            menu.addAction("Customize Visuals...", lambda: self.customize_folder(rel_path))
            meta = library_core.get_folder_meta(rel_path)
            is_pinned = meta.get("pin_global", False)
            menu.addAction("Unpin from Top" if is_pinned else "Pin to Top (Global)", lambda: self.toggle_pin(rel_path, not is_pinned))
            menu.addSeparator()

        menu.addAction("New Folder", lambda: self.browser.create_new_folder(rel_path))
        
        if rel_path != "":
            menu.addAction("Rename", lambda: self.rename_folder(rel_path))
            menu.addAction("Delete", lambda: self.delete_folder(rel_path))
        
        menu.addSeparator()
        menu.addAction("Open in OS", lambda: self.browser.open_current_location())
        menu.exec_(self.tree_folders.mapToGlobal(pos))

    def customize_folder(self, rel_path):
        meta = library_core.get_folder_meta(rel_path)
        folder_name = rel_path.replace("\\", "/").split("/")[-1]
        dlg = FolderCustomizerDialog(meta, folder_name=folder_name, parent=self)
        if dlg.exec_():
            library_core.set_folder_meta(rel_path, dlg.result_meta)
            if dlg.chk_apply_subfolders.isChecked():
                library_core.set_folder_meta_recursive(rel_path, {"color": dlg.result_meta.get("color", "")})
            self.refresh_folders()
            self.sync_folder_selection(self.browser.current_path)
            if hasattr(self.browser, "breadcrumb"):
                self.browser.breadcrumb.build(self.browser.current_path or "")
            self.browser.refresh_grid()

    def toggle_pin(self, rel_path, state):
        library_core.set_folder_meta(rel_path, {"pin_global": state})
        self.refresh_folders()

    def rename_folder(self, rel_path):
        old_name = rel_path.split("/")[-1]
        new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename", "New Name:", text=old_name)
        if ok and new_name and new_name != old_name:
            if library_core.rename_folder(rel_path, new_name):
                self.browser.reload_lib()
            else: cmds.warning("Rename failed.")

    def delete_folder(self, rel_path):
        if QtWidgets.QMessageBox.question(self, "Delete", f"Delete folder?\n{rel_path}", QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
            library_core.delete_folder(rel_path)
            self.browser.reload_lib()

    # -- SETS LOGIC --
    def refresh_sets(self, path):
        self.list_sets.clear()
        if path is None: return
        local_sets, ancestor_list, use_inherited, has_ancestor = library_core.get_resolved_sets(path)
        
        self.chk_inherit.blockSignals(True)
        self.chk_inherit.setVisible(path != "")
        self.chk_inherit.setEnabled(has_ancestor)
        self.chk_inherit.setChecked(use_inherited)
        self.chk_inherit.blockSignals(False)
        
        overridden = set(local_sets.keys())
        for anc_name, anc_sets in ancestor_list:
            header = QtWidgets.QListWidgetItem(f"--- {anc_name} ---")
            header.setTextAlignment(QtCore.Qt.AlignCenter)
            header.setForeground(QtGui.QColor("#7A8B99"))
            header.setFlags(QtCore.Qt.NoItemFlags)
            self.list_sets.addItem(header)
            for name in sorted(anc_sets.keys()):
                if name not in overridden:
                    item = QtWidgets.QListWidgetItem(name)
                    item.setForeground(QtGui.QColor("#F5B041"))
                    item.setData(QtCore.Qt.UserRole, "inherited")
                    item.setData(QtCore.Qt.UserRole + 1, name)
                    self.list_sets.addItem(item)

        if ancestor_list and local_sets:
            header = QtWidgets.QListWidgetItem("--- Local ---")
            header.setTextAlignment(QtCore.Qt.AlignCenter)
            header.setForeground(QtGui.QColor("#7A8B99"))
            header.setFlags(QtCore.Qt.NoItemFlags)
            self.list_sets.addItem(header)

        for name in sorted(local_sets.keys()):
            item = QtWidgets.QListWidgetItem(name)
            item.setForeground(QtGui.QColor("#FFFFFF"))
            item.setData(QtCore.Qt.UserRole, "local")
            item.setData(QtCore.Qt.UserRole + 1, name)
            self.list_sets.addItem(item)

    def on_inherit_toggled(self, state):
        library_core.set_inheritance_flag(self.browser.current_path, state)
        self.refresh_sets(self.browser.current_path)

    def on_set_clicked(self, item):
        if item.flags() == QtCore.Qt.NoItemFlags:
            return
        mods = QtWidgets.QApplication.keyboardModifiers()
        if mods & QtCore.Qt.ControlModifier:
            mode = "deselect"
            item.setSelected(False)
        elif mods & QtCore.Qt.ShiftModifier:
            mode = "add"
            item.setSelected(True)
        else:
            mode = "replace"
            self.list_sets.clearSelection()
            item.setSelected(True)
        raw_name = item.data(QtCore.Qt.UserRole + 1) or item.text()
        self.browser.select_set_controls(raw_name, self.browser.current_path, mode=mode)
    
    def show_set_context(self, pos):
        item = self.list_sets.itemAt(pos)
        if not item: return
        is_inherited = item.data(QtCore.Qt.UserRole) == "inherited"
        raw_name = item.data(QtCore.Qt.UserRole + 1) or item.text()
        
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet("QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; } QMenu::item:selected { background: #4CAF50; }")
        menu.addAction("Select Controls", lambda: self.browser.select_set_controls(raw_name, self.browser.current_path))
        menu.addSeparator()
        
        act_upd = menu.addAction("Update with Selected", lambda: self.browser.update_selection_set(raw_name))
        act_ren = menu.addAction("Rename Set", lambda: self.browser.rename_selection_set(raw_name))
        act_del = menu.addAction("Delete Set", lambda: self.browser.delete_selection_set(raw_name))
        
        if is_inherited: act_upd.setEnabled(False); act_ren.setEnabled(False); act_del.setEnabled(False)
        menu.exec_(self.list_sets.mapToGlobal(pos))

# -------------------------------------------------------------------------
# VIRTUALIZED MODEL / DELEGATE / VIEW (FLAT GRID ENGINE)
# -------------------------------------------------------------------------
class LibraryItemRecord(object):
    def __init__(self, item_id, name, relative_path, thumb_path, item_root, meta, versions=None, current_version=None, updated_at=0.0, is_favorite=False):
        self.item_id = item_id
        self.name = name
        self.relative_path = relative_path
        self.thumb_path = thumb_path
        self.item_root = item_root
        self.meta = meta or {}
        self.versions = list(versions or ["V1"])
        self.current_version = current_version or (self.versions[-1] if self.versions else "V1")
        self.updated_at = float(updated_at or 0.0)
        self.is_favorite = bool(is_favorite)
        self.is_selected = False
        self.pixmaps = []
        self.sequence_loaded = False
        self.sequence_loading = False
        self.cover_requested = False

    def cache_key(self):
        return f"{self.item_root}|{int(self.updated_at)}"

    def update(self):
        pass


class LibraryModel(QtCore.QAbstractListModel):
    def __init__(self, parent=None):
        QtCore.QAbstractListModel.__init__(self, parent)
        self.items = []
        self._row_map = {}

    def rowCount(self, parent=QtCore.QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.items)

    def data(self, index, role=QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        if row < 0 or row >= len(self.items):
            return None
        item = self.items[row]
        if role == QtCore.Qt.UserRole:
            return item
        if role == QtCore.Qt.DisplayRole:
            return item.name
        return None

    def set_items(self, items):
        self.beginResetModel()
        self.items = list(items)
        self._row_map = {itm.item_id: idx for idx, itm in enumerate(self.items)}
        self.endResetModel()

    def row_for_item(self, item):
        if not item:
            return -1
        row = self._row_map.get(item.item_id, -1)
        if 0 <= row < len(self.items) and self.items[row] is item:
            return row
        return -1


class LibraryItemDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, browser, parent=None):
        QtWidgets.QStyledItemDelegate.__init__(self, parent)
        self.browser = browser
        icons_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "icons"))
        self.pose_icon = QtGui.QIcon(os.path.join(icons_dir, "lib_pose.svg"))
        self.anim_icon = QtGui.QIcon(os.path.join(icons_dir, "film_strip.svg"))
        self._icon_pix_cache = {}

    def sizeHint(self, option, index):
        return self.browser._cell_size

    def version_rect(self, cell_rect, item, show_detail):
        combo_w = max(36, (len(item.current_version) * 7) + 22)
        combo_h = 20
        grad_y = cell_rect.bottom() - 54
        text_y = grad_y + (10 if show_detail else 28)
        return QtCore.QRect(cell_rect.right() - combo_w - 8, text_y - 1, combo_w, combo_h)

    def slider_rect(self, cell_rect):
        return QtCore.QRect(cell_rect.left() + 6, cell_rect.bottom() - 15, max(10, cell_rect.width() - 12), 14)

    def _get_type_pixmaps(self, is_pose, size):
        key = (is_pose, size.width(), size.height())
        if key in self._icon_pix_cache:
            return self._icon_pix_cache[key]
        icon = self.pose_icon if is_pose else self.anim_icon
        pix = icon.pixmap(size)
        shadow = QtGui.QPixmap()
        if not pix.isNull():
            shadow = QtGui.QPixmap(pix.size())
            shadow.fill(QtCore.Qt.transparent)
            sp = QtGui.QPainter(shadow)
            sp.drawPixmap(0, 0, pix)
            sp.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
            sp.fillRect(shadow.rect(), QtGui.QColor(0, 0, 0, 210))
            sp.end()
        self._icon_pix_cache[key] = (pix, shadow)
        return pix, shadow

    def paint(self, painter, option, index):
        item = index.data(QtCore.Qt.UserRole)
        if not item:
            return

        view = self.browser.list_view
        show_detail = self.browser.show_thumbnail_detail
        rect = option.rect
        w, h = rect.width(), rect.height()
        if w <= 4 or h <= 4:
            return

        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        radius = 10.0
        outer_rect = QtCore.QRectF(rect.left() + 1, rect.top() + 1, w - 2, h - 2)
        clip_path = QtGui.QPainterPath()
        clip_path.addRoundedRect(outer_rect, radius, radius)
        painter.setClipPath(clip_path)

        is_pose = (item.meta.get("type", "anim") == "pose")
        is_hovered = (view._hovered_item is item)
        is_blending = (view._blending_item is item)
        type_col = QtGui.QColor("#4CAF50") if item.meta.get("method") == "local" else QtGui.QColor("#2196F3")

        painter.fillRect(rect, QtGui.QColor("#162028") if item.is_selected else QtGui.QColor("#10161C"))

        pix = None
        if is_hovered and len(item.pixmaps) > 1:
            f_idx = view._hover_frame_idx % len(item.pixmaps)
            pix = view.get_hover_pixmap(item, f_idx)
        if pix is None:
            pix = self.browser.get_cached_cover(item)
            if pix is None and not item.cover_requested:
                self.browser.request_cover_thumbnail(item)

        if pix is not None and not pix.isNull():
            pw, ph = pix.width(), pix.height()
            if pw > 0 and ph > 0:
                img_rect = QtCore.QRectF(rect.left() + 1, rect.top() + 1, w - 2, h - 2)
                scale = max(img_rect.width() / float(pw), img_rect.height() / float(ph))
                sw, sh = pw * scale, ph * scale
                sx = img_rect.center().x() - (sw * 0.5)
                sy = img_rect.center().y() - (sh * 0.5)
                painter.drawPixmap(QtCore.QRectF(sx, sy, sw, sh), pix, QtCore.QRectF(0, 0, pw, ph))
        else:
            painter.setPen(QtGui.QColor("#61717D"))
            painter.drawText(rect, QtCore.Qt.AlignCenter, "Loading..." if item.cover_requested else "No Image")

        top_glow = QtGui.QLinearGradient(rect.left(), rect.top(), rect.left(), rect.top() + 36)
        top_glow.setColorAt(0, QtGui.QColor(255, 255, 255, 28))
        top_glow.setColorAt(1, QtGui.QColor(255, 255, 255, 0))
        painter.fillRect(rect.left(), rect.top(), w, 36, top_glow)

        grad_height = 54
        grad_y = rect.bottom() - grad_height + 1
        grad = QtGui.QLinearGradient(rect.left(), grad_y, rect.left(), rect.bottom() + 1)
        grad.setColorAt(0, QtGui.QColor(0, 0, 0, 0))
        grad.setColorAt(1, QtGui.QColor(7, 10, 14, 235))
        painter.fillRect(rect.left(), grad_y, w, grad_height, grad)

        type_rect = QtCore.QRect(rect.left() + 8, rect.top() + 6, 24, 22)
        t_pix, t_shad = self._get_type_pixmaps(is_pose, type_rect.size())
        if not t_pix.isNull():
            if not t_shad.isNull():
                painter.setOpacity(0.5)
                painter.drawPixmap(type_rect.translated(1, 1), t_shad)
                painter.setOpacity(1.0)
            painter.drawPixmap(type_rect, t_pix)

        if item.is_favorite:
            star_font = painter.font()
            star_font.setPointSize(11)
            star_font.setBold(True)
            painter.setFont(star_font)
            painter.setPen(QtGui.QColor("#F5B041"))
            painter.drawText(QtCore.QRect(rect.left() + 34, rect.top() + 4, 22, 24), QtCore.Qt.AlignCenter, "★")

        if show_detail:
            method_text = (item.meta.get("method", "local") or "local").upper()
            method_width = max(46, 12 + (len(method_text) * 7))
            method_rect = QtCore.QRect(rect.right() - method_width - 8, rect.top() + 8, method_width, 18)
            painter.setBrush(QtGui.QColor(13, 19, 24, 170))
            painter.setPen(QtGui.QPen(QtGui.QColor("#50616E")))
            painter.drawRoundedRect(method_rect, 9, 9)
            m_font = painter.font()
            m_font.setPointSize(7)
            m_font.setBold(True)
            painter.setFont(m_font)
            painter.setPen(QtGui.QColor("#D7E1E8"))
            painter.drawText(method_rect, QtCore.Qt.AlignCenter, method_text)

        v_rect = self.version_rect(rect, item, show_detail)
        painter.setBrush(QtGui.QColor(17, 24, 30, 215))
        painter.setPen(QtGui.QPen(QtGui.QColor("#6B7E8A") if is_hovered else QtGui.QColor("#465661")))
        painter.drawRoundedRect(v_rect, 6, 6)
        v_font = painter.font()
        v_font.setPointSize(8)
        v_font.setBold(True)
        painter.setFont(v_font)
        painter.setPen(QtGui.QColor("#DCE5EA"))
        painter.drawText(v_rect, QtCore.Qt.AlignCenter, f"{item.current_version} ▾")

        painter.setPen(QtGui.QColor("#F5F7F9"))
        title_font = painter.font()
        title_font.setBold(True)
        title_font.setPointSize(9)
        painter.setFont(title_font)
        text_w = max(20, w - 24 - v_rect.width())
        text_rect = QtCore.QRect(rect.left() + 10, grad_y + (10 if show_detail else 28), text_w, 18)
        elided = QtGui.QFontMetrics(title_font).elidedText(item.name, QtCore.Qt.ElideRight, text_w)
        painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, elided)

        if show_detail:
            detail_bits = []
            if is_pose:
                detail_bits.append("Blend Preview")
            else:
                start = item.meta.get("start")
                end = item.meta.get("end")
                start_ok = str(start).lstrip("-").isdigit() if start is not None else False
                end_ok = str(end).lstrip("-").isdigit() if end is not None else False
                if start_ok and end_ok:
                    detail_bits.append(f"{int(end) - int(start) + 1} fr")
            controls = item.meta.get("controls")
            if controls:
                detail_bits.append(f"{controls} ctrls")
            fps = item.meta.get("fps")
            if fps and not is_pose:
                detail_bits.append(f"{fps} fps")

            painter.setPen(QtGui.QColor("#9FB0BC"))
            detail_font = painter.font()
            detail_font.setBold(False)
            detail_font.setPointSize(7)
            painter.setFont(detail_font)
            detail_rect = QtCore.QRect(rect.left() + 10, grad_y + 28, w - 20, 14)
            painter.drawText(detail_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, "  |  ".join(detail_bits))

        if is_pose and (is_hovered or is_blending):
            s_rect = self.slider_rect(rect)
            pct = view._blend_pct if is_blending else 0.0
            track_y = s_rect.center().y()
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(255, 255, 255, 55))
            painter.drawRoundedRect(QtCore.QRectF(s_rect.left(), track_y - 1.5, s_rect.width(), 3.0), 1.5, 1.5)
            if pct > 0.0:
                painter.setBrush(QtGui.QColor("#FF9800"))
                painter.drawRoundedRect(QtCore.QRectF(s_rect.left(), track_y - 1.5, s_rect.width() * pct, 3.0), 1.5, 1.5)
            hx = s_rect.left() + int(s_rect.width() * pct)
            painter.setBrush(QtGui.QColor("#FF9800"))
            painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 1.5))
            painter.drawEllipse(QtCore.QPointF(hx, track_y), 5.0, 5.0)
            if is_blending:
                pct_rect = QtCore.QRect(rect.center().x() - 28, rect.center().y() - 12, 56, 24)
                painter.setBrush(QtGui.QColor(12, 17, 22, 210))
                painter.setPen(QtGui.QPen(QtGui.QColor("#FF9800"), 1.5))
                painter.drawRoundedRect(pct_rect, 6, 6)
                p_font = painter.font()
                p_font.setPointSize(9)
                p_font.setBold(True)
                painter.setFont(p_font)
                painter.setPen(QtGui.QColor("#FFFFFF"))
                painter.drawText(pct_rect, QtCore.Qt.AlignCenter, f"{int(round(pct * 100))}%")

        if item.is_selected:
            pen = QtGui.QPen(type_col)
            pen.setWidth(2)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRoundedRect(outer_rect, radius, radius)
        else:
            pen = QtGui.QPen(QtGui.QColor("#28343D"))
            pen.setWidth(1)
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRoundedRect(outer_rect, radius, radius)

        painter.restore()


class LibraryGridView(QtWidgets.QListView):
    def __init__(self, browser, parent=None):
        QtWidgets.QListView.__init__(self, parent)
        self.browser = browser
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setMovement(QtWidgets.QListView.Static)
        self.setFlow(QtWidgets.QListView.LeftToRight)
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setStyleSheet("QListView { background: transparent; border: none; outline: none; }")

        self._hovered_index = QtCore.QModelIndex()
        self._hovered_item = None
        self._hover_frame_idx = 0
        self._hover_pix_cache = {}

        self._blending_item = None
        self._blending_index = QtCore.QModelIndex()
        self._blending_rect = QtCore.QRect()
        self._blend_pct = 0.0
        self._blender = None
        self._blend_autokey = False

        self.hover_play_timer = QtCore.QTimer(self)
        self.hover_play_timer.timeout.connect(self._advance_hover_frame)

    def _event_pos(self, event):
        if hasattr(event, "position"):
            return event.position().toPoint()
        return event.pos()

    def get_hover_pixmap(self, item, f_idx):
        key = (item.item_id, item.current_version, f_idx)
        pix = self._hover_pix_cache.get(key)
        if pix is None and 0 <= f_idx < len(item.pixmaps):
            pix = QtGui.QPixmap.fromImage(item.pixmaps[f_idx])
            if len(self._hover_pix_cache) > 120:
                self._hover_pix_cache.clear()
            self._hover_pix_cache[key] = pix
        return pix

    def start_hover_playback(self, item):
        if self._hovered_item is item and len(item.pixmaps) > 1:
            fps = float(item.meta.get("fps", 24.0) or 24.0)
            if fps <= 0.0:
                fps = 24.0
            self.hover_play_timer.start(max(16, int(1000.0 / fps)))

    def _advance_hover_frame(self):
        if not self._hovered_item or len(self._hovered_item.pixmaps) <= 1:
            self.hover_play_timer.stop()
            return
        self._hover_frame_idx = (self._hover_frame_idx + 1) % len(self._hovered_item.pixmaps)
        if self._hovered_index.isValid():
            self.viewport().update(self.visualRect(self._hovered_index))

    def repaint_item(self, item):
        row = self.browser.lib_model.row_for_item(item)
        if row >= 0:
            idx = self.browser.lib_model.index(row, 0)
            self.viewport().update(self.visualRect(idx))

    def clear_hover(self):
        self.hover_play_timer.stop()
        old_idx = self._hovered_index
        self._hovered_index = QtCore.QModelIndex()
        self._hovered_item = None
        self._hover_frame_idx = 0
        self._hover_pix_cache.clear()
        if old_idx.isValid():
            self.viewport().update(self.visualRect(old_idx))

    def _start_pose_blend(self, item, index, cell_rect, mouse_x):
        cmds.undoInfo(openChunk=True, chunkName="ARTools_LibPoseBlend")
        cmds.scriptEditorInfo(e=True, suppressWarnings=True, suppressInfo=True, suppressErrors=True, suppressResults=True)
        self._blend_autokey = cmds.autoKeyframe(q=True, state=True)
        if self._blend_autokey:
            cmds.autoKeyframe(state=False)

        data_tuple = library_core.load_item_data(item.relative_path, item.name, version=item.current_version)
        target_data = data_tuple[0] if isinstance(data_tuple, tuple) else data_tuple
        if not target_data:
            if self._blend_autokey:
                cmds.autoKeyframe(state=True)
            cmds.undoInfo(closeChunk=True)
            cmds.scriptEditorInfo(e=True, suppressWarnings=False, suppressInfo=False, suppressErrors=False, suppressResults=False)
            return

        mods = QtWidgets.QApplication.keyboardModifiers()
        if mods == QtCore.Qt.AltModifier:
            ns = self.browser.resolve_namespace(self.browser.ns_mode, {"metadata": item.meta})
            from ARTools.anim import logic_pose
            target_data = logic_pose.calculate_mirror_data(target_data, ns)

        is_global = (item.meta.get("method") == "world")
        from ARTools.anim import logic_pose
        self._blender = logic_pose.PoseBlender(target_data, global_space=is_global)
        self._blending_item = item
        self._blending_index = index
        self._blending_rect = cell_rect
        self._update_pose_blend(mouse_x)

    def _update_pose_blend(self, mouse_x):
        if self._blending_item is None or self._blending_rect.width() <= 0:
            return
        pct = float(mouse_x - self._blending_rect.left()) / float(self._blending_rect.width())
        self._blend_pct = max(0.0, min(1.0, pct))
        if self._blender:
            self._blender.update(self._blend_pct)
            cmds.refresh(cv=True, f=True)
        if self._blending_index.isValid():
            self.viewport().update(self.visualRect(self._blending_index))

    def _end_pose_blend(self):
        if self._blend_autokey and self._blender:
            cmds.autoKeyframe(state=True)
            self._blender.update(self._blend_pct)
        cmds.undoInfo(closeChunk=True)
        cmds.scriptEditorInfo(e=True, suppressWarnings=False, suppressInfo=False, suppressErrors=False, suppressResults=False)
        old_idx = self._blending_index
        self._blender = None
        self._blending_item = None
        self._blending_index = QtCore.QModelIndex()
        self._blend_pct = 0.0
        if old_idx.isValid():
            self.viewport().update(self.visualRect(old_idx))

    def _open_version_menu(self, item, v_rect):
        menu = QtWidgets.QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
        menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        menu.setStyleSheet("""
            QMenu { background: #182129; color: #E8EEF2; border: 1px solid #32414B; border-radius: 6px; padding: 3px; }
            QMenu::item { padding: 4px 16px; border-radius: 4px; }
            QMenu::item:selected { background: #4FB8A7; color: #FFF; }
        """)
        for ver in item.versions:
            act = menu.addAction(ver)
            if ver == item.current_version:
                f = act.font()
                f.setBold(True)
                act.setFont(f)
            act.triggered.connect(partial(self.browser.handle_action, "change_version", (item, ver)))
        menu.exec_(self.viewport().mapToGlobal(QtCore.QPoint(v_rect.left(), v_rect.bottom() + 2)))

    def mouseMoveEvent(self, event):
        pos = self._event_pos(event)
        if self._blending_item is not None:
            self._update_pose_blend(pos.x())
            event.accept()
            return

        idx = self.indexAt(pos)
        new_item = idx.data(QtCore.Qt.UserRole) if idx.isValid() else None

        if new_item is not self._hovered_item:
            old_idx = self._hovered_index
            self.hover_play_timer.stop()
            self._hovered_index = idx
            self._hovered_item = new_item
            self._hover_frame_idx = 0
            self._hover_pix_cache.clear()
            if old_idx.isValid():
                self.viewport().update(self.visualRect(old_idx))
            if idx.isValid():
                self.viewport().update(self.visualRect(idx))
            if new_item is not None:
                if not new_item.sequence_loaded and not new_item.sequence_loading:
                    self.browser.load_sequence_for_item(new_item)
                elif len(new_item.pixmaps) > 1:
                    self.start_hover_playback(new_item)

        if new_item is not None and idx.isValid():
            cell_rect = self.visualRect(idx)
            if new_item.meta.get("type") == "pose" and self.browser.lib_delegate.slider_rect(cell_rect).contains(pos):
                self.viewport().setCursor(QtCore.Qt.SizeHorCursor)
            else:
                self.viewport().setCursor(QtCore.Qt.PointingHandCursor)
        else:
            self.viewport().setCursor(QtCore.Qt.ArrowCursor)

        QtWidgets.QListView.mouseMoveEvent(self, event)

    def leaveEvent(self, event):
        if self._blending_item is None:
            self.clear_hover()
        self.viewport().setCursor(QtCore.Qt.ArrowCursor)
        QtWidgets.QListView.leaveEvent(self, event)

    def mousePressEvent(self, event):
        pos = self._event_pos(event)
        idx = self.indexAt(pos)
        if not idx.isValid():
            if event.button() == QtCore.Qt.LeftButton:
                self.browser.close_prop()
            event.accept()
            return

        item = idx.data(QtCore.Qt.UserRole)
        cell_rect = self.visualRect(idx)

        if event.button() == QtCore.Qt.RightButton:
            self.browser.show_item_context_menu(item, QtGui.QCursor.pos())
            event.accept()
            return

        if event.button() == QtCore.Qt.MiddleButton and item.meta.get("type") == "pose":
            self._start_pose_blend(item, idx, cell_rect, pos.x())
            event.accept()
            return

        if event.button() == QtCore.Qt.LeftButton:
            v_rect = self.browser.lib_delegate.version_rect(cell_rect, item, self.browser.show_thumbnail_detail)
            if v_rect.contains(pos):
                self._open_version_menu(item, v_rect)
                event.accept()
                return
            if item.meta.get("type") == "pose" and self.browser.lib_delegate.slider_rect(cell_rect).contains(pos):
                self._start_pose_blend(item, idx, cell_rect, pos.x())
                event.accept()
                return
            self.browser.on_thumb_click(item)
            event.accept()
            return

        QtWidgets.QListView.mousePressEvent(self, event)

    def mouseReleaseEvent(self, event):
        if self._blending_item is not None:
            self._end_pose_blend()
            event.accept()
            return
        QtWidgets.QListView.mouseReleaseEvent(self, event)

# -------------------------------------------------------------------------
# PREVIEW DIALOG
# -------------------------------------------------------------------------
class PreviewDialog(QtWidgets.QDialog):
    def __init__(self, name, images=None, fps=24.0, parent=None):
        super(PreviewDialog, self).__init__(parent)
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setMinimumSize(420, 300)
        self.setStyleSheet("""
            QDialog { background-color: #12171D; border: 1px solid #2E3B45; border-radius: 10px; }
            QLabel { color: #E8EEF2; }
            QPushButton#PreviewClose {
                background: #26313A;
                color: #D9E2E7;
                border: 1px solid #3B4A54;
                border-radius: 7px;
                font-weight: bold;
            }
            QPushButton#PreviewClose:hover { background: #B94E4E; color: white; }
            QPushButton#PreviewPlay {
                background: #2E8C74;
                color: white;
                border: none;
                border-radius: 7px;
                font-weight: bold;
            }
            QPushButton#PreviewPlay:hover { background: #39A188; }
            QSlider::groove:horizontal {
                height: 5px;
                background: #26313A;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #D8E2E8;
                border: 1px solid #0E1419;
                width: 13px;
                margin: -5px 0;
                border-radius: 6px;
            }
            QSlider::sub-page:horizontal { background: #4FB8A7; border-radius: 2px; }
        """)
        self.pixmaps = []
        for img in images or []:
            if isinstance(img, QtGui.QPixmap):
                self.pixmaps.append(img)
            elif isinstance(img, QtGui.QImage):
                self.pixmaps.append(QtGui.QPixmap.fromImage(img))
        self.idx = 0
        self.drag_pos = None
        self.fps = float(fps) if fps else 24.0
        if self.fps <= 0:
            self.fps = 24.0
        self.playing = len(self.pixmaps) > 1
        self.was_playing_before_seek = False
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.advance)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title_row = QtWidgets.QHBoxLayout()
        self.lbl_title = QtWidgets.QLabel(name)
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 10pt;")
        self.lbl_counter = QtWidgets.QLabel("")
        self.lbl_counter.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.lbl_counter.setStyleSheet("color: #92A1AB; font-size: 8pt;")
        self.btn_close = QtWidgets.QPushButton("X")
        self.btn_close.setObjectName("PreviewClose")
        self.btn_close.setFixedSize(24, 22)
        self.btn_close.clicked.connect(self.close)
        title_row.addWidget(self.lbl_title, 1)
        title_row.addWidget(self.lbl_counter)
        title_row.addWidget(self.btn_close)
        layout.addLayout(title_row)

        self.lbl_preview = QtWidgets.QLabel()
        self.lbl_preview.setAlignment(QtCore.Qt.AlignCenter)
        self.lbl_preview.setMinimumSize(480, 300)
        self.lbl_preview.setStyleSheet("background: #0D1217; border: 1px solid #222D35; border-radius: 8px;")
        layout.addWidget(self.lbl_preview, 1)

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(8)
        self.btn_play = QtWidgets.QPushButton("Pause" if self.playing else "Play")
        self.btn_play.setObjectName("PreviewPlay")
        self.btn_play.setFixedSize(58, 24)
        self.btn_play.setEnabled(len(self.pixmaps) > 1)
        self.btn_play.clicked.connect(self.toggle_play)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, max(0, len(self.pixmaps) - 1))
        self.slider.setEnabled(len(self.pixmaps) > 1)
        self.slider.sliderPressed.connect(self.begin_seek)
        self.slider.valueChanged.connect(self.seek_to)
        self.slider.sliderReleased.connect(self.end_seek)
        controls.addWidget(self.btn_play)
        controls.addWidget(self.slider, 1)
        layout.addLayout(controls)

        grip_row = QtWidgets.QHBoxLayout()
        grip_row.addStretch(1)
        grip_row.addWidget(QtWidgets.QSizeGrip(self))
        layout.addLayout(grip_row)

        self.resize(620, 430)
        self.update_preview()

        if self.playing:
            self.timer.start(self.timer_interval())

    def _event_global_pos(self, event):
        if hasattr(event, "globalPosition"):
            return event.globalPosition().toPoint()
        return event.globalPos()

    def mousePressEvent(self, event):
        blocked = (self.btn_close, self.btn_play, self.slider)
        if event.button() == QtCore.Qt.LeftButton and self.childAt(event.pos()) not in blocked:
            self.drag_pos = self._event_global_pos(event) - self.frameGeometry().topLeft()
            event.accept()
            return
        super(PreviewDialog, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None and event.buttons() & QtCore.Qt.LeftButton:
            self.move(self._event_global_pos(event) - self.drag_pos)
            event.accept()
            return
        super(PreviewDialog, self).mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
        super(PreviewDialog, self).mouseReleaseEvent(event)

    def timer_interval(self):
        return max(20, int(round(1000.0 / self.fps)))

    def advance(self):
        if not self.pixmaps:
            return
        self.idx = (self.idx + 1) % len(self.pixmaps)
        self.update_preview()

    def toggle_play(self):
        if len(self.pixmaps) <= 1:
            return
        self.playing = not self.playing
        if self.playing:
            self.timer.start(self.timer_interval())
            self.btn_play.setText("Pause")
        else:
            self.timer.stop()
            self.btn_play.setText("Play")

    def begin_seek(self):
        self.was_playing_before_seek = self.playing
        if self.playing:
            self.timer.stop()

    def seek_to(self, frame):
        self.idx = max(0, min(int(frame), len(self.pixmaps) - 1))
        self.update_preview()

    def end_seek(self):
        self.seek_to(self.slider.value())
        if self.was_playing_before_seek:
            self.playing = True
            self.timer.start(self.timer_interval())
            self.btn_play.setText("Pause")

    def resizeEvent(self, event):
        super(PreviewDialog, self).resizeEvent(event)
        self.update_preview()

    def update_preview(self):
        if not self.pixmaps:
            self.lbl_preview.setText("No Preview")
            return
        pix = self.pixmaps[self.idx].scaled(
            self.lbl_preview.size(),
            QtCore.Qt.KeepAspectRatio,
            QtCore.Qt.SmoothTransformation
        )
        self.lbl_preview.setPixmap(pix)
        if hasattr(self, "slider"):
            self.slider.blockSignals(True)
            self.slider.setValue(self.idx)
            self.slider.blockSignals(False)
        if hasattr(self, "lbl_counter"):
            self.lbl_counter.setText("{0} / {1}   {2:g} FPS".format(self.idx + 1, len(self.pixmaps), self.fps))

# -------------------------------------------------------------------------
# RESIZABLE WINDOW
# -------------------------------------------------------------------------
class ResizableWindow(QtWidgets.QMainWindow):
    def __init__(self, parent=None):
        super(ResizableWindow, self).__init__(parent)
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.Window)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setMinimumSize(120, 120)
        self.setMouseTracking(True)
        self.grip_size = 10
        self.moving = False; self.resizing = False; self.edge = None; self.old_pos = None

    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self.old_pos = QtGui.QCursor.pos()
            self.edge = self.check_edge(e.pos())
            if self.edge: self.resizing = True
            else: self.moving = True
    
    def mouseReleaseEvent(self, e):
        self.moving = False; self.resizing = False; self.edge = None
        self.setCursor(QtCore.Qt.ArrowCursor)

    def mouseMoveEvent(self, e):
        if self.resizing:
            delta = QtGui.QCursor.pos() - self.old_pos
            geo = self.geometry()
            if self.edge == "R": geo.setWidth(max(120, geo.width() + delta.x()))
            elif self.edge == "B": geo.setHeight(max(120, geo.height() + delta.y()))
            elif self.edge == "BR":
                geo.setWidth(max(120, geo.width() + delta.x()))
                geo.setHeight(max(120, geo.height() + delta.y()))
            self.setGeometry(geo)
            self.old_pos = QtGui.QCursor.pos()
        elif self.moving:
            self.move(self.pos() + (QtGui.QCursor.pos() - self.old_pos))
            self.old_pos = QtGui.QCursor.pos()
        else:
            edge = self.check_edge(e.pos())
            if edge == "R": self.setCursor(QtCore.Qt.SizeHorCursor)
            elif edge == "B": self.setCursor(QtCore.Qt.SizeVerCursor)
            elif edge == "BR": self.setCursor(QtCore.Qt.SizeFDiagCursor)
            else: self.setCursor(QtCore.Qt.ArrowCursor)

    def check_edge(self, pos):
        w, h = self.width(), self.height()
        if pos.x() > w - self.grip_size and pos.y() > h - self.grip_size: return "BR"
        if pos.x() > w - self.grip_size: return "R"
        if pos.y() > h - self.grip_size: return "B"
        return None

# -------------------------------------------------------------------------
# TAG MANAGER
# -------------------------------------------------------------------------
class TagManagerDialog(QtWidgets.QDialog):
    def __init__(self, widget, parent=None):
        super(TagManagerDialog, self).__init__(parent)
        self.widget = widget
        self.setWindowTitle(f"Tags: {widget.name}")
        self.setMinimumWidth(280)
        self.setStyleSheet("background: #222; color: #DDD;")
        
        layout = QtWidgets.QVBoxLayout(self)
        
        layout.addWidget(QtWidgets.QLabel("Applied Tags:"))
        self.applied_list = QtWidgets.QListWidget()
        self.applied_list.setStyleSheet("background: #111; border: 1px solid #444; border-radius: 4px;")
        self.applied_list.setFixedHeight(120)
        self.applied_list.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        layout.addWidget(self.applied_list)
        
        layout.addWidget(QtWidgets.QLabel("Available Tags (Click to Add):"))
        self.available_list = QtWidgets.QListWidget()
        self.available_list.setStyleSheet("background: #111; border: 1px solid #444; border-radius: 4px;")
        self.available_list.setFixedHeight(120)
        self.available_list.itemClicked.connect(self.on_available_clicked)
        layout.addWidget(self.available_list)
        
        add_lay = QtWidgets.QHBoxLayout()
        self.inp_new = QtWidgets.QLineEdit()
        self.inp_new.setPlaceholderText("Enter new tag...")
        self.inp_new.setStyleSheet("background: #111; border: 1px solid #444; padding: 4px;")
        self.inp_new.returnPressed.connect(self.add_new_tag)
        
        btn_add = QtWidgets.QPushButton("Add")
        btn_add.setStyleSheet("background: #2E7D32; color: white; padding: 4px; border-radius: 4px;")
        btn_add.clicked.connect(self.add_new_tag)
        
        add_lay.addWidget(self.inp_new)
        add_lay.addWidget(btn_add)
        layout.addLayout(add_lay)
        self.load_tags()

    def load_tags(self):
        self.applied_list.clear()
        self.available_list.clear()
        
        import json
        meta_path = os.path.join(self.widget.item_root, "meta.json")
        self.tags = []
        if os.path.exists(meta_path):
            with open(meta_path, 'r') as f:
                meta = json.load(f)
                self.tags = meta.get("tags", [])
        
        for t in self.tags:
            self.add_applied_item(t)
            
        global_tags_dict = library_core.get_global_tags()
        unique_global = set()
        for item_id, tg_list in global_tags_dict.items():
            if os.path.exists(os.path.join(library_core.data_root, item_id)):
                unique_global.update(tg_list)
        
        for gt in sorted(list(unique_global)):
            if gt not in self.tags:
                self.available_list.addItem(gt)

    def add_applied_item(self, tag_text):
        item = QtWidgets.QListWidgetItem(self.applied_list)
        row = QtWidgets.QWidget()
        row_lay = QtWidgets.QHBoxLayout(row)
        row_lay.setContentsMargins(4, 2, 4, 2)
        lbl = QtWidgets.QLabel(tag_text)
        btn_x = QtWidgets.QPushButton("X")
        btn_x.setFixedSize(20, 20)
        btn_x.setStyleSheet("background: #D32F2F; color: white; border: none; border-radius: 3px; font-weight: bold;")
        btn_x.clicked.connect(lambda *args, t=tag_text: self.remove_tag(t))
        row_lay.addWidget(lbl)
        row_lay.addWidget(btn_x)
        item.setSizeHint(row.sizeHint())
        self.applied_list.setItemWidget(item, row)

    def save_tags(self):
        import json
        meta_path = os.path.join(self.widget.item_root, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path, 'r') as f:
                meta = json.load(f)
            meta["tags"] = self.tags
            with open(meta_path, 'w') as f:
                json.dump(meta, f, indent=4)
        
        item_id = os.path.join(self.widget.relative_path, self.widget.name).replace("\\", "/")
        library_core.update_global_tags(item_id, self.tags)
        self.load_tags()
        
        if hasattr(self.parent(), "populate_tag_filter"):
            self.parent().populate_tag_filter()

    def on_available_clicked(self, item):
        t = item.text()
        if t not in self.tags:
            self.tags.append(t)
            self.save_tags()

    def add_new_tag(self):
        t = self.inp_new.text().strip().lower()
        if t and t not in self.tags:
            self.tags.append(t)
            self.inp_new.clear()
            self.save_tags()

    def remove_tag(self, t):
        if t in self.tags:
            self.tags.remove(t)
            self.save_tags()

# -------------------------------------------------------------------------
# MAIN BROWSER
# -------------------------------------------------------------------------
class RibbonBrowser(ResizableWindow):
    def __init__(self, parent=None):
        super(RibbonBrowser, self).__init__(parent)
        
        from ARTools.preferences import PrefManager
        prefs = PrefManager()
        
        if not prefs.get("eula_accepted"):
            from ARTools import ui
            if ui.show_eula_interceptor(self):
                prefs.set("eula_accepted", True)
            else:
                cmds.warning("[ARTools] Boot aborted. You must accept the EULA.")
                self.deleteLater()
                raise RuntimeError("EULA Declined")
                
        from ARTools import security
        
        io_check = security.enforce_license("library", parent_window=self)

        if not io_check or getattr(io_check, "_ase_secure_stamp", "") != "JAY_SHREE_KRISHNA_1986":
            cmds.warning("[ARTools] License Invalid. Library aborted.")
            self.deleteLater() # Safely destroys the window before it shows
            raise RuntimeError("License Invalid")

        self.sort_reverse = False
        self.current_item = None
        self.property_win = None
        self.scale = self.get_dpi_scale()
        self._cover_cache = OrderedDict()
        self._cover_cache_max = 400
        self._cell_size = QtCore.QSize(140, 105)
        
        # State: "" is Root, None is All (though both behave recursively now)
        self.current_path = "" 

        self.thread_pool = QtCore.QThreadPool()
        self.thread_pool.setMaxThreadCount(4)
        self._sync_in_flight = False
        self.sync_timer = QtCore.QTimer(self)
        self.sync_timer.setInterval(6000)
        self.sync_timer.timeout.connect(self._trigger_server_sync)

        from ARTools import preferences
        self.col_count = preferences.Prefs.library_columns()
        self.ns_mode = preferences.Prefs.library_namespace_mode()
        self.show_thumbnail_detail = preferences.Prefs.library_thumbnail_detail()
        self.show_recent = cmds.optionVar(q="ASE_Library_ShowRecent") if cmds.optionVar(ex="ASE_Library_ShowRecent") else 0
        
        self.build_ui()
        self.reload_lib()
        
        self.resize(int(240 * self.scale), int(800 * self.scale))
        self.center_window()
        
        if preferences.Prefs.remember_window_size():
            try:
                from ARTools.preferences import PrefManager
                prefs = PrefManager()
                
                x = prefs.get("lib_x")
                y = prefs.get("lib_y")
                w = prefs.get("lib_w")
                h = prefs.get("lib_h")
                
                # Apply size
                if w and h:
                    self.resize(w, h)
                
                # Apply position
                if x is not None and y is not None and x != -9999 and y != -9999:
                    self.move(x, y)
            except Exception:
                pass

    def get_dpi_scale(self):
        screen = QtWidgets.QApplication.primaryScreen()
        return max(1.0, screen.logicalDotsPerInch() / 96.0) if screen else 1.0

    def center_window(self):
        geo = QtGui.QGuiApplication.primaryScreen().geometry()
        self.move((geo.width() - self.width())//2, (geo.height() - self.height())//2)

    def build_ui(self):
        self.central = QtWidgets.QFrame()
        self.central.setObjectName("Ribbon")
        self.central.setStyleSheet(f"""
            #Ribbon {{
                background-color: #12171D;
                border: 1px solid #29323B;
                border-radius: 14px;
            }}
            #TitleBar {{
                background-color: #171E26;
                border-top-left-radius: 13px;
                border-top-right-radius: 13px;
                border-bottom: 1px solid #232D36;
            }}
            QLineEdit, QComboBox, QPushButton {{
                background: #1A232B;
                color: #E8EEF2;
                border: 1px solid #2F3B45;
                padding: {5*self.scale}px;
                border-radius: 6px;
                font-size: 9pt;
            }}
            QLineEdit:focus, QComboBox:focus {{
                border: 1px solid #4FB8A7;
                background: #1E2830;
            }}
            QComboBox::drop-down {{ border: none; width: {18*self.scale}px; }}
            #SearchField {{ padding-left: {10*self.scale}px; }}
            #TagFilter {{ min-width: {92*self.scale}px; }}
            #PathBtn {{
                text-align: left;
                padding-left: {10*self.scale}px;
                font-weight: bold;
                background-color: #182129;
                font-size: 9pt;
            }}
            #PathBtn:hover {{
                border: 1px solid #51616D;
                background-color: #202B34;
            }}
            #IconBtn {{
                background: transparent;
                border: none;
                color: #A4B0B9;
            }}
            #IconBtn:hover {{
                color: #FFFFFF;
                background-color: #24303A;
                border-radius: 5px;
            }}
            #DangerBtn {{
                background: transparent;
                border: none;
            }}
            #DangerBtn:hover {{
                background-color: #C5534A;
                border-radius: 5px;
            }}
            #FooterBar {{
                background-color: #151C23;
                border: 1px solid #232D36;
                border-radius: 8px;
            }}
            #FolderHeader {{
                background-color: #151D24;
                border: 1px solid #24303A;
                border-radius: 8px;
            }}
            #FolderTitle {{
                color: #E6EEF2;
                font-weight: bold;
                font-size: 10pt;
            }}
            #FolderMeta {{
                color: #8B98A4;
                font-size: 8pt;
                font-weight: bold;
            }}
            #EmptyState {{
                background-color: #151D24;
                border: 1px dashed #31414D;
                border-radius: 12px;
            }}
            #EmptyTitle {{
                color: #E8EEF2;
                font-size: 12pt;
                font-weight: bold;
            }}
            #EmptyHint {{
                color: #91A0AB;
                font-size: 9pt;
            }}
            QScrollBar:vertical {{ background: #141B22; width: 8px; }}
            QScrollBar::handle:vertical {{ background: #41515D; min-height: 20px; border-radius: 4px; }}
        """)
        self.setCentralWidget(self.central)
        self.central.setMouseTracking(True)
        
        layout = QtWidgets.QVBoxLayout(self.central)
        layout.setContentsMargins(0, 0, 0, 5)
        layout.setSpacing(6)
        
        # --- TITLE BAR ---
        self.title_bar = QtWidgets.QFrame()
        self.title_bar.setObjectName("TitleBar")
        self.title_bar.setFixedHeight(int(34 * self.scale))
        t_layout = QtWidgets.QHBoxLayout(self.title_bar)
        t_layout.setContentsMargins(int(10*self.scale), 0, int(5*self.scale), 0)
        t_layout.setSpacing(int(6 * self.scale))
        
        self.lbl_title = QtWidgets.QLabel("Library")
        self.lbl_title.setStyleSheet("color: #E7EDF1; font-weight: bold; font-size: 10pt; letter-spacing: 0.4px;")
        t_layout.addWidget(self.lbl_title)
        t_layout.addStretch()
        
        self.btn_settings = QtWidgets.QPushButton("☰")
        self.btn_settings.setFixedSize(int(24*self.scale), int(24*self.scale))
        self.btn_settings.setObjectName("IconBtn")
        self.btn_settings.clicked.connect(self.show_settings_menu)
        t_layout.addWidget(self.btn_settings)

        btn_min = QtWidgets.QPushButton("—")
        btn_min.setObjectName("IconBtn")
        btn_min.setFixedSize(int(24*self.scale), int(24*self.scale))
        btn_min.clicked.connect(self.toggle_minimize)
        t_layout.addWidget(btn_min)
        
        btn_close = QtWidgets.QPushButton("✕")
        btn_close.setObjectName("DangerBtn")
        btn_close.setFixedSize(int(24*self.scale), int(24*self.scale))
        btn_close.clicked.connect(self.close)
        t_layout.addWidget(btn_close)
        
        layout.addWidget(self.title_bar)

        # --- CONTENT WRAPPER ---
        self.body_widget = QtWidgets.QWidget()
        self.content_lay = QtWidgets.QVBoxLayout(self.body_widget)
        self.content_lay.setContentsMargins(8, 0, 8, 4)
        self.content_lay.setSpacing(8)
        layout.addWidget(self.body_widget)

        # --- HEADER ---
        h_row = QtWidgets.QHBoxLayout()
        h_row.setSpacing(int(6 * self.scale))
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("Search library items")
        self.search.setStyleSheet(f"background-color: #FFFFFF; color: #000000; border-radius: {int(4*self.scale)}px;")
        self._search_timer = QtCore.QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(80)
        self._search_timer.timeout.connect(self.refresh_grid)
        self.search.textChanged.connect(self._search_timer.start)
        h_row.addWidget(self.search)
        
        # --- TAG FILTER ---
        self.combo_tags = QtWidgets.QComboBox()
        self.combo_tags.setObjectName("TagFilter")
        self.combo_tags.addItem("All Tags")
        self.combo_tags.setMaximumWidth(int(110 * self.scale))
        self.combo_tags.setMinimumWidth(int(80 * self.scale))
        self.combo_tags.currentIndexChanged.connect(self.refresh_grid)
        h_row.addWidget(self.combo_tags)
        
        # --- PATH BUTTON (BREADCRUMBS) ---
        self.breadcrumb = BreadcrumbWidget()
        self.breadcrumb.path_clicked.connect(self.set_current_path)
        h_row.addWidget(self.breadcrumb, 1)

        self.btn_add_new = QtWidgets.QPushButton("+")
        self.btn_add_new.setFixedSize(int(26*self.scale), int(26*self.scale))
        self.btn_add_new.setStyleSheet(f"background-color: #4CAF50; color: #FFFFFF; font-weight: bold; font-size: 12pt; border-radius: {int(4*self.scale)}px;")
        self.btn_add_new.setToolTip("Save new item to library")
        self.btn_add_new.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_add_new.clicked.connect(self.open_saver)
        h_row.addWidget(self.btn_add_new)

        self.btn_toggle_sets = QtWidgets.QPushButton("")
        self.btn_toggle_sets.setCheckable(True)
        self.btn_toggle_sets.setFixedSize(int(26*self.scale), int(26*self.scale))
        self.btn_toggle_sets.setStyleSheet(f"QPushButton {{ background-color: #57C7FF; border-radius: {int(4*self.scale)}px; }} QPushButton:checked {{ background-color: #3498DB; }}")
        
        # --- Pure Code Icon Generation ---
        pix = QtGui.QPixmap(24, 24)
        pix.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(pix)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor("white"), 2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.drawLine(5, 7, 19, 7)
        painter.drawLine(5, 12, 19, 12)
        painter.drawLine(5, 17, 19, 17)
        painter.end()
        self.btn_toggle_sets.setIcon(QtGui.QIcon(pix))
        
        self.btn_toggle_sets.setIconSize(QtCore.QSize(int(16*self.scale), int(16*self.scale)))
        self.btn_toggle_sets.setToolTip("Toggle Selection Sets Panel")
        self.btn_toggle_sets.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_toggle_sets.clicked.connect(self.toggle_sets_panel)
        h_row.addWidget(self.btn_toggle_sets)

        self.content_lay.addLayout(h_row)
        
        line = QtWidgets.QFrame(); line.setFrameShape(QtWidgets.QFrame.HLine); line.setStyleSheet("background: #444; height: 1px;")
        self.content_lay.addWidget(line)
        
        # --- VIRTUALIZED FLAT GRID VIEW ---
        self.lib_model = LibraryModel(self)
        self.lib_delegate = LibraryItemDelegate(self, self)
        self.list_view = LibraryGridView(self, self)
        self.list_view.setModel(self.lib_model)
        self.list_view.setItemDelegate(self.lib_delegate)
        self.scroll = self.list_view
        self.content_lay.addWidget(self.list_view, 1)

        self.empty_frame = QtWidgets.QFrame()
        self.empty_frame.setObjectName("EmptyState")
        empty_lay = QtWidgets.QVBoxLayout(self.empty_frame)
        empty_lay.setContentsMargins(int(18 * self.scale), int(26 * self.scale), int(18 * self.scale), int(26 * self.scale))
        empty_lay.setSpacing(int(6 * self.scale))
        empty_lay.setAlignment(QtCore.Qt.AlignCenter)
        empty_title = QtWidgets.QLabel("No library items found")
        empty_title.setObjectName("EmptyTitle")
        empty_title.setAlignment(QtCore.Qt.AlignCenter)
        empty_hint = QtWidgets.QLabel("Try another folder, clear the tag filter, or search with a different name.")
        empty_hint.setObjectName("EmptyHint")
        empty_hint.setWordWrap(True)
        empty_hint.setAlignment(QtCore.Qt.AlignCenter)
        empty_lay.addWidget(empty_title)
        empty_lay.addWidget(empty_hint)
        self.empty_frame.hide()
        self.content_lay.addWidget(self.empty_frame, 1)

        # --- FLOATING OVERLAY SCROLLBAR ---
        self.overlay_scroll = QtWidgets.QScrollBar(QtCore.Qt.Vertical, self.list_view)
        self.overlay_scroll.setStyleSheet(f"""
            QScrollBar:vertical {{ 
                background-color: rgba(0, 0, 0, 0); 
                border: none;
                width: {int(14*self.scale)}px; 
                margin: 0px; 
            }}
            QScrollBar::handle:vertical {{ 
                background-color: rgba(135, 206, 235, 70); 
                border-radius: {int(7*self.scale)}px; 
                min-height: 30px; 
                margin: 2px;
            }}
            QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{ 
                background-color: #87CEEB; 
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ 
                height: 0px; 
                background-color: rgba(0, 0, 0, 0); 
                border: none;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ 
                background-color: rgba(0, 0, 0, 0); 
                border: none;
            }}
        """)
        
        native_vsb = self.scroll.verticalScrollBar()
        
        def sync_scroll(*args):
            self.overlay_scroll.setRange(native_vsb.minimum(), native_vsb.maximum())
            self.overlay_scroll.setPageStep(native_vsb.pageStep())
            
        native_vsb.rangeChanged.connect(sync_scroll)
        self.overlay_scroll.valueChanged.connect(native_vsb.setValue)
        native_vsb.valueChanged.connect(self.overlay_scroll.setValue)
        
        sync_scroll()
        self.overlay_scroll.show()
        self.overlay_scroll.raise_()
        
        # --- FOOTER ---
        self.footer_bar = QtWidgets.QFrame()
        self.footer_bar.setObjectName("FooterBar")
        self.footer_bar.setFixedHeight(24)
        f_layout = QtWidgets.QHBoxLayout(self.footer_bar)
        f_layout.setContentsMargins(5, 0, 5, 0)
        
        self.lbl_status = QtWidgets.QLabel("0 Items")
        self.lbl_status.setStyleSheet("color: #888; font-size: 8pt; font-weight: bold;")
        f_layout.addWidget(self.lbl_status)
        
        f_layout.addStretch()
        
        self.slider_zoom = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider_zoom.setRange(1, 6)
        self.slider_zoom.setValue(self.col_count)
        self.slider_zoom.setFixedWidth(80)
        self.slider_zoom.setStyleSheet("""
            QSlider::groove:horizontal { border: 1px solid #444; height: 4px; background: #222; border-radius: 2px; }
            QSlider::handle:horizontal { background: #888; border: 1px solid #555; width: 12px; margin: -4px 0; border-radius: 6px; }
        """)
        self.slider_zoom.valueChanged.connect(self._on_zoom_changed)
        f_layout.addWidget(self.slider_zoom)
        
        self.content_lay.addWidget(self.footer_bar)

    def toggle_minimize(self):
        self.is_minimized = not getattr(self, 'is_minimized', False)
        if self.is_minimized:
            self.normal_size = self.size()
            self.body_widget.hide()
            self.central.layout().setContentsMargins(0, 0, 0, 0)
            
            # Absolute lock to bypass OS/Maya limits (+2px accounts for the borders)
            self.setFixedHeight(self.title_bar.height() + 2)
        else:
            self.body_widget.show()
            self.central.layout().setContentsMargins(0, 0, 0, 5)
            
            # Release the absolute lock (16777215 is the Qt default maximum)
            self.setMinimumHeight(120)
            self.setMaximumHeight(16777215)
            
            self.resize(self.normal_size)
    
    def _on_zoom_changed(self, val):
        from ARTools import preferences
        self.col_count = val
        preferences.Prefs.set_library_columns(val)
        self.update_thumb_sizes()

    def _thumb_spacing(self):
        viewport = self.list_view.viewport().width() if hasattr(self, "list_view") else self.width()
        per_thumb = float(viewport) / max(1, self.col_count)
        if per_thumb <= 160:
            return 2
        if per_thumb <= 220:
            return 3
        return 4

    def _item_id(self, rel_path, name):
        return os.path.join(rel_path, name).replace("\\", "/").strip("/")

    def _remember_recent_item(self, rel_path, name):
        from ARTools import preferences
        item_id = self._item_id(rel_path, name)
        recent = [x for x in preferences.Prefs.library_recent_items() if x != item_id]
        recent.insert(0, item_id)
        preferences.Prefs.set_library_recent_items(recent)

    def _preview_images_for_widget(self, widget):
        seq_dir = os.path.join(widget.item_root, "preview_sequence")
        if os.path.exists(seq_dir):
            imgs = []
            for path in sorted(glob.glob(os.path.join(seq_dir, "*.jpg"))):
                img = QtGui.QImage(path)
                if not img.isNull():
                    imgs.append(img.copy())
            if imgs:
                return imgs
        if widget.pixmaps:
            return list(widget.pixmaps)
        if os.path.exists(widget.thumb_path):
            return [QtGui.QImage(widget.thumb_path)]
        return []

    def _load_widget_version(self, widget, version):
        old_key = widget.cache_key()
        self._cover_cache.pop(old_key, None)

        versions = library_core.list_item_versions(widget.relative_path, widget.name)
        current_version = version if version in versions else (versions[-1] if versions else "V1")
        item_root = library_core.get_item_path(widget.relative_path, widget.name, current_version)
        thumb = os.path.join(item_root, "thumbnail.jpg")
        _, meta = library_core.load_item_data(widget.relative_path, widget.name, version=current_version)
        meta = meta or {}

        widget.versions = versions or ["V1"]
        widget.current_version = current_version
        widget.item_root = item_root
        widget.thumb_path = thumb
        widget.meta = meta
        widget.updated_at = float(meta.get("created_at", widget.updated_at))
        widget.pixmaps = []
        widget.sequence_loaded = False
        widget.sequence_loading = False
        widget.cover_requested = False

        self.request_cover_thumbnail(widget)
        self.list_view.repaint_item(widget)
        if self.current_item is widget and self.property_win and self.property_win.isVisible():
            self.property_win.populate(widget)

    def update_thumb_sizes(self):
        if not hasattr(self, "list_view"):
            return
        avail_w = max(80, self.list_view.viewport().width() - 6)
        spacing = self._thumb_spacing()
        if self.col_count < 1:
            self.col_count = 1
        item_w = int((avail_w - (spacing * (self.col_count + 1))) / self.col_count)
        if item_w < 50:
            item_w = 50
        item_h = int(item_w * 0.75)
        self._cell_size = QtCore.QSize(item_w, item_h)
        self.list_view.setSpacing(spacing)
        self.list_view.setGridSize(QtCore.QSize(item_w + spacing, item_h + spacing))
        self.list_view.doItemsLayout()
        self.list_view.viewport().update()

    def resizeEvent(self, event):
        super(RibbonBrowser, self).resizeEvent(event)
        self.update_thumb_sizes()
        if hasattr(self, 'overlay_scroll') and hasattr(self, 'scroll'):
            sw = self.scroll.width()
            sh = self.scroll.height()
            w = int(14 * self.scale)
            self.overlay_scroll.setGeometry(sw - w, 0, w, sh)
            
            native_vsb = self.scroll.verticalScrollBar()
            self.overlay_scroll.setPageStep(native_vsb.pageStep())
            self.overlay_scroll.setRange(native_vsb.minimum(), native_vsb.maximum())
            
            self.overlay_scroll.raise_()
        self.update_sets_geometry()

    def showEvent(self, event):
        super(RibbonBrowser, self).showEvent(event)
        self.update_thumb_sizes()
        if hasattr(self, 'overlay_scroll') and hasattr(self, 'scroll'):
            sw = self.scroll.width()
            sh = self.scroll.height()
            w = int(14 * self.scale)
            self.overlay_scroll.setGeometry(sw - w, 0, w, sh)
            
            native_vsb = self.scroll.verticalScrollBar()
            self.overlay_scroll.setPageStep(native_vsb.pageStep())
            self.overlay_scroll.setRange(native_vsb.minimum(), native_vsb.maximum())
            
            self.overlay_scroll.raise_()

    def reload_lib(self):
        global library_core
        from ARTools import preferences
        
        stored_path = preferences.Prefs.library_last_path()
        all_libs = preferences.Prefs.library_paths()
        active_name = preferences.Prefs.active_library()

        if active_name in all_libs:
            path = all_libs[active_name]
            if not os.path.exists(path):
                QtWidgets.QMessageBox.warning(self, "Path Missing", 
                    f"The folder for library '{active_name}' is missing:\n{path}\n\nIt has been removed from preferences.")
                preferences.Prefs.remove_library_path(active_name)
                all_libs = preferences.Prefs.library_paths()
                active_name = ""

        # --- Removed infinite while loop! ---
        if not all_libs:
            res = QtWidgets.QMessageBox.question(self, "No Library Found", 
                "No valid libraries detected.\nWould you like to create one now?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
            
            if res == QtWidgets.QMessageBox.Yes:
                path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Folder for New Library")
                if path:
                    name, ok = QtWidgets.QInputDialog.getText(self, "New Library", "Enter Library Name:", text="MyLibrary")
                    if ok and name:
                        preferences.Prefs.add_library_path(name, path)
                        preferences.Prefs.set_active_library(name)
                        all_libs = preferences.Prefs.library_paths()

        if not all_libs:
            # GHOST STATE: Allows the window to open safely even if empty!
            self.structure = {}
            self.active_library_name = "None"
            self.setWindowTitle("Lib: None")
            if hasattr(self, "lbl_title"): self.lbl_title.setText("No Library")
            self.refresh_grid()
            return

        if not active_name or active_name not in all_libs:
            active_name = sorted(list(all_libs.keys()))[0]
            preferences.Prefs.set_active_library(active_name)

        path = all_libs.get(active_name, "")
        library_core = core.LibraryCore(path)
        warm = library_core.load_fast_local_cache()
        self.structure = library_core.get_structure() if warm is not None else {}

        self.active_library_name = active_name
        self.setWindowTitle(f"Lib: {active_name}")
        if hasattr(self, "lbl_title"):
            self.lbl_title.setText(f"{active_name} Library")
        if hasattr(self, "btn_settings"):
            self.btn_settings.setToolTip(f"Settings (Current: {active_name})")

        if hasattr(self, 'populate_tag_filter'):
            self.populate_tag_filter()

        if getattr(self, 'side_win', None):
            self.side_win.refresh_folders()

        self.set_current_path(stored_path if stored_path else "")

        if warm is None:
            self.start_background_rebuild()
        else:
            self._trigger_server_sync(force=True)

        if not self.sync_timer.isActive():
            self.sync_timer.start()

    def start_background_rebuild(self):
        if not library_core or self._sync_in_flight:
            return
        self._sync_in_flight = True
        if hasattr(self, "lbl_status"):
            self.lbl_status.setText(f"{getattr(self, 'active_library_name', 'Library')}  |  Indexing server...")
        worker = ColdIndexWorker(library_core)
        worker.signals.finished.connect(self._on_cold_index_done)
        self.thread_pool.start(worker)

    def _on_cold_index_done(self, idx):
        self._sync_in_flight = False
        if not library_core or idx is None:
            return
        library_core.commit_index_snapshot(idx, write_server=True)
        self.structure = library_core.get_structure()
        if hasattr(self, "populate_tag_filter"):
            self.populate_tag_filter()
        if getattr(self, "side_win", None):
            self.side_win.refresh_folders()
        self.refresh_grid()

    def _trigger_server_sync(self, force=False):
        if not library_core or self._sync_in_flight:
            return
        if not force and not self.isVisible():
            return
        self._sync_in_flight = True
        worker = ServerSyncWorker(library_core, force=force)
        worker.signals.finished.connect(self._on_server_sync_done)
        self.thread_pool.start(worker)

    def _on_server_sync_done(self, changed, updated_index, manifest_mtime, events_mtime, sync_ts):
        self._sync_in_flight = False
        if not library_core:
            return
        library_core.apply_server_sync_result(updated_index if changed else None, manifest_mtime, events_mtime, sync_ts)
        if changed:
            self.structure = library_core.get_structure()
            if hasattr(self, "populate_tag_filter"):
                self.populate_tag_filter()
            if getattr(self, "side_win", None) and self.side_win.isVisible():
                self.side_win.refresh_folders()
                self.side_win.sync_folder_selection(self.current_path)
            self.refresh_grid()
    
    def show_path_menu(self):
        menu = QtWidgets.QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
        menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        menu.setStyleSheet("""
            QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; border-radius: 8px; padding: 4px; }
            QMenu::item { padding: 4px 20px; border-radius: 4px; }
            QMenu::item:selected { background: #444; }
            QMenu::separator { height: 1px; background: #444; margin: 4px 4px; }
            /* Header Buttons */
            QPushButton { background: transparent; border: none; border-radius: 3px; }
            QPushButton:hover { background: #555; border: 1px solid #777; }
            QLabel { font-weight: bold; color: #DDD; padding-left: 5px; }
        """)

        act_all = menu.addAction("All Items")
        act_all.triggered.connect(lambda *_: self.set_current_path("")) 
        menu.addSeparator()

        def _delete_folder_action(folder_path):
            if QtWidgets.QMessageBox.question(self, "Delete", f"Delete folder?\n{folder_path}", QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                library_core.delete_folder(folder_path)
                self.reload_lib()

        def _rename_folder_action(folder_path, old_name):
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename", "New Name:", text=old_name)
            if ok and new_name and new_name != old_name:
                if library_core.rename_folder(folder_path, new_name):
                    self.reload_lib()
                else:
                    cmds.warning("Rename failed (Name exists or invalid).")

        def _open_folder_action(folder_path):
            full_path = os.path.join(library_core.data_root, folder_path)
            if os.path.exists(full_path):
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(full_path))
            else:
                cmds.warning(f"Path not found: {full_path}")

        def _build_menu(parent_menu, struct, current_rel_path=""):
            for key in sorted(struct.keys()):
                this_path = os.path.join(current_rel_path, key).replace("\\", "/")
                sub = parent_menu.addMenu(key)
                sub.setWindowFlags(sub.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
                sub.setAttribute(QtCore.Qt.WA_TranslucentBackground)
                
                # Header Row Frame
                header_frame = QtWidgets.QWidget()
                header_lay = QtWidgets.QHBoxLayout(header_frame)
                header_lay.setContentsMargins(2, 2, 2, 6)
                header_lay.setSpacing(4)
                
                # Label
                lbl = QtWidgets.QLabel(key); header_lay.addWidget(lbl); header_lay.addStretch()
                
                # Rename Icon
                btn_ren = QtWidgets.QPushButton()
                btn_ren.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_FileDialogDetailedView)) 
                btn_ren.setToolTip(f"Rename '{key}'")
                btn_ren.setFixedSize(22, 22)
                btn_ren.clicked.connect(lambda *_, p=this_path, n=key: (menu.close(), _rename_folder_action(p, n)))
                header_lay.addWidget(btn_ren)

                # Select Icon
                btn_sel = QtWidgets.QPushButton()
                btn_sel.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_DialogApplyButton)) 
                btn_sel.setToolTip(f"Select '{key}'")
                btn_sel.setFixedSize(22, 22)
                btn_sel.clicked.connect(lambda *_, p=this_path: (self.set_current_path(p), menu.close()))
                header_lay.addWidget(btn_sel)
                
                # Open Icon
                btn_open = QtWidgets.QPushButton()
                btn_open.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_DirOpenIcon)) 
                btn_open.setToolTip(f"Open '{key}' in OS")
                btn_open.setFixedSize(22, 22)
                btn_open.clicked.connect(lambda *_, p=this_path: (menu.close(), _open_folder_action(p)))
                header_lay.addWidget(btn_open)
                
                # Delete Icon
                btn_del = QtWidgets.QPushButton()
                btn_del.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_TrashIcon)) 
                btn_del.setToolTip(f"Delete '{key}'")
                btn_del.setFixedSize(22, 22)
                btn_del.clicked.connect(lambda *_, p=this_path: (menu.close(), _delete_folder_action(p)))
                header_lay.addWidget(btn_del)
                
                wa = QtWidgets.QWidgetAction(sub)
                wa.setDefaultWidget(header_frame)
                sub.addAction(wa)
                
                sub.addSeparator()
                _build_menu(sub, struct[key], this_path)

        _build_menu(menu, self.structure)
        pt = self.btn_path.mapToGlobal(QtCore.QPoint(0, self.btn_path.height()))
        menu.exec_(pt)

    def set_current_path(self, path):
        self.current_path = path
        from ARTools import preferences
        preferences.Prefs.set_library_last_path(path if path is not None else "")
        
        # Build Breadcrumb
        if hasattr(self, "breadcrumb"): self.breadcrumb.build(path if path is not None else "")
        
        self.refresh_grid()
        
        # Sync the Side Panel
        if getattr(self, 'side_win', None) and self.side_win.isVisible():
            self.side_win.refresh_sets(self.current_path)
            self.side_win.sync_folder_selection(self.current_path)

    def toggle_sets_panel(self):
        if self.btn_toggle_sets.isChecked():
            if not getattr(self, 'side_win', None): self.side_win = SidePanelSatellite(self)
            self.side_win.refresh_sets(self.current_path)
            self.side_win.refresh_folders()
            self.side_win.sync_folder_selection(self.current_path)
            self.side_win.show()
            self.update_sets_geometry()
        else:
            if getattr(self, 'side_win', None): self.side_win.hide()

    def update_sets_geometry(self):
        if getattr(self, 'side_win', None) and self.side_win.isVisible():
            geo = self.geometry()
            self.side_win.setGeometry(geo.x() - self.side_win.width() - 4, geo.y(), self.side_win.width(), geo.height())

    def create_new_folder(self, target_rel_path=None):
        parent = target_rel_path if target_rel_path is not None else (self.current_path if self.current_path else "")
        parent_display = parent if parent else "Root"
        
        name, ok = QtWidgets.QInputDialog.getText(self, "New Folder", f"Create folder inside '{parent_display}':")
        if ok and name:
            safe_name = "".join([c for c in name if c.isalnum() or c in (' ', '_', '-')]).strip()
            if not safe_name: return
            
            if library_core.create_folder(parent, safe_name):
                new_rel = f"{parent}/{safe_name}" if parent else safe_name
                self.structure = library_core.get_structure()
                if getattr(self, "side_win", None):
                    self.side_win.refresh_folders()
                self.set_current_path(new_rel)
                cmds.inViewMessage(amg=f"Created: {safe_name}", pos="midCenter", fade=True)
            else:
                cmds.warning("Exists or could not be created.")
    
    def open_current_location(self):
        import os, platform, subprocess
        target = library_core.data_root if not self.current_path else os.path.join(library_core.data_root, self.current_path)
        if not os.path.exists(target): return
        try:
            if platform.system() == "Windows": os.startfile(target)
            elif platform.system() == "Darwin": subprocess.Popen(["open", target])
            else: subprocess.Popen(["xdg-open", target])
        except Exception as e:
            cmds.warning(f"Could not open OS folder: {e}")
    
    def show_license_status(self, *args):
        from ARTools import security
        security.show_license_status_ui(self)
    
    def show_preferences(self, *args):
        from ARTools.preferences import PrefsWindow
        if not hasattr(self, "_prefs_win") or not self._prefs_win.isVisible():
            self._prefs_win = PrefsWindow(self)
            self._prefs_win.show()
        else:
            self._prefs_win.raise_()
            self._prefs_win.activateWindow()
    
    def open_saver(self):
        from . import saver
        target_ns = self.resolve_namespace(self.ns_mode, {})
        saver.LibrarySaver(method="local", ns=target_ns, mode="anim", prefill={"path": self.current_path}, lock_method=False)
    
    def populate_sets_panel(self):
        self.list_sets.clear()
        if not self.current_path is None and library_core:
            sets = library_core.get_selection_sets(self.current_path)
            for s_name in sorted(sets.keys()):
                self.list_sets.addItem(s_name)

    def on_set_clicked(self, item):
        self.select_set_controls(item.text(), self.current_path)

    def select_set_controls(self, set_name, rel_path, widget=None, mode="replace"):
        local_sets, ancestor_list, _, _ = library_core.get_resolved_sets(rel_path)
        controls = local_sets.get(set_name)
        if not controls:
            for _, anc_sets in reversed(ancestor_list):
                if set_name in anc_sets:
                    controls = anc_sets[set_name]
                    break
        
        if controls:
            target_ns = ""
            # --- FIX: Context-Aware File Namespace Extraction ---
            if self.ns_mode == "file":
                source_widget = widget or self.current_item
                if source_widget:
                    file_ns = source_widget.meta.get("source_ns", "")
                    try:
                        item_data, _ = library_core.load_item_data(source_widget.relative_path, source_widget.name, version=source_widget.current_version)
                        if isinstance(item_data, dict):
                            if "__namespace__" in item_data: file_ns = item_data["__namespace__"]
                            elif "data" in item_data and isinstance(item_data, dict) and "__namespace__" in item_data["data"]:
                                file_ns = item_data["data"]["__namespace__"]
                    except: pass
                    
                    if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                        file_ns = source_widget.meta.get("source_ns", "")
                        if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                            file_ns = ""
                    target_ns = file_ns
                else:
                    cmds.warning("[ARTools] 'File' namespace mode requires an active library item. Falling back to 'Selection' mode.")
                    target_ns = self.resolve_namespace("selection", {})
            else:
                target_ns = self.resolve_namespace(self.ns_mode, {})
            # ----------------------------------------------------
                
            to_select = []
            for short in controls:
                full = f"{target_ns}:{short}" if target_ns else short
                if cmds.objExists(full): to_select.append(full)
                
            if to_select:
                if mode == "add":
                    cmds.select(to_select, add=True)
                elif mode == "deselect":
                    cmds.select(to_select, deselect=True)
                else:
                    cmds.select(to_select, replace=True)
            else:
                cmds.warning(f"[ARTools] No matching controls found in scene for set '{set_name}' under namespace '{target_ns}'.")

    def add_selection_set(self):
        sel = cmds.ls(sl=True)
        if not sel: return
        shorts = [x.split("|")[-1].split(":")[-1] for x in sel]
        name, ok = QtWidgets.QInputDialog.getText(self, "New Selection Set", "Set Name:")
        if ok and name:
            if library_core.save_selection_set(self.current_path, name, shorts):
                if getattr(self, 'side_win', None): self.side_win.refresh_sets(self.current_path)

    def update_selection_set(self, set_name):
        sel = cmds.ls(sl=True)
        if not sel: return
        shorts = [x.split("|")[-1].split(":")[-1] for x in sel]
        library_core.save_selection_set(self.current_path, set_name, shorts)
        if getattr(self, 'side_win', None): self.side_win.refresh_sets(self.current_path)

    def rename_selection_set(self, old_name):
        new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename Set", "New Name:", text=old_name)
        if ok and new_name and new_name != old_name:
            library_core.rename_selection_set(self.current_path, old_name, new_name)
            if getattr(self, 'side_win', None): self.side_win.refresh_sets(self.current_path)

    def delete_selection_set(self, set_name):
        library_core.delete_selection_set(self.current_path, set_name)
        if getattr(self, 'side_win', None): self.side_win.refresh_sets(self.current_path)
    
    def show_sets_context_menu(self, pos):
        item = self.list_sets.itemAt(pos)
        if not item: return
        set_name = item.text()
        
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet("QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; border-radius: 6px; padding: 4px; } QMenu::item:selected { background: #4CAF50; color: white; }")
        
        menu.addAction("Select Controls", lambda: self.select_set_controls(set_name, self.current_path))
        menu.addSeparator()
        
        def update_set():
            sel = cmds.ls(sl=True)
            if not sel:
                cmds.warning("Select controls to update this set.")
                return
            shorts = [x.split("|")[-1].split(":")[-1] for x in sel]
            library_core.save_selection_set(self.current_path, set_name, shorts)
            cmds.inViewMessage(amg=f"Updated Set: {set_name}", pos="midCenter", fade=True)
            
        def rename_set():
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename Set", "New Name:", text=set_name)
            if ok and new_name and new_name != set_name:
                library_core.rename_selection_set(self.current_path, set_name, new_name)
                self.populate_sets_panel()
                
        def delete_set():
            if QtWidgets.QMessageBox.question(self, "Delete", f"Delete Set '{set_name}'?", QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                library_core.delete_selection_set(self.current_path, set_name)
                self.populate_sets_panel()
                
        menu.addAction("Update with Selected", update_set)
        menu.addAction("Rename Set", rename_set)
        menu.addAction("Delete Set", delete_set)
        menu.exec_(self.list_sets.mapToGlobal(pos))

    def populate_tag_filter(self):
        from ARTools import preferences
        current_tag = preferences.Prefs.library_last_tag()
        self.combo_tags.blockSignals(True)
        self.combo_tags.clear()
        self.combo_tags.addItem("All Tags")
        
        if library_core:
            global_tags = library_core.get_global_tags()
            unique_tags = set()
            ghost_items = []

            cached_ids = library_core.cache_data or {}
            for item_id, tags in global_tags.items():
                if item_id in cached_ids:
                    if tags: unique_tags.update(tags)
                elif cached_ids:
                    ghost_items.append(item_id)

            # Silently clean up deleted ghost items from the memory database!
            if ghost_items:
                for ghost in ghost_items:
                    library_core.update_global_tags(ghost, [])
            
            for tag in sorted(list(unique_tags)):
                self.combo_tags.addItem(tag)
        
        idx = self.combo_tags.findText(current_tag)
        if idx >= 0:
            self.combo_tags.setCurrentIndex(idx)
        else:
            self.combo_tags.setCurrentIndex(0)
            
        self.combo_tags.blockSignals(False)

    def get_cached_cover(self, item):
        key = item.cache_key()
        pix = self._cover_cache.get(key)
        if pix is not None:
            self._cover_cache.move_to_end(key)
        return pix

    def request_cover_thumbnail(self, item):
        if not library_core or item.cover_requested:
            return
        item.cover_requested = True
        thumb_cache_dir = getattr(library_core, "thumb_cache_dir", "")
        loader = ThumbnailLoader(
            item.thumb_path, item.item_root, item,
            load_sequence=False, updated_at=item.updated_at, thumb_cache_dir=thumb_cache_dir
        )
        loader.signals.result.connect(self._on_image_loaded)
        self.thread_pool.start(loader, 2)

    def refresh_grid(self, *args):
        self.close_prop()
        self.list_view.clear_hover()

        query = self.search.text().strip().lower()
        active_tag = self.combo_tags.currentText() if hasattr(self, "combo_tags") else "All Tags"
        from ARTools import preferences
        preferences.Prefs.set_library_last_tag(active_tag)
        filter_tag = None if active_tag == "All Tags" else active_tag
        global_tags = library_core.get_global_tags() if (filter_tag and library_core) else {}

        cache_data = (library_core.cache_data or {}) if library_core else {}
        target_prefix = self.current_path.replace("\\", "/").strip("/") if self.current_path else ""

        favorite_ids = set(preferences.Prefs.library_favorites())
        recent_ids = preferences.Prefs.library_recent_items()
        show_recent = bool(getattr(self, "show_recent", 0))

        matched = {}
        for item_id, c_data in cache_data.items():
            rel_path = c_data.get("rel_path", "").replace("\\", "/").strip("/")
            if target_prefix == "" or rel_path == target_prefix or rel_path.startswith(target_prefix + "/"):
                if filter_tag and filter_tag not in global_tags.get(item_id, []):
                    continue
                name = c_data.get("name", "")
                if query and query not in name.lower():
                    continue
                matched[item_id] = (name, rel_path, c_data)

        def _make_record(item_id, name, rel_path, c_data, is_fav):
            versions = c_data.get("versions", ["V1"])
            cur_ver = c_data.get("current_version", "V1")
            meta = c_data.get("meta", {})
            updated_at = float(c_data.get("updated_at", 0.0))
            root_path = library_core.get_item_path(rel_path, name, cur_ver)
            thumb = os.path.join(root_path, "thumbnail.jpg")
            return LibraryItemRecord(
                item_id, name, rel_path, thumb, root_path, meta,
                versions=versions, current_version=cur_ver, updated_at=updated_at, is_favorite=is_fav
            )

        fav_records = []
        recent_records = []
        normal_records = []
        placed = set()

        for item_id, (name, rel_path, c_data) in matched.items():
            if item_id in favorite_ids:
                fav_records.append(_make_record(item_id, name, rel_path, c_data, True))
                placed.add(item_id)
        fav_records.sort(key=lambda r: r.name.lower(), reverse=self.sort_reverse)

        if show_recent:
            for item_id in recent_ids:
                if item_id in matched and item_id not in placed:
                    name, rel_path, c_data = matched[item_id]
                    recent_records.append(_make_record(item_id, name, rel_path, c_data, False))
                    placed.add(item_id)

        for item_id, (name, rel_path, c_data) in matched.items():
            if item_id not in placed:
                normal_records.append(_make_record(item_id, name, rel_path, c_data, False))
        normal_records.sort(key=lambda r: r.name.lower(), reverse=self.sort_reverse)

        flat_records = fav_records + recent_records + normal_records
        self.lib_model.set_items(flat_records)

        if hasattr(self, "lbl_status"):
            active_lib = getattr(self, "active_library_name", "Library")
            self.lbl_status.setText(f"{active_lib}  |  {len(flat_records)} items")

        has_items = len(flat_records) > 0
        self.list_view.setVisible(has_items)
        self.empty_frame.setVisible(not has_items)
        if has_items:
            self.update_thumb_sizes()

    def show_item_context_menu(self, item, pos):
        from ARTools import preferences
        menu = QtWidgets.QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
        menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        menu.setStyleSheet("""
            QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; border-radius: 6px; padding: 4px; }
            QMenu::item { padding: 5px 20px; border-radius: 4px; }
            QMenu::item:selected { background: #4CAF50; color: white; }
            QMenu::separator { height: 1px; background: #444; margin: 4px 4px; }
        """)

        act_apply = menu.addAction("Apply")
        act_apply.triggered.connect(partial(self.handle_action, "apply", item))
        act_sel = menu.addAction("Select Controls")
        act_sel.triggered.connect(partial(self.handle_action, "select", item))
        menu.addSeparator()

        menu.addAction("Replace", partial(self.handle_action, "replace", item))
        menu.addAction("Preview", partial(self.handle_action, "preview", item))
        menu.addAction("Duplicate", partial(self.handle_action, "duplicate", item))
        menu.addSeparator()

        favorites = set(preferences.Prefs.library_favorites())
        pin_label = "Unpin from Favorites" if item.item_id in favorites else "Pin to Favorites"
        menu.addAction(pin_label, partial(self.handle_action, "toggle_favorite", item))

        move_menu = menu.addMenu("Move To")
        structure = library_core.get_structure() if library_core else {}

        def _build_move_menu(parent_menu, struct, current_rel_path=""):
            for key in sorted(struct.keys()):
                this_path = os.path.join(current_rel_path, key).replace("\\", "/")
                sub_menu = parent_menu.addMenu(key)
                sub_menu.setWindowFlags(sub_menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
                sub_menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
                if this_path != item.relative_path.replace("\\", "/"):
                    sub_menu.addAction(f"Move Here ({key})", partial(self.handle_action, "move", (item, this_path)))
                sub_menu.addSeparator()
                _build_move_menu(sub_menu, struct[key], this_path)

        if item.relative_path:
            move_menu.addAction("Move to Library Root", partial(self.handle_action, "move", (item, "")))
            move_menu.addSeparator()
        _build_move_menu(move_menu, structure)

        menu.addSeparator()
        sets_menu = menu.addMenu("Selection Sets")
        local_sets, ancestor_list, _, _ = library_core.get_resolved_sets(item.relative_path)
        overridden = set(local_sets.keys())

        if local_sets or ancestor_list:
            for anc_name, anc_sets in ancestor_list:
                sets_menu.addAction(f"--- {anc_name} ---").setEnabled(False)
                for s_name in sorted(anc_sets.keys()):
                    if s_name not in overridden:
                        sets_menu.addAction(s_name, partial(self.handle_action, "select_set", (item, s_name)))
            if ancestor_list and local_sets:
                sets_menu.addAction("--- Local ---").setEnabled(False)
            for s_name in sorted(local_sets.keys()):
                sets_menu.addAction(s_name, partial(self.handle_action, "select_set", (item, s_name)))
        else:
            sets_menu.addAction("(No Sets Available)").setEnabled(False)

        menu.addSeparator()
        menu.addAction("Manage Tags...", partial(self.handle_action, "manage_tags", item))
        menu.addAction("Rename", partial(self.handle_action, "rename", item))
        menu.addAction("Delete", partial(self.handle_action, "delete", item))
        menu.addAction("Open Location", partial(self.handle_action, "open_location", item))
        menu.exec_(pos)
    
    def handle_action(self, act, data):
        if isinstance(data, tuple):
            widget = data[0]
            extra = data[1]
        else:
            widget = data
            extra = None

        if act == "apply":
            self.current_item = widget
            settings = {}
            # Check if property window is open and matches current item
            if self.property_win and self.property_win.isVisible() and self.property_win.lbl_name.text() == widget.name:
                self.property_win.emit_apply() # Use property window logic
            else:
                self.do_apply_logic({"namespace_mode": self.ns_mode})

        elif act == "replace":
            from . import saver
            p_info = {
                "name": widget.name,
                "path": widget.relative_path,
                "type": widget.meta.get("type", "anim"),
                "method": widget.meta.get("method", "local"),
                "version": widget.current_version
            }

            target_ns = self.resolve_namespace(self.ns_mode, {"metadata": widget.meta})
            
            # Open saver with pre-filled data
            saver.LibrarySaver(
                method=p_info["method"], 
                ns=target_ns, 
                mode=p_info["type"], 
                prefill=p_info
            )

        elif act == "change_version":
            self._load_widget_version(widget, extra)

        elif act == "preview":
            images = self._preview_images_for_widget(widget)
            self.preview_win = PreviewDialog(widget.name, images, fps=widget.meta.get("fps", 24.0), parent=self)
            geo = self.geometry()
            self.preview_win.move(geo.center() - self.preview_win.rect().center())
            self.preview_win.show()

        elif act == "duplicate":
            anim_data, meta = library_core.load_item_data(widget.relative_path, widget.name, version=widget.current_version)
            if not anim_data or not meta:
                cmds.warning("Failed to duplicate item data.")
                return
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Duplicate Item", "New Name:", text=f"{widget.name} Copy")
            if not ok or not new_name or new_name == widget.name:
                return
            thumb_source = widget.thumb_path if os.path.exists(widget.thumb_path) else None
            preview_source = None
            for candidate in glob.glob(os.path.join(widget.item_root, "preview.*")):
                if os.path.isfile(candidate):
                    preview_source = candidate
                    break
            if library_core.save_item(new_name, widget.relative_path, anim_data, meta, thumb_source=thumb_source, preview_source=preview_source, version_mode="replace", version="V1"):
                QtCore.QTimer.singleShot(0, self.refresh_grid)
            else:
                cmds.warning("Duplicate failed.")

        elif act == "open_location":
            path = widget.item_root
            if path and os.path.exists(path):
                # Using Qt's native desktop services to open folder on any OS
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
            else:
                cmds.warning(f"Path not found: {path}")

        # Added missing handler for Thumbnail Context Menu Selection Sets
        elif act == "select_set":
            set_name = extra
            self.select_set_controls(set_name, widget.relative_path, widget=widget)

        elif act == "select":
            ns_mode = self.ns_mode
            if self.property_win and self.property_win.isVisible() and self.property_win.lbl_name.text() == widget.name:
                if self.property_win.rb_ns_picker.isChecked(): ns_mode = "picker"
                elif self.property_win.rb_ns_file.isChecked(): ns_mode = "file"
                else: ns_mode = "selection"
            item_data, _ = library_core.load_item_data(widget.relative_path, widget.name, version=widget.current_version)
            target_ns = self.resolve_namespace(ns_mode, {"metadata": widget.meta})
            
            # --- Ensure 'File' mode strictly uses the embedded payload namespace ---
            if ns_mode == "file" and item_data:
                file_ns = widget.meta.get("source_ns", "")
                
                if isinstance(item_data, dict):
                    if "__namespace__" in item_data:
                        file_ns = item_data["__namespace__"]
                    elif "data" in item_data and isinstance(item_data["data"], dict) and "__namespace__" in item_data["data"]:
                        file_ns = item_data["data"]["__namespace__"]
                
                # --- FIX: Purge legacy corrupted namespace strings ---
                if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                    file_ns = widget.meta.get("source_ns", "")
                    if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                        file_ns = ""
                        
                target_ns = file_ns
            
            to_select = []
            if item_data:
                data_keys = item_data.get("data", {}).keys() if isinstance(item_data, dict) and "data" in item_data else item_data.keys() if isinstance(item_data, dict) else []
                for ctl in data_keys:
                    if ctl == "__namespace__": continue # Protect against selecting the string!
                    node = f"{target_ns}:{ctl}" if target_ns else ctl
                    if cmds.objExists(node): to_select.append(node)
            
            if to_select: 
                cmds.select(to_select)
            else:
                cmds.warning(f"[ARTools] No matching controls found in scene for namespace '{target_ns}'.")

        elif act == "move":
            new_path = extra
            if new_path == widget.relative_path:
                return
            if library_core.move_item(widget.relative_path, new_path, widget.name):
                QtCore.QTimer.singleShot(0, self.refresh_grid)
            else:
                cmds.warning("Move failed or item already exists in destination.")

        elif act == "manage_tags":
            self.tag_win = TagManagerDialog(widget, self)
            self.tag_win.show()

        elif act == "toggle_favorite":
            from ARTools import preferences
            item_id = os.path.join(widget.relative_path, widget.name).replace("\\", "/").strip("/")
            favorites = preferences.Prefs.library_favorites()
            if item_id in favorites:
                favorites = [x for x in favorites if x != item_id]
            else:
                favorites.append(item_id)
            preferences.Prefs.set_library_favorites(favorites)
            QtCore.QTimer.singleShot(0, self.refresh_grid)

        elif act == "rename":
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename Item", "New Name:", text=widget.name)
            if ok and new_name and new_name != widget.name:
                if library_core.rename_item(widget.relative_path, widget.name, new_name):
                    QtCore.QTimer.singleShot(0, self.refresh_grid)
                else:
                    cmds.warning("Rename failed (name exists or invalid).")

        elif act == "delete":
            versions = library_core.list_item_versions(widget.relative_path, widget.name)
            if len(versions) > 1:
                msg = QtWidgets.QMessageBox(self)
                msg.setWindowTitle("Delete Version")
                msg.setText(f"Delete '{widget.name}' version?")
                msg.setInformativeText(f"Current version: {widget.current_version}")
                btn_current = msg.addButton("Delete Current", QtWidgets.QMessageBox.AcceptRole)
                btn_all = msg.addButton("Delete All", QtWidgets.QMessageBox.DestructiveRole)
                msg.addButton("Cancel", QtWidgets.QMessageBox.RejectRole)
                msg.exec_()
                clicked = msg.clickedButton()
                if clicked == btn_current:
                    library_core.delete_item_version(widget.relative_path, widget.name, widget.current_version)
                    QtCore.QTimer.singleShot(0, self.refresh_grid)
                elif clicked == btn_all:
                    library_core.delete_item(widget.relative_path, widget.name)
                    QtCore.QTimer.singleShot(0, self.refresh_grid)
            elif QtWidgets.QMessageBox.question(self, "Delete", f"Delete {widget.name}?", QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                library_core.delete_item(widget.relative_path, widget.name)
                QtCore.QTimer.singleShot(0, self.refresh_grid)

    def do_apply_logic(self, settings):
        if not self.current_item: return
        data_tuple = library_core.load_item_data(self.current_item.relative_path, self.current_item.name, version=self.current_item.current_version)
        if isinstance(data_tuple, tuple): anim_data, meta = data_tuple
        else: anim_data = data_tuple; meta = {}
        if not anim_data: cmds.warning("Failed to load item data."); return
        self._remember_recent_item(self.current_item.relative_path, self.current_item.name)

        ns_mode = settings.get("namespace_mode", "selection")
        selection = cmds.ls(sl=True)

        # --- VIEWPORT WARNINGS (Pre-Flight Checks) ---
        if ns_mode == "selection" and not selection:
            cmds.inViewMessage(amg="<span style='color:#FF5555; font-weight:bold; font-size:16px;'>Nothing selected</span>", pos="midCenter", fade=True, fadeStayTime=2000)
            cmds.warning("[ARTools] Nothing selected.")
            return
            
        if ns_mode == "picker":
            picker_open, _ = self._get_picker_info()
            if not picker_open:
                cmds.inViewMessage(amg="<span style='color:#FF5555; font-weight:bold; font-size:16px;'>Picker is not open</span>", pos="midCenter", fade=True, fadeStayTime=2000)
                cmds.warning("[ARTools] Picker is not open.")
                return

        # 1. RESOLVE NAMESPACE FIRST
        target_ns = self.resolve_namespace(ns_mode, {"metadata": self.current_item.meta})
        
        if ns_mode == "file":
            file_ns = self.current_item.meta.get("source_ns", "")
            
            if isinstance(anim_data, dict):
                if "__namespace__" in anim_data:
                    file_ns = anim_data["__namespace__"]
                elif "data" in anim_data and isinstance(anim_data["data"], dict) and "__namespace__" in anim_data["data"]:
                    file_ns = anim_data["data"]["__namespace__"]
            
            # --- FIX: Purge legacy corrupted namespace strings ---
            if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                file_ns = self.current_item.meta.get("source_ns", "")
                if file_ns in ["picker", "selection", "file", "None", "-", "Selected"]:
                    file_ns = "" # Fallback to global if metadata is also corrupted
                    
            target_ns = file_ns

        # 2. SELECTION FILTERING
        if selection:
            sel_names = set([x.split(":")[-1] for x in selection])
            if isinstance(anim_data, dict):
                filtered_data = {}
                
                if "__namespace__" in anim_data:
                    filtered_data["__namespace__"] = anim_data["__namespace__"]
                    
                for ctl, info in anim_data.items():
                    if ctl == "__namespace__": continue
                    if ctl in sel_names: filtered_data[ctl] = info
                
                check_len = 1 if "__namespace__" in filtered_data else 0
                if len(filtered_data) <= check_len: 
                    # --- VIEWPORT WARNING: Selection Miss ---
                    cmds.inViewMessage(amg="<span style='color:#FF5555; font-weight:bold; font-size:16px;'>Not matching with Library Data</span>", pos="midCenter", fade=True, fadeStayTime=2000)
                    cmds.warning("[ARTools] Selection found, but no matching controls in item.")
                    return
                    
                anim_data = filtered_data

        item_type = self.current_item.meta.get("type", "anim")
        
        # --- Buttery Smooth Apply Wrapper ---
        cmds.undoInfo(openChunk=True, chunkName="ARTools_LibraryApply")
        cmds.scriptEditorInfo(e=True, suppressWarnings=True, suppressInfo=True, suppressErrors=True, suppressResults=True)
        
        # --- SPEED FIX: Suspend AutoKey ---
        _global_autokey = cmds.autoKeyframe(q=True, state=True)
        if _global_autokey:
            cmds.autoKeyframe(state=False)
        
        if item_type == "pose":
            from ARTools.anim import logic_pose
            is_global = (self.current_item.meta.get("method") == "world")
            
            if settings.get("mirror", False):
                anim_data = logic_pose.calculate_mirror_data(anim_data, target_ns)
                
            blender = logic_pose.PoseBlender(anim_data, global_space=is_global)
            
            # Re-enable AutoKey BEFORE updating so the final pose bakes correctly
            if _global_autokey:
                cmds.autoKeyframe(state=True)
                
            blender.update(1.0)
        else:
            logic_anim.apply_library_item(anim_data, settings, target_ns)
            if _global_autokey:
                cmds.autoKeyframe(state=True)
            
        cmds.refresh(cv=True, f=True)
        cmds.undoInfo(closeChunk=True)
        cmds.scriptEditorInfo(e=True, suppressWarnings=False, suppressInfo=False, suppressErrors=False, suppressResults=False)

    # --- SETTINGS MENU ---
    def show_settings_menu(self):
        from ARTools import preferences
        menu = QtWidgets.QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
        menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        menu.setStyleSheet("""
            QMenu { background: #2A2A2A; color: #EEE; border: 1px solid #555; border-radius: 8px; padding: 5px; }
            QMenu::item { padding: 5px 20px; border-radius: 4px; }
            QMenu::item:selected { background: #444; }
            QMenu::separator { height: 1px; background: #444; margin: 4px 4px; }
            QSlider::groove:horizontal { border: 1px solid #555; height: 4px; background: #222; margin: 2px 0; border-radius: 2px; }
            QSlider::handle:horizontal { background: #AAA; border: 1px solid #555; width: 14px; margin: -6px 0; border-radius: 7px; }
            QLabel { color: #BBB; font-weight: bold; padding: 2px 5px; }
        """)

        # Sort
        sort_grp = QtWidgets.QActionGroup(menu) if IS_PYSIDE2 else QtGui.QActionGroup(menu)
        act_asc = menu.addAction("Sort: Ascending")
        act_asc.setCheckable(True); act_asc.setChecked(not self.sort_reverse); act_asc.setActionGroup(sort_grp)
        act_asc.triggered.connect(lambda: self.set_sort_order(False))

        act_desc = menu.addAction("Sort: Descending")
        act_desc.setCheckable(True); act_desc.setChecked(self.sort_reverse); act_desc.setActionGroup(sort_grp)
        act_desc.triggered.connect(lambda: self.set_sort_order(True))
        
        menu.addSeparator()
        
        # Libraries
        libs_menu = menu.addMenu("Libraries")
        libs_menu.setWindowFlags(libs_menu.windowFlags() | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint)
        libs_menu.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        current_lib = preferences.Prefs.active_library()
        all_libs = preferences.Prefs.library_paths()

        def on_lib_change(new_lib):
            if new_lib != current_lib:
                preferences.Prefs.set_active_library(new_lib)
                self.reload_lib()

        def _open_lib_path(path):
            if os.path.exists(path):
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
            else:
                cmds.warning(f"Path not found: {path}")

        for name in sorted(all_libs.keys()):
            path = all_libs[name]
            row_widget = QtWidgets.QWidget()
            row_lay = QtWidgets.QHBoxLayout(row_widget)
            row_lay.setContentsMargins(10, 2, 5, 2)
            row_lay.setSpacing(5)
            
            btn_name = QtWidgets.QPushButton(name)
            btn_name.setCheckable(True)
            btn_name.setChecked(name == current_lib)
            btn_name.setStyleSheet("QPushButton { text-align: left; background: transparent; border: none; color: #EEE; } QPushButton:checked { color: #4CAF50; font-weight: bold; } QPushButton:hover { color: #FFF; }")
            btn_name.clicked.connect(lambda *_, n=name: (menu.close(), on_lib_change(n)))
            row_lay.addWidget(btn_name, 1)
            
            btn_open = QtWidgets.QPushButton()
            btn_open.setIcon(CodeIcon.get("Folder"))
            btn_open.setToolTip(f"Open Location: {path}")
            btn_open.setFixedSize(22, 22)
            btn_open.setStyleSheet("QPushButton { background: transparent; border: none; } QPushButton:hover { background: #555; border-radius: 3px; }")
            btn_open.clicked.connect(lambda *_, p=path: (menu.close(), _open_lib_path(p)))
            row_lay.addWidget(btn_open)
            
            wa = QtWidgets.QWidgetAction(libs_menu)
            wa.setDefaultWidget(row_widget)
            libs_menu.addAction(wa)
        
        libs_menu.addSeparator()

        def _rename_lib():
            old_name = preferences.Prefs.active_library()
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename Library", "New Name:", text=old_name)
            if ok and new_name and new_name != old_name:
                if preferences.Prefs.rename_library(old_name, new_name):
                    self.reload_lib()
                else:
                    cmds.warning("Rename failed (Name exists or invalid).")
        
        act_ren = libs_menu.addAction(f"Rename '{current_lib}'")
        act_ren.triggered.connect(_rename_lib)

        act_add = libs_menu.addAction("Add New...")
        def do_add_lib():
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Root")
            if not path: return
            name, ok = QtWidgets.QInputDialog.getText(self, "Add", "Name:")
            if ok and name:
                preferences.Prefs.add_library_path(name, path)
                preferences.Prefs.set_active_library(name)
                self.reload_lib()
        act_add.triggered.connect(do_add_lib)
        
        if len(all_libs) > 1:
            act_rem = libs_menu.addAction(f"Remove '{current_lib}'")
            def do_remove_lib():
                if QtWidgets.QMessageBox.question(self, "Remove", f"Remove '{current_lib}'?", QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                    preferences.Prefs.remove_library_path(current_lib)
                    self.reload_lib()
            act_rem.triggered.connect(do_remove_lib)

        menu.addSeparator()
        act_refresh = menu.addAction("Refresh (Rebuild Cache)")
        act_refresh.triggered.connect(self.start_background_rebuild)
        menu.addSeparator()

        act_snap = menu.addAction("Generate Rig Snapshot (Mirror Setup)")
        act_snap.triggered.connect(self._generate_standalone_snapshot)
        menu.addSeparator()
        
        act_lic = menu.addAction("🔑 License Status")
        act_lic.triggered.connect(self.show_license_status)
        
        act_prefs = menu.addAction("⚙ Preferences")
        act_prefs.triggered.connect(self.show_preferences)
        
        menu.addSeparator()
        
        # Columns Slider
        lbl_col = QtWidgets.QWidgetAction(menu)
        lbl_wid = QtWidgets.QLabel("Columns: " + str(self.col_count))
        lbl_col.setDefaultWidget(lbl_wid)
        menu.addAction(lbl_col)

        sl_action = QtWidgets.QWidgetAction(menu)
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setRange(1, 5); slider.setValue(self.col_count); slider.setFixedWidth(140)
        sl_container = QtWidgets.QWidget(); sl_layout = QtWidgets.QHBoxLayout(sl_container); sl_layout.setContentsMargins(10, 0, 10, 5); sl_layout.addWidget(slider)
        sl_action.setDefaultWidget(sl_container)
        menu.addAction(sl_action)

        def on_slide(val):
            lbl_wid.setText(f"Columns: {val}")
            self.col_count = val
            preferences.Prefs.set_library_columns(val)
            if hasattr(self, "slider_zoom"):
                self.slider_zoom.blockSignals(True)
                self.slider_zoom.setValue(val)
                self.slider_zoom.blockSignals(False)
            self.update_thumb_sizes()
        slider.valueChanged.connect(on_slide)

        menu.addSeparator()
        
        act_thumb_detail = menu.addAction("Thumbnail Detail")
        act_thumb_detail.setCheckable(True)
        act_thumb_detail.setChecked(self.show_thumbnail_detail)

        def on_thumb_detail_changed(checked):
            self.show_thumbnail_detail = checked
            preferences.Prefs.set_library_thumbnail_detail(checked)
            self.refresh_grid()
        act_thumb_detail.toggled.connect(on_thumb_detail_changed)
        
        act_recent = menu.addAction("Show Recent Items")
        act_recent.setCheckable(True)
        act_recent.setChecked(bool(getattr(self, 'show_recent', 0)))

        def on_recent_changed(checked):
            self.show_recent = 1 if checked else 0
            cmds.optionVar(intValue=("ASE_Library_ShowRecent", self.show_recent))
            self.refresh_grid()
        act_recent.toggled.connect(on_recent_changed)

        menu.addSeparator()
        
        # NS Mode
        lbl_ns = QtWidgets.QWidgetAction(menu)
        l_ns = QtWidgets.QLabel("Default Namespace:")
        lbl_ns.setDefaultWidget(l_ns)
        menu.addAction(lbl_ns)
        ns_group = QtWidgets.QActionGroup(menu) if IS_PYSIDE2 else QtGui.QActionGroup(menu)
        modes = [("Picker", "picker"), ("Selected", "selection"), ("File", "file")]
        
        # --- Disable Picker option if Picker is closed ---
        picker_open, _ = self._get_picker_info()
        
        for label, mode in modes:
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setData(mode)
            
            if mode == "picker" and not picker_open:
                act.setEnabled(False)
                if self.ns_mode == "picker": 
                    self.ns_mode = "selection" # Force fallback
                    preferences.Prefs.set_library_namespace_mode("selection")
                    
            act.setChecked(self.ns_mode == mode)
            ns_group.addAction(act)
            
        def on_ns_change(action):
            mode = action.data()
            self.ns_mode = mode
            preferences.Prefs.set_library_namespace_mode(mode)
            if self.property_win and self.property_win.isVisible(): self.property_win.set_namespace_mode_ui(mode)
        ns_group.triggered.connect(on_ns_change)

        menu.exec_(QtGui.QCursor.pos())

    def load_sequence_for_item(self, item):
        if not item or not library_core:
            return
        item.sequence_loading = True
        thumb_cache_dir = getattr(library_core, "thumb_cache_dir", "")
        loader = ThumbnailLoader(
            item.thumb_path, item.item_root, item,
            load_sequence=True, updated_at=item.updated_at, thumb_cache_dir=thumb_cache_dir
        )
        loader.signals.result.connect(self._on_image_loaded)
        self.thread_pool.start(loader, 10)

    def set_sort_order(self, reverse):
        self.sort_reverse = reverse
        self.refresh_grid()

    def _on_image_loaded(self, item, images):
        if not item or not images:
            if item:
                item.sequence_loading = False
            return

        if len(images) > 1:
            item.pixmaps = images
            item.sequence_loaded = True
            item.sequence_loading = False
            if self.list_view._hovered_item is item:
                self.list_view.start_hover_playback(item)
        else:
            if item.sequence_loading:
                item.sequence_loading = False
                item.sequence_loaded = True
            pix = QtGui.QPixmap.fromImage(images[0])
            if not pix.isNull():
                key = item.cache_key()
                self._cover_cache[key] = pix
                self._cover_cache.move_to_end(key)
                while len(self._cover_cache) > self._cover_cache_max:
                    self._cover_cache.popitem(last=False)

        self.list_view.repaint_item(item)

    def _get_picker_info(self):
        """Instantly reads the active Picker namespace from memory with zero UI lag."""
        try:
            import sys
            # Only attempt lookup if the module is loaded to prevent circular import loops
            if "ARTools.main" in sys.modules:
                main_mod = sys.modules["ARTools.main"]
                app = getattr(main_mod, "_app_instance", None)
                if app and getattr(app, "window", None):
                    main_tabs = getattr(app.window, "main_tabs", None)
                    if main_tabs and hasattr(main_tabs, "currentWidget"):
                        char_tab = main_tabs.currentWidget()
                        if char_tab and hasattr(char_tab, "sub_tabs"):
                            sub_tab = char_tab.sub_tabs.currentWidget()
                            if sub_tab:
                                ns = getattr(sub_tab, "custom_namespace", getattr(sub_tab, "namespace", ""))
                                return True, ns
        except Exception:
            pass
            
        return False, ""

    def resolve_namespace(self, mode, item_data):
        if mode == "picker":
            is_open, found_ns = self._get_picker_info()
            if is_open: return found_ns if found_ns is not None else ""
            return ""
        elif mode == "file":
            return item_data.get("metadata", {}).get("source_ns", "")
        else:
            sel = cmds.ls(sl=True)
            if sel and ":" in sel[0]: return sel[0].rsplit(":", 1)[0]
            return ""

    def on_thumb_click(self, widget):
        if self.current_item is widget:
            self.close_prop()
            return
        if self.current_item:
            old_item = self.current_item
            old_item.is_selected = False
            self.list_view.repaint_item(old_item)
        self.current_item = widget
        widget.is_selected = True
        self.list_view.repaint_item(widget)
        self.open_prop(widget)

    def _generate_standalone_snapshot(self):
        """Generates a rig snapshot for mirroring, completely independent of the AnimBar."""
        from maya import cmds
        from ARTools import api
        from ARTools.anim import snapshot
        
        sel = cmds.ls(sl=True)
        if not sel:
            cmds.warning("[ARTools] Please select at least one character control to generate a snapshot.")
            return
            
        ns = api.get_namespace()
        ns_display = ns if ns else "Global"
        
        msg = QtWidgets.QMessageBox(self)
        msg.setWindowTitle("Generate Snapshot")
        msg.setText(f"Generate mirror snapshot for namespace: '{ns_display}'?")
        msg.setInformativeText("This allows the Library to mirror animations without needing the AnimBar.")
        msg.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
        msg.setStyleSheet("background-color: #222; color: #EEE;")
        
        if msg.exec_() == QtWidgets.QMessageBox.Yes:
            try:
                # Trigger the core snapshot math directly
                # (Ensure 'create_snapshot' matches your actual generation def in snapshot.py)
                snapshot.create_character_snapshot(ns)
                cmds.inViewMessage(amg=f"Snapshot created for '{ns_display}'!", pos="midCenter", fade=True)
            except Exception as e:
                cmds.warning(f"[ARTools] Snapshot generation failed: {e}")
    
    def open_prop(self, widget):
        if self.property_win:
            self.property_win.close()
        self.property_win = PropertySatellite(self)
        self.property_win.setFixedWidth(int(292 * self.scale))
        self.property_win.populate(widget)
        self.property_win.apply_triggered.connect(self.do_apply_logic)

        geo = self.geometry()
        row = self.lib_model.row_for_item(widget)
        if row >= 0:
            v_rect = self.list_view.visualRect(self.lib_model.index(row, 0))
            t_global = self.list_view.viewport().mapToGlobal(v_rect.topLeft())
        else:
            t_global = QtGui.QCursor.pos()

        screen = QtGui.QGuiApplication.primaryScreen().geometry()
        sat_w = self.property_win.width()
        if geo.right() + 5 + sat_w > screen.right():
            x = geo.left() - sat_w - 5
        else:
            x = geo.right() + 5

        y = t_global.y()
        h = self.property_win.sizeHint().height()
        if y + h > screen.bottom():
            y = screen.bottom() - h - 10
        self.property_win.move(x, y)
        self.property_win.set_namespace_mode_ui(self.ns_mode)
        self.property_win.show()

    def close_prop(self):
        if self.property_win:
            self.property_win.close()
            self.property_win = None
        if self.current_item:
            old_item = self.current_item
            old_item.is_selected = False
            self.current_item = None
            if hasattr(self, "list_view"):
                self.list_view.repaint_item(old_item)

    def closeEvent(self, event):
        from ARTools import preferences
        if preferences.Prefs.remember_window_size():
            try:
                from ARTools.preferences import PrefManager
                prefs = PrefManager()
                prefs.set("lib_x", self.x())
                prefs.set("lib_y", self.y())
                prefs.set("lib_w", self.width())
                prefs.set("lib_h", self.height())
            except Exception:
                pass
            
        if hasattr(self, "sync_timer") and self.sync_timer.isActive():
            self.sync_timer.stop()
        if self.property_win: self.property_win.close()
        if getattr(self, 'side_win', None): self.side_win.close()
        ResizableWindow.closeEvent(self, event)

    def moveEvent(self, event):
        super(RibbonBrowser, self).moveEvent(event)
        if hasattr(self, 'property_win') and self.property_win and self.property_win.isVisible():
            delta = event.pos() - event.oldPos()
            if not delta.isNull():
                self.property_win.move(self.property_win.pos() + delta)
        self.update_sets_geometry()

def _get_maya_window():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.objectName() == "MayaWindow": return widget
    return None

def LibraryBrowser(toggle=False):
    global _browser_instance, _property_instance
    is_open = False
    if _browser_instance:
        try:
            if _browser_instance.isVisible(): is_open = True
        except RuntimeError: _browser_instance = None

    if toggle and is_open:
        try: _browser_instance.close(); _browser_instance.deleteLater()
        except: pass
        _browser_instance = None
        if _property_instance:
            try: _property_instance.close(); _property_instance.deleteLater()
            except: pass
            _property_instance = None
        return None

    if _browser_instance:
        try: _browser_instance.close(); _browser_instance.deleteLater()
        except: pass
    if _property_instance:
        try: _property_instance.close(); _property_instance.deleteLater()
        except: pass
        
    _browser_instance = RibbonBrowser(parent=_get_maya_window())
    _browser_instance.show()
    return _browser_instance

class WorkerSignals(QtCore.QObject):
    result = QtCore.Signal(object, object)

class ThumbnailLoader(QtCore.QRunnable):
    def __init__(self, path, root, widget, load_sequence=False, updated_at=0.0, thumb_cache_dir=""):
        QtCore.QRunnable.__init__(self)
        self.path = path
        self.root = root
        self.widget = widget
        self.load_sequence = load_sequence
        self.updated_at = float(updated_at or 0.0)
        self.thumb_cache_dir = thumb_cache_dir
        self.signals = WorkerSignals()

    def run(self):
        imgs = []
        module_dir = os.path.dirname(os.path.abspath(__file__))
        parent_dir = os.path.dirname(os.path.dirname(module_dir))

        if self.load_sequence:
            seq_dir = os.path.join(self.root, "preview_sequence")
            if os.path.isdir(seq_dir):
                seq_cache_dir = os.path.join(parent_dir, "ARTools_Data", "Library_Cache", "Sequences")
                if not os.path.isdir(seq_cache_dir):
                    os.makedirs(seq_cache_dir, exist_ok=True)

                safe_hash = hashlib.md5(self.root.encode('utf-8')).hexdigest()
                seq_cache_file = os.path.join(seq_cache_dir, f"{safe_hash}.seq")

                use_cache = bool(
                    os.path.isfile(seq_cache_file)
                    and os.path.getsize(seq_cache_file) > 0
                    and os.path.getmtime(seq_cache_file) >= os.path.getmtime(seq_dir)
                )

                if use_cache:
                    with open(seq_cache_file, 'rb') as f:
                        byte_list = pickle.load(f)
                    if isinstance(byte_list, list):
                        for b_data in byte_list:
                            img = QtGui.QImage()
                            img.loadFromData(b_data, "JPG")
                            if not img.isNull():
                                imgs.append(img)

                if not imgs:
                    files = sorted(glob.glob(os.path.join(seq_dir, "*.jpg")))
                    byte_list = []
                    for f in files:
                        img = QtGui.QImage(f)
                        if not img.isNull():
                            if img.width() > 300:
                                img = img.scaledToWidth(300, QtCore.Qt.SmoothTransformation)
                            else:
                                img = img.copy()
                            imgs.append(img)

                            ba = QtCore.QByteArray()
                            buf = QtCore.QBuffer(ba)
                            buf.open(QtCore.QIODevice.WriteOnly)
                            img.save(buf, "JPG", 85)
                            byte_list.append(ba.data())

                    if byte_list:
                        with open(seq_cache_file, 'wb') as f:
                            pickle.dump(byte_list, f, protocol=pickle.HIGHEST_PROTOCOL)

        if not imgs:
            t_dir = self.thumb_cache_dir or os.path.join(parent_dir, "ARTools_Data", "Library_Cache", "Thumbs")
            if not os.path.isdir(t_dir):
                os.makedirs(t_dir, exist_ok=True)

            cover_key = f"{self.root}|{int(self.updated_at)}"
            cover_hash = hashlib.md5(cover_key.encode('utf-8')).hexdigest()
            local_cover = os.path.join(t_dir, f"{cover_hash}.jpg")

            if os.path.isfile(local_cover) and os.path.getsize(local_cover) > 0:
                img = QtGui.QImage(local_cover)
                if not img.isNull():
                    imgs.append(img.copy())
            elif os.path.isfile(self.path):
                img = QtGui.QImage(self.path)
                if not img.isNull():
                    if img.width() > 300:
                        img = img.scaledToWidth(300, QtCore.Qt.SmoothTransformation)
                    else:
                        img = img.copy()
                    img.save(local_cover, "JPG", 85)
                    imgs.append(img)

        self.signals.result.emit(self.widget, imgs)

class ServerSyncSignals(QtCore.QObject):
    finished = QtCore.Signal(bool, object, float, float, float)

class ServerSyncWorker(QtCore.QRunnable):
    def __init__(self, lib_core, force=False):
        QtCore.QRunnable.__init__(self)
        self.lib_core = lib_core
        self.force = force
        self.signals = ServerSyncSignals()

    def run(self):
        changed, updated_index, m_mtime, e_mtime, sync_ts = self.lib_core.compute_server_sync(force=self.force)
        self.signals.finished.emit(changed, updated_index, m_mtime, e_mtime, sync_ts)

class ColdIndexSignals(QtCore.QObject):
    finished = QtCore.Signal(object)

class ColdIndexWorker(QtCore.QRunnable):
    def __init__(self, lib_core):
        QtCore.QRunnable.__init__(self)
        self.lib_core = lib_core
        self.signals = ColdIndexSignals()

    def run(self):
        idx = self.lib_core.build_index_snapshot()
        self.signals.finished.emit(idx)