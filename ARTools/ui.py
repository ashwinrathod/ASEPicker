# ARTools/ui.py
from maya import cmds
from functools import partial  # <--- CRITICAL IMPORT FOR CYTHON

from PySide6 import QtWidgets, QtGui, QtCore
IS_PYSIDE2 = False

from .picker_shapes import (
    PickerRectangleItem, PickerRoundRectangleItem, PickerCircleItem, 
    PickerPolygonItem, PickerTextItem, PickerSliderItem, 
    PickerPoseItem, PickerCheckboxItem, PickerImageItem,
    PickerHierarchyLayer, PickerDropdownItem, PickerLineItem
)

from . import editor_panel
from .preferences import PrefsWindow

class SubTab(QtWidgets.QWidget):
    def __init__(self, *args, **kwargs):
        name = kwargs.get("name", args[0] if len(args) > 0 else 'Main')
        parent = kwargs.get("parent", args[1] if len(args) > 1 else None)
        QtWidgets.QWidget.__init__(self, parent)
        self.name = name
        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = PickerCanvas(self)
        self.main_layout.addWidget(self.canvas)

class CharacterTab(QtWidgets.QWidget):
    def __init__(self, *args, **kwargs):
        name = kwargs.get("name", args[0] if len(args) > 0 else 'Character')
        parent = kwargs.get("parent", None)
        QtWidgets.QWidget.__init__(self, parent)
        self.name = name
        self.ikfk_chains = []
        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(4, 4, 4, 4)
        
        self.sub_tabs = QtWidgets.QTabWidget(self)
        self.sub_tabs.setMovable(True)
        self.main_layout.addWidget(self.sub_tabs)
        self.sub_tabs.tabBar().setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        
        if hasattr(self, "show_tab_menu"):
            self.sub_tabs.tabBar().customContextMenuRequested.connect(self.show_tab_menu)
            self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            self.customContextMenuRequested.connect(self.show_tab_menu)
            
        self.sub_tabs.currentChanged.connect(partial(self._on_subtab_changed))
    
    def add_sub_tab(self, name, *args, **kwargs):
        sub = SubTab(name, self)
        
        # 1. Inherit namespace from the active sub-tab
        current_sub = self.sub_tabs.currentWidget()
        sub.custom_namespace = getattr(current_sub, "custom_namespace", "") if current_sub else ""
        
        # 2. Add Tab cleanly without visual namespace brackets
        self.sub_tabs.addTab(sub, name)
        
        window = self.window()
        
        # THE FIX: We DO NOT connect the context menu here anymore. 
        # mouse_magic.py handles it natively!
        
        if hasattr(window, "selection_requested"): sub.canvas.item_selected.connect(self._route_selection)
        if hasattr(window, "alignment_requested"): sub.canvas.alignment_requested.connect(self._route_alignment)
        if hasattr(window, "item_interacted"): sub.canvas.item_interacted.connect(self._route_interaction)
        if hasattr(window, "slider_moved"): sub.canvas.slider_moved.connect(self._route_slider)

        if window:
            sub.canvas.is_edit_mode = getattr(window, "is_edit_mode", False)
            
        return sub

    def _route_selection(self, lst, mode, *args, **kwargs): 
        if getattr(self, "_route_lock_sel", False): return
        self._route_lock_sel = True
        if self.window(): self.window().selection_requested.emit(lst, mode)
        self._route_lock_sel = False

    def _route_alignment(self, act, lst=None, *args, **kwargs): 
        if getattr(self, "_route_lock_align", False): return
        self._route_lock_align = True
        if self.window(): self.window().alignment_requested.emit(act, lst)
        self._route_lock_align = False

    def _route_interaction(self, item, click, mods, *args, **kwargs): 
        if getattr(self, "_route_lock_int", False): return
        self._route_lock_int = True
        if self.window(): self.window().item_interacted.emit(item, click, mods)
        self._route_lock_int = False

    def _route_slider(self, item, val, *args, **kwargs): 
        if getattr(self, "_route_lock_sli", False): return
        self._route_lock_sli = True
        if self.window(): self.window().slider_moved.emit(item, val)
        self._route_lock_sli = False

    def _on_subtab_changed(self, idx):
        win = self.window()
        if win and win.isVisible():
            # Immediately sync the window title to show the new namespace!
            if hasattr(win, "_trigger_sync_title"):
                from maya import cmds
                cmds.evalDeferred(win._trigger_sync_title)
                
            if hasattr(win, "_trigger_smart_sync") and not getattr(win, "_is_loading", False):
                from maya import cmds
                cmds.evalDeferred(win._trigger_smart_sync)
        
        # --- Snap HUD elements into place instantly ---
        current_sub = self.sub_tabs.widget(idx)
        if current_sub and hasattr(current_sub, "canvas") and hasattr(current_sub.canvas, "update_screen_items"):
            current_sub.canvas.update_screen_items()
            current_sub.canvas.viewport().update()

################################################

def get_maya_main_window():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.objectName() == 'MayaWindow': return widget
    return None

class PickerWindow(QtWidgets.QMainWindow):
    selection_requested = QtCore.Signal(list, str)
    alignment_requested = QtCore.Signal(str, list)
    item_interacted = QtCore.Signal(object, str, object)
    slider_moved = QtCore.Signal(object, float)
    controls_modified_requested = QtCore.Signal(list, str)
    attribute_modified_requested = QtCore.Signal(list, str)
    checkbox_action_requested = QtCore.Signal(list, str, str)
    checkbox_toggled = QtCore.Signal(object)
    image_action_requested = QtCore.Signal(list, str)
    mirror_requested = QtCore.Signal(list, str, bool)
    
    pose_drag_started = QtCore.Signal(object)
    pose_dragged = QtCore.Signal(object, float)
    pose_drag_ended = QtCore.Signal(object)
    pose_action_requested = QtCore.Signal(list, str)
    
    edit_mode_toggled = QtCore.Signal(bool)
    bg_lock_toggled = QtCore.Signal(bool)
    hier_toggled = QtCore.Signal(bool)
    prefs_requested = QtCore.Signal()
    namespace_refresh_requested = QtCore.Signal()
    namespace_changed = QtCore.Signal(str)
    menu_action_requested = QtCore.Signal(str)

    copy_requested = QtCore.Signal(list)
    paste_requested = QtCore.Signal(object)
    window_closed = QtCore.Signal()

    EULA_HTML_STRING = """
    <h2 style='color: #dfdfdf; text-align: center; margin-bottom: 20px;'>END USER LICENSE AGREEMENT (EULA)</h2>
    
    <p><b>IMPORTANT - READ CAREFULLY:</b> This End User License Agreement ("EULA") is a legal agreement between you (either an individual or a single entity) and Ashwin V Rathod for the ARTools software product.</p>
    
    <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 4px;'>1. GRANT OF LICENSE</h3>
    <p>ARTools is licensed, not sold. Upon activation, you are granted a non-exclusive, non-transferable right to use the software on a single workstation corresponding to the registered System ID. Network licenses ("NET-" keys) permit usage strictly up to the purchased concurrent seat limit.</p>
    
    <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 4px;'>2. DISCLAIMER OF WARRANTY (AS-IS)</h3>
    <p>THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. The entire risk arising out of the use or performance of the software remains with you.</p>
    
    <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 4px;'>3. LIMITATION OF LIABILITY</h3>
    <p>IN NO EVENT SHALL ASHWIN V RATHOD BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE. <b>This explicitly includes liability for lost profits, production delays, business interruptions, data corruption, or damage to Autodesk Maya scene files.</b></p>
    
    <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 4px;'>4. RESTRICTIONS & SECURITY VERIFICATION</h3>
    <p>You may not reverse engineer, decompile, or disassemble the software. The software utilizes cryptographic temporal tracking and remote server verification ("phoning home") strictly for the purpose of validating license authenticity and seat allocation. Any attempt to artificially alter, roll back, or modify the system clock or license files to bypass expiration dates is strictly prohibited and will result in immediate, permanent revocation of your license without refund.</p>
    
    <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 4px;'>5. INDEMNIFICATION</h3>
    <p>You agree to indemnify, defend, and hold harmless Ashwin V Rathod from and against any and all claims, liabilities, damages, losses, costs, expenses, or fees arising from your use of the software.</p>
    """

    def closeEvent(self, event):
        self.window_closed.emit()
        self.menu_action_requested.emit("close")
        event.ignore() 
        self.hide()

    def __init__(self, *args, **kwargs):
        parent = kwargs.get("parent", args[0] if len(args) > 0 else None)
        if parent is None: parent = get_maya_main_window()
        QtWidgets.QMainWindow.__init__(self, parent)

        self.setWindowTitle("ARTools Picker 2.1.0")
        import os
        icon_path = os.path.join(os.path.dirname(__file__), "icons", "artools.svg")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(os.path.dirname(__file__), "Icons", "artools.svg")
        
        if os.path.exists(icon_path):
            self.app_icon = QtGui.QIcon(icon_path)
            self.setWindowIcon(self.app_icon)
        else:
            self.app_icon = QtGui.QIcon()
        
        self.resize(600, 800)
        self.setWindowFlags(QtCore.Qt.Window)

        self.central_widget = QtWidgets.QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QtWidgets.QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 5, 0, 0)
        
        self.is_edit_mode = False
        self.bg_locked = False
        self.current_namespace = ""
        self.available_namespaces = []

        self._init_canvas_area()

        self.prefs_requested.connect(partial(self.show_preferences))
        self.main_tabs.currentChanged.connect(partial(self._on_main_tab_changed))

    # --- SAFE CYTHON SIGNAL HELPERS ---
    def _emit_menu_action(self, action_name, *args):
        self.menu_action_requested.emit(action_name)
    def _trigger_sync_title(self, *args):
        self.menu_action_requested.emit("sync_title")
    def _trigger_smart_sync(self, *args):
        self.menu_action_requested.emit("smart_sync")
    def _emit_prefs(self, *args, **kwargs):
        self.prefs_requested.emit()
    def _close_window(self, _=None):
        self.close()
    
    def _on_editor_controls_modified(self, act):
        self.controls_modified_requested.emit(self.editor_panel_ui.target_items, act)
    def _on_editor_attr_modified(self, act):
        self.attribute_modified_requested.emit(self.editor_panel_ui.target_items, act)
    def _on_editor_pose_action(self, act):
        self.pose_action_requested.emit(self.editor_panel_ui.target_items, act)
    def _on_editor_checkbox_action(self, state, act):
        self.checkbox_action_requested.emit(self.editor_panel_ui.target_items, state, act)
    def _on_editor_alignment(self, act):
        self.alignment_requested.emit(act, self.editor_panel_ui.target_items)
    def _on_editor_image(self, act):
        self.image_action_requested.emit(self.editor_panel_ui.target_items, act)
    # ----------------------------------
    
    def show_preferences(self, *args, **kwargs):
        if not hasattr(self, "prefs_ui") or self.prefs_ui is None:
            self.prefs_ui = PrefsWindow()                # <--- 0 arguments
            self.prefs_ui.setParent(self)                # <--- Assign parent safely
            self.prefs_ui.setWindowFlags(QtCore.Qt.Tool) # Ensure it floats
        self.prefs_ui.show()
        self.prefs_ui.raise_()
    
    def show_api_help(self, _=None):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("ARTools API & Scripting Guide")
        dialog.resize(850, 750)
        dialog.setWindowFlags(dialog.windowFlags() | QtCore.Qt.WindowMaximizeButtonHint)
        lay = QtWidgets.QVBoxLayout(dialog)
        
        text = QtWidgets.QTextEdit()
        text.setReadOnly(True)
        text.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #dfdfdf; font-family: Consolas, monospace; font-size: 13px; border: 1px solid #444; padding: 10px; }")
        
        html = """
        <h1 style='color: #5285a6; margin-bottom: 0px;'>ARTools API Guide</h1>
        <p style='color: #888; margin-top: 0px;'>Use these commands in your <b>Command Presets</b> or <b>Script Editor</b> to create dynamic, interactive UI elements.</p>
        <hr style='border: 1px solid #444;'>
        
        <h3 style='color: #4CAF50;'>1. Getting Started (Always Include This!)</h3>
        <p>At the top of every script, you must import the API:</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'>import ARTools.api as api</pre>
        
        <h3 style='color: #4CAF50;'>2. How to find a Button's ID (Safe Method)</h3>
        <p>Using Names/Labels is risky because they can change. It is safer to use the button's permanent ID. To find an ID:</p>
        <ul>
            <li>Select the button in Edit Mode.</li>
            <li>Open the Script Editor and click <b>Run / Test Script</b> with this code: <br>
            <pre style='background: #111; padding: 8px; display: inline-block; color: #f1fa8c;'>import ARTools.api as api<br>print(api.get_selected_ids())</pre>
            </li>
            <li>Copy the ID from the Maya Script Editor output to use in your scripts!</li>
        </ul>

        <h3 style='color: #4CAF50;'>3. Core Commands (Using IDs)</h3>
        <table width="100%" cellspacing="0" cellpadding="8" style="background: #222; border: 1px solid #333;">
            <tr><td style="color:#ff79c6; border-bottom: 1px solid #333;"><b>Visibility</b></td><td style="border-bottom: 1px solid #333;"><code>api.set_visibility("YOUR_ID", False)</code></td></tr>
            <tr><td style="color:#ff79c6; border-bottom: 1px solid #333;"><b>Change Text</b></td><td style="border-bottom: 1px solid #333;"><code>api.set_text("YOUR_ID", "New Text!")</code></td></tr>
            <tr><td style="color:#ff79c6; border-bottom: 1px solid #333;"><b>BG Color</b></td><td style="border-bottom: 1px solid #333;"><code>api.set_color("YOUR_ID", "#ff0000")</code></td></tr>
            <tr><td style="color:#ff79c6; border-bottom: 1px solid #333;"><b>Set Checkbox</b></td><td style="border-bottom: 1px solid #333;"><code>api.set_checkbox("YOUR_ID", True)</code></td></tr>
        </table>
        
        <h3 style='color: #4CAF50;'>4. Layer Control</h3>
        <p>Toggle layers locally or across all Sub-Tabs for a character.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># Local toggle<br>api.set_layer_visibility("FK Controls", True)<br><br># Toggle across ALL Sub-Tabs in current Tab<br>api.set_layer_visibility_all("FK Controls", True)</pre>

        <h3 style='color: #4CAF50;'>5. Rigging & Sub-Tab Helpers</h3>
        <p>Retrieve complex rig data or iterate through canvas tabs.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># Get all SubTab objects in current character<br>tabs = api.get_all_subtabs()<br><br># Select ALL controls across the active canvas<br>api.select_all()<br><br># Get assigned controls for a specific shape<br>ctrls = api.get_controls("YOUR_ID")</pre>

        <h3 style='color: #4CAF50;'>6. IK/FK Matching Engine</h3>
        <p>Trigger the built-in AAA Matrix matching engine. The chain name must match the name in Rig Settings.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># Switch limb pose<br>api.match_ikfk("Right Hand", "to_ik")<br>api.match_ikfk("Right Hand", "to_fk")</pre>

        <h3 style='color: #4CAF50;'>7. AnimBar & Reset Helpers</h3>
        <p>Trigger the AnimBar's snapshot engine to reset selected controls.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># Resets selected shapes to their library snapshot pose<br>api.reset_selected_shapes()</pre>
        
        <h3 style='color: #4CAF50;'>8. Checkable Menus & State Tracking</h3>
        <p>Read/Write toggle states for custom menu items.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># API Check<br>if api.MENU_CHECKED(): ...<br><br># Read/Force state of different menu<br>is_on = api.get_menu_state("YOUR_ID", "Enable Armor")<br>api.set_menu_state("YOUR_ID", "Enable Armor", True)</pre>

        <h3 style='color: #4CAF50;'>9. Space Switching (Seamless Match)</h3>
        <p>Change space attributes via Checkbox or Dropdown without popping your character's limbs.</p>
        <pre style='background: #111; padding: 8px; border-radius: 4px; color: #f1fa8c;'># Checkbox Example (ON = World Space [value 1], OFF = Local [value 0])<br>
        val = 1 if api.MENU_CHECKED() else 0<br>
        api.match_space(["Your_Control_Name"], "Your_Space_Attribute", val)<br><br>

        # Dropdown Example (Snaps automatically to whatever Enum value is selected)<br>
        # Use this in a Dropdown's "On Value Change" script:<br>
        import maya.cmds as cmds<br>
        current_val = cmds.getAttr("Your_Control_Name.Your_Space_Attribute")<br>
        api.match_space(["Your_Control_Name"], "Your_Space_Attribute", current_val)</pre>
        """
        text.setHtml(html)
        lay.addWidget(text)
        
        btn = QtWidgets.QPushButton("Close Guide")
        btn.setStyleSheet("padding: 8px; font-weight: bold; background: #333;")
        # FIX: Reverted to native dialog.accept() which naturally catches hidden C++ args
        btn.clicked.connect(dialog.accept)
        lay.addWidget(btn)
        
        getattr(dialog, "exec", dialog.exec_)()
    
    def show_release_notes(self, _=None):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Release Notes")
        dialog.resize(550, 450)
        lay = QtWidgets.QVBoxLayout(dialog)
        
        text = QtWidgets.QTextEdit()
        text.setReadOnly(True)
        text.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #dfdfdf; font-family: Consolas, monospace; font-size: 13px; border: 1px solid #444; padding: 10px; }")
        
        html = """
        <h2 style='color: #5285a6; margin-bottom: 0px;'>ARTools v2.1.0 (Current Update)</h2>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Studio Folder Customizer Overhaul (Maya &amp; Blender):</b> Upgraded Library folder customization with 68 categorized icons (Body/Face, Actions, Characters, Props, Status), a curated 30-color palette with custom color picker, live folder preview banner, 6 one-click Studio Quick Presets, instant icon search, custom emoji/monogram tag support, and one-click color cascading to subfolders.</li>
            <li><b>Multi-Select Library Sets (Shift / Ctrl):</b> Side-panel Selection Sets now support Shift+Click to add sets to the current selection and Ctrl+Click to deselect controls directly across both Maya and Blender.</li>
            <li><b>Instant Saver Location Tree &amp; Menu Polish:</b> Upgraded the Library Saver's Location dropdown to use the instant cached folder tree popup and fixed translucent rounded-corner rendering on the thumbnail Version context menu.</li>
            <li><b>Template Browser Ascending Sort:</b> Fixed sorting in the Picker Template Browser so both category tabs and template thumbnails display in clean, natural ascending order (A–Z and numeric).</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v2.0.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Library v2.0 Studio Server Auto-Sync (Maya &amp; Blender):</b> Introduced a shared <code>.artools_index/</code> master manifest and lock-free atomic delta event engine with automatic 6-second background polling. Poses, Animations, folders, tags, and edits saved by any teammate now appear automatically across all workstations without manual refreshes.</li>
            <li><b>Zero-Freeze Network Engine &amp; Local SSD Thumbnail Cache:</b> Eliminated synchronous SMB/NAS disk scans from the UI thread using multi-threaded <code>os.scandir()</code> cold indexing and a local SSD cover thumbnail cache, delivering instant startup even on massive studio server libraries.</li>
            <li><b>Virtualized Flat Thumbnail Grid:</b> Replaced per-item widgets with a native Qt Model/View/Delegate pipeline featuring a continuous flat grid, Favorites pinned at the top, 80ms debounced instant search, viewport-only LRU image caching, a single shared hover-playback timer, integrated Pose blend dragging, and inline version switching.</li>
            <li><b>Library Stability &amp; UI Polish:</b> Resolved a Maya PySide6 <code>QProxyStyle</code> crash on launch by replacing style-dependent icons with standalone icons. Added always-on-top window locking for the Blender Library and its satellite panels, and grayed out animation-only controls (Range, Paste Time, and Paste Method) when inspecting Pose thumbnails.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.9.5</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Responsive Screen-Flagged HUD Engine (Maya &amp; Blender):</b> Screen-anchored shapes now scale proportionally when resizing the Picker window while remaining locked in position and scale during canvas pan and zoom. Switching back to World mode cleanly restores the original world position and 1:1 scale.</li>
            <li><b>Zero-Jitter HUD Sync &amp; Editing:</b> Upgraded screen-space placement to sub-pixel inverse viewport math with single-pass synchronization during panning, Alt-zooming, Focus (F), Reset (R), and window resizing. Fixed Edit Mode mouse dragging and arrow-key nudging for screen-flagged shapes.</li>
            <li><b>Polygon Vertex Deletion (Edit Mode):</b> Pressing the Delete key while editing polygon points now removes only the selected outer or inner-hole vertices (preserving a minimum of 3 points per contour) instead of deleting the entire polygon shape.</li>
            <li><b>Floating Slider Palette Stability:</b> Fixed multi-monitor, DPI, and Windows visibility issues on the AnimBar Floating Dynamics Palette. Added automatic screen-bounds clamping, reliable top-level window parenting, and immediate preference registration for palette coordinates.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.9.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Drag & Drop SVG / Image Engine:</b> Seamlessly drag and drop PNG, JPG, JPEG, and SVG files directly onto the canvas. SVGs feature an advanced import prompt allowing them to be loaded as standard images or mathematically converted into native, fully editable Bezier Polygon shapes with 1:1 scale, color, and placement matching.</li>
            <li><b>Auto-Overlap Physics Studio:</b> Complete UI overhaul featuring modern Collapsible Sections, active progress bars, and custom-themed gradient sliders for a premium physics simulation experience.</li>
            <li><b>Dedicated Material Engine:</b> Added a massive internal database with 8 distinct material classes (Cloth, Hair, Metal, Flesh, etc.) and over 40 specific profiles (Silk, Denim, Heavy Sword, etc.) that instantly configure complex spring, damping, and inertia math.</li>
            <li><b>Tip Payload & Tamer (Tied Objects):</b> Introduced advanced physics to accurately simulate heavy ornaments, weapons, or bells tied to the end of chains, complete with a "Tip Tamer" to prevent wild flips during fast turns.</li>
            <li><b>Harmonic Wave Presets:</b> Upgraded the Wave Engine with quick-set harmonic profiles (Gentle Breeze, Underwater Drift, Idle Breathing) for continuous overlapping S-curves without keyframes.</li>
            <li><b>Smart Settle AI:</b> Added intelligent motion detection that automatically damps leftover drifting and swimming when the character's body comes to a complete stop.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.8.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Ultimate Overlap Physics Engine:</b> Massive overhaul to the simulation solver. Introduced 8 one-click Material Presets (Hair, Cloth, Metal, Flesh, etc.) and a "Pro Mode" toggle to hide/show advanced physics sliders. Added a fully organic Wind & Turbulence engine.</li>
            <li><b>Seamless Looping & Advanced Collisions:</b> Added a "Seamless Cycle" pre-roll warmup pass for perfect walk/run loops. Introduced a Virtual Floor Plane, collision bounce/friction controls, and the ability to bake simulation strictly on 2s or 4s.</li>
            <li><b>Global Simulation Presets & Workflow:</b> You can now save and load complete JSON presets of your simulation state (including target chains, colliders, and physics parameters). Added individual "Mute" toggles for target chains to isolate simulations easily.</li>
            <li><b>Enterprise Security Suite:</b> Completely rebuilt the licensing architecture with a Hardware Triad Hash to permanently defeat hard drive cloning. Introduced a Serverless Floating Network Seat engine with active heartbeats and an ironclad EULA boot-interceptor.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.7.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Boolean Subtraction Engine:</b> Custom Bezier Polygons now support a true "Hole" engine. This allows artists to dynamically punch out the center of custom shapes using an Affine Transform Matrix to create hollow outlines, group boxes, and frames where the inner space can be clicked through perfectly.</li>
            <li><b>Independent Inner Border Sculpting:</b> By toggling "Separate" mode in the Editor, the subtracted inner border can be freely sculpted with completely independent bezier handles from the outer rim. Fully supported by the Mirror and Preset engines.</li>
            <li><b>Vault Explorer Upgrade:</b> Upgraded the open browser with a dedicated cross-platform "My Computer" home state, displaying all available system drives natively.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.6</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>The ARTools Vault:</b> Replaced the standard OS file explorer with a dedicated, high-performance Layout Browser. Features include a modern path mapper with complete drive navigation ("My Computer"), and an interactive Inspector Panel that safely extracts internal JSON metadata (Author, Rig Name, Shape/Script counts) without opening the file.</li>
            <li><b>Dynamic Thumbnail Engine:</b> Upgraded both the Template Browser and Vault with a custom Qt Rendering Delegate. Layout thumbnails generate in memory as grayscale assets, blooming into full color instantly upon mouse hover or selection to guarantee buttery smooth 60fps scrolling.</li>
            <li><b>Smart Directory Cleanup:</b> Deleting a layout directly from the Vault now automatically detects and securely wipes its associated companion image folders and thumbnail caches to keep your asset directories pristine.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.5</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Add Multiple (Drag &amp; Draw):</b> Introduced a new canvas context menu feature allowing artists to select multiple rig controls, choose a shape type, and drag a line across the canvas to instantly distribute and auto-link all controls into individual buttons with precise hierarchy mapping.</li>
            <li><b>Editor Panel UI Fix:</b> Resolved an issue where newly added presets (Visuals, Scripts, Shapes) would not immediately display in the panel due to rigid layout bounds. Flow layouts now forcefully adjust bounds upon creation.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.4</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Tabbed Template Browser:</b> Upgraded the Template Browser architecture to automatically categorize templates by subfolders, organizing them into dedicated dynamic tabs for cleaner asset segregation.</li>
            <li><b>Matrix-Accurate Space Switcher:</b> Completely revamped the space switching engine to solve rotation inaccuracies across complex rig hierarchies. Utilizes full world-matrix transforms and native Maya matching to deliver flawless orientation matching alongside positional snapping.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.3</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Dynamic Template Browser:</b> Introduced a dedicated templates browser that automatically scans the <code>ARTools/templates/</code> directory. Features real-time search filtering, dynamic category tooltips, and an interactive slider to seamlessly scale thumbnail sizes on-the-fly.</li>
            <li><b>Universal Flush Selection:</b> Overhauled the canvas selection highlighting engine. Eliminated artificial padding and scaling; all shapes (Rectangles, Images, Sliders, etc.) now feature a precise, flush 2.5px dashed outline that perfectly tracks their exact geometric contours.</li>
            <li><b>Responsive Editor Presets:</b> Upgraded the Editor Panel's preset buttons (Visuals, Scripts, Shapes) to utilize a dynamic auto-wrapping flow layout, abandoning rigid grid constraints so presets naturally adapt to any window width.</li>
            <li><b>UI & UX Polish:</b> Added full-name hover tooltips to Script Presets to safely reveal truncated commands. Fixed HUD toggle buttons (Background Lock, Hierarchy) to display solid active highlight states. Muted repetitive Smart Sync console messages to ensure a clean Maya Script Editor.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.2</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Dynamic Trail Velocity:</b> Upgraded the motion trail velocity color mapping to dynamically calculate the global maximum speed of the arc, ensuring perfect color contrast (Blue to Red) regardless of the animation's timing or scene scale.</li>
            <li><b>Anim Slider Auto-Keying:</b> Enhanced the AnimBar dynamics sliders to automatically insert a precise keyframe when dragging on an empty frame, eliminating the need to manually key controls before blending.</li>
            <li><b>Trail Selection Persistence:</b> Fixed an issue in the Motion Trail generator to ensure original object selections are perfectly restored after trails are created or toggled.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.1</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Binary Core Cache (.art):</b> Replaced live disk scanning with a blazing-fast compiled binary cache system, reducing library load times for thousands of items down to milliseconds. Includes a silent background thread to auto-validate and clean up orphaned files.</li>
            <li><b>Anim Sequence Memory Caching (.seq):</b> Animation thumbnail previews now compile into dedicated binary memory dumps upon first hover, completely bypassing JPEG decompression for zero-lag, instant 60fps playback.</li>
            <li><b>Fake Parent Engine:</b> Introduced a constraint-free dynamic space matching tool to the AnimBar. Features a two-state memory workflow (Capture & Apply), multi-child support, and seamless timeline baking with integrated Euler filtering to prevent gimbal flips.</li>
            <li><b>Pose Thumbnail Refinement:</b> Modernized the pose thumbnail layout by eliminating UI noise and bottom gradients, embedding an invisible hover-state slider, and snapping the version button flush with the title for a cleaner presentation.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.6.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>3D Arc Sculptor (WPI):</b> Introduced interactive viewport handles for sculpting animation arcs directly in 3D space, featuring dynamic visibility, comet tapering, and true world-space locking.</li>
            <li><b>Auto-Smooth Arc:</b> Added a one-click Laplacian smoothing algorithm to motion trails, mathematically averaging out jagged arc jitters without destroying keyframe timing.</li>
            <li><b>Pure Anim Layer Isolation:</b> Completely rewrote the AnimBar's math engine to operate in strict local layer space, perfectly blending offsets into active animation layers without double-transform viewport bugs.</li>
            <li><b>Live QTimer Engine:</b> Replaced legacy scriptJobs with a high-speed, independent timer loop for flawless live-scrubbing, visual tapering, and dynamic keyframe detection.</li>
            <li><b>Overlap Physics Engine:</b> The physics engine now supports saving and loading comprehensive JSON presets, capturing active chains, proxy colliders, and all physical parameters.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.5.1</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Floating Dynamics Palette:</b> Introduced a premium, free-floating translucent slider palette for the AnimBar with cinematic hover fading, color-coded tools, and persistent spatial memory.</li>
            <li><b>Sealed Undo/Redo Engine:</b> Re-engineered the AnimBar dynamics slider loop to hermetically seal chunk executions. Guarantees a single, clean Undo step per drag.</li>
            <li><b>Library Apply Acceleration:</b> Added new functions that drastically accelerating paste speeds on complex rigs.</li>
            <li><b>Live Selection Sets Sync:</b> Corrected a UI routing disconnect to ensure the Library's modern Selection Sets side-panel instantly refreshes in real-time when adding, removing, or modifying sets.</li>
            <li><b>True Namespace Serialization:</b> The Library Saver now securely extracts and embeds the absolute source namespace directly from the core payload, immunizing the "File" apply mode against legacy metadata corruption.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.5.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Hard Shadow (Neumorphism) Engine:</b> Added zero-lag vector drop shadows to all shapes with customizable direction, thickness, and alpha/color. Fully serialized in presets and custom shapes.</li>
            <li><b>Library Speed Overhaul:</b> "Apply" operations now use the lightning-fast engine, bypassing the Dependency Graph for instant pose/anim application on heavy rigs.</li>
            <li><b>Zero-Lag Memory Sync:</b> Completely rewrote the Library-to-Picker communication protocol. Eliminating UI scanning lag entirely.</li>
            <li><b>Metadata Fallback Engine:</b> Bulletproofed "File" namespace application by extracting namespaces directly from internal payloads, safely overriding corrupted or legacy Maya metadata.</li>
            <li><b>Viewport Selection Warnings:</b> Integrated intelligent viewport warnings to alert animators directly in the 3D view when selections fail to match library data or when tools require a selection.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.4.1</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>IK/FK Batch Baking Engine:</b> Upgraded IK/FK snapping to process multiple chains concurrently across the timeline (Time Slider Selection, Entire Timeline, or Custom Ranges).</li>
            <li><b>Master Keylist & Tangent Preservation:</b> IK/FK matching now dynamically scans all chain joints to guarantee zero missed poses, preserves stepped/spline tangents during the switch, and automatically applies Euler filtering to prevent gimbal flips.</li>
            <li><b>Context-Aware AnimBar UI:</b> AnimBar IK/FK buttons now dynamically read the Picker state and Maya selection to illuminate contextually, actively assisting the animator by highlighting the correct matching direction. Disables automatically if no chains are configured.</li>
            <li><b>Lightning Fast Slider Engine:</b> Dynamics sliders now directly edit underlying animation curves in memory, bypassing heavy Dependency Graph evaluations for 60fps real-time viewport performance on all keyable attributes.</li>
            <li><b>Dynamic Slider Tooling:</b> AnimBar sliders now intelligently rebuild their layout, handle positions, and color palettes on-the-fly when cycling tools via keyboard shortcuts.</li>
            <li><b>API Expansion:</b> <code>api.match_ikfk</code> now supports <code>time_mode</code> and <code>bake_mode</code> arguments for custom batch-processing scripts.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.4.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Selection Engine Overhaul:</b> Rebuilt the selection highlighting engine to bypass Maya's Dependency Graph and absolute-path string overhead. Implemented an intelligent memory cache with O(1) set-intersection math, providing instant 0ms latency UI highlighting even in heavy scenes with complex group buttons.</li>
            <li><b>Space Switcher v2.0 (Baking Engine):</b> Upgraded the AnimBar Space Switcher into a robust keyframe baking engine. Added a 'Time Mode' menu to seamlessly bake space switches across the 'Current Frame', 'Time Slider Selection', or the 'Entire Time Slider' with zero popping. Expanded keyword detection to include "global", "orient", and "dyn".</li>
            <li><b>Universal Space Match API:</b> Introduced <code>api.match_space()</code> to the scripting guide. Animators can now link seamless space matching directly to Canvas Dropdowns and Checkboxes with a single line of code.</li>
            <li><b>IK/FK Snap Stabilization:</b> Rewrote the IK/FK matching sequence to completely eliminate "stretch gap" offset calculations and Pole Vector micro-shifts. The engine now triggers precise Dependency Graph evaluations to guarantee complex space switches update accurately before snapping.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.3.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Context-Aware API Execution:</b> Re-engineered the API to dynamically track the executing canvas during background operations. Scripts triggered by Smart Sync now reliably target their own UI elements even when their tab is not currently active.</li>
            <li><b>Layer Visibility Overrides:</b> Upgraded the core visibility engine so Checkbox states explicitly override base layer visibilities, ensuring shapes correctly hide or unhide regardless of layer status.</li>
            <li><b>Smart Sync Memory Optimization:</b> Resolved a Python scoping leak where background syncs only evaluated scripts for the last drawn shape. Smart Sync now accurately evaluates all shapes and scripts across the entire canvas simultaneously.</li>
            <li><b>Secure Autokey Injection:</b> Checkable Context Menus now flawlessly respect Maya's Autokey settings, dynamically detecting existing animation curves to selectively update keys rather than forcing unwanted keyframes on static attributes.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.2.5</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Global Transform Engine:</b> Introduced a macro-scaling suite within the Property Editor to globally scale positions and dimensions of multiple selected shapes simultaneously.</li>
            <li><b>3x3 Transform Anchor Pivot:</b> Added a 9-point anchor grid for global scaling, allowing precise directional expanding (e.g., pushing a column out from its left edge or scaling a row perfectly from the bottom).</li>
            <li><b>Scale Mode Toggle:</b> Implemented distinct modes for "Scale Layout" (scales positions and sizes together) versus "Scale Size Only" (resizes elements individually while keeping their layout coordinates locked).</li>
            <li><b>Motion Trail Live Arc Engine:</b> Re-engineered the HyperTrail evaluation to use direct array buffer injection via <code>MDGContext</code>. Dragging rig controls now instantly calculates and visually bends accurate 50-frame tangent arcs in real-time without timeline scrubbing lag.</li>
            <li><b>Viewport Depth Bypass:</b> Upgraded the HyperTrail "On Top" mode with an optical depth trick that dynamically scales and teleports the mesh in front of the camera lens, bypassing Viewport 2.0 depth-clipping while remaining fully solid.</li>
            <li><b>Smart Menu Keying:</b> Canvas Context Menu checkboxes now securely respect existing animation. Checkboxes dynamically resolve node paths and will intelligently update existing keys instead of forcefully baking new ones on static attributes.</li>
            <li><b>Editor List UX:</b> Enhanced the Property Editor's control list removal logic to intelligently prioritize explicit UI list selections before falling back to Maya's viewport selection, complete with smart safety warnings.</li>
            <li><b>Library Context Routing:</b> Resolved a lambda late-binding disconnect within the Library Browser, restoring full functionality to Selection Set triggers directly from the thumbnail right-click menus.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.2.4</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Line Shape Engine:</b> Introduced a fully functional Line shape for UI framing and flowcharts. Features Solid, Dotted, Dashed, Smooth (Wavy), and Zigzag styles.</li>
            <li><b>Customizable Line Caps:</b> Added support for Arrow, Bar, and Point caps at the start and end of lines, with dynamic scaling and auto-rotation that follows the line's orientation.</li>
            <li><b>HUD Selection Fix:</b> Rewrote rubber-band selection logic to use Viewport-coordinate intersection, ensuring "Screen" flagged HUD elements (like Line shapes and overlays) are correctly ignored during selection dragging, even when zoomed in.</li>
            <li><b>HUD Snap Stabilization:</b> Integrated an auto-snap update during Sub-Tab and Main-Tab switching, ensuring all HUD shapes instantly re-anchor to their correct screen corners without manual viewport refreshes.</li>
            <li><b>Serialization & Persistence:</b> Full data support for all Line Shape parameters (Style, Orientation, Caps, Scale, Wave Count), guaranteeing perfect state restoration.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.2.3</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Image Shape Masking Engine:</b> Added support for Rectangle, Round Rectangle, and Circle masks, allowing images to perfectly conform to custom shape boundaries.</li>
            <li><b>Professional Image Alignment & Padding:</b> Implemented native padding controls and 9-point alignment (Top/Center/Bottom/Left/Right) for Image shapes, enabling precise placement of assets within shape bounds.</li>
            <li><b>Safe Selection Toggle:</b> Added "Selectable in Pose Mode" flag support, allowing static images or UI elements to be locked against accidental canvas selection while still executing custom click-scripts.</li>
            <li><b>Serialized Asset Persistence:</b> Full data serialization for all new image properties (Padding, Alignment, Mask Shape, Corner Radius), ensuring perfect state restoration after save/load and during Undo/Redo operations.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.2.2</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Polygon Point Alignment Engine:</b> Added multi-point selection (Shift+Click and Rubber-Band box select) with a dedicated alignment menu (Align Left, Right, Center X/Y, Top, Bottom) to maintain clean geometry for custom shapes.</li>
            <li><b>Pixel-Perfect Hit Detection:</b> Rewrote the polygon hit-box logic to ignore empty space within the bounding box. Mouse clicks now strictly trigger on drawn lines or handles, enabling rubber-band selection from anywhere on the canvas without dragging the polygon itself.</li>
            <li><b>Sticky UI Persistence:</b> Fixed window positioning bugs for the Editor Panel. The panel now captures and restores its exact screen coordinates, preventing the "creeping window" issue on restart.</li>
            <li><b>Undo/Redo Canvas Stability:</b> Significantly improved the Undo/Redo engine by injecting a forced screen-anchor update, ensuring "Screen" flagged HUD shapes (like library buttons or layer overlays) correctly snap to their corners after scene state restoration.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6; margin-bottom: 0px;'>ARTools v1.2.1</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Native Dropdown Shape (Enum Switcher):</b> Introduced a sleek, interactive Dropdown shape that dynamically reads and writes Maya Enum attributes (e.g., Costume/Space switchers) directly from the canvas via a deferred pop-up menu.</li>
            <li><b>Independent Split-Text Engine:</b> Dropdowns feature an advanced split-text rendering mode, allowing complete separation of the static label (outside) and the dynamic Maya value (inside), complete with independent formatting controls (color, size, bold, alignment).</li>
            <li><b>Zero-Lag "Buttery Smooth" Execution:</b> Completely eliminated UI lag for Sliders, Poses, and Library blending. The new Smart Debounce Engine instantly suspends Auto-Key and mutes console spam during dragging, delivering 60fps real-time viewport updates and snapping a single clean keyframe upon release.</li>
            <li><b>Studio Tactile Sliders:</b> Sliders received a massive visual overhaul featuring a rounded pill chassis, tactile handle grip lines, and a "Bi-directional Zero-Origin Fill" that intelligently tracks values outward from zero (perfect for negative-to-positive attributes).</li>
            <li><b>Deep Attribute Mirroring:</b> The Canvas Mirroring Engine now intelligently dissects attribute strings for Sliders, Checkboxes, and Dropdowns, automatically flipping prefixes (e.g., <code>L_arm.tx</code> to <code>R_arm.tx</code>) while retaining the attribute suffix.</li>
            <li><b>Polygon Outline & Event Fixes:</b> Solved contour distortion on complex Polygon selection lines, and set dashed outlines to auto-hide during point-editing for clear visibility. Fixed a Qt event loop bug preventing rubber-band selection after closing context menus.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.1.1</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Smart Library Navigation:</b> Replaced the legacy breadcrumb trail with a sleek, space-saving Smart Folder button. Clicking it spawns a fully interactive library tree that smartly highlights your active path while auto-collapsing inactive branches.</li>
            <li><b>Code-Based Icon Engine:</b> Eliminated dependencies on external Maya SVGs by introducing a 100% pure-code Unicode icon engine. Folders now dynamically flood-fill with custom colors and unbreakable, high-resolution icons.</li>
            <li><b>Deep Namespace X-Ray Scanner:</b> The Library now utilizes an aggressive memory structural scan to flawlessly detect active namespaces from the Picker, even when heavily docked or nested inside Maya's UI. Dynamically disables namespace UI options if the Picker is closed.</li>
            <li><b>Self-Cleaning Tag System:</b> Unified tag memory IDs between the Property Panel and Global Filters. Introduced a silent auto-cleanup protocol that instantly sweeps and removes "ghost tags" left behind by deleted OS folders.</li>
            <li><b>AnimBar Memory & Safeties:</b> The AnimBar now persistently remembers your last-used dynamics tool (e.g., Smooth, Tweener) across Maya restarts. Added robust failsafes to prevent Progress Bar crashes when applying animation to empty selections.</li>
            <li><b>Workflow Enhancements:</b> Added interactive Ascending/Descending sorting to the Editor's Layer Tab. Reduced the "F" hotkey viewport focus padding to 2% for incredibly tight and precise camera framing around selections.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.1.0</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>AnimBar Dynamics Suite:</b> Introduced a complete, stateless curve dynamics engine featuring 7 professional animation tools (Tweener, Neighbor, Push/Pull, Scale Avg, Linearize, Smooth, and an S-Curve Ease In/Out).</li>
            <li><b>Context-Aware Animation Engine:</b> The AnimBar now intelligently targets edits based on Maya's UI focus, seamlessly supporting Graph Editor curves, Time Slider blocks, and active Viewport selections.</li>
            <li><b>Live Viewport & Modifier Drag:</b> Instantly swap tools mid-drag using Global Shortcuts (Shift, Ctrl, Alt). Maya's viewport now evaluates and redraws character poses in real-time without breaking the Undo Queue.</li>
            <li><b>High-Fidelity Snapshots:</b> Pose snapshots now capture at 3x resolution to match exact shape aspect ratios, utilizing a dynamic background scaling loop to retain PNG alphas while strictly keeping file sizes under 200KB.</li>
            <li><b>Canvas Workflow Overhaul:</b> Implemented 'Smart Target Split', allowing layout actions (Mirror, Z-Depth, Delete) to safely apply to multiple grouped shapes simultaneously, while restricting data actions to hovered shapes.</li>
            <li><b>Checkbox Execution Engine:</b> Reprogrammed the Checkbox toggle API to fully support Sub-Tab Namespaces and reliably execute embedded Python/MEL custom scripts.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.0.4</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Modular Enterprise Architecture:</b> The Picker, AnimBar, and Library tools are now completely decoupled, operating independently with a seamless Smart Routing system.</li>
            <li><b>Safe Geometry Serialization:</b> Optimized window size and position tracking, fully migrating away from legacy raw-byte outputs to clean JSON parameters across all tools.</li>
            <li><b>Universal License Dashboard:</b> Added dynamic tracking UI for modules, days remaining, and live status checking, fully updated to securely process the new 3-Part Tiered License format.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.0.3</h3>
        <ul style='color: #888; margin-top: 5px;'>
            <li><b>Relative Namespace Engine:</b> Namespaces are now exclusively assigned to Sub-Tabs, enabling multi-rig and multi-namespace workflows to perfectly coexist on a single canvas.</li>
            <li><b>Smart Stripper & Rebuilder:</b> Nested namespaces are dynamically stripped upon assignment and flawlessly rebuilt during selection, fully supporting complex nested rig hierarchies.</li>
            <li><b>Robust Sub-Tab Menus:</b> Upgraded Context Menus with mathematically accurate mouse-projection. "Set Namespace", "Rename", and "Delete" now accurately target Sub-Tabs without main-tab interference.</li>
            <li><b>"Select All" Overhaul:</b> The selection engine now fully integrates with the Smart Rebuilder, completely eliminating missing control errors when using multi-rig canvases.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.0.2</h3>
        <ul style='color: #888;'>
            <li><b>Hierarchy Z-Layer Engine:</b> Hierarchy connection lines now render independently on a dedicated Z-Layer, ensuring they display beautifully above Background Images but safely below interactive buttons.</li>
            <li><b>Smart Sync API for Checkboxes:</b> Checkboxes using custom <i>api.match_ikfk</i> commands now dynamically read rig states via Regex, syncing visual canvas updates without standard Maya attributes.</li>
            <li><b>Custom Command UI Refresh:</b> Custom shape scripts (e.g., right-click to zero-out attributes) can now trigger instant UI refreshes by calling the Smart Sync API.</li>
            <li><b>Background Image Selection Fix:</b> Resolved Qt bounding box interference, allowing seamless click-selection of Background Images and transparent PNGs.</li>
            <li><b>In-App Release Notes:</b> Added this dedicated UI to track version history and updates.</li>
        </ul>
        <hr style='border: 1px solid #444;'>
        <h3 style='color: #5285a6;'>ARTools v1.0.1</h3>
        <ul style='color: #888;'>
            <li>Implemented dynamic visual Shape Picker popup for Checkbox Shape linking.</li>
            <li>Upgraded cross-platform C-Extension compiler setup (Cython) for Mac (Not available currently), Windows, and Linux.</li>
            <li>Fixed Qt event recursion bugs to stabilize compiled context menus.</li>
            <li>Added Bezier tangent breaking via Shift-Drag for Custom Polygons.</li>
        </ul>
        """
        text.setHtml(html)
        lay.addWidget(text)
        
        btn = QtWidgets.QPushButton("Close")
        btn.setStyleSheet("padding: 8px; font-weight: bold; background: #333;")
        btn.clicked.connect(dialog.accept)
        lay.addWidget(btn)
        
        getattr(dialog, "exec", dialog.exec_)()
    
    def show_about(self, _=None):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("About ARTools")
        dialog.resize(550, 400)
        lay = QtWidgets.QVBoxLayout(dialog)
        
        text = QtWidgets.QTextEdit()
        text.setReadOnly(True)
        text.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #dfdfdf; font-family: 'Segoe UI', Arial, sans-serif; font-size: 14px; border: 1px solid #444; padding: 15px; }")
        
        html = """
        <h2 style='color: #5285a6; margin-bottom: 5px;'>ARTools v2.1.0</h2>
        <p style='color: #888; font-size: 12px; margin-top: 0px;'>Professional Animation Picker & Workflow Suite</p>
        <p style='color: #777; font-size: 11px; margin-top: 0px;'>&copy; 2026 Ashwin V Rathod. All rights reserved.</p>
        
        <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 5px;'>Creator & Developer</h3>
        <p><b>Ashwin V Rathod</b><br>
        <i>Senior Animator, Animation Technical Lead & Parttime Animation Supervisor</i><br>
        With extensive experience directing and supervising high-end animated series across the industry, Ashwin developed ARTools to solve the most complex workflow bottlenecks faced by professional animators in production environments.</p>
        
        <h3 style='color: #5285a6; border-bottom: 1px solid #444; padding-bottom: 5px;'>Tool Workflow & Architecture</h3>
        <p>ARTools is a premium, highly customizable animation interface designed specifically for Autodesk Maya. It goes beyond standard selection tools by offering an advanced <b>Smart Sync API</b> that bi-directionally communicates with complex rig attributes. Featuring custom bezier-driven polygons, independent hierarchy rendering layers. ARTools is engineered to significantly accelerate the daily animation pipeline.</p>
        """
        text.setHtml(html)
        lay.addWidget(text)
        
        btn = QtWidgets.QPushButton("Close")
        btn.setStyleSheet("padding: 8px; font-weight: bold; background: #333;")
        btn.clicked.connect(dialog.accept)
        lay.addWidget(btn)
        
        getattr(dialog, "exec", dialog.exec_)()

    def show_eula(self, _=None):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("End User License Agreement (EULA)")
        dialog.resize(700, 550)
        lay = QtWidgets.QVBoxLayout(dialog)
        
        text = QtWidgets.QTextEdit()
        text.setReadOnly(True)
        text.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #b0b0b0; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; border: 1px solid #444; padding: 15px; }")
        
        text.setHtml(PickerWindow.EULA_HTML_STRING)
        lay.addWidget(text)
        
        btn = QtWidgets.QPushButton("Close")
        btn.setStyleSheet("padding: 8px; font-weight: bold; background: #333;")
        btn.clicked.connect(dialog.accept)
        lay.addWidget(btn)
        
        getattr(dialog, "exec", dialog.exec_)()

    def show_license_status(self, *args):
        from . import security
        security.show_license_status_ui(self)

    def _init_canvas_area(self):
        self.main_tabs = QtWidgets.QTabWidget()
        self.main_tabs.setMovable(True)
        self.main_layout.addWidget(self.main_tabs)
        
        self.main_tabs.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        if hasattr(self, "show_main_tab_menu"):
            self.main_tabs.customContextMenuRequested.connect(self.show_main_tab_menu)
        
        self.corner_widget = QtWidgets.QWidget()
        self.corner_widget.setContextMenuPolicy(QtCore.Qt.PreventContextMenu)
        self.corner_layout = QtWidgets.QHBoxLayout(self.corner_widget)
        self.corner_layout.setContentsMargins(0, 0, 4, 0)
        self.corner_layout.setSpacing(0)
        
        self.corner_widget.setStyleSheet("""
            QToolButton { border: none; padding: 2px 4px; margin: 0px; border-radius: 3px; font-weight: bold; }
            QToolButton:hover { background-color: rgba(255, 255, 255, 30); }
            QToolButton:checked { background-color: #5285a6; color: white; }
            QToolButton::menu-indicator { image: none; }
        """)
        
        self.btn_edit = QtWidgets.QToolButton()
        self.btn_edit.setText("Pose") 
        self.btn_edit.setToolTip("Toggle Edit / Pose Mode")
        self.btn_edit.setCheckable(True)
        self.btn_edit.clicked.connect(partial(self._on_edit_toggled))
        
        self.btn_bg_lock = QtWidgets.QToolButton()
        self.btn_bg_lock.setText("🖼️")
        self.btn_bg_lock.setToolTip("Lock BG Images")
        self.btn_bg_lock.setCheckable(True)
        self.btn_bg_lock.clicked.connect(partial(self._on_bg_lock_toggled))
        
        self.btn_hier = QtWidgets.QToolButton()
        self.btn_hier.setText("🔗")
        self.btn_hier.setToolTip("Toggle Hierarchy Visibility")
        self.btn_hier.setCheckable(True)
        self.btn_hier.clicked.connect(partial(self._on_hier_toggled))
        
        self.btn_menu = QtWidgets.QToolButton()
        self.btn_menu.setText("☰")
        self.btn_menu.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.main_menu = QtWidgets.QMenu(self.btn_menu)
        
        from .preferences import Prefs
        self.main_menu = Prefs.create_styled_menu(self.btn_menu)

        # FIX: Replaced ALL lambdas with functools.partial to guarantee Cython compilation stability
        act_open = self.main_menu.addAction("📂 Open...")
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(partial(self._emit_menu_action, "open"))
        
        self.main_menu.addAction("🖼️ Templates Browser").triggered.connect(partial(self._emit_menu_action, "open_templates"))
        
        act_save = self.main_menu.addAction("💾 Save")
        act_save.setShortcut("Ctrl+S")
        act_save.triggered.connect(partial(self._emit_menu_action, "save"))
        
        act_save_as = self.main_menu.addAction("💾 Save As...")
        act_save_as.setShortcut("Ctrl+Shift+S")
        act_save_as.triggered.connect(partial(self._emit_menu_action, "save_as"))
        
        self.main_menu.addAction("📦 Save to Scene").triggered.connect(partial(self._emit_menu_action, "save_scene"))
        self.main_menu.addSeparator()
        
        self.main_menu.addAction("🔄 Smart Sync UI").triggered.connect(partial(self._emit_menu_action, "smart_sync"))
        self.main_menu.addSeparator()
        
        from . import security
        has_animbar = security.enforce_license("animbar")
        has_library = security.enforce_license("library")

        anim_menu = Prefs.create_styled_menu(self.main_menu)
        anim_menu.setTitle("🎬 Anim Tools")
        self.main_menu.addMenu(anim_menu)
        
        # --- ANIMBAR MENU ITEMS ---
        act_ab = anim_menu.addAction("Floating Anim Bar")
        act_ab.triggered.connect(partial(self._emit_menu_action, "open_anim_bar"))
        act_ab_shelf = anim_menu.addAction("  ↳ Add AnimBar to Shelf")
        act_ab_shelf.triggered.connect(partial(self._emit_menu_action, "shelf_animbar"))
        
        if not has_animbar:
            act_ab.setEnabled(False)
            act_ab_shelf.setEnabled(False)
            act_ab.setToolTip("Requires AnimBar License. Mail to ashwinrathod@zohomail.com to upgrade!")
            act_ab_shelf.setToolTip("Requires AnimBar License.")
        
        anim_menu.addSeparator()
        
        # --- LIBRARY MENU ITEMS ---
        act_lib = anim_menu.addAction("Animation Library")
        act_lib.triggered.connect(partial(self._emit_menu_action, "open_library"))
        act_lib_shelf = anim_menu.addAction("  ↳ Add Library to Shelf")
        act_lib_shelf.triggered.connect(partial(self._emit_menu_action, "shelf_library"))
        
        if not has_library:
            act_lib.setEnabled(False)
            act_lib_shelf.setEnabled(False)
            act_lib.setToolTip("Requires Library License. Mail to ashwinrathod@zohomail.com to upgrade!")
            act_lib_shelf.setToolTip("Requires Library License.")
        
        self.main_menu.addSeparator()

        self.main_menu.addAction("⚙️ Preferences").triggered.connect(partial(self._emit_prefs))
        self.main_menu.addSeparator()
        
        self.main_menu.addAction("📖 Help / API Guide").triggered.connect(partial(self.show_api_help))
        self.main_menu.addAction("📝 Release Notes").triggered.connect(partial(self.show_release_notes))
        self.main_menu.addSeparator()

        self.main_menu.addAction("📜 EULA").triggered.connect(partial(self.show_eula))
        self.main_menu.addAction("🔑 License Status").triggered.connect(partial(self.show_license_status))
        self.main_menu.addSeparator()

        self.main_menu.addAction(getattr(self.window(), "app_icon", QtGui.QIcon()), "About ARTools").triggered.connect(partial(self.show_about))
        self.main_menu.addSeparator()
        
        self.main_menu.addAction("❌ Close").triggered.connect(partial(self._close_window))
        self.main_menu.addAction("💀 Kill ARTools").triggered.connect(partial(self._emit_menu_action, "kill"))
        
        self.btn_menu.setMenu(self.main_menu)
        
        self.corner_layout.addWidget(self.btn_edit)
        self.corner_layout.addWidget(self.btn_bg_lock)
        self.corner_layout.addWidget(self.btn_hier)
        self.corner_layout.addWidget(self.btn_menu)
        
        self.main_tabs.setCornerWidget(self.corner_widget, QtCore.Qt.TopRightCorner)

    def _on_edit_toggled(self, *args, **kwargs):
        checked = self.btn_edit.isChecked()
        self.btn_edit.setText("Edit" if checked else "Pose")
        self.is_edit_mode = checked
        
        # Hard clear Maya Selection Highlights when entering Edit Mode
        if checked:
            for i in range(self.main_tabs.count()):
                char_tab = self.main_tabs.widget(i)
                for j in range(char_tab.sub_tabs.count()):
                    canvas = char_tab.sub_tabs.widget(j).canvas
                    for item in canvas.scene().items():
                        if hasattr(item, "maya_selection_state"):
                            item.maya_selection_state = "none" # Wipe Maya blue highlight
                    canvas.scene().clearSelection() # Wipe Qt selection
                    canvas.viewport().update()

        self.edit_mode_toggled.emit(checked)
    
    def _on_bg_lock_toggled(self, *args, **kwargs):
        checked = self.btn_bg_lock.isChecked()
        self.bg_locked = checked
        self.bg_lock_toggled.emit(checked)

    def _on_hier_toggled(self, *args, **kwargs):
        checked = self.btn_hier.isChecked()
        self.hier_toggled.emit(checked)
        for i in range(self.main_tabs.count()):
            char_tab = self.main_tabs.widget(i)
            for j in range(char_tab.sub_tabs.count()):
                char_tab.sub_tabs.widget(j).canvas.viewport().update()

    def _on_main_tab_changed(self, idx):
        cmds.evalDeferred(self._trigger_sync_title)
        if not getattr(self, "_is_loading", False):
            self.namespace_changed.emit("")
        
        # --- Snap HUD elements into place instantly ---
        char_tab = self.main_tabs.widget(idx)
        if char_tab and hasattr(char_tab, "sub_tabs"):
            current_sub = char_tab.sub_tabs.currentWidget()
            if current_sub and hasattr(current_sub, "canvas") and hasattr(current_sub.canvas, "update_screen_items"):
                current_sub.canvas.update_screen_items()
                current_sub.canvas.viewport().update()

    def add_character_tab(self, name, *args, **kwargs):
        tab = CharacterTab(name=name, parent=self)
        self.main_tabs.addTab(tab, name)
        return tab

    def show_editor_panel(self, items):
        if not hasattr(self, "editor_panel_ui") or self.editor_panel_ui is None:
            self.editor_panel_ui = editor_panel.EditorPanel(self)  # <-- Added prefix
            self.editor_panel_ui.setWindowFlags(QtCore.Qt.Tool)
            
            self.editor_panel_ui.controls_modified.connect(self._on_editor_controls_modified)
            self.editor_panel_ui.attribute_modified.connect(self._on_editor_attr_modified)
            self.editor_panel_ui.pose_action_requested.connect(self._on_editor_pose_action)
            self.editor_panel_ui.checkbox_action_requested.connect(self._on_editor_checkbox_action)
            self.editor_panel_ui.alignment_requested.connect(self._on_editor_alignment)
            self.editor_panel_ui.image_action_requested.connect(self._on_editor_image)
        
        if not isinstance(items, list): items = [items]
        self.editor_panel_ui.show()
        self.editor_panel_ui.raise_()
        self.editor_panel_ui.set_target_items(items)

#######################################################

class PickerCanvas(QtWidgets.QGraphicsView):
    item_selected = QtCore.Signal(list, str)  
    item_interacted = QtCore.Signal(object, str, object)
    alignment_requested = QtCore.Signal(str, list)
    slider_moved = QtCore.Signal(object, float)

    def __init__(self, *args, **kwargs):
        parent = kwargs.get("parent", args[0] if len(args) > 0 else None)
        QtWidgets.QGraphicsView.__init__(self, parent)
        core_scene = QtWidgets.QGraphicsScene(self)
        self.setScene(core_scene)
        self.scene().setSceneRect(-32000, -32000, 64000, 64000)

        self.hier_layer = PickerHierarchyLayer()
        self.scene().addItem(self.hier_layer)

        from .preferences import PrefManager
        prefs = PrefManager()
        self.grid_visible = prefs.get("grid_visible")
        self.grid_scale = prefs.get("grid_scale")
        self.grid_color = QtGui.QColor(255, 255, 255, 30)

        self.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
        self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorViewCenter)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QtWidgets.QGraphicsView.FullViewportUpdate)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setDragMode(QtWidgets.QGraphicsView.NoDrag)
        self.setAcceptDrops(True)
        
        self._rb_active = False
        self._rb_origin_scene = QtCore.QPointF()
        self._rb_visual_rect = QtCore.QRectF()
        
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.background_color = QtGui.QColor("#474747")

        self._is_panning = False
        self._pan_start_pos = QtCore.QPoint()
        self._suspend_screen_sync = False
        self.is_edit_mode = False
        
        self._hier_mode = None
        self._hier_drag_source = None
        self._hier_drag_pos = None

        self._mirror_use_canvas = prefs.get("mirror_use_canvas")
        
        self.layer_data = []
        self.canvas_scripts = []

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            import os
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in [".png", ".jpg", ".jpeg", ".svg"]:
                        event.acceptProposedAction()
                        return
        super(PickerCanvas, self).dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super(PickerCanvas, self).dragMoveEvent(event)

    def dropEvent(self, event):
        if not getattr(self, "is_edit_mode", False):
            #import maya.cmds as cmds
            cmds.warning("[ARTools] Please switch to Edit Mode to import images and shapes.")
            return

        urls = event.mimeData().urls()
        if not urls: return
        
        scene_pos = self.mapToScene(event.pos())
        
        import os
        for url in urls:
            if not url.isLocalFile(): continue
            file_path = url.toLocalFile()
            ext = os.path.splitext(file_path)[1].lower()
            
            if ext in [".png", ".jpg", ".jpeg"]:
                self._import_as_image(file_path, scene_pos)
            elif ext == ".svg":
                msg = QtWidgets.QMessageBox(self.window())
                msg.setWindowTitle("SVG Import")
                msg.setText(f"How would you like to import:\n{os.path.basename(file_path)}?")
                msg.setStyleSheet("background-color: #1e1e1e; color: #dfdfdf;")
                btn_poly = msg.addButton("Convert to Polygons", QtWidgets.QMessageBox.AcceptRole)
                btn_img = msg.addButton("Import as Image", QtWidgets.QMessageBox.ActionRole)
                msg.addButton("Cancel", QtWidgets.QMessageBox.RejectRole)
                
                getattr(msg, "exec", msg.exec_)()
                if msg.clickedButton() == btn_poly:
                    self._import_svg_as_polygons(file_path, scene_pos)
                elif msg.clickedButton() == btn_img:
                    self._import_as_image(file_path, scene_pos)
                    
        event.acceptProposedAction()

    def _import_as_image(self, file_path, scene_pos):
        import os, uuid, shutil
        main_win = self.window()
        base_dir = getattr(main_win, "image_base_dir", "")
        if not base_dir:
            import tempfile
            base_dir = os.path.join(tempfile.gettempdir(), "ARTools_Cache")
            if not os.path.exists(base_dir): os.makedirs(base_dir)
            
        ext = os.path.splitext(file_path)[1].lower()
        filename = f"img_{uuid.uuid4().hex[:8]}{ext}"
        dest_path = os.path.join(base_dir, filename)
        
        try:
            shutil.copy(file_path, dest_path)
            img = QtGui.QImage(dest_path)
            # Respect the actual pixel dimensions of the image 1:1!
            w = float(img.width()) if not img.isNull() else 200.0
            h = float(img.height()) if not img.isNull() else 200.0
            
            data = {
                "type": "Image", "label": "",
                "image_path": filename,
                "pos": [scene_pos.x(), scene_pos.y()],
                "width": w, "height": h,
                "z_index": -1000.0,
                "image_mask_shape": "Rectangle",
                "image_scale_mode": "Stretch"
            }
            
            new_items = self.build_items_from_data([data])
            if new_items:
                self.scene().clearSelection()
                new_items[0].setSelected(True)
                if hasattr(self.window(), "menu_action_requested"):
                    self.window().menu_action_requested.emit("push_undo")
                self._update_editor_ui()
                
        except Exception as e:
            cmds.warning(f"[ARTools] Failed to import image: {e}")

    def _import_svg_as_polygons(self, file_path, scene_pos):
        import xml.etree.ElementTree as ET
        import re
        
        try:
            tree = ET.parse(file_path)
            root = tree.getroot()
            
            # Clean namespace tags from Illustrator/Inkscape SVGs
            for elem in root.iter():
                if '}' in elem.tag:
                    elem.tag = elem.tag.split('}', 1)[1]
            
            # 1. Parse SVG Root Scaling (Matches QImage pixel dimensions 1:1)
            base_transform = QtGui.QTransform()
            viewbox = root.attrib.get('viewBox', '')
            svg_img = QtGui.QImage(file_path)
            
            if viewbox:
                vb_parts = [float(x) for x in re.findall(r'[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?', viewbox)]
                if len(vb_parts) == 4 and vb_parts[2] > 0.0 and vb_parts[3] > 0.0:
                    vb_x, vb_y, vb_w, vb_h = vb_parts[0], vb_parts[1], vb_parts[2], vb_parts[3]
                    t_trans = QtGui.QTransform.fromTranslate(-vb_x, -vb_y)
                    if not svg_img.isNull() and svg_img.width() > 0 and svg_img.height() > 0:
                        t_scale = QtGui.QTransform.fromScale(float(svg_img.width()) / vb_w, float(svg_img.height()) / vb_h)
                        base_transform = t_trans * t_scale
                    else:
                        base_transform = t_trans
            
            paths = [] # Holds tuple: (d_string, combined_qtransform)
            
            # 2. SVG Transform Math Parser
            def parse_transform(tf_str):
                t = QtGui.QTransform()
                if not tf_str: return t
                for tr in re.finditer(r'(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]+)\)', tf_str):
                    cmd = tr.group(1)
                    args = [float(x) for x in re.findall(r'[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?', tr.group(2))]
                    if cmd == 'matrix' and len(args) == 6:
                        t = QtGui.QTransform(args[0], args[1], args[2], args[3], args[4], args[5]) * t
                    elif cmd == 'translate':
                        dx = args[0]
                        dy = args[1] if len(args) > 1 else 0.0
                        temp = QtGui.QTransform(); temp.translate(dx, dy); t = temp * t
                    elif cmd == 'scale':
                        sx = args[0]
                        sy = args[1] if len(args) > 1 else sx
                        temp = QtGui.QTransform(); temp.scale(sx, sy); t = temp * t
                    elif cmd == 'rotate':
                        angle = args[0]
                        temp = QtGui.QTransform()
                        if len(args) == 3:
                            temp.translate(args[1], args[2])
                            temp.rotate(angle)
                            temp.translate(-args[1], -args[2])
                        else:
                            temp.rotate(angle)
                        t = temp * t
                return t

            css_classes = {}
            for elem in root.iter():
                if elem.tag == 'style' and elem.text:
                    for cls_m in re.finditer(r'\.([a-zA-Z0-9_-]+)\s*\{([^}]+)\}', elem.text):
                        cls_name = cls_m.group(1).strip()
                        cls_props = {}
                        for prop in cls_m.group(2).split(';'):
                            if ':' in prop:
                                k, v = prop.split(':', 1)
                                cls_props[k.strip().lower()] = v.strip()
                        css_classes[cls_name] = cls_props

            style_keys = ('fill', 'stroke', 'stroke-width', 'opacity', 'fill-opacity', 'stroke-opacity')
            stack = [(root, base_transform, {})]
            while stack:
                node, current_transform, parent_style = stack.pop(0)
                node_tf_str = node.attrib.get('transform', '')
                local_tf = parse_transform(node_tf_str)
                combined_tf = local_tf * current_transform
                
                cur_style = dict(parent_style)
                if 'class' in node.attrib:
                    for cn in node.attrib['class'].split():
                        if cn in css_classes:
                            cur_style.update(css_classes[cn])
                for sk in style_keys:
                    if sk in node.attrib:
                        cur_style[sk] = node.attrib[sk].strip()
                if 'style' in node.attrib:
                    for prop in node.attrib['style'].split(';'):
                        if ':' in prop:
                            k, v = prop.split(':', 1)
                            cur_style[k.strip().lower()] = v.strip()
                
                if node.tag == 'path' and 'd' in node.attrib:
                    paths.append((node.attrib['d'], combined_tf, cur_style))
                    
                children = list(node)
                for child in reversed(children):
                    stack.insert(0, (child, combined_tf, cur_style))
            
            if not paths:
                cmds.warning("[ARTools] No valid vector <path> elements found in SVG. Expand shapes to paths before exporting.")
                return
            
            all_shapes_data = []
            all_styles_data = []
            
            for d_str, transform, style_dict in paths:
                tokens = re.findall(r'([a-zA-Z])|([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)', d_str)
                tokens = [t[0] or t[1] for t in tokens]
                
                subpaths = []
                curr_pts = []
                curr_pos = QtCore.QPointF(0, 0)
                cmd = 'M'
                i = 0
                
                while i < len(tokens):
                    t = tokens[i]
                    if t.isalpha():
                        cmd = t
                        i += 1
                        if i >= len(tokens): break
                        
                    def get_pt(is_rel):
                        nonlocal i, curr_pos
                        if i + 1 >= len(tokens): return curr_pos
                        try: x, y = float(tokens[i]), float(tokens[i+1])
                        except: x, y = 0.0, 0.0
                        i += 2
                        if is_rel: return QtCore.QPointF(curr_pos.x() + x, curr_pos.y() + y)
                        return QtCore.QPointF(x, y)

                    if cmd in ['M', 'm']:
                        if curr_pts:
                            subpaths.append(curr_pts)
                            curr_pts = []
                        curr_pos = get_pt(cmd == 'm')
                        abs_p = transform.map(curr_pos)
                        curr_pts.append({"p": abs_p, "in": QtCore.QPointF(0,0), "out": QtCore.QPointF(0,0), "s": False})
                        cmd = 'L' if cmd == 'M' else 'l'
                        
                    elif cmd in ['L', 'l']:
                        curr_pos = get_pt(cmd == 'l')
                        abs_p = transform.map(curr_pos)
                        curr_pts.append({"p": abs_p, "in": QtCore.QPointF(0,0), "out": QtCore.QPointF(0,0), "s": False})
                        
                    elif cmd in ['H', 'h']:
                        try: val = float(tokens[i])
                        except: val = 0.0
                        i += 1
                        nx = curr_pos.x() + val if cmd == 'h' else val
                        curr_pos = QtCore.QPointF(nx, curr_pos.y())
                        abs_p = transform.map(curr_pos)
                        curr_pts.append({"p": abs_p, "in": QtCore.QPointF(0,0), "out": QtCore.QPointF(0,0), "s": False})
                        
                    elif cmd in ['V', 'v']:
                        try: val = float(tokens[i])
                        except: val = 0.0
                        i += 1
                        ny = curr_pos.y() + val if cmd == 'v' else val
                        curr_pos = QtCore.QPointF(curr_pos.x(), ny)
                        abs_p = transform.map(curr_pos)
                        curr_pts.append({"p": abs_p, "in": QtCore.QPointF(0,0), "out": QtCore.QPointF(0,0), "s": False})
                        
                    elif cmd in ['C', 'c']:
                        cp1 = get_pt(cmd == 'c')
                        cp2 = get_pt(cmd == 'c')
                        end = get_pt(cmd == 'c')
                        
                        abs_cp1 = transform.map(cp1)
                        abs_cp2 = transform.map(cp2)
                        abs_end = transform.map(end)
                        
                        if curr_pts: curr_pts[-1]["out"] = abs_cp1 - curr_pts[-1]["p"]
                        curr_pts.append({"p": abs_end, "in": abs_cp2 - abs_end, "out": QtCore.QPointF(0,0), "s": False})
                        curr_pos = end
                        
                    elif cmd in ['S', 's']:
                        cp2 = get_pt(cmd == 's')
                        end = get_pt(cmd == 's')
                        
                        abs_cp2 = transform.map(cp2)
                        abs_end = transform.map(end)
                        
                        cp1 = curr_pos
                        if curr_pts and not curr_pts[-1]["in"].isNull():
                            cp1 = curr_pos - curr_pts[-1]["in"] 
                            
                        abs_cp1 = transform.map(cp1)
                        if curr_pts: curr_pts[-1]["out"] = abs_cp1 - curr_pts[-1]["p"]
                        curr_pts.append({"p": abs_end, "in": abs_cp2 - abs_end, "out": QtCore.QPointF(0,0), "s": False})
                        curr_pos = end
                        
                    elif cmd in ['Z', 'z']:
                        if curr_pts:
                            subpaths.append(curr_pts)
                            curr_pts = []
                    else:
                        i += 1
                
                if curr_pts: subpaths.append(curr_pts)
                if not subpaths: continue
                all_shapes_data.append(subpaths)
                all_styles_data.append((style_dict, transform))
                
            if not all_shapes_data: return
            
            def make_qpath(pts_list):
                p = QtGui.QPainterPath()
                if pts_list:
                    p.moveTo(pts_list[0]["p"])
                    n_pts = len(pts_list)
                    for idx in range(1, n_pts + 1):
                        prev_pt = pts_list[idx - 1]
                        curr_pt = pts_list[idx % n_pts]
                        if prev_pt["out"].isNull() and curr_pt["in"].isNull():
                            p.lineTo(curr_pt["p"])
                        else:
                            p.cubicTo(prev_pt["p"] + prev_pt["out"], curr_pt["p"] + curr_pt["in"], curr_pt["p"])
                return p

            # 3. Find the true Bezier GLOBAL center of all extracted paths
            global_rect = QtCore.QRectF()
            for subpaths in all_shapes_data:
                for sp in subpaths:
                    br = make_qpath(sp).boundingRect()
                    global_rect = br if global_rect.isEmpty() else global_rect.united(br)
            
            global_cx = global_rect.center().x()
            global_cy = global_rect.center().y()
            
            max_z = 0.0
            for item in self.scene().items():
                if hasattr(item, "shape_name"):
                    max_z = max(max_z, float(item.zValue()))
                    
            build_data = []
            
            for shape_idx, subpaths in enumerate(all_shapes_data):
                max_z += 1.0
                outer = subpaths[0]
                inner = subpaths[1] if len(subpaths) > 1 else []
                style_dict, shape_tf = all_styles_data[shape_idx]
                
                # 4. Find the true Bezier LOCAL center for this specific sub-shape
                local_rect = make_qpath(outer).boundingRect()
                local_cx = local_rect.center().x()
                local_cy = local_rect.center().y()
                
                # 5. Accurately place the shape in the scene relative to the drop point
                shape_pos_x = scene_pos.x() + (local_cx - global_cx)
                shape_pos_y = scene_pos.y() + (local_cy - global_cy)
                
                def format_pts(pts_list):
                    out = []
                    for pt in pts_list:
                        # 6. Strip the global offset so vertex points stay perfectly tight around 0,0 locally
                        local_p_x = pt["p"].x() - local_cx
                        local_p_y = pt["p"].y() - local_cy
                        
                        out.append({
                            "p": [local_p_x, local_p_y],
                            "in": [pt["in"].x(), pt["in"].y()],
                            "out": [pt["out"].x(), pt["out"].y()],
                            "s": pt["s"]
                        })
                    return out

                m_op = re.search(r'[-+]?[0-9]*\.?[0-9]+', style_dict.get('opacity', '1.0'))
                base_op = float(m_op.group(0)) if m_op else 1.0
                m_fop = re.search(r'[-+]?[0-9]*\.?[0-9]+', style_dict.get('fill-opacity', '1.0'))
                fill_op = float(m_fop.group(0)) if m_fop else 1.0
                m_sop = re.search(r'[-+]?[0-9]*\.?[0-9]+', style_dict.get('stroke-opacity', '1.0'))
                stroke_op = float(m_sop.group(0)) if m_sop else 1.0

                raw_fill = style_dict.get('fill', '#000000').strip().lower()
                if raw_fill in ['none', 'transparent']:
                    bg_n = bg_h = bg_p = "#00000000"
                else:
                    if raw_fill.startswith('rgb'):
                        rgb_nums = [float(x) for x in re.findall(r'[-+]?[0-9]*\.?[0-9]+', raw_fill)]
                        f_col = QtGui.QColor(int(rgb_nums[0]), int(rgb_nums[1]), int(rgb_nums[2])) if len(rgb_nums) >= 3 else QtGui.QColor("#3c6e71")
                    else:
                        f_col = QtGui.QColor(raw_fill)
                        if not f_col.isValid():
                            f_col = QtGui.QColor("#3c6e71")
                    f_alpha = max(0.0, min(1.0, base_op * fill_op))
                    f_col.setAlphaF(f_alpha)
                    h_col = QtGui.QColor("#333333") if (f_col.red() < 20 and f_col.green() < 20 and f_col.blue() < 20) else f_col.lighter(115)
                    h_col.setAlphaF(f_alpha)
                    p_col = f_col.darker(125)
                    p_col.setAlphaF(f_alpha)
                    bg_n = f_col.name(QtGui.QColor.HexArgb)
                    bg_h = h_col.name(QtGui.QColor.HexArgb)
                    bg_p = p_col.name(QtGui.QColor.HexArgb)

                raw_stroke = style_dict.get('stroke', 'none').strip().lower()
                m_sw = re.search(r'[-+]?[0-9]*\.?[0-9]+', style_dict.get('stroke-width', '1.0'))
                raw_sw = float(m_sw.group(0)) if m_sw else 1.0
                tf_scale = (abs(shape_tf.m11()) + abs(shape_tf.m22())) * 0.5
                if tf_scale <= 0.0001:
                    tf_scale = 1.0
                scaled_sw = max(0.5, raw_sw * tf_scale)

                if raw_stroke in ['', 'none', 'transparent'] or raw_sw <= 0.0:
                    edge_vis = False
                    edge_n = "#111111"
                    edge_h = "#ffffff"
                    edge_p = "#000000"
                    edge_th_n = 1.5
                    edge_th_h = 2.0
                    edge_th_p = 1.5
                else:
                    edge_vis = True
                    if raw_stroke.startswith('rgb'):
                        s_nums = [float(x) for x in re.findall(r'[-+]?[0-9]*\.?[0-9]+', raw_stroke)]
                        s_col = QtGui.QColor(int(s_nums[0]), int(s_nums[1]), int(s_nums[2])) if len(s_nums) >= 3 else QtGui.QColor("#111111")
                    else:
                        s_col = QtGui.QColor(raw_stroke)
                        if not s_col.isValid():
                            s_col = QtGui.QColor("#111111")
                    s_alpha = max(0.0, min(1.0, base_op * stroke_op))
                    s_col.setAlphaF(s_alpha)
                    sh_col = s_col.lighter(120)
                    sh_col.setAlphaF(s_alpha)
                    sp_col = s_col.darker(120)
                    sp_col.setAlphaF(s_alpha)
                    edge_n = s_col.name(QtGui.QColor.HexArgb)
                    edge_h = sh_col.name(QtGui.QColor.HexArgb)
                    edge_p = sp_col.name(QtGui.QColor.HexArgb)
                    edge_th_n = scaled_sw
                    edge_th_h = scaled_sw + 0.5
                    edge_th_p = scaled_sw
                
                shape_dict = {
                    "type": "Polygon", "label": "",
                    "pos": [shape_pos_x, shape_pos_y],
                    "z_index": max_z,
                    "bg_normal": bg_n, "bg_hover": bg_h, "bg_press": bg_p,
                    "edge_visible": edge_vis,
                    "edge_normal": edge_n, "edge_hover": edge_h, "edge_press": edge_p,
                    "edge_thick_n": edge_th_n, "edge_thick_h": edge_th_h, "edge_thick_p": edge_th_p,
                    "path_data": format_pts(outer)
                }
                
                if inner:
                    shape_dict["has_hole"] = True
                    shape_dict["hole_separate"] = True
                    shape_dict["inner_path_data"] = format_pts(inner)
                    
                build_data.append(shape_dict)
            
            new_items = self.build_items_from_data(build_data)
            if new_items:
                self.scene().clearSelection()
                for item in new_items: item.setSelected(True)
                if hasattr(self.window(), "menu_action_requested"):
                    self.window().menu_action_requested.emit("push_undo")
                self._update_editor_ui()
                
        except Exception as e:
            cmds.warning(f"[ARTools] SVG Parse Error: {e}")
    
    def apply_layer_visibility(self):
        is_edit = getattr(self, "is_edit_mode", False)
        all_shapes = [i for i in self.scene().items() if hasattr(i, "item_id")]
        
        shape_to_layer = {}
        for layer in getattr(self, "layer_data", []):
            for sid in layer.get("shapes", []):
                shape_to_layer[sid] = layer

        # Collect Checkbox Overrides
        cb_hidden = set()
        cb_shown = set()
        if not is_edit:
            for item in all_shapes:
                if getattr(item, "shape_name", "") == "Checkbox":
                    state = "ON" if getattr(item, "is_checked", False) else "OFF"
                    anti_state = "OFF" if state == "ON" else "ON"
                    data = getattr(item, "cb_data", {}).get(state, {})
                    anti_data = getattr(item, "cb_data", {}).get(anti_state, {})

                    s_show = [s.split("::")[0] for s in data.get("shapes", [])]
                    s_hide = [s.split("::")[0] for s in anti_data.get("shapes", []) if s.split("::")[0] not in s_show]
                    cb_shown.update(s_show)
                    cb_hidden.update(s_hide)

        for item in all_shapes:
            layer = shape_to_layer.get(item.item_id)
            vis = True
            if layer:
                vis = layer.get("vis_edit", True) if is_edit else layer.get("vis_pose", True)
                
            # Apply Checkbox Overrides
            if not is_edit:
                if item.item_id in cb_hidden:
                    vis = False
                elif item.item_id in cb_shown:
                    vis = True
                    
            item.setVisible(vis)
            self.update_item_flags(item)

    def update_item_flags(self, item):
        if not hasattr(item, "shape_name"): return
        
        win = self.window()
        is_edit = getattr(win, "is_edit_mode", False) if win else False
        is_bg_locked = getattr(win, "bg_locked", False) if win else False
        
        layer = next((l for l in getattr(self, "layer_data", []) if item.item_id in l.get("shapes", [])), None)

        item.setAcceptedMouseButtons(QtCore.Qt.LeftButton | QtCore.Qt.RightButton | QtCore.Qt.MiddleButton)
        if is_edit:
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsSelectable, True)
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, not getattr(item, "locked_edit", False))
        else:
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsSelectable, getattr(item, "selectable_pose", True))
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, False)

        if item.shape_name in ["Image", "Line"] and is_bg_locked:
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsSelectable, False)
            item.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, False)
            item.setAcceptedMouseButtons(QtCore.Qt.NoButton)

    def update_all_flags(self):
        for item in self.scene().items():
            self.update_item_flags(item)
    
    def execute_custom_script(self, cmd, cmd_type, is_checked=False):
        if not cmd or not cmd.strip(): return
        
        from . import api
        api._ACTIVE_MENU_STATE = is_checked
        api._EXECUTING_CANVAS = self
        
        # FORCE update the globally registered module to prevent Python aliasing bugs!
        import sys
        if "ARTools.api" in sys.modules:
            sys.modules["ARTools.api"]._ACTIVE_MENU_STATE = is_checked
            sys.modules["ARTools.api"]._EXECUTING_CANVAS = self
        
        try:
            if cmd_type == "mel":
                import maya.mel as mel
                mel.eval(f"int $MENU_CHECKED = {1 if is_checked else 0};")
                mel.eval(cmd)
            else:
                import maya.cmds as cmds
                env = globals().copy()
                env["cmds"] = cmds
                env["api"] = api
                env["MENU_CHECKED"] = is_checked
                exec(cmd, env)
        except Exception as e:
            print(f"ARTools Script Execution Error: {e}")
        finally:
            # Clean up the context override so manual clicks work properly later
            api._EXECUTING_CANVAS = None
            if "ARTools.api" in sys.modules:
                sys.modules["ARTools.api"]._EXECUTING_CANVAS = None
    
    def drawBackground(self, painter, rect):
        painter.fillRect(rect, self.background_color)
        if getattr(self, "grid_visible", False):
            scale = max(10, getattr(self, "grid_scale", 50))
            color = getattr(self, "grid_color", QtGui.QColor(255, 255, 255, 30))
            
            left = int(rect.left()) - (int(rect.left()) % scale)
            top = int(rect.top()) - (int(rect.top()) % scale)
            
            lines = []
            painter.setPen(QtGui.QPen(color, 1))
            
            x = left
            while x < rect.right():
                if x != 0: lines.append(QtCore.QLineF(x, rect.top(), x, rect.bottom()))
                x += scale
            y = top
            while y < rect.bottom():
                if y != 0: lines.append(QtCore.QLineF(rect.left(), y, rect.right(), y))
                y += scale
                
            painter.drawLines(lines)
            
            painter.setPen(QtGui.QPen(color, 2))
            painter.drawLine(QtCore.QLineF(0, rect.top(), 0, rect.bottom()))
            painter.drawLine(QtCore.QLineF(rect.left(), 0, rect.right(), 0))

    def _update_editor_ui(self):
        window = self.window()
        if hasattr(window, "editor_panel_ui") and window.editor_panel_ui:
            sel_shapes = [i for i in self.scene().selectedItems() if hasattr(i, "shape_name")]
            window.editor_panel_ui.set_target_items(sel_shapes)

    def drawForeground(self, painter, rect):
        if getattr(self, "_rb_active", False) and getattr(self, "_rb_visual_rect", None):
            pen = QtGui.QPen(QtGui.QColor(100, 150, 255, 200), 1, QtCore.Qt.SolidLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(QtGui.QBrush(QtGui.QColor(100, 150, 255, 100)))
            painter.drawRect(self._rb_visual_rect)
            
        if getattr(self, "_hier_drag_source", None) and getattr(self, "_hier_drag_pos", None):
            mode = getattr(self, "_hier_mode", "add")
            color = QtGui.QColor(100, 255, 100, 200) if mode == "add" else QtGui.QColor(255, 100, 100, 200)
            pen = QtGui.QPen(color, 2, QtCore.Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(self._hier_drag_source.sceneBoundingRect().center(), self._hier_drag_pos)

        if getattr(self, "_add_multi_start", None) is not None and getattr(self, "_add_multi_end", None) is not None:
            pen = QtGui.QPen(QtGui.QColor(255, 200, 50, 250), 2, QtCore.Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(self.mapToScene(self._add_multi_start), self.mapToScene(self._add_multi_end))

    def change_z_depth(self, items, direction):
        if not items: return
        self.alignment_requested.emit("z_front" if direction == "front" else "z_back", items)

    def add_new_shape(self, shape_type, scene_pos):
        max_z = 0.0
        for item in self.scene().items():
            if hasattr(item, "shape_name"):
                max_z = max(max_z, float(item.zValue()))
                
        data = {"type": shape_type, "label": "New", "pos": [scene_pos.x(), scene_pos.y()], "width": 60, "height": 30, "z_index": max_z + 1.0}
        if shape_type == "Circle": data["width"] = 50; data["height"] = 50
        elif shape_type == "Image": data["width"] = 200; data["height"] = 200; data["z_index"] = -1000.0 
        
        before = set(self.scene().items()); self.build_items_from_data([data]); after = set(self.scene().items())
        diff = list(after - before)
        return diff[0] if diff else None

    def edit_shape_properties(self, items):
        window = self.window()
        if hasattr(window, "show_editor_panel"): window.show_editor_panel(items)
    
    def build_items_from_data(self, items_list):
        shape_map = {
            "Rectangle": PickerRectangleItem, "Round Rectangle": PickerRoundRectangleItem, 
            "Circle": PickerCircleItem, "Polygon": PickerPolygonItem, 
            "Text": PickerTextItem, "Slider": PickerSliderItem, 
            "Pose": PickerPoseItem, "Checkbox": PickerCheckboxItem, "Image": PickerImageItem,
            "Dropdown": PickerDropdownItem, "Line": PickerLineItem
        }
        new_items = []

        for data in items_list:
            item_type = data.get("type", "Rectangle")
            shape_class = shape_map.get(item_type, PickerRectangleItem)
            shape_item = shape_class(label=data.get("label", "Ctrl"), controls=data.get("controls", []))
            
            if "id" in data and data["id"]: shape_item.item_id = str(data["id"])
            
            def _f(key, default): 
                val = data.get(key, default)
                try: return float(val) if val is not None else default
                except: return default
            
            if item_type == "Polygon":
                shape_item.has_hole = bool(data.get("has_hole", False))
                shape_item.hole_scale = float(data.get("hole_scale", 0.8))
                shape_item.hole_separate = bool(data.get("hole_separate", False))
                
                if "path_data" in data:
                    pd = []
                    for d in data["path_data"]:
                        pd.append({
                            "p": QtCore.QPointF(float(d["p"][0]), float(d["p"][1])),
                            "in": QtCore.QPointF(float(d["in"][0]), float(d["in"][1])),
                            "out": QtCore.QPointF(float(d["out"][0]), float(d["out"][1])),
                            "s": bool(d.get("s", False))
                        })
                    shape_item.path_points = pd
                    
                if "inner_path_data" in data:
                    ipd = []
                    for d in data["inner_path_data"]:
                        ipd.append({
                            "p": QtCore.QPointF(float(d["p"][0]), float(d["p"][1])),
                            "in": QtCore.QPointF(float(d["in"][0]), float(d["in"][1])),
                            "out": QtCore.QPointF(float(d["out"][0]), float(d["out"][1])),
                            "s": bool(d.get("s", False))
                        })
                    shape_item.inner_path_points = ipd
                    
                elif "points" in data:
                    points_data = data.get("points", [])
                    if points_data:
                        pd = []
                        for p in points_data:
                            pd.append({
                                "p": QtCore.QPointF(float(p[0] if p[0] is not None else 0), float(p[1] if p[1] is not None else 0)),
                                "in": QtCore.QPointF(0,0), "out": QtCore.QPointF(0,0), "s": False
                            })
                        shape_item.path_points = pd
                if hasattr(shape_item, "_calculate_rect"): shape_item._calculate_rect()
            
            elif item_type == "Round Rectangle":
                shape_item.rad_tl = _f("rad_tl", 4.0); shape_item.rad_tr = _f("rad_tr", 4.0)
                shape_item.rad_bl = _f("rad_bl", 4.0); shape_item.rad_br = _f("rad_br", 4.0)
            
            elif item_type == "Pose":
                shape_item.pose_data = data.get("pose_data", {})
                shape_item.image_path = str(data.get("image_path", ""))
                shape_item.inside_text = bool(data.get("inside_text", False))
                shape_item.pose_shape = str(data.get("pose_shape", "Rectangle"))
                shape_item.pose_scale_mode = str(data.get("pose_scale_mode", "Fit"))
                shape_item.pose_padding = _f("pose_padding", 0.0)
                shape_item.pose_roundness = _f("pose_roundness", 8.0)
            
            elif item_type == "Text":
                shape_item.text_orientation = str(data.get("text_orientation", "Horizontal"))
                shape_item.text_v_gap = _f("text_v_gap", 0.0)
            
            elif item_type == "Line":
                shape_item.line_style = str(data.get("line_style", "Solid"))
                shape_item.line_orient = str(data.get("line_orient", "Horizontal"))
                shape_item.line_start_cap = str(data.get("line_start_cap", "None"))
                shape_item.line_end_cap = str(data.get("line_end_cap", "None"))
                shape_item.line_cap_scale = _f("line_cap_scale", 1.0)
                shape_item.line_wave_count = int(data.get("line_wave_count", 5))
            
            elif item_type == "Checkbox": 
                shape_item.is_checked = bool(data.get("is_checked", False))
                shape_item.show_mark = bool(data.get("show_mark", True))
                shape_item.inside_text = bool(data.get("inside_text", False))
                shape_item.cb_shape = str(data.get("cb_shape", "Rectangle"))
                shape_item.cb_roundness = _f("cb_roundness", 8.0)
                
                mc = data.get("mark_color", "#ffffff")
                shape_item.mark_color = QtGui.QColor(mc) if mc else QtGui.QColor("#ffffff")
                
                cb_data = data.get("cb_data", {})
                for state in ["ON", "OFF"]:
                    if state not in cb_data: cb_data[state] = {}
                    cb_data[state]["text"] = cb_data[state].get("text", state)
                    cb_data[state]["color"] = cb_data[state].get("color", "#4d8c90" if state == "ON" else "#3c6e71")
                    cb_data[state]["attributes"] = cb_data[state].get("attributes", {})
                    cb_data[state]["shapes"] = cb_data[state].get("shapes", [])
                    cb_data[state]["command"] = cb_data[state].get("command", "")
                    cb_data[state]["cmd_type"] = cb_data[state].get("cmd_type", "python")
                shape_item.cb_data = cb_data
            
            elif item_type == "Image":
                shape_item.image_path = str(data.get("image_path", ""))
                shape_item.image_opacity = _f("image_opacity", 1.0)
                shape_item.image_scale_mode = str(data.get("image_scale_mode", "Fit"))
                shape_item.image_padding = _f("image_padding", 0.0)
                shape_item.image_alignment = str(data.get("image_alignment", "Center"))
                shape_item.image_mask_shape = str(data.get("image_mask_shape", "Rectangle"))
                shape_item.image_roundness = _f("image_roundness", 8.0)
            
            elif item_type == "Dropdown":
                shape_item.attribute = str(data.get("attribute", ""))
                shape_item.inside_text = bool(data.get("inside_text", True))
                shape_item.dd_shape = str(data.get("dd_shape", "Round Rectangle"))
                shape_item.dd_roundness = float(data.get("dd_roundness", 6.0))
                shape_item.dyn_text_color = str(data.get("dyn_text_color", "#ffffff"))
                shape_item.dyn_font_size = float(data.get("dyn_font_size", 11.0))
                shape_item.dyn_font_bold = bool(data.get("dyn_font_bold", True))
                shape_item.dyn_font_italic = bool(data.get("dyn_font_italic", False))
                shape_item.dyn_align_h = str(data.get("dyn_align_h", "Center"))
            
            elif item_type == "Slider":
                shape_item.attribute = str(data.get("attribute", "") or "")
                shape_item.inside_text = bool(data.get("inside_text", False))
                shape_item.min_value = _f("min_value", 0.0)
                shape_item.max_value = _f("max_value", 1.0)
                shape_item.value = _f("value", 0.0)
                shape_item.handle_scale = _f("handle_scale", 1.0)
                
                hc = data.get("handle_color", "#bfbfbf")
                shape_item.handle_color = QtGui.QColor(hc) if hc else QtGui.QColor("#bfbfbf")
            
            if item_type == "Polygon" and ("width" not in data or "height" not in data):
                pass
            else:
                shape_item.width = _f("width", 60.0); shape_item.height = _f("height", 30.0)
                if hasattr(shape_item, "setRect"): shape_item.setRect(-shape_item.width/2.0, -shape_item.height/2.0, shape_item.width, shape_item.height)
            shape_item.setRotation(_f("rotation", 0.0))
            
            pos = data.get("pos", [0.0, 0.0])
            x_pos = float(pos[0]) if len(pos) > 0 and pos[0] is not None else 0.0
            y_pos = float(pos[1]) if len(pos) > 1 and pos[1] is not None else 0.0
            shape_item.setPos(x_pos, y_pos)
            shape_item.setZValue(_f("z_index", 1.0))
            
            shape_item.parent_links = data.get("parent_links", [])
            shape_item.child_links = data.get("child_links", [])
            shape_item.scripts = data.get("scripts", [])
            
            shape_item.placement_mode = str(data.get("placement_mode", "world"))
            shape_item.screen_anchor = str(data.get("screen_anchor", "center"))
            shape_item.thumb_path = str(data.get("thumb_path", ""))
            shape_item.thumb_padding = _f("thumb_padding", 6.0)
            shape_item.thumb_scale_mode = str(data.get("thumb_scale_mode", "fit"))
            
            shape_item.bg = {"normal": str(data.get("bg_normal", "#3c6e71")), "hover": str(data.get("bg_hover", "#4d8c90")), "press": str(data.get("bg_press", "#2a4d4f"))}
            shape_item.edge_color = {"normal": str(data.get("edge_normal", "#111111")), "hover": str(data.get("edge_hover", "#ffffff")), "press": str(data.get("edge_press", "#000000"))}
            shape_item.text_color = {"normal": str(data.get("text_normal", "#ffffff")), "hover": str(data.get("text_hover", "#ffffff")), "press": str(data.get("text_press", "#cccccc"))}
            
            shape_item.edge_visible = bool(data.get("edge_visible", True))
            shape_item.edge_thickness = {"normal": _f("edge_thick_n", 1.5), "hover": _f("edge_thick_h", 2.0), "press": _f("edge_thick_p", 1.5)}
            shape_item.font_point_size = int(_f("font_size", 10))
            shape_item.font_bold = bool(data.get("font_bold", False)); shape_item.font_italic = bool(data.get("font_italic", False))
            shape_item.text_align_h = str(data.get("text_align_h", "center")); shape_item.text_align_v = str(data.get("text_align_v", "center"))
            
            is_movable = data.get("movable_edit", not data.get("locked", False))
            shape_item.movable_edit = bool(is_movable)
            shape_item.locked = not bool(is_movable)
            shape_item.locked_edit = not bool(is_movable)
            shape_item.selectable_pose = bool(data.get("selectable_pose", True))
            
            shape_item.placement_mode = str(data.get("placement_mode", "world"))
            shape_item.screen_anchor = str(data.get("screen_anchor", "center"))
            raw_off = data.get("screen_offset_px", [0.0, 0.0])
            shape_item.screen_offset_px = [float(raw_off[0]), float(raw_off[1])] if (raw_off and len(raw_off) == 2) else [0.0, 0.0]
            raw_wp = data.get("world_pos", [x_pos, y_pos])
            shape_item.world_pos = [float(raw_wp[0]), float(raw_wp[1])] if (raw_wp and len(raw_wp) == 2) else [x_pos, y_pos]
            raw_ref = data.get("screen_ref_size", None)
            shape_item.screen_ref_size = [float(raw_ref[0]), float(raw_ref[1])] if (raw_ref and len(raw_ref) == 2 and float(raw_ref[0]) > 0.0 and float(raw_ref[1]) > 0.0) else None

            shape_item.command_type = str(data.get("command_type", "python")); shape_item.command_left = str(data.get("command_left", "")); shape_item.command_right = str(data.get("command_right", ""))

            shape_item.shadow_visible = bool(data.get("shadow_visible", False))
            shape_item.shadow_color = str(data.get("shadow_color", "#99000000"))
            shape_item.shadow_thickness = float(data.get("shadow_thickness", 4.0))
            shape_item.shadow_dir = int(data.get("shadow_dir", 8))

            if item_type == "Image" and "image_path" in data:
                shape_item.image_path = str(data["image_path"])
            
            # --- Add to scene FIRST so it can access the window's image directory! ---
            self.scene().addItem(shape_item)
            
            if item_type == "Image" and getattr(shape_item, "image_path", ""):
                try:
                    if hasattr(shape_item, "load_image"): shape_item.load_image(shape_item.image_path)
                    elif hasattr(shape_item, "update_image"): shape_item.update_image()
                except Exception: pass
            
            self.update_item_flags(shape_item)
            new_items.append(shape_item)
        
        if not any(getattr(i, "is_hierarchy_layer", False) for i in self.scene().items()):
            self.hier_layer = PickerHierarchyLayer()
            self.scene().addItem(self.hier_layer)
        
        return new_items
    
    def _get_screen_scale_for_item(self, item, w, h):
        ref = getattr(item, "screen_ref_size", None)
        if not ref or len(ref) < 2 or float(ref[0]) <= 0.0 or float(ref[1]) <= 0.0:
            if self.isVisible() and w >= 50.0 and h >= 50.0:
                item.screen_ref_size = [w, h]
            return 1.0
        scale = min(w / float(ref[0]), h / float(ref[1]))
        return max(0.15, min(5.0, scale))

    def sync_screen_item_offset(self, item):
        vp_size = self.viewport().size()
        w, h = float(vp_size.width()), float(vp_size.height())
        if w < 50.0 or h < 50.0: return

        s = self._get_screen_scale_for_item(item, w, h)
        vp_pt = self.viewportTransform().map(item.pos())

        anchor = getattr(item, "screen_anchor", "center")
        ax, ay = w / 2.0, h / 2.0
        if "left" in anchor: ax = 0.0
        elif "right" in anchor: ax = w
        if "top" in anchor: ay = 0.0
        elif "bottom" in anchor: ay = h

        item.screen_offset_px = [(vp_pt.x() - ax) / s, (vp_pt.y() - ay) / s]

    # FIX: Added *args to properly absorb the C++ arguments
    def update_screen_items(self, *args):
        if getattr(self, "_updating_screen", False): return
        self._updating_screen = True

        if self.scene() is None:
            self._updating_screen = False
            return

        vp_size = self.viewport().size()
        w, h = float(vp_size.width()), float(vp_size.height())
        if w < 50.0 or h < 50.0:
            self._updating_screen = False
            return

        inv_tf, inv_ok = self.viewportTransform().inverted()

        for item in self.scene().items():
            if not hasattr(item, "shape_name"): continue
            if getattr(item, "placement_mode", "world") == "screen":
                if not (item.flags() & QtWidgets.QGraphicsItem.ItemIgnoresTransformations):
                    item.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True)

                s = self._get_screen_scale_for_item(item, w, h)
                if abs(item.scale() - s) > 0.0001:
                    item.setScale(s)

                anchor = getattr(item, "screen_anchor", "center")
                ax, ay = w / 2.0, h / 2.0
                if "left" in anchor: ax = 0.0
                elif "right" in anchor: ax = w
                if "top" in anchor: ay = 0.0
                elif "bottom" in anchor: ay = h

                offset = getattr(item, "screen_offset_px", [0.0, 0.0])
                px = ax + (float(offset[0]) * s)
                py = ay + (float(offset[1]) * s)

                if inv_ok:
                    scene_pt = inv_tf.map(QtCore.QPointF(px, py))
                else:
                    scene_pt = self.mapToScene(int(round(px)), int(round(py)))
                item.setPos(scene_pt)
            else:
                if item.flags() & QtWidgets.QGraphicsItem.ItemIgnoresTransformations:
                    item.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, False)
                if abs(item.scale() - 1.0) > 0.0001:
                    item.setScale(1.0)

        self._updating_screen = False

    def scrollContentsBy(self, dx, dy):
        if getattr(self, "_scroll_lock", False): return
        self._scroll_lock = True

        QtWidgets.QGraphicsView.scrollContentsBy(self, dx, dy)
        if not getattr(self, "_suspend_screen_sync", False):
            self.update_screen_items()

        self._scroll_lock = False

    def resizeEvent(self, event):
        QtWidgets.QGraphicsView.resizeEvent(self, event)
        self.update_screen_items()

    def showEvent(self, event):
        QtWidgets.QGraphicsView.showEvent(self, event)
        self.update_screen_items()

def show_eula_interceptor(parent_window=None):
    """
    Forces the user to agree to the EULA before the software can boot.
    Returns True if they check the box and click 'I Agree', False if they cancel.
    """
    from PySide6 import QtWidgets, QtCore
    
    dialog = QtWidgets.QDialog(parent_window)
    dialog.setWindowTitle("ARTools - End User License Agreement")
    dialog.resize(700, 550)
    dialog.setWindowFlags(dialog.windowFlags() & ~QtCore.Qt.WindowCloseButtonHint)
    
    # Force application modal (Blocks everything else)
    dialog.setWindowModality(QtCore.Qt.ApplicationModal)
    
    layout = QtWidgets.QVBoxLayout(dialog)
    
    text = QtWidgets.QTextEdit()
    text.setReadOnly(True)
    text.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #b0b0b0; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; border: 1px solid #444; padding: 15px; }")
    
    text.setHtml(PickerWindow.EULA_HTML_STRING)
    layout.addWidget(text)
    
    consent_layout = QtWidgets.QHBoxLayout()
    chk_consent = QtWidgets.QCheckBox("I have carefully read, understood, and agree to be bound by these terms.")
    chk_consent.setStyleSheet("font-weight: bold; color: #ff9800; font-size: 13px; margin: 10px 0px;")
    consent_layout.addWidget(chk_consent)
    consent_layout.addStretch()
    layout.addLayout(consent_layout)
    
    btn_layout = QtWidgets.QHBoxLayout()
    btn_agree = QtWidgets.QPushButton("Accept & Continue")
    btn_agree.setStyleSheet("background-color: #4CAF50; color: white; padding: 8px 15px; font-weight: bold; border-radius: 4px;")
    btn_agree.setEnabled(False) 
    
    btn_cancel = QtWidgets.QPushButton("Decline & Exit")
    btn_cancel.setStyleSheet("background-color: #F44336; color: white; padding: 8px 15px; font-weight: bold; border-radius: 4px;")
    
    btn_layout.addStretch()
    btn_layout.addWidget(btn_cancel)
    btn_layout.addWidget(btn_agree)
    layout.addLayout(btn_layout)
    
    chk_consent.toggled.connect(btn_agree.setEnabled)
    btn_agree.clicked.connect(dialog.accept)
    btn_cancel.clicked.connect(dialog.reject)
    
    result = getattr(dialog, "exec", dialog.exec_)()
    return result == QtWidgets.QDialog.Accepted