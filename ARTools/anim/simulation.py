# ARTools/anim/simulation.py
from PySide6 import QtWidgets, QtCore, QtGui
import maya.cmds as cmds
import maya.api.OpenMaya as om
import math
import json
import os

class TargetItemWidget(QtWidgets.QWidget):
    def __init__(self, name, parent=None):
        super(TargetItemWidget, self).__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(5, 2, 5, 2)
        
        self.lbl = QtWidgets.QLabel(name)
        self.lbl.setStyleSheet("color: #E8EEF2; font-weight: bold;")
        
        self.btn_mute = QtWidgets.QPushButton("Mute")
        self.btn_mute.setCheckable(True)
        self.btn_mute.setFixedWidth(72)
        self.btn_mute.setStyleSheet("""
            QPushButton { background: #2A353D; border: 1px solid #3A454D; border-radius: 4px; padding: 4px; color: #FFF; }
            QPushButton:checked { background: #C5534A; color: white; border: 1px solid #A03A3A; }
        """)
        
        layout.addWidget(self.lbl)
        layout.addWidget(self.btn_mute)

class OverlapPhysicsSolver:
    MATERIAL_DB = {
        "Cloth": {
            "engine_id": 0,
            "labels": ("Air Catch (Billow)", "Fold Stiffness", "Hem Flutter"),
            "tips": (
                "How strongly fabric catches air and glides outward when falling or moving.",
                "Bending resistance along the fabric (Low = soft silk drape, High = stiff leather/denim).",
                "Subtle high-frequency aerodynamic ripple at the bottom edge of the cloth."
            ),
            "sections": {
                # (weight, drag, grav, smooth, spec1, spec2, spec3)
                "Silk":       (12, 82, 22, 75, 85, 10, 45),
                "Cotton":     (25, 74, 35, 60, 55, 30, 25),
                "Woolen":     (45, 80, 50, 70, 35, 55, 10),
                "Leather":    (68, 86, 65, 50, 20, 82,  5),
                "Denim":      (58, 84, 60, 55, 25, 75,  8),
                "Chiffon":    ( 8, 88, 15, 85, 92,  6, 60),
                "Heavy Cape": (52, 78, 45, 65, 65, 40, 30)
            }
        },
        "Hair": {
            "engine_id": 1,
            "labels": ("Root Volume", "Clump Friction", "Tip Whip"),
            "tips": (
                "Preserves the artist's styled root arch near the scalp before cascading down.",
                "Strand-to-strand cohesion so hair settles smoothly without bouncy spring oscillation.",
                "Extra follow-through whip at the hair tips during fast head turns."
            ),
            "sections": {
                "Long":     (28, 76, 30, 75, 45, 70, 65),
                "Short":    (14, 68, 10, 55, 80, 50, 35),
                "Wet":      (72, 90, 80, 85, 15, 92, 20),
                "Thick":    (48, 82, 42, 70, 65, 80, 40),
                "Ponytail": (35, 62, 25, 60, 75, 45, 85),
                "Curly":    (22, 65, 18, 50, 70, 60, 50),
                "Fur Mane": (40, 78, 28, 65, 72, 75, 30)
            }
        },
        "Tail": {
            "engine_id": 2,
            "labels": ("Spine Flex", "S-Curve Lag", "Tip Curl"),
            "tips": (
                "Muscular stiffness along the tail spine (Low = loose whip, High = firm muscular control).",
                "Phase delay from hip to tip that creates natural overlapping S-curves.",
                "Extra curling follow-through at the final tail segments."
            ),
            "sections": {
                "Cat":         (30, 68,  0, 70, 45, 75, 70),
                "Dog":         (38, 60,  5, 55, 65, 45, 40),
                "Reptile":     (70, 82, 45, 75, 75, 65, 25),
                "Fox Bushy":   (42, 78, 15, 75, 40, 70, 55),
                "Demon Whip":  (25, 55,  0, 60, 35, 88, 90),
                "Aquatic Fin": (35, 86, -5, 85, 30, 85, 75)
            }
        },
        "Earrings & Bangles": {
            "engine_id": 3,
            "labels": ("Swing Freedom", "Anti-Clip Limit", "Micro-Jingle"),
            "tips": (
                "How freely the jewelry swings as a rigid pendulum from head or wrist movement.",
                "Invisible rebound cushion that stops earrings or bangles from clipping into skin.",
                "High-frequency metallic shimmer when settling to a stop."
            ),
            "sections": {
                "Dangle Earring": (22, 45, 65, 40, 85, 60, 55),
                "Hoop Earring":   (30, 50, 60, 45, 75, 55, 65),
                "Heavy Gem":      (65, 62, 85, 55, 65, 70, 25),
                "Gold Bangle":    (45, 48, 70, 40, 80, 75, 70),
                "Bracelet":       (38, 58, 65, 50, 60, 80, 40),
                "Pendant":        (50, 55, 75, 50, 78, 65, 35)
            }
        },
        "Rope & Chain": {
            "engine_id": 4,
            "labels": ("Slack Tension", "Link Friction", "Swing Decay"),
            "tips": (
                "How tightly parent links pull child links along the chain.",
                "Internal grinding resistance between rope fibers or metal chain links.",
                "How quickly pendulum swinging dies down at the bottom of the arc."
            ),
            "sections": {
                "Hemp Rope":   (45, 74, 75, 65, 65, 70, 65),
                "Silk Cord":   (20, 65, 55, 75, 50, 40, 50),
                "Iron Chain":  (85, 80, 95, 50, 90, 82, 75),
                "Steel Cable": (75, 85, 80, 60, 95, 88, 80),
                "Whip":        (35, 58, 40, 55, 75, 35, 40),
                "Jungle Vine": (52, 76, 65, 70, 70, 65, 70)
            }
        },
        "Metal & Armor": {
            "engine_id": 5,
            "labels": ("Mount Stiffness", "Dead-Stop Brake", "Inertia Lag"),
            "tips": (
                "How firmly the armor plate or weapon holster is strapped to the body.",
                "Braking force on return so heavy metal stops dead without rubbery bouncing.",
                "Heavy momentum delay when the character starts or stops suddenly."
            ),
            "sections": {
                "Pauldron":    (75, 82, 65, 50, 70, 85, 75),
                "Hip Plate":   (68, 78, 70, 50, 60, 88, 70),
                "Heavy Sword": (90, 86, 85, 55, 80, 92, 90),
                "Mech Joint":  (85, 90, 50, 45, 88, 95, 65),
                "Belt Gear":   (55, 72, 65, 50, 55, 75, 60),
                "Shield":      (88, 85, 80, 55, 82, 90, 85)
            }
        },
        "Flesh & Soft Body": {
            "engine_id": 6,
            "labels": ("Tissue Firmness", "Jiggle Decay", "Squash Limit"),
            "tips": (
                "Elastic muscle/fat tone (Low = soft wobble, High = tight athletic muscle).",
                "How fast impact vibrations settle after a footstep or landing.",
                "Safety clamp that prevents soft-body controls from over-stretching."
            ),
            "sections": {
                "Belly":        (55, 52, 20, 60, 50, 55, 75),
                "Chest":        (40, 56, 15, 60, 62, 60, 80),
                "Cheek / Face": (25, 65,  5, 65, 78, 75, 90),
                "Creature Fat": (75, 45, 35, 55, 35, 42, 65),
                "Gelatin":      (45, 30, 15, 50, 30, 25, 55),
                "Heavy Muscle": (65, 72, 10, 65, 85, 82, 88)
            }
        },
        "Feathers & Foliage": {
            "engine_id": 7,
            "labels": ("Stem Stiffness", "Up/Down Lift", "Tip Bend"),
            "tips": (
                "Structural rigidity of the feather quill or plant stem.",
                "Directional air catch (bends easily when rising, catches air lift when falling).",
                "Delicate whip and curvature at the outer tip."
            ),
            "sections": {
                "Wing Feather": (18, 72,  5, 70, 75, 85, 60),
                "Hat Plume":    (12, 65, 10, 75, 50, 80, 85),
                "Tree Branch":  (55, 70, 25, 60, 80, 55, 45),
                "Fern Leaf":    (15, 76, 15, 75, 45, 90, 75),
                "Flower Stem":  (25, 62, 20, 65, 60, 65, 70),
                "Antenna":      (15, 42,  0, 50, 78, 35, 80)
            }
        }
    }

    WAVE_PRESETS = {
        "Custom":               (35, 25, 50),
        "Gentle Breeze Ripple": (25, 18, 45),
        "Creature Tail S-Wave": (40, 42, 65),
        "Flag / Cape Flap":     (75, 35, 80),
        "Underwater Drift":     (15, 38, 35),
        "Idle Breathing":       (12, 12, 20)
    }

    PAYLOAD_PRESETS = {
        # (payload_weight, tip_lock, tip_tamer)
        "None (Free Tip)":        ( 0,  0, 65),
        "Braid Tie / Bead":       (25, 40, 75),
        "Hair Ornament / Clasp":  (45, 75, 82),
        "Bell / Charm":           (55, 70, 80),
        "Kunai / Tied Weapon":    (78, 92, 88),
        "Heavy Anchor / Lantern": (95, 96, 92)
    }

    SIM_CTRL_NODE = "ARTools_Sim_Controller"

    def __init__(self):
        self.preview_layer = "ARTools_Overlap_Preview"
        self.last_baked_layer = None

    def _apply_wind(self, frame, wind_dir, turbulence):
        wx0 = float(wind_dir[0])
        wy0 = float(wind_dir[1])
        wz0 = float(wind_dir[2])
        speed = math.sqrt((wx0 * wx0) + (wy0 * wy0) + (wz0 * wz0))
        if speed < 0.001:
            return (0.0, 0.0, 0.0)
            
        freq = speed * 0.5
        amp = turbulence * speed
        noise_x = math.sin(frame * 0.20 * freq) * amp
        noise_y = math.cos(frame * 0.15 * freq) * amp
        noise_z = math.sin(frame * 0.25 * freq) * amp
        
        return ((wx0 + noise_x) * 0.1, (wy0 + noise_y) * 0.1, (wz0 + noise_z) * 0.1)

    def _apply_wave(self, frame, depth_ratio, wave_speed, wave_amp, wave_len, aim_x, aim_y, aim_z, is_z_up):
        if wave_amp < 0.001:
            return (0.0, 0.0, 0.0)
        if is_z_up:
            px, py, pz = -aim_y, aim_x, 0.0
            sx, sy, sz = 0.0, 0.0, 1.0
        else:
            px, py, pz = aim_z, 0.0, -aim_x
            sx, sy, sz = 0.0, 1.0, 0.0
        p_len = math.sqrt((px * px) + (py * py) + (pz * pz))
        if p_len > 0.0001:
            px /= p_len
            py /= p_len
            pz /= p_len
        else:
            px, py, pz = 1.0, 0.0, 0.0
        phase = (frame * (0.04 + (wave_speed * 0.38))) - (depth_ratio * (1.2 + (wave_len * 5.2)))
        envelope = 0.25 + (0.75 * depth_ratio)
        w1 = math.sin(phase) * wave_amp * envelope * 0.055
        w2 = math.cos((phase * 0.5) + 1.1) * wave_amp * envelope * 0.022
        return ((px * w1) + (sx * w2), (py * w1) + (sy * w2), (pz * w1) + (sz * w2))

    def clear_preview(self, clear_baked=False, progress_cb=None):
        if progress_cb:
            progress_cb(30, 100, "Clearing Preview Layer...")
        if cmds.objExists(self.preview_layer):
            cmds.delete(self.preview_layer)
        if clear_baked:
            if progress_cb:
                progress_cb(70, 100, "Removing Baked Dynamics Layers...")
            if cmds.objExists("ARTools_Dynamics"):
                cmds.delete("ARTools_Dynamics")
            if self.last_baked_layer and cmds.objExists(self.last_baked_layer):
                cmds.delete(self.last_baked_layer)
            self.last_baked_layer = None
        if progress_cb:
            progress_cb(100, 100, "Cleared")

    def run_simulation(self, target_chains, colliders, params, bake_target=None, step=1, progress_cb=None):
        if not target_chains:
            cmds.warning("[ARTools] No unmuted target chains loaded for simulation.")
            return

        valid_chains = []
        for chain in target_chains:
            clean_chain = [c for c in chain if cmds.objExists(c)]
            if clean_chain:
                valid_chains.append(clean_chain)
        target_chains = valid_chains
        if not target_chains:
            cmds.warning("[ARTools] No valid target controls found in scene.")
            return

        cmds.undoInfo(openChunk=True, chunkName="ARTools_Simulate")
        orig_time = cmds.currentTime(q=True)

        start = int(cmds.playbackOptions(q=True, minTime=True))
        end = int(cmds.playbackOptions(q=True, maxTime=True))
        up_axis = (cmds.upAxis(q=True, axis=True) or "y").lower()

        flat_controls = []
        for chain in target_chains:
            for c in chain:
                if c not in flat_controls:
                    flat_controls.append(c)

        use_physics = bool(params.get("use_physics", True))
        smart_settle = bool(params.get("smart_settle", True))
        engine_id = int(params.get("engine_id", 0))
        weight_ratio = params.get("weight", 35) / 100.0
        drag_ratio = params.get("drag", 65) / 100.0
        grav_ratio = params.get("gravity", 0.0) / 100.0
        smooth_ratio = params.get("smooth", 65) / 100.0
        spec1_ratio = params.get("spec1", 50) / 100.0
        spec2_ratio = params.get("spec2", 50) / 100.0
        spec3_ratio = params.get("spec3", 50) / 100.0

        payload_w = params.get("payload_weight", 0) / 100.0
        payload_lock = params.get("payload_lock", 0) / 100.0
        tip_tamer = params.get("tip_tamer", 65) / 100.0
        
        base_intensity = params.get("intensity", 100) / 100.0
        ctrl_plug = f"{self.SIM_CTRL_NODE}.overlapIntensity"
        has_anim_intensity = cmds.objExists(ctrl_plug) and bool(cmds.keyframe(ctrl_plug, q=True, keyframeCount=True))

        loop_sim = params.get("loop_sim", False)
        use_floor = params.get("use_floor", False)
        floor_height = float(params.get("floor_height", 0.0))
        
        col_thick = params.get("col_thick", 1.5)
        col_bounce = params.get("col_bounce", 0.0)
        respect_keys = params.get("respect_keys", True)
        
        use_wind = params.get("use_wind", False)
        wind_dir = params.get("wind_dir", [1.0, 0.0, 0.0])
        use_wave = params.get("use_wave", False)
        wave_speed = params.get("wave_speed", 35) / 100.0
        wave_amp = params.get("wave_amp", 25) / 100.0
        wave_len = params.get("wave_len", 50) / 100.0

        self.clear_preview()
        target_layer = self.preview_layer

        if bake_target == "Base Animation":
            target_layer = None
        elif bake_target == "Current AnimLayer":
            target_layer = None
            all_layers = cmds.ls(type="animLayer") or []
            for layer in all_layers:
                if layer != "BaseAnimation" and cmds.animLayer(layer, query=True, selected=True):
                    target_layer = layer
                    break
            if not target_layer:
                target_layer = "ARTools_Dynamics"
                cmds.warning("[ARTools] No AnimLayer selected; baking safely to 'ARTools_Dynamics'.")
        elif bake_target == "New AnimLayer":
            if cmds.objExists("ARTools_Dynamics"):
                cmds.delete("ARTools_Dynamics")
            target_layer = cmds.animLayer("ARTools_Dynamics", override=True)
        else:
            cmds.animLayer(self.preview_layer, override=True)

        if bake_target and bake_target != "Preview":
            if self.last_baked_layer and self.last_baked_layer != target_layer and cmds.objExists(self.last_baked_layer):
                cmds.delete(self.last_baked_layer)
            if target_layer != "ARTools_Dynamics" and cmds.objExists("ARTools_Dynamics"):
                cmds.delete("ARTools_Dynamics")
            self.last_baked_layer = target_layer

        if target_layer and not cmds.objExists(target_layer):
            cmds.animLayer(target_layer, override=True)

        if target_layer:
            for ctl in flat_controls:
                for axis in ["rx", "ry", "rz"]:
                    plug = f"{ctl}.{axis}"
                    if cmds.objExists(plug) and cmds.getAttr(plug, settable=True):
                        cmds.animLayer(target_layer, edit=True, attribute=plug)
            layer_curves = cmds.animLayer(target_layer, query=True, animCurves=True) or []
            if layer_curves:
                cmds.cutKey(layer_curves, time=(start, end), clear=True)
            cmds.animLayer(target_layer, edit=True, mute=True)

        anim_cache = {}
        for ctl in flat_controls:
            anim_cache[ctl] = {}
            ctl_keys = set()
            for axis in ["rx", "ry", "rz"]:
                plug = f"{ctl}.{axis}"
                if cmds.objExists(plug):
                    keys = cmds.keyframe(plug, q=True, time=(start, end)) or []
                    ctl_keys.update([int(k) for k in keys])
            
            ctl_keys.add(start)
            sorted_keys = sorted(list(ctl_keys))
            
            raw_rots = {}
            for f in range(start, end + 1):
                rx = cmds.getAttr(f"{ctl}.rx", time=f) if cmds.objExists(f"{ctl}.rx") else 0.0
                ry = cmds.getAttr(f"{ctl}.ry", time=f) if cmds.objExists(f"{ctl}.ry") else 0.0
                rz = cmds.getAttr(f"{ctl}.rz", time=f) if cmds.objExists(f"{ctl}.rz") else 0.0
                raw_rots[f] = (rx, ry, rz)

            pose_keys = set([start, end])
            for idx, k in enumerate(sorted_keys):
                if start < k < end:
                    prev_gap = k - sorted_keys[idx - 1] if idx > 0 else 99
                    next_gap = sorted_keys[idx + 1] - k if idx < len(sorted_keys) - 1 else 99
                    r_prev = raw_rots.get(max(start, k - 1), raw_rots[k])
                    r_next = raw_rots.get(min(end, k + 1), raw_rots[k])
                    vel_delta = abs(r_next[0] - r_prev[0]) + abs(r_next[1] - r_prev[1]) + abs(r_next[2] - r_prev[2])
                    if prev_gap >= 4 or next_gap >= 4 or vel_delta < 0.4:
                        pose_keys.add(k)

            for f in range(start, end + 1):
                future_keys = [k for k in pose_keys if k >= f]
                dist = (min(future_keys) - f) if future_keys else 9999
                anim_cache[ctl][f] = {
                    "rot": raw_rots[f],
                    "is_key": (f in pose_keys),
                    "dist_to_key": dist
                }

        if target_layer:
            cmds.animLayer(target_layer, edit=True, mute=False)
        elif bake_target == "Base Animation":
            for ctl in flat_controls:
                for axis in ["rx", "ry", "rz"]:
                    plug = f"{ctl}.{axis}"
                    if cmds.objExists(plug) and cmds.getAttr(plug, settable=True):
                        cmds.cutKey(plug, time=(start, end), clear=True)

        states = {}
        cmds.currentTime(start)
        
        for chain in target_chains:
            total_depth = max(1, len(chain))
            sel_list = om.MSelectionList()
            for ctl in chain:
                sel_list.add(ctl)
                
            for i, ctl in enumerate(chain):
                if ctl in states: 
                    continue 
                
                dag_path = sel_list.getDagPath(i)
                fn_transform = om.MFnTransform(dag_path)
                
                rx, ry, rz = anim_cache[ctl][start]["rot"]
                if cmds.getAttr(f"{ctl}.rx", settable=True): cmds.setAttr(f"{ctl}.rx", rx)
                if cmds.getAttr(f"{ctl}.ry", settable=True): cmds.setAttr(f"{ctl}.ry", ry)
                if cmds.getAttr(f"{ctl}.rz", settable=True): cmds.setAttr(f"{ctl}.rz", rz)
                
                w_mat = om.MMatrix(cmds.xform(ctl, q=True, ws=True, matrix=True))
                base_pos = om.MVector(w_mat[12], w_mat[13], w_mat[14])
                
                child_pos = None
                if i < len(chain) - 1:
                    next_ctl = chain[i+1]
                    cw_mat = om.MMatrix(cmds.xform(next_ctl, q=True, ws=True, matrix=True))
                    c_pos = om.MVector(cw_mat[12], cw_mat[13], cw_mat[14])
                    if (c_pos - base_pos).length() > 0.001:
                        child_pos = c_pos
                
                if not child_pos:
                    if i > 0:
                        prev_ctl = chain[i-1]
                        pw_mat = om.MMatrix(cmds.xform(prev_ctl, q=True, ws=True, matrix=True))
                        prev_pos = om.MVector(pw_mat[12], pw_mat[13], pw_mat[14])
                        extrapolated_vec = base_pos - prev_pos
                        if extrapolated_vec.length() > 0.001:
                            child_pos = base_pos + extrapolated_vec
                    if not child_pos:
                        child_pos = base_pos + (om.MVector(w_mat[0], w_mat[1], w_mat[2]).normal() * 5.0)
                    
                bone_vec = child_pos - base_pos
                length = bone_vec.length()
                local_aim = bone_vec * w_mat.inverse()
                
                depth_ratio = (i / float(total_depth - 1)) if total_depth > 1 else 1.0
                is_tip_joint = (i == total_depth - 1) and (total_depth > 1)
                stiff_driver = spec2_ratio if engine_id in (0, 4) else (1.0 - spec1_ratio) if engine_id == 3 else spec1_ratio
                root_driver = spec1_ratio if engine_id in (1, 5, 7) else spec2_ratio if engine_id == 0 else 0.35

                eff_weight = weight_ratio
                if payload_w > 0.001:
                    if is_tip_joint:
                        eff_weight = min(1.5, weight_ratio + (payload_w * 0.95))
                    else:
                        # Upper chain pulls taut under heavy tip payload
                        stiff_driver = min(1.0, stiff_driver + (payload_w * (1.0 - depth_ratio) * 0.55))

                omega = (0.16 + (0.66 * (stiff_driver ** 1.25))) / (1.0 + (0.65 * eff_weight * (0.35 + (0.65 * depth_ratio))))
                if engine_id == 4:
                    omega *= 0.38
                elif engine_id == 6:
                    omega *= 1.45
                omega = min(omega, 0.62)

                sub_spring = omega * omega
                sub_damping = 1.0 - (0.03 + (0.44 * (drag_ratio ** 1.15)))
                lag_driver = spec2_ratio if engine_id == 2 else spec3_ratio if engine_id in (1, 5) else eff_weight
                wave_rate = max(0.18, 1.0 - (depth_ratio * (0.25 + (0.52 * lag_driver))))
                chain_falloff = max(0.12, 1.0 - (root_driver * 0.82 * ((1.0 - depth_ratio) ** 1.4)))
                if is_tip_joint and payload_lock > 0.001:
                    chain_falloff *= (1.0 - (payload_lock * 0.85))

                states[ctl] = {
                    "depth_ratio": depth_ratio,
                    "is_tip_joint": is_tip_joint,
                    "still_frames": 0,
                    "prev_base": (base_pos.x, base_pos.y, base_pos.z),
                    "base_vel": (0.0, 0.0, 0.0),
                    "sim_tip": child_pos,
                    "goal_tip": child_pos,
                    "prev_target": child_pos,
                    "prev_out": child_pos,
                    "vel": om.MVector(0, 0, 0),
                    "sub_spring": sub_spring,
                    "sub_damping": sub_damping,
                    "wave_rate": wave_rate,
                    "chain_falloff": chain_falloff,
                    "length": max(0.01, length),
                    "local_aim": local_aim,
                    "can_x": cmds.objExists(f"{ctl}.rx") and cmds.getAttr(f"{ctl}.rx", settable=True),
                    "can_y": cmds.objExists(f"{ctl}.ry") and cmds.getAttr(f"{ctl}.ry", settable=True),
                    "can_z": cmds.objExists(f"{ctl}.rz") and cmds.getAttr(f"{ctl}.rz", settable=True),
                    "ro_order": (cmds.getAttr(f"{ctl}.rotateOrder") + 1) if cmds.objExists(f"{ctl}.rotateOrder") else 1,
                    "prev_rot": (rx, ry, rz)
                }

        col_dags = []
        col_sel = om.MSelectionList()
        for c in colliders:
            if cmds.objExists(c):
                shapes = cmds.listRelatives(c, allDescendents=True, fullPath=True, type="mesh") or []
                if cmds.nodeType(c) == "mesh":
                    shapes.append(cmds.ls(c, long=True)[0])

                for shape in shapes:
                    if not cmds.getAttr(f"{shape}.intermediateObject"):
                        col_sel.add(shape)
                        dag = col_sel.getDagPath(col_sel.length() - 1)
                        if dag.hasFn(om.MFn.kMesh):
                            col_dags.append((dag, om.MFnMesh(dag), shape))

        auto_key_state = cmds.autoKeyframe(q=True, state=True)
        if auto_key_state: cmds.autoKeyframe(state=False)
        
        cmds.refresh(suspend=True)
        current_eval = cmds.evaluationManager(q=True, mode=True)[0]
        if current_eval != "off": cmds.evaluationManager(mode="off")
        
        base_frames = list(range(start, end + 1))
        sim_schedule = (base_frames[:-1] + base_frames) if (loop_sim and len(base_frames) > 1) else base_frames
        warmup_count = (len(base_frames) - 1) if (loop_sim and len(base_frames) > 1) else 0
        total_steps = max(1, len(sim_schedule))

        for step_idx, f in enumerate(sim_schedule):
            if progress_cb:
                phase = "Simulating" if step_idx >= warmup_count else "Loop Warmup"
                progress_cb(step_idx + 1, total_steps, f"{phase} Frame {f}...")
            is_record_pass = (step_idx >= warmup_count)
            cmds.currentTime(f)
            if col_dags:
                for c_idx in range(len(col_dags)):
                    dag, _, shape_name = col_dags[c_idx]
                    cmds.getAttr(f"{shape_name}.boundingBoxMinX")
                    col_dags[c_idx] = (dag, om.MFnMesh(dag), shape_name)
            raw_wx, raw_wy, raw_wz = self._apply_wind(f, wind_dir, 0.5) if use_wind else (0.0, 0.0, 0.0)
            frame_intensity = (cmds.getAttr(ctrl_plug, time=f) / 100.0) if has_anim_intensity else base_intensity

            for chain in target_chains:
                parent_shift_x, parent_shift_y, parent_shift_z = 0.0, 0.0, 0.0
                for ctl in chain:
                    state = states[ctl]
                    
                    rx, ry, rz = anim_cache[ctl][f]["rot"]
                    if state["can_x"]: cmds.setAttr(f"{ctl}.rx", rx)
                    if state["can_y"]: cmds.setAttr(f"{ctl}.ry", ry)
                    if state["can_z"]: cmds.setAttr(f"{ctl}.rz", rz)
                    
                    w_mat = om.MMatrix(cmds.xform(ctl, q=True, ws=True, matrix=True))
                    base_pos = om.MVector(w_mat[12], w_mat[13], w_mat[14])
                    target_tip = base_pos + (state["local_aim"] * w_mat)
                    
                    is_key = anim_cache[ctl][f]["is_key"]
                    should_key = ((f - start) % step == 0) or (f == start) or (f == end) or (respect_keys and is_key)

                    if step_idx == 0:
                        state["still_frames"] = 0
                        state["prev_base"] = (base_pos.x, base_pos.y, base_pos.z)
                        state["base_vel"] = (0.0, 0.0, 0.0)
                        state["sim_tip"] = target_tip
                        state["goal_tip"] = target_tip
                        state["prev_target"] = target_tip
                        state["prev_out"] = target_tip
                        state["vel"] = om.MVector(0, 0, 0)
                        state["prev_rot"] = (rx, ry, rz)
                        
                        if is_record_pass and should_key:
                            k_args = {"time": (f, f)}
                            if target_layer: k_args["animLayer"] = target_layer
                            if state["can_x"]: cmds.setKeyframe(f"{ctl}.rx", **k_args)
                            if state["can_y"]: cmds.setKeyframe(f"{ctl}.ry", **k_args)
                            if state["can_z"]: cmds.setKeyframe(f"{ctl}.rz", **k_args)
                        continue

                    bone_len = float(state["length"])
                    depth_r = float(state["depth_ratio"])
                    is_tip_joint = bool(state["is_tip_joint"])
                    sub_spring = float(state["sub_spring"])
                    sub_damping = float(state["sub_damping"])
                    wave_rate = float(state["wave_rate"])
                    is_z_up = (up_axis == "z")

                    bx, by, bz = base_pos.x, base_pos.y, base_pos.z
                    tx, ty, tz = target_tip.x, target_tip.y, target_tip.z
                    px, py, pz = state["prev_target"].x, state["prev_target"].y, state["prev_target"].z
                    sx, sy, sz = state["sim_tip"].x, state["sim_tip"].y, state["sim_tip"].z
                    gx, gy, gz = state["goal_tip"].x, state["goal_tip"].y, state["goal_tip"].z
                    vx, vy, vz = state["vel"].x, state["vel"].y, state["vel"].z

                    pbx, pby, pbz = state["prev_base"]
                    bvx_old, bvy_old, bvz_old = state["base_vel"]
                    # Subtract 65% of parent simulated shift so child hair tips never snowball parent whip
                    bvx = (bx - pbx) - (parent_shift_x * 0.65)
                    bvy = (by - pby) - (parent_shift_y * 0.65)
                    bvz = (bz - pbz) - (parent_shift_z * 0.65)
                    bax, bay, baz = bvx - bvx_old, bvy - bvy_old, bvz - bvz_old
                    state["prev_base"] = (bx, by, bz)
                    state["base_vel"] = (bvx, bvy, bvz)

                    dtx, dty, dtz = tx - px, ty - py, tz - pz
                    psx, psy, psz = state["prev_out"].x, state["prev_out"].y, state["prev_out"].z

                    # Smart Settle AI: detect when character root & pose come to a stop
                    b_spd_sq = (bvx * bvx) + (bvy * bvy) + (bvz * bvz)
                    t_spd_sq = (dtx * dtx) + (dty * dty) + (dtz * dtz)
                    still_thresh_sq = (bone_len * 0.008) * (bone_len * 0.008)
                    if b_spd_sq < still_thresh_sq and t_spd_sq < still_thresh_sq:
                        state["still_frames"] += 1
                    else:
                        state["still_frames"] = 0

                    wvx, wvy, wvz = (0.0, 0.0, 0.0)
                    if use_wave:
                        aim_dx, aim_dy, aim_dz = tx - bx, ty - by, tz - bz
                        wvx, wvy, wvz = self._apply_wave(
                            f, depth_r, wave_speed, wave_amp, wave_len,
                            aim_dx, aim_dy, aim_dz, is_z_up
                        )
                        wvx *= bone_len
                        wvy *= bone_len
                        wvz *= bone_len

                    if not use_physics:
                        # PURE PROCEDURAL AIR & WAVE MODE (Material Physics Engine OFF)
                        proc_wx = raw_wx * bone_len * 0.38 * (0.35 + (0.65 * depth_r)) if use_wind else 0.0
                        proc_wy = raw_wy * bone_len * 0.38 * (0.35 + (0.65 * depth_r)) if use_wind else 0.0
                        proc_wz = raw_wz * bone_len * 0.38 * (0.35 + (0.65 * depth_r)) if use_wind else 0.0
                        sx = tx + proc_wx + (wvx * 8.5)
                        sy = ty + proc_wy + (wvy * 8.5)
                        sz = tz + proc_wz + (wvz * 8.5)
                        dx, dy, dz = sx - bx, sy - by, sz - bz
                        d_sq = (dx * dx) + (dy * dy) + (dz * dz)
                        if d_sq > 1e-8:
                            d_scale = bone_len / math.sqrt(d_sq)
                            sx = bx + (dx * d_scale)
                            sy = by + (dy * d_scale)
                            sz = bz + (dz * d_scale)
                        gx, gy, gz = sx, sy, sz
                        vx, vy, vz = sx - psx, sy - psy, sz - psz
                    else:
                        if step_idx <= 1:
                            bax, bay, baz = 0.0, 0.0, 0.0
                        ba_len = math.sqrt((bax * bax) + (bay * bay) + (baz * baz))
                        ba_max = bone_len * 0.22
                        if ba_len > ba_max:
                            ba_scale = ba_max / ba_len
                            bax *= ba_scale
                            bay *= ba_scale
                            baz *= ba_scale

                        inertia_gain = (0.14 + (0.36 * weight_ratio)) * (0.4 + (0.6 * depth_r))
                        if engine_id in (3, 4):
                            inertia_gain *= 1.45
                        elif engine_id == 5:
                            inertia_gain *= (0.8 + (0.9 * spec3_ratio))
                        elif engine_id == 6:
                            inertia_gain *= 1.65
                        if is_tip_joint and payload_w > 0.001:
                            inertia_gain *= (1.0 + (payload_w * 0.85))

                        ix = -bax * inertia_gain * 0.25
                        iy = -bay * inertia_gain * 0.25
                        iz = -baz * inertia_gain * 0.25

                        grav_mult = 1.65 if engine_id in (3, 4) else 1.25 if engine_id == 5 else 1.0
                        if payload_w > 0.001:
                            grav_mult *= (1.0 + (payload_w * (1.85 if is_tip_joint else 0.45)))
                        grav_step = grav_ratio * abs(grav_ratio) * bone_len * 0.045 * grav_mult
                        wind_scale = (bone_len * 0.025) if use_wind else 0.0
                        wx = raw_wx * wind_scale
                        wy = raw_wy * wind_scale
                        wz = raw_wz * wind_scale

                        max_vel = bone_len * (0.28 + (0.32 * (1.0 - spec3_ratio)) if engine_id == 6 else 0.50)
                        max_vel_sq = max_vel * max_vel

                        for sub in range(1, 5):
                            sub_alpha = sub * 0.25
                            stx = px + (dtx * sub_alpha)
                            sty = py + (dty * sub_alpha)
                            stz = pz + (dtz * sub_alpha)

                            gx += (stx - gx) * wave_rate
                            gy += (sty - gy) * wave_rate
                            gz += (stz - gz) * wave_rate

                            fx = ((gx - sx) * sub_spring) + wx + wvx + ix
                            fy = ((gy - sy) * sub_spring) + wy + wvy + iy
                            fz = ((gz - sz) * sub_spring) + wz + wvz + iz
                            if is_z_up:
                                fz -= grav_step
                            else:
                                fy -= grav_step

                            step_damp = sub_damping

                            if engine_id == 0:
                                down_v = -vz if is_z_up else -vy
                                if down_v > 0.0:
                                    lift = down_v * spec1_ratio * 0.38
                                    if is_z_up:
                                        fz += lift
                                    else:
                                        fy += lift
                                    out_x, out_y, out_z = sx - tx, sy - ty, sz - tz
                                    fx += out_x * spec1_ratio * 0.04
                                    fy += out_y * spec1_ratio * 0.04
                                    fz += out_z * spec1_ratio * 0.04
                                if spec3_ratio > 0.05:
                                    flt = math.sin((f * 1.9) + (sub * 0.8) + (depth_r * 4.5)) * spec3_ratio * bone_len * 0.008 * depth_r
                                    fx += flt
                                    fz += flt * 0.7

                            elif engine_id == 1:
                                # HAIR: Viscous strand cohesion + controlled tip whip (attenuated by tip_tamer & payload)
                                step_damp *= (1.0 - (spec2_ratio * 0.18) - (tip_tamer * depth_r * depth_r * 0.14))
                                whip_allow = max(0.15, 1.0 - (tip_tamer * 0.65) - (payload_w * 0.50))
                                whip = 1.0 + (spec3_ratio * depth_r * 0.65 * whip_allow)
                                fx += ix * (whip - 1.0)
                                fy += iy * (whip - 1.0)
                                fz += iz * (whip - 1.0)

                            elif engine_id == 2:
                                if spec3_ratio > 0.05 and depth_r > 0.35:
                                    curl = math.sin((f * 0.35) - (depth_r * 3.8)) * spec3_ratio * bone_len * 0.012 * depth_r
                                    fx += curl
                                    if is_z_up:
                                        fy += curl * 0.8
                                    else:
                                        fz += curl * 0.8

                            elif engine_id == 3:
                                if spec3_ratio > 0.05:
                                    jng = math.sin((f * 2.8) + (sub * 1.4)) * spec3_ratio * bone_len * 0.006
                                    fx += jng
                                    fy += jng * 0.5
                                max_exc = bone_len * (1.25 - (spec2_ratio * 0.82))
                                ex, ey, ez = sx - tx, sy - ty, sz - tz
                                e_sq = (ex * ex) + (ey * ey) + (ez * ez)
                                if e_sq > (max_exc * max_exc) and e_sq > 1e-8:
                                    e_len = math.sqrt(e_sq)
                                    sx = tx + (ex * (max_exc / e_len))
                                    sy = ty + (ey * (max_exc / e_len))
                                    sz = tz + (ez * (max_exc / e_len))
                                    vx *= -0.35
                                    vy *= -0.35
                                    vz *= -0.35

                            elif engine_id == 4:
                                step_damp *= (1.0 - (spec3_ratio * 0.16))
                                fx += (tx - sx) * (spec1_ratio * 0.035)
                                fy += (ty - sy) * (spec1_ratio * 0.035)
                                fz += (tz - sz) * (spec1_ratio * 0.035)

                            elif engine_id == 5:
                                ret_dot = ((tx - sx) * vx) + ((ty - sy) * vy) + ((tz - sz) * vz)
                                if ret_dot > 0.0:
                                    step_damp *= (1.0 - (spec2_ratio * 0.55))

                            elif engine_id == 6:
                                step_damp *= (1.0 - (spec2_ratio * 0.24))
                                max_sq = bone_len * (0.55 - (spec3_ratio * 0.42))
                                ex, ey, ez = sx - tx, sy - ty, sz - tz
                                e_sq = (ex * ex) + (ey * ey) + (ez * ez)
                                if e_sq > (max_sq * max_sq) and e_sq > 1e-8:
                                    e_len = math.sqrt(e_sq)
                                    sx = tx + (ex * (max_sq / e_len))
                                    sy = ty + (ey * (max_sq / e_len))
                                    sz = tz + (ez * (max_sq / e_len))
                                    vx *= 0.3
                                    vy *= 0.3
                                    vz *= 0.3

                            elif engine_id == 7:
                                up_v = vz if is_z_up else vy
                                if up_v < 0.0:
                                    step_damp *= (1.0 - (spec2_ratio * 0.32))
                                fx += ix * spec3_ratio * depth_r * 0.6
                                fy += iy * spec3_ratio * depth_r * 0.6
                                fz += iz * spec3_ratio * depth_r * 0.6

                            # Payload Taut-Line Damping on upper hair/rope segments
                            if payload_w > 0.01 and not is_tip_joint:
                                step_damp *= (1.0 - (payload_w * (1.0 - depth_r) * 0.15))

                            vx = (vx + fx) * step_damp
                            vy = (vy + fy) * step_damp
                            vz = (vz + fz) * step_damp

                            v_sq = (vx * vx) + (vy * vy) + (vz * vz)
                            if v_sq > max_vel_sq:
                                v_scale = max_vel / math.sqrt(v_sq)
                                vx *= v_scale
                                vy *= v_scale
                                vz *= v_scale

                            sx += vx
                            sy += vy
                            sz += vz

                            # Tip Angular Cone Tamer: prevents wild hair/tail tip flips
                            if tip_tamer > 0.01 and depth_r > 0.45:
                                max_cone = bone_len * (1.35 - (tip_tamer * 0.78 * (depth_r * depth_r)))
                                cx_d, cy_d, cz_d = sx - tx, sy - ty, sz - tz
                                c_sq = (cx_d * cx_d) + (cy_d * cy_d) + (cz_d * cz_d)
                                if c_sq > (max_cone * max_cone) and c_sq > 1e-8:
                                    c_len = math.sqrt(c_sq)
                                    c_pull = (c_len - max_cone) / c_len
                                    sx -= cx_d * c_pull * 0.65
                                    sy -= cy_d * c_pull * 0.65
                                    sz -= cz_d * c_pull * 0.65
                                    vx *= 0.72
                                    vy *= 0.72
                                    vz *= 0.72

                            dx = sx - bx
                            dy = sy - by
                            dz = sz - bz
                            d_sq = (dx * dx) + (dy * dy) + (dz * dz)
                            if d_sq > 1e-8:
                                d_scale = bone_len / math.sqrt(d_sq)
                                sx = bx + (dx * d_scale)
                                sy = by + (dy * d_scale)
                                sz = bz + (dz * d_scale)

                        # Smart Settle AI: smoothly calm swimming when character holds a pose
                        if smart_settle and state["still_frames"] >= 3 and not use_wave and not use_wind:
                            calm = min(0.65, (state["still_frames"] - 2) * 0.07)
                            vx *= (1.0 - calm)
                            vy *= (1.0 - calm)
                            vz *= (1.0 - calm)
                            sx += (gx - sx) * (calm * 0.35)
                            sy += (gy - sy) * (calm * 0.35)
                            sz += (gz - sz) * (calm * 0.35)

                        if respect_keys:
                            dist_f = anim_cache[ctl][f]["dist_to_key"]
                            if is_key:
                                sx += (tx - sx) * 0.75
                                sy += (ty - sy) * 0.75
                                sz += (tz - sz) * 0.75
                                gx += (tx - gx) * 0.75
                                gy += (ty - gy) * 0.75
                                gz += (tz - gz) * 0.75
                                vx *= 0.25
                                vy *= 0.25
                                vz *= 0.25
                            elif dist_f <= 6:
                                pull = ((6.0 - dist_f) / 6.0) ** 2.0
                                p_pos = pull * 0.38
                                p_vel = 1.0 - (pull * 0.25)
                                sx += (tx - sx) * p_pos
                                sy += (ty - sy) * p_pos
                                sz += (tz - sz) * p_pos
                                gx += (tx - gx) * p_pos
                                gy += (ty - gy) * p_pos
                                gz += (tz - gz) * p_pos
                                vx *= p_vel
                                vy *= p_vel
                                vz *= p_vel

                    eff_blend = frame_intensity * float(state["chain_falloff"])
                    out_x = tx + ((sx - tx) * eff_blend)
                    out_y = ty + ((sy - ty) * eff_blend)
                    out_z = tz + ((sz - tz) * eff_blend)
                    dx, dy, dz = out_x - bx, out_y - by, out_z - bz
                    d_sq = (dx * dx) + (dy * dy) + (dz * dz)
                    if d_sq > 1e-8:
                        d_scale = bone_len / math.sqrt(d_sq)
                        out_x = bx + (dx * d_scale)
                        out_y = by + (dy * d_scale)
                        out_z = bz + (dz * d_scale)

                    frict_ratio = params.get("col_frict", 30) / 100.0
                    slide_keep = (1.0 - frict_ratio) * (1.0 - frict_ratio)
                    raw_fvx, raw_fvy, raw_fvz = out_x - psx, out_y - psy, out_z - psz
                    did_collide = False

                    if use_floor:
                        min_h = floor_height + col_thick
                        if is_z_up:
                            if out_z < min_h:
                                pen_f = min_h - out_z
                                out_z = min_h
                                out_x -= raw_fvx * frict_ratio * 0.85
                                out_y -= raw_fvy * frict_ratio * 0.85
                                vx *= slide_keep
                                vy *= slide_keep
                                if vz < 0.0 or raw_fvz < 0.0:
                                    imp = max(-vz, -raw_fvz * 0.65) + (pen_f * 0.25)
                                    vz = imp * col_bounce * 1.65
                                    out_z += vz * 0.65
                                did_collide = True
                        else:
                            if out_y < min_h:
                                pen_f = min_h - out_y
                                out_y = min_h
                                out_x -= raw_fvx * frict_ratio * 0.85
                                out_z -= raw_fvz * frict_ratio * 0.85
                                vx *= slide_keep
                                vz *= slide_keep
                                if vy < 0.0 or raw_fvy < 0.0:
                                    imp = max(-vy, -raw_fvy * 0.65) + (pen_f * 0.25)
                                    vy = imp * col_bounce * 1.65
                                    out_y += vy * 0.65
                                did_collide = True

                    pre_col_x, pre_col_y, pre_col_z = out_x, out_y, out_z

                    if col_dags:
                        max_search = (bone_len * 3.0) + (col_thick * 4.0)
                        max_inside = (bone_len * 0.65) + (col_thick * 2.0)
                        max_push = bone_len * 0.45

                        for dag, fn_mesh, _ in col_dags:
                            if fn_mesh.numPolygons <= 0:
                                continue

                            for sample_w in (0.5, 0.75, 1.0):
                                qx = bx + ((out_x - bx) * sample_w)
                                qy = by + ((out_y - by) * sample_w)
                                qz = bz + ((out_z - bz) * sample_w)
                                q_pt = om.MPoint(qx, qy, qz)

                                closest_pt = fn_mesh.getClosestPoint(q_pt, om.MSpace.kWorld)[0]
                                norm_vec = om.MVector(fn_mesh.getClosestNormal(q_pt, om.MSpace.kWorld)[0]).normal()
                                nx, ny, nz = norm_vec.x, norm_vec.y, norm_vec.z

                                vcx, vcy, vcz = qx - closest_pt.x, qy - closest_pt.y, qz - closest_pt.z
                                dist = math.sqrt((vcx * vcx) + (vcy * vcy) + (vcz * vcz))
                                if dist > max_search:
                                    continue

                                dot = (vcx * nx) + (vcy * ny) + (vcz * nz)
                                if dot < 0.0 and dist > max_inside:
                                    continue

                                signed_d = -dist if dot < 0.0 else dist
                                if signed_d >= col_thick:
                                    continue

                                pen = min((col_thick - signed_d) / sample_w, max_push)
                                ubx, uby, ubz = (out_x - bx) / bone_len, (out_y - by) / bone_len, (out_z - bz) / bone_len
                                n_dot_b = (nx * ubx) + (ny * uby) + (nz * ubz)
                                tnx = nx - (n_dot_b * ubx * 0.75)
                                tny = ny - (n_dot_b * uby * 0.75)
                                tnz = nz - (n_dot_b * ubz * 0.75)
                                tn_len = math.sqrt((tnx * tnx) + (tny * tny) + (tnz * tnz))
                                if tn_len > 1e-6:
                                    tnx /= tn_len
                                    tny /= tn_len
                                    tnz /= tn_len
                                else:
                                    tnx, tny, tnz = nx, ny, nz

                                out_x += tnx * pen
                                out_y += tny * pen
                                out_z += tnz * pen

                                vn_sub = (vx * nx) + (vy * ny) + (vz * nz)
                                vn_frm = (raw_fvx * nx) + (raw_fvy * ny) + (raw_fvz * nz)

                                vtx = (vx - (vn_sub * nx)) * slide_keep
                                vty = (vy - (vn_sub * ny)) * slide_keep
                                vtz = (vz - (vn_sub * nz)) * slide_keep

                                slx = raw_fvx - (vn_frm * nx)
                                sly = raw_fvy - (vn_frm * ny)
                                slz = raw_fvz - (vn_frm * nz)
                                out_x -= slx * frict_ratio * 0.85
                                out_y -= sly * frict_ratio * 0.85
                                out_z -= slz * frict_ratio * 0.85

                                vn_out = max(0.0, vn_sub)
                                if col_bounce > 0.0 and (vn_sub < 0.0 or vn_frm < 0.0):
                                    imp = max(0.0, -vn_sub, -vn_frm * 0.65) + (pen * 0.25)
                                    vn_out = imp * col_bounce * 1.65
                                    out_x += tnx * (vn_out * 0.65)
                                    out_y += tny * (vn_out * 0.65)
                                    out_z += tnz * (vn_out * 0.65)

                                vx = vtx + (tnx * vn_out)
                                vy = vty + (tny * vn_out)
                                vz = vtz + (tnz * vn_out)
                                did_collide = True
                                break

                    if did_collide:
                        dx, dy, dz = out_x - bx, out_y - by, out_z - bz
                        d_sq = (dx * dx) + (dy * dy) + (dz * dz)
                        if d_sq > 1e-8:
                            d_scale = bone_len / math.sqrt(d_sq)
                            out_x = bx + (dx * d_scale)
                            out_y = by + (dy * d_scale)
                            out_z = bz + (dz * d_scale)

                        inv_blend = 1.0 / max(0.25, eff_blend)
                        sx += (out_x - pre_col_x) * inv_blend
                        sy += (out_y - pre_col_y) * inv_blend
                        sz += (out_z - pre_col_z) * inv_blend
                        sdx, sdy, sdz = sx - bx, sy - by, sz - bz
                        sd_sq = (sdx * sdx) + (sdy * sdy) + (sdz * sdz)
                        if sd_sq > 1e-8:
                            sd_scale = bone_len / math.sqrt(sd_sq)
                            sx = bx + (sdx * sd_scale)
                            sy = by + (sdy * sd_scale)
                            sz = bz + (sdz * sd_scale)
                        gx = sx + (vx * 0.65)
                        gy = sy + (vy * 0.65)
                        gz = sz + (vz * 0.65)

                    state["sim_tip"] = om.MVector(sx, sy, sz)
                    state["goal_tip"] = om.MVector(gx, gy, gz)
                    state["vel"] = om.MVector(vx, vy, vz)
                    state["prev_target"] = target_tip
                    state["prev_out"] = om.MVector(out_x, out_y, out_z)
                    parent_shift_x = out_x - tx
                    parent_shift_y = out_y - ty
                    parent_shift_z = out_z - tz
                    
                    current_aim = (target_tip - base_pos).normal()
                    sim_aim = (om.MVector(out_x, out_y, out_z) - base_pos).normal()
                    
                    if current_aim.length() > 0.0001 and sim_aim.length() > 0.0001:
                        world_quat = om.MQuaternion(current_aim, sim_aim)
                        
                        t_mat = om.MTransformationMatrix(w_mat)
                        t_mat.rotateBy(world_quat, om.MSpace.kWorld)
                        new_w_mat = t_mat.asMatrix()
                        
                        parent_inv = om.MMatrix(cmds.getAttr(f"{ctl}.parentInverseMatrix[0]"))
                        local_mat = new_w_mat * parent_inv
                        local_t_mat = om.MTransformationMatrix(local_mat)
                        
                        local_t_mat.reorderRotation(state["ro_order"])
                        euler = local_t_mat.rotation(False)
                        
                        rx, ry, rz = math.degrees(euler.x), math.degrees(euler.y), math.degrees(euler.z)
                        prx, pry, prz = state["prev_rot"]
                        rx -= round((rx - prx) / 360.0) * 360.0
                        ry -= round((ry - pry) / 360.0) * 360.0
                        rz -= round((rz - prz) / 360.0) * 360.0
                        state["prev_rot"] = (rx, ry, rz)
                    
                        if state["can_x"]: cmds.setAttr(f"{ctl}.rx", rx)
                        if state["can_y"]: cmds.setAttr(f"{ctl}.ry", ry)
                        if state["can_z"]: cmds.setAttr(f"{ctl}.rz", rz)

                    if is_record_pass and should_key:
                        k_args = {"time": (f, f)}
                        if target_layer: k_args["animLayer"] = target_layer
                        if state["can_x"]: cmds.setKeyframe(f"{ctl}.rx", **k_args)
                        if state["can_y"]: cmds.setKeyframe(f"{ctl}.ry", **k_args)
                        if state["can_z"]: cmds.setKeyframe(f"{ctl}.rz", **k_args)

        baked_curves = []
        if target_layer and cmds.objExists(target_layer):
            baked_curves = cmds.animLayer(target_layer, query=True, animCurves=True) or []
        else:
            for ctl in flat_controls:
                for axis in ["rx", "ry", "rz"]:
                    plug = f"{ctl}.{axis}"
                    if cmds.objExists(plug):
                        crvs = cmds.keyframe(plug, q=True, name=True) or []
                        for c in crvs:
                            if c not in baked_curves:
                                baked_curves.append(c)

        if baked_curves:
            cmds.filterCurve(baked_curves, filter="euler")
            cmds.keyTangent(baked_curves, edit=True, time=(start, end), inTangentType="auto", outTangentType="auto")

        if params.get("do_smooth", False) and bake_target and baked_curves:
            for crv in baked_curves:
                k_times = cmds.keyframe(crv, query=True, time=(start, end), timeChange=True) or []
                k_vals = cmds.keyframe(crv, query=True, time=(start, end), valueChange=True) or []
                if len(k_times) >= 3 and len(k_times) == len(k_vals):
                    ctl_Match = None
                    for ctl in flat_controls:
                        if crv.startswith(ctl.split("|")[-1].split(":")[-1]):
                            ctl_Match = ctl
                            break
                    new_vals = list(k_vals)
                    for idx in range(1, len(k_times) - 1):
                        f_int = int(round(k_times[idx]))
                        if respect_keys and ctl_Match and anim_cache.get(ctl_Match, {}).get(f_int, {}).get("is_key", False):
                            continue
                        sw = 0.35 * smooth_ratio; new_vals[idx] = (sw * k_vals[idx - 1]) + ((1.0 - (2.0 * sw)) * k_vals[idx]) + (sw * k_vals[idx + 1])
                    for idx in range(1, len(k_times) - 1):
                        t_val = k_times[idx]
                        cmds.keyframe(crv, edit=True, time=(t_val, t_val), valueChange=new_vals[idx])
                    cmds.keyTangent(crv, edit=True, time=(start, end), inTangentType="auto", outTangentType="auto")

        cmds.currentTime(orig_time)
        if current_eval != "off": cmds.evaluationManager(mode=current_eval)
        if auto_key_state: cmds.autoKeyframe(state=True)
        cmds.refresh(suspend=False)
        cmds.refresh(force=True)
        
        cmds.undoInfo(closeChunk=True)

class CollapsibleSection(QtWidgets.QWidget):
    def __init__(self, title, accent="#6366F1", expanded=True, parent=None):
        super(CollapsibleSection, self).__init__(parent)
        self._title = title
        self._accent = accent

        main_lay = QtWidgets.QVBoxLayout(self)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        self.btn_header = QtWidgets.QPushButton()
        self.btn_header.setCheckable(True)
        self.btn_header.setChecked(expanded)
        self.btn_header.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_header.setFixedHeight(44)

        self.content = QtWidgets.QWidget()
        self.content.setObjectName("SectionBody")
        self.body_layout = QtWidgets.QVBoxLayout(self.content)
        self.body_layout.setContentsMargins(12, 10, 12, 12)
        self.body_layout.setSpacing(8)
        self.content.setVisible(expanded)

        self.btn_header.toggled.connect(self._on_toggled)
        self._update_header_style(expanded)

        main_lay.addWidget(self.btn_header)
        main_lay.addWidget(self.content)

    def _update_header_style(self, expanded):
        arrow = "▼" if expanded else "▶"
        self.btn_header.setText(f"  {arrow}   {self._title}")
        btm_rad = "0px" if expanded else "7px"
        self.btn_header.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1D2432, stop:1 #151B26);
                border: 1px solid #2A3446;
                border-left: 4px solid {self._accent};
                border-top-left-radius: 7px;
                border-top-right-radius: 7px;
                border-bottom-left-radius: {btm_rad};
                border-bottom-right-radius: {btm_rad};
                color: #F1F5F9;
                font-weight: bold;
                font-size: 16px;
                text-align: left;
                padding-left: 6px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #252F42, stop:1 #1B2230);
                border-color: {self._accent};
            }}
        """)
        self.content.setStyleSheet(f"""
            QWidget#SectionBody {{
                background-color: #141923;
                border: 1px solid #263042;
                border-top: none;
                border-left: 2px solid {self._accent};
                border-bottom-left-radius: 7px;
                border-bottom-right-radius: 7px;
            }}
        """)

    def _on_toggled(self, expanded):
        self.content.setVisible(expanded)
        self._update_header_style(expanded)


class OverlapWindow(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(OverlapWindow, self).__init__(parent)
        self.setWindowTitle("✨ ARTools — Auto-Overlap Physics Studio")
        self.setWindowFlags(
            QtCore.Qt.Window
            | QtCore.Qt.WindowTitleHint
            | QtCore.Qt.WindowMinimizeButtonHint
            | QtCore.Qt.WindowCloseButtonHint
        )
        self.setMinimumWidth(620)
        self.solver = OverlapPhysicsSolver()
        self.build_ui()
        self.apply_styles()

    def build_ui(self):
        outer_layout = QtWidgets.QVBoxLayout(self)
        outer_layout.setContentsMargins(10, 10, 10, 10)
        outer_layout.setSpacing(8)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll_content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(scroll_content)
        layout.setContentsMargins(4, 4, 8, 4)
        layout.setSpacing(10)
        scroll.setWidget(scroll_content)
        outer_layout.addWidget(scroll, 1)

        # --- 0. TARGET CONTROLS ---
        grp_targets = CollapsibleSection("Target Chains", accent="#38BDF8", expanded=True)
        lay_targets = grp_targets.body_layout
        
        self.list_targets = QtWidgets.QListWidget()
        self.list_targets.setMinimumHeight(120)
        self.list_targets.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list_targets.customContextMenuRequested.connect(self._show_target_menu)
        lay_targets.addWidget(self.list_targets)
        
        row_tgt_btns = QtWidgets.QHBoxLayout()
        btn_add_tgt = QtWidgets.QPushButton("＋ Add Selected")
        btn_add_tgt.clicked.connect(self._add_target)
        btn_rem_tgt = QtWidgets.QPushButton("－ Remove")
        btn_rem_tgt.clicked.connect(self._remove_target)
        btn_clr_tgt = QtWidgets.QPushButton("✕ Clear")
        btn_clr_tgt.clicked.connect(self.list_targets.clear)
        
        row_tgt_btns.addWidget(btn_add_tgt)
        row_tgt_btns.addWidget(btn_rem_tgt)
        row_tgt_btns.addWidget(btn_clr_tgt)
        lay_targets.addLayout(row_tgt_btns)
        layout.addWidget(grp_targets)

        # --- 0B. DEDICATED MATERIAL ENGINE & SUB-SECTIONS ---
        grp_presets = CollapsibleSection("1. Material Engine & Profile", accent="#A855F7", expanded=True)
        lay_presets = grp_presets.body_layout

        self.chk_use_physics = QtWidgets.QCheckBox("Enable Material Physics Engine (Turn OFF for Pure Air / Wave Mode)")
        self.chk_use_physics.setChecked(True)
        self.chk_use_physics.setToolTip(
            "When ON: Full material spring, weight, gravity, and inertia solver runs.\n"
            "When OFF: Bypasses material physics so you can drive controls purely with Air Engine, Wave Engine, and Animatable Intensity."
        )
        self.chk_use_physics.toggled.connect(self._on_physics_toggled)
        lay_presets.addWidget(self.chk_use_physics)

        self.wid_mat_engine = QtWidgets.QWidget()
        lay_mat_engine = QtWidgets.QVBoxLayout(self.wid_mat_engine)
        lay_mat_engine.setContentsMargins(0, 0, 0, 0)

        row_cat = QtWidgets.QHBoxLayout()
        lbl_cat = QtWidgets.QLabel("Material Engine:")
        lbl_cat.setFixedWidth(165)
        self.combo_category = QtWidgets.QComboBox()
        self.combo_category.addItems(list(OverlapPhysicsSolver.MATERIAL_DB.keys()))
        self.combo_category.setToolTip("Selects a dedicated physics solver tailored to the chosen material class.")
        row_cat.addWidget(lbl_cat)
        row_cat.addWidget(self.combo_category, 1)
        lay_mat_engine.addLayout(row_cat)

        self.wid_sections = QtWidgets.QWidget()
        self.grid_sections = QtWidgets.QGridLayout(self.wid_sections)
        self.grid_sections.setContentsMargins(0, 4, 0, 0)
        self.grid_sections.setSpacing(5)
        self.section_group = QtWidgets.QButtonGroup(self)
        self.section_group.setExclusive(True)
        lay_mat_engine.addWidget(self.wid_sections)
        lay_presets.addWidget(self.wid_mat_engine)
        layout.addWidget(grp_presets)

        # --- 1. SLIDERS (CONTEXT-AWARE MATERIAL PARAMETERS) ---
        grp_phys = CollapsibleSection("2. Material Properties & Animatable Intensity", accent="#EC4899", expanded=True)
        lay_phys = grp_phys.body_layout

        row_int = QtWidgets.QHBoxLayout()
        lbl_int = QtWidgets.QLabel("Intensity (%)")
        lbl_int.setFixedWidth(165)
        lbl_int.setStyleSheet("color: #FDE047; font-weight: bold;")
        self.sl_intensity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.sl_intensity.setProperty("theme", "gold")
        self.sl_intensity.setFixedHeight(28)
        self.sl_intensity.setRange(0, 150)
        self.sl_intensity.setValue(100)
        self.val_intensity = QtWidgets.QLabel("100")
        self.val_intensity.setObjectName("ValueBadge")
        self.val_intensity.setAlignment(QtCore.Qt.AlignCenter)
        self.val_intensity.setFixedWidth(54)
        self.sl_intensity.valueChanged.connect(self._on_intensity_slider_changed)

        self.btn_key_int = QtWidgets.QPushButton("🔑 Key")
        self.btn_key_int.setFixedWidth(80)
        self.btn_key_int.setToolTip("Set a keyframe on ARTools_Sim_Controller.overlapIntensity at the current frame.")
        self.btn_key_int.clicked.connect(self._key_intensity)

        self.btn_graph_int = QtWidgets.QPushButton("Select")
        self.btn_graph_int.setFixedWidth(104)
        self.btn_graph_int.setToolTip("Select ARTools_Sim_Controller and open Maya's Graph Editor to edit the Intensity curve.")
        self.btn_graph_int.clicked.connect(self._open_intensity_graph)

        int_tip = "Master envelope (0–150%). Click 'Key' to animate Intensity over time and 'Graph' to sculpt its curve in Maya's Graph Editor!"
        lbl_int.setToolTip(int_tip)
        self.sl_intensity.setToolTip(int_tip)
        row_int.addWidget(lbl_int)
        row_int.addWidget(self.sl_intensity, 1)
        row_int.addWidget(self.val_intensity)
        row_int.addWidget(self.btn_key_int)
        row_int.addWidget(self.btn_graph_int)
        lay_phys.addLayout(row_int)

        self.btn_pro_mode = QtWidgets.QPushButton("⚙️ Fine-Tune Material Properties")
        self.btn_pro_mode.setCheckable(True)
        self.btn_pro_mode.setToolTip("Show or hide individual material and universal physics sliders.")
        self.btn_pro_mode.toggled.connect(self._toggle_pro_mode)
        lay_phys.addWidget(self.btn_pro_mode)

        self.wid_pro_sliders = QtWidgets.QWidget()
        lay_pro = QtWidgets.QVBoxLayout(self.wid_pro_sliders)
        lay_pro.setContentsMargins(0, 4, 0, 0)

        self.sl_mass, self.val_mass, self.lbl_mass = self._add_dynamic_slider_row(
            lay_pro, "Weight (Mass)", 1, 100, 25,
            "Controls how heavy the material feels and how strongly it whips when the character starts or stops.", "cyan"
        )
        self.sl_drag, self.val_drag, self.lbl_drag = self._add_dynamic_slider_row(
            lay_pro, "Friction (Drag)", 1, 99, 75,
            "Controls air/internal resistance and how smoothly vibrations settle down.", "cyan"
        )
        self.sl_grav, self.val_grav, self.lbl_grav = self._add_dynamic_slider_row(
            lay_pro, "Gravity", -100, 100, 20,
            "Pulls the material downward toward the floor (positive) or floats it upward (negative).", "cyan"
        )
        self.sl_smooth, self.val_smooth, self.lbl_smooth = self._add_dynamic_slider_row(
            lay_pro, "Smooth", 0, 100, 70,
            "Controls curve polishing and micro-jitter removal on the final motion.", "cyan"
        )

        self.sl_spec1, self.val_spec1, self.lbl_spec1 = self._add_dynamic_slider_row(
            lay_pro, "Air Catch", 0, 100, 80, "", "purple"
        )
        self.sl_spec2, self.val_spec2, self.lbl_spec2 = self._add_dynamic_slider_row(
            lay_pro, "Fold Stiffness", 0, 100, 20, "", "purple"
        )
        self.sl_spec3, self.val_spec3, self.lbl_spec3 = self._add_dynamic_slider_row(
            lay_pro, "Hem Flutter", 0, 100, 40, "", "purple"
        )

        self.wid_pro_sliders.setVisible(False)
        lay_phys.addWidget(self.wid_pro_sliders)
        layout.addWidget(grp_phys)

        # --- 1B. TIP PAYLOAD (TIED OBJECT) & HAIR TIP STABILIZER ---
        grp_payload = CollapsibleSection("3. Tip Control & Tied Payload (Ornaments / Weapons)", accent="#F97316", expanded=False)
        lay_payload = grp_payload.body_layout

        row_pay_top = QtWidgets.QHBoxLayout()
        lbl_pay = QtWidgets.QLabel("Tied Object:")
        lbl_pay.setFixedWidth(165)
        self.combo_payload = QtWidgets.QComboBox()
        self.combo_payload.addItems(list(OverlapPhysicsSolver.PAYLOAD_PRESETS.keys()))
        self.combo_payload.setToolTip("Select if something is tied to the end of the hair, rope, or chain (bead, clasp, bell, weapon, lantern).")
        self.combo_payload.currentTextChanged.connect(self._on_payload_preset_changed)
        row_pay_top.addWidget(lbl_pay)
        row_pay_top.addWidget(self.combo_payload, 1)
        lay_payload.addLayout(row_pay_top)

        self.sl_tip_tamer, self.val_tip_tamer = self._add_slider_row(
            lay_payload, "Tip Tamer", 0, 100, 65,
            "Prevents hair and tail tips from flailing or flipping wildly during fast turns (0 = raw loose tip, 100 = tight angular cone control).", "coral"
        )
        self.sl_pay_weight, self.val_pay_weight = self._add_slider_row(
            lay_payload, "Payload Weight", 0, 100, 0,
            "Weight of an object tied to the chain tip. Pulls upper strands taut and gives the tip heavy pendulum momentum.", "coral"
        )
        self.sl_pay_lock, self.val_pay_lock = self._add_slider_row(
            lay_payload, "Tip Rigidity", 0, 100, 0,
            "Keeps the final tip control rigid when it represents a solid ornament, weapon, or lantern.", "coral"
        )
        layout.addWidget(grp_payload)

        # --- 2A. AIR ENGINE (WIND TURBULENCE) ---
        grp_wind = CollapsibleSection("4. Air Engine (Directional Wind)", accent="#06B6D4", expanded=False)
        lay_wind = QtWidgets.QHBoxLayout()
        self.chk_wind = QtWidgets.QCheckBox("Enable Air")
        self.chk_wind.setToolTip("Pushes the chain in a world X/Y/Z direction with organic gust turbulence.")
        lay_wind.addWidget(self.chk_wind)

        self.sp_wx = QtWidgets.QDoubleSpinBox(); self.sp_wx.setRange(-100, 100); self.sp_wx.setValue(1.0)
        self.sp_wy = QtWidgets.QDoubleSpinBox(); self.sp_wy.setRange(-100, 100); self.sp_wy.setValue(0.0)
        self.sp_wz = QtWidgets.QDoubleSpinBox(); self.sp_wz.setRange(-100, 100); self.sp_wz.setValue(0.0)

        lay_wind.addWidget(QtWidgets.QLabel("X:")); lay_wind.addWidget(self.sp_wx)
        lay_wind.addWidget(QtWidgets.QLabel("Y:")); lay_wind.addWidget(self.sp_wy)
        lay_wind.addWidget(QtWidgets.QLabel("Z:")); lay_wind.addWidget(self.sp_wz)
        grp_wind.body_layout.addLayout(lay_wind)
        layout.addWidget(grp_wind)

        # --- 2B. WAVE ENGINE (HARMONIC S-CURVE RIPPLE) ---
        grp_wave = CollapsibleSection("5. Wave Engine (Harmonic Ripple)", accent="#3B82F6", expanded=False)
        lay_wave = grp_wave.body_layout

        row_wave_top = QtWidgets.QHBoxLayout()
        self.chk_wave = QtWidgets.QCheckBox("Enable Wave")
        self.chk_wave.setToolTip("Generates a continuous traveling S-curve wave down the chain (ideal for flags, tails, capes, underwater hair, and idle breathing).")
        self.combo_wave_preset = QtWidgets.QComboBox()
        self.combo_wave_preset.addItems(list(OverlapPhysicsSolver.WAVE_PRESETS.keys()))
        self.combo_wave_preset.setToolTip("Quick-set wave rhythm and ripple size.")
        self.combo_wave_preset.currentTextChanged.connect(self._on_wave_preset_changed)
        row_wave_top.addWidget(self.chk_wave)
        row_wave_top.addWidget(QtWidgets.QLabel("Style:"))
        row_wave_top.addWidget(self.combo_wave_preset, 1)
        lay_wave.addLayout(row_wave_top)

        self.sl_wave_spd, self.val_wave_spd = self._add_slider_row(
            lay_wave, "Wave Speed", 1, 100, 35,
            "How fast the traveling S-wave cycles over time.", "sky"
        )
        self.sl_wave_amp, self.val_wave_amp = self._add_slider_row(
            lay_wave, "Wave Height", 0, 100, 25,
            "How wide the wave ripples from side to side.", "sky"
        )
        self.sl_wave_len, self.val_wave_len = self._add_slider_row(
            lay_wave, "Wavelength", 1, 100, 50,
            "Controls phase offset from root to tip (Low = gentle single arc, High = tight S-curve ripples).", "sky"
        )
        layout.addWidget(grp_wave)

        # --- 3. COLLIDERS ---
        grp_col = CollapsibleSection("6. Proxy Colliders & Floor", accent="#10B981", expanded=False)
        lay_col = grp_col.body_layout
        self.list_colliders = QtWidgets.QListWidget()
        self.list_colliders.setMinimumHeight(90)
        lay_col.addWidget(self.list_colliders)
        
        row_thick = QtWidgets.QHBoxLayout()
        lbl_thick = QtWidgets.QLabel("Radius (Padding)")
        lbl_thick.setFixedWidth(165)
        self.sp_thick = QtWidgets.QDoubleSpinBox()
        self.sp_thick.setDecimals(3)
        self.sp_thick.setRange(0.0, 1000.0)
        self.sp_thick.setSingleStep(0.05)
        self.sp_thick.setValue(0.1)
        thick_tip = "Invisible thickness around collider meshes and floor, in scene units (e.g. 0.2). 0 = no padding."
        lbl_thick.setToolTip(thick_tip)
        self.sp_thick.setToolTip(thick_tip)
        row_thick.addWidget(lbl_thick)
        row_thick.addWidget(self.sp_thick, 1)
        lay_col.addLayout(row_thick)

        self.sl_frict, self.val_frict = self._add_slider_row(
            lay_col, "Surface Friction", 0, 100, 30,
            "Controls how much the chain slows down when sliding across a collider or floor (0 = slippery ice, 100 = sticky).", "emerald"
        )
        self.sl_bounce, self.val_bounce = self._add_slider_row(
            lay_col, "Bounce", 0, 100, 0,
            "Controls how much the chain rebounds when hitting a collider or floor at high speed.", "emerald"
        )
        
        row_floor = QtWidgets.QHBoxLayout()
        self.chk_floor = QtWidgets.QCheckBox("Virtual Floor Plane")
        self.chk_floor.setToolTip("Prevents the chain from dropping below a ground height without needing a floor mesh.")
        self.sp_floor = QtWidgets.QDoubleSpinBox()
        self.sp_floor.setRange(-10000.0, 10000.0)
        self.sp_floor.setValue(0.0)
        self.sp_floor.setToolTip("World height (Y or Z depending on scene up-axis) of the virtual ground plane.")
        row_floor.addWidget(self.chk_floor)
        row_floor.addWidget(QtWidgets.QLabel("Height:"))
        row_floor.addWidget(self.sp_floor)
        lay_col.addLayout(row_floor)
        
        btn_add_col = QtWidgets.QPushButton("＋ Add Selected")
        btn_add_col.clicked.connect(self._add_colliders)
        btn_rem_col = QtWidgets.QPushButton("－ Remove")
        btn_rem_col.clicked.connect(self._remove_collider)
        btn_clr_col = QtWidgets.QPushButton("✕ Clear")
        btn_clr_col.clicked.connect(self.list_colliders.clear)
        
        row_col_btns = QtWidgets.QHBoxLayout()
        row_col_btns.addWidget(btn_add_col)
        row_col_btns.addWidget(btn_rem_col)
        row_col_btns.addWidget(btn_clr_col)
        lay_col.addLayout(row_col_btns)
        layout.addWidget(grp_col)

        # --- 4. BAKE SETTINGS ---
        grp_bake = CollapsibleSection("7. Bake & Cycle Settings", accent="#F59E0B", expanded=True)
        lay_bake = grp_bake.body_layout

        self.chk_smart_settle = QtWidgets.QCheckBox("Smart Settle AI (Auto-calm swimming when character holds)")
        self.chk_smart_settle.setChecked(True)
        self.chk_smart_settle.setToolTip("Automatically damps leftover drifting when the character's body stops moving for 3+ frames.")
        lay_bake.addWidget(self.chk_smart_settle)
        
        self.chk_loop = QtWidgets.QCheckBox("Seamless Cycle (Loop Mode for Walk/Run/Idle)")
        self.chk_loop.setToolTip("Runs a pre-roll warmup pass across the timeline so the last frame loops seamlessly into the first frame.")
        lay_bake.addWidget(self.chk_loop)
        
        self.chk_respect_keys = QtWidgets.QCheckBox("Magnetic Poses (Flow seamlessly into existing keys)")
        self.chk_respect_keys.setChecked(True)
        self.chk_respect_keys.setToolTip("Gradually guides the simulation back into your hand-keyed poses so story keys are preserved.")
        lay_bake.addWidget(self.chk_respect_keys)
        
        self.chk_smooth = QtWidgets.QCheckBox("Post-Bake Smoothing (Euler + Butterworth)")
        self.chk_smooth.setChecked(True)
        self.chk_smooth.setToolTip("Applies Euler gimbal filtering and Butterworth curve smoothing after baking.")
        lay_bake.addWidget(self.chk_smooth)
        
        row_bake = QtWidgets.QHBoxLayout()
        self.combo_target = QtWidgets.QComboBox()
        self.combo_target.addItems(["Current AnimLayer", "New AnimLayer", "Base Animation"])
        self.combo_step = QtWidgets.QComboBox()
        self.combo_step.addItems(["Default (1s)", "2s", "4s"])
        row_bake.addWidget(QtWidgets.QLabel("Target:"))
        row_bake.addWidget(self.combo_target, 1)
        row_bake.addWidget(QtWidgets.QLabel("Step:"))
        row_bake.addWidget(self.combo_step)
        lay_bake.addLayout(row_bake)
        layout.addWidget(grp_bake)
        layout.addStretch(1)

        # --- 5. ACTION BUTTONS ---
        self.prog_bar = QtWidgets.QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setTextVisible(True)
        self.prog_bar.setFormat("Ready")
        self.prog_bar.setFixedHeight(26)
        outer_layout.addWidget(self.prog_bar)

        row_actions = QtWidgets.QHBoxLayout()
        self.btn_preview = QtWidgets.QPushButton("▶ PREVIEW")
        self.btn_preview.setObjectName("PreviewBtn")
        self.btn_preview.clicked.connect(self.on_preview)
        
        self.btn_bake = QtWidgets.QPushButton("⚡ BAKE")
        self.btn_bake.setObjectName("ActionBtn")
        self.btn_bake.clicked.connect(self.on_bake)
        
        self.btn_clear = QtWidgets.QPushButton("✕ CLEAR")
        self.btn_clear.setObjectName("DangerBtn")
        self.btn_clear.clicked.connect(self.on_clear)

        row_actions.addWidget(self.btn_preview)
        row_actions.addWidget(self.btn_bake)
        row_actions.addWidget(self.btn_clear)
        outer_layout.addLayout(row_actions)

        # --- 6. PRESET MANAGEMENT (SAVE/LOAD STATE) ---
        row_presets_io = QtWidgets.QHBoxLayout()
        btn_save_preset = QtWidgets.QPushButton("💾 Save Preset")
        btn_load_preset = QtWidgets.QPushButton("📂 Load Preset")
        
        btn_save_preset.clicked.connect(self._save_preset)
        btn_load_preset.clicked.connect(self._load_preset)
        
        row_presets_io.addWidget(btn_save_preset)
        row_presets_io.addWidget(btn_load_preset)
        outer_layout.addLayout(row_presets_io)

        self.combo_category.currentTextChanged.connect(self._on_category_changed)
        self._on_category_changed(self.combo_category.currentText())

    def _on_physics_toggled(self, checked):
        self.wid_mat_engine.setEnabled(checked)
        self.btn_pro_mode.setEnabled(checked)
        if not checked:
            self.wid_pro_sliders.setVisible(False)
        elif self.btn_pro_mode.isChecked():
            self.wid_pro_sliders.setVisible(True)

    def _on_payload_preset_changed(self, preset_name):
        vals = OverlapPhysicsSolver.PAYLOAD_PRESETS.get(preset_name)
        if vals:
            self.sl_pay_weight.setValue(vals[0])
            self.sl_pay_lock.setValue(vals[1])
            self.sl_tip_tamer.setValue(vals[2])

    def _ensure_sim_controller(self):
        node = OverlapPhysicsSolver.SIM_CTRL_NODE
        if not cmds.objExists(node):
            node = cmds.createNode("network", name=node)
        if not cmds.attributeQuery("overlapIntensity", node=node, exists=True):
            cmds.addAttr(node, longName="overlapIntensity", attributeType="double", min=0.0, max=150.0, defaultValue=100.0, keyable=True)
        return f"{node}.overlapIntensity"

    def _on_intensity_slider_changed(self, val):
        self.val_intensity.setText(str(val))
        node = OverlapPhysicsSolver.SIM_CTRL_NODE
        plug = f"{node}.overlapIntensity"
        if cmds.objExists(plug):
            cmds.setAttr(plug, float(val))

    def _key_intensity(self):
        plug = self._ensure_sim_controller()
        val = float(self.sl_intensity.value())
        cmds.setAttr(plug, val)
        cmds.setKeyframe(plug, value=val)
        self.val_intensity.setStyleSheet("color: #FF6B6B; font-weight: bold;")
        cmds.inViewMessage(amg=f"Keyed Overlap Intensity = {int(val)}% at Frame {int(cmds.currentTime(q=True))}", pos="midCenter", fade=True)

    def _open_intensity_graph(self):
        plug = self._ensure_sim_controller()
        node = OverlapPhysicsSolver.SIM_CTRL_NODE
        if not cmds.keyframe(plug, q=True, keyframeCount=True):
            self._key_intensity()
        cmds.select(node, replace=True)
        cmds.GraphEditor()
        cmds.inViewMessage(amg="Selected 'ARTools_Sim_Controller' in Graph Editor (overlapIntensity)", pos="midCenter", fade=True)

    def _toggle_pro_mode(self, checked):
        self.wid_pro_sliders.setVisible(checked)
        self.btn_pro_mode.setText("✨ Hide Material Sliders (Quick Mode)" if checked else "⚙️ Fine-Tune Material Properties")

    def _add_dynamic_slider_row(self, parent_layout, name, min_val, max_val, default, tooltip="", theme="cyan"):
        row = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel(name)
        lbl.setFixedWidth(165)
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setProperty("theme", theme)
        slider.setFixedHeight(28)
        slider.setRange(min_val, max_val)
        slider.setValue(default)
        val_lbl = QtWidgets.QLabel(str(default))
        val_lbl.setObjectName("ValueBadge")
        val_lbl.setAlignment(QtCore.Qt.AlignCenter)
        val_lbl.setFixedWidth(54)
        if tooltip:
            lbl.setToolTip(tooltip)
            slider.setToolTip(tooltip)
            val_lbl.setToolTip(tooltip)
        slider.valueChanged.connect(lambda v, l=val_lbl: l.setText(str(v)))
        row.addWidget(lbl)
        row.addWidget(slider)
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)
        return slider, val_lbl, lbl

    def _on_category_changed(self, category):
        cat_data = OverlapPhysicsSolver.MATERIAL_DB.get(category)
        if not cat_data:
            return

        labels = cat_data["labels"]
        tips = cat_data["tips"]
        for lbl_w, sl_w, val_w, text, tip in (
            (self.lbl_spec1, self.sl_spec1, self.val_spec1, labels[0], tips[0]),
            (self.lbl_spec2, self.sl_spec2, self.val_spec2, labels[1], tips[1]),
            (self.lbl_spec3, self.sl_spec3, self.val_spec3, labels[2], tips[2]),
        ):
            lbl_w.setText(text)
            lbl_w.setToolTip(tip)
            sl_w.setToolTip(tip)
            val_w.setToolTip(tip)

        for btn in self.section_group.buttons():
            self.section_group.removeButton(btn)
            btn.deleteLater()

        sections = list(cat_data["sections"].keys())
        for idx, sec_name in enumerate(sections):
            btn = QtWidgets.QPushButton(sec_name)
            btn.setCheckable(True)
            btn.setStyleSheet("""
                QPushButton { background: #1B2230; border: 1px solid #2E3A4E; border-radius: 6px; padding: 5px; color: #CBD5E1; font-weight: 600; }
                QPushButton:hover { background: #252F42; border-color: #8B5CF6; color: #FFFFFF; }
                QPushButton:checked {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #EC4899);
                    border: 1px solid #F472B6; color: #FFFFFF; font-weight: bold;
                }
            """)
            btn.clicked.connect(lambda checked=False, c=category, s=sec_name: self._apply_section_profile(c, s))
            self.section_group.addButton(btn)
            self.grid_sections.addWidget(btn, idx // 4, idx % 4)
            if idx == 0:
                btn.setChecked(True)
                self._apply_section_profile(category, sec_name)

    def _apply_section_profile(self, category, section_name):
        cat_data = OverlapPhysicsSolver.MATERIAL_DB.get(category, {})
        vals = cat_data.get("sections", {}).get(section_name)
        if not vals:
            return
        weight, drag, grav, smooth, s1, s2, s3 = vals
        self.sl_mass.setValue(weight)
        self.sl_drag.setValue(drag)
        self.sl_grav.setValue(grav)
        self.sl_smooth.setValue(smooth)
        self.sl_spec1.setValue(s1)
        self.sl_spec2.setValue(s2)
        self.sl_spec3.setValue(s3)
        if hasattr(self, "chk_smooth"):
            self.chk_smooth.setChecked(smooth > 0)

    def _on_wave_preset_changed(self, preset_name):
        vals = OverlapPhysicsSolver.WAVE_PRESETS.get(preset_name)
        if vals and preset_name != "Custom":
            self.sl_wave_spd.setValue(vals[0])
            self.sl_wave_amp.setValue(vals[1])
            self.sl_wave_len.setValue(vals[2])
            self.chk_wave.setChecked(True)
    
    def _add_slider_row(self, parent_layout, name, min_val, max_val, default, tooltip="", theme="cyan"):
        row = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel(name)
        lbl.setFixedWidth(165)
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setProperty("theme", theme)
        slider.setFixedHeight(28)
        slider.setRange(min_val, max_val)
        slider.setValue(default)
        val_lbl = QtWidgets.QLabel(str(default))
        val_lbl.setObjectName("ValueBadge")
        val_lbl.setAlignment(QtCore.Qt.AlignCenter)
        val_lbl.setFixedWidth(54)
        if tooltip:
            lbl.setToolTip(tooltip)
            slider.setToolTip(tooltip)
            val_lbl.setToolTip(tooltip)
        
        slider.valueChanged.connect(lambda v, l=val_lbl: l.setText(str(v)))
        row.addWidget(lbl)
        row.addWidget(slider)
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)
        return slider, val_lbl

    def apply_styles(self):
        self.setStyleSheet("""
            QDialog, QScrollArea { background-color: #0E131B; color: #E2E8F0; }
            QWidget { color: #E2E8F0; font-size: 16px; }
            QToolTip {
                background-color: #0F172A; color: #F8FAFC;
                border: 1px solid #38BDF8; padding: 7px; border-radius: 6px;
            }
            QLabel#ValueBadge {
                background-color: #1E293B; color: #F8FAFC;
                border: 1px solid #334155; border-radius: 5px;
                padding: 2px 4px; font-weight: bold;
            }
            /* LAVISH FULL-COLOR THICK SLIDERS WITH FLUSH ROUNDED-RECTANGLE HANDLE */
            QSlider::groove:horizontal {
                background: #0B0F17;
                border: 1px solid #263144;
                height: 20px;
                border-radius: 6px;
            }
            QSlider::add-page:horizontal {
                background: #0B0F17;
                border: 1px solid #263144;
                border-radius: 6px;
            }
            QSlider::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06B6D4, stop:0.5 #3B82F6, stop:1 #6366F1);
                border-radius: 6px;
            }
            QSlider[theme="gold"]::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F59E0B, stop:0.5 #EC4899, stop:1 #8B5CF6);
                border-radius: 6px;
            }
            QSlider[theme="purple"]::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366F1, stop:0.5 #A855F7, stop:1 #EC4899);
                border-radius: 6px;
            }
            QSlider[theme="coral"]::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:0.5 #EF4444, stop:1 #EC4899);
                border-radius: 6px;
            }
            QSlider[theme="sky"]::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:0.5 #38BDF8, stop:1 #818CF8);
                border-radius: 6px;
            }
            QSlider[theme="emerald"]::sub-page:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10B981, stop:0.5 #14B8A6, stop:1 #06B6D4);
                border-radius: 6px;
            }
            QSlider::handle:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #CBD5E1);
                border: 1px solid #0F172A;
                width: 30px;
                margin: 0px;
                border-radius: 5px;
            }
            QSlider::handle:horizontal:hover {
                background: #FFFFFF;
                border: 1px solid #38BDF8;
            }
            QComboBox, QDoubleSpinBox, QListWidget {
                background-color: #0B0F17; border: 1px solid #2A364B;
                border-radius: 5px; padding: 4px 6px; color: #F1F5F9;
            }
            QComboBox:hover, QDoubleSpinBox:hover { border-color: #38BDF8; }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #242F42, stop:1 #1A2232);
                border: 1px solid #334155; border-radius: 6px;
                padding: 6px 8px; color: #F8FAFC; font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2E3C54, stop:1 #222D40);
                border-color: #60A5FA;
            }
            QProgressBar {
                background: #0B0F17; border: 1px solid #2A364B; border-radius: 6px;
                text-align: center; color: #FFFFFF; font-weight: bold; font-size: 16px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06B6D4, stop:0.5 #8B5CF6, stop:1 #EC4899);
                border-radius: 5px;
            }
            #PreviewBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563EB, stop:1 #7C3AED);
                border: 1px solid #60A5FA; padding: 8px; font-size: 16px;
            }
            #PreviewBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #8B5CF6);
            }
            #ActionBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #0D9488);
                border: 1px solid #34D399; padding: 8px; font-size: 16px;
            }
            #ActionBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10B981, stop:1 #14B8A6);
            }
            #DangerBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E11D48, stop:1 #EA580C);
                border: 1px solid #FB7185; padding: 8px; font-size: 16px;
            }
            #DangerBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F43F5E, stop:1 #F97316);
            }
        """)

    def _show_target_menu(self, pos):
        item = self.list_targets.itemAt(pos)
        if item:
            menu = QtWidgets.QMenu(self)
            rename_action = menu.addAction("Rename Chain")
            action = menu.exec(self.list_targets.mapToGlobal(pos))
            if action == rename_action:
                widget = self.list_targets.itemWidget(item)
                new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename", "New Name:", text=widget.lbl.text())
                if ok and new_name:
                    widget.lbl.setText(new_name)

    def _add_target(self):
        sel = cmds.ls(sl=True, long=True) or []
        if not sel:
            cmds.warning("[ARTools] Please select controls to add a target chain.")
            return

        if len(sel) == 1:
            desc = cmds.listRelatives(sel[0], allDescendents=True, fullPath=True, type="transform") or []
            curve_children = []
            for d in desc:
                shapes = cmds.listRelatives(d, shapes=True, fullPath=True, type="nurbsCurve") or []
                if shapes:
                    curve_children.append(d)
            if curve_children:
                sel = [sel[0]] + curve_children

        sorted_sel = sorted(sel, key=lambda x: len(x.split("|")))
        chains = []
        for node in sorted_sel:
            placed = False
            for ch in chains:
                last_node = ch[-1]
                if node.startswith(last_node + "|"):
                    ch.append(node)
                    placed = True
                    break
            if not placed:
                chains.append([node])

        if len(chains) > 1 and all(len(ch) == 1 for ch in chains):
            chains = [sorted_sel]

        for ch in chains:
            short_controls = [cmds.ls(n)[0] for n in ch]
            name = f"Chain ({short_controls[0].split(':')[-1]})"
            
            item = QtWidgets.QListWidgetItem(self.list_targets)
            widget = TargetItemWidget(name)
            item.setSizeHint(widget.sizeHint())
            
            self.list_targets.addItem(item)
            self.list_targets.setItemWidget(item, widget)
            item.setData(QtCore.Qt.UserRole, short_controls)
        self._auto_calc_collider_radius()

    def _remove_target(self):
        for item in self.list_targets.selectedItems():
            self.list_targets.takeItem(self.list_targets.row(item))

    def _save_preset(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Global Preset", "", "JSON Files (*.json)")
        if path:
            chains_data = []
            for i in range(self.list_targets.count()):
                item = self.list_targets.item(i)
                widget = self.list_targets.itemWidget(item)
                chains_data.append({
                    "name": widget.lbl.text(),
                    "muted": widget.btn_mute.isChecked(),
                    "controls": item.data(QtCore.Qt.UserRole)
                })
                
            colliders_data = [self.list_colliders.item(i).text() for i in range(self.list_colliders.count())]
            
            checked_sec = self.section_group.checkedButton()
            params_data = {
                "use_physics": self.chk_use_physics.isChecked(),
                "smart_settle": self.chk_smart_settle.isChecked(),
                "category": self.combo_category.currentText(),
                "section": checked_sec.text() if checked_sec else "",
                "payload_preset": self.combo_payload.currentText(),
                "tip_tamer": self.sl_tip_tamer.value(),
                "payload_weight": self.sl_pay_weight.value(),
                "payload_lock": self.sl_pay_lock.value(),
                "drag": self.sl_drag.value(),
                "weight": self.sl_mass.value(),
                "gravity": self.sl_grav.value(),
                "smooth": self.sl_smooth.value(),
                "spec1": self.sl_spec1.value(),
                "spec2": self.sl_spec2.value(),
                "spec3": self.sl_spec3.value(),
                "intensity": self.sl_intensity.value(),
                "use_wind": self.chk_wind.isChecked(),
                "wind_x": self.sp_wx.value(),
                "wind_y": self.sp_wy.value(),
                "wind_z": self.sp_wz.value(),
                "use_wave": self.chk_wave.isChecked(),
                "wave_speed": self.sl_wave_spd.value(),
                "wave_amp": self.sl_wave_amp.value(),
                "wave_len": self.sl_wave_len.value(),
                "col_thick_units": self.sp_thick.value(),
                "col_frict": self.sl_frict.value(),
                "col_bounce": self.sl_bounce.value(),
                "use_floor": self.chk_floor.isChecked(),
                "floor_height": self.sp_floor.value(),
                "loop_sim": self.chk_loop.isChecked(),
                "respect_keys": self.chk_respect_keys.isChecked(),
                "do_smooth": self.chk_smooth.isChecked(),
                "bake_target": self.combo_target.currentIndex(),
                "bake_step": self.combo_step.currentIndex()
            }
            
            preset_data = {
                "chains": chains_data,
                "colliders": colliders_data,
                "params": params_data
            }
            
            with open(path, 'w') as f:
                json.dump(preset_data, f, indent=4)
            cmds.inViewMessage(amg=f"Global Preset saved to {os.path.basename(path)}", pos="midCenter", fade=True)

    def _load_preset(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Load Global Preset", "", "JSON Files (*.json)")
        if path and os.path.exists(path):
            with open(path, 'r') as f:
                data = json.load(f)
            
            self.list_targets.clear()
            self.list_colliders.clear()
            
            for chain_data in data.get("chains", []):
                item = QtWidgets.QListWidgetItem(self.list_targets)
                widget = TargetItemWidget(chain_data.get("name", "Chain"))
                if chain_data.get("muted", False):
                    widget.btn_mute.setChecked(True)
                    
                item.setSizeHint(widget.sizeHint())
                self.list_targets.addItem(item)
                self.list_targets.setItemWidget(item, widget)
                item.setData(QtCore.Qt.UserRole, chain_data.get("controls", []))
                
            self.list_colliders.addItems(data.get("colliders", []))
            
            params = data.get("params", {})
            if params:
                self.chk_use_physics.setChecked(params.get("use_physics", True))
                self.chk_smart_settle.setChecked(params.get("smart_settle", True))
                self.combo_payload.setCurrentText(params.get("payload_preset", "None (Free Tip)"))
                self.sl_tip_tamer.setValue(params.get("tip_tamer", 65))
                self.sl_pay_weight.setValue(params.get("payload_weight", 0))
                self.sl_pay_lock.setValue(params.get("payload_lock", 0))
                cat = params.get("category", "Cloth")
                self.combo_category.setCurrentText(cat)
                sec = params.get("section", "")
                if sec:
                    for btn in self.section_group.buttons():
                        if btn.text() == sec:
                            btn.setChecked(True)
                            break
                self.sl_drag.setValue(params.get("drag", 75))
                self.sl_mass.setValue(params.get("weight", params.get("mass", 25)))
                self.sl_grav.setValue(params.get("gravity", 0))
                self.sl_smooth.setValue(params.get("smooth", 70))
                self.sl_spec1.setValue(params.get("spec1", 50))
                self.sl_spec2.setValue(params.get("spec2", 50))
                self.sl_spec3.setValue(params.get("spec3", 50))
                self.sl_intensity.setValue(params.get("intensity", 100))
                
                self.chk_wind.setChecked(params.get("use_wind", False))
                self.sp_wx.setValue(params.get("wind_x", 1.0))
                self.sp_wy.setValue(params.get("wind_y", 0.0))
                self.sp_wz.setValue(params.get("wind_z", 0.0))
                self.chk_wave.setChecked(params.get("use_wave", False))
                self.sl_wave_spd.setValue(params.get("wave_speed", 35))
                self.sl_wave_amp.setValue(params.get("wave_amp", 25))
                self.sl_wave_len.setValue(params.get("wave_len", 50))
                
                thick_val = params.get("col_thick_units", params.get("col_thick", 1.0) / 10.0)
                self.sp_thick.setValue(float(thick_val))
                self.sl_frict.setValue(params.get("col_frict", 30))
                self.sl_bounce.setValue(params.get("col_bounce", 0))
                self.chk_floor.setChecked(params.get("use_floor", False))
                self.sp_floor.setValue(params.get("floor_height", 0.0))
                
                self.chk_loop.setChecked(params.get("loop_sim", False))
                self.chk_respect_keys.setChecked(params.get("respect_keys", True))
                self.chk_smooth.setChecked(params.get("do_smooth", True))
                
                self.combo_target.setCurrentIndex(params.get("bake_target", 0))
                self.combo_step.setCurrentIndex(params.get("bake_step", 0))
            
            cmds.inViewMessage(amg="Global Preset successfully loaded", pos="midCenter", fade=True)

    def _get_active_chains(self):
        chains = []
        for i in range(self.list_targets.count()):
            item = self.list_targets.item(i)
            widget = self.list_targets.itemWidget(item)
            if not widget.btn_mute.isChecked():
                chains.append(item.data(QtCore.Qt.UserRole))
        return chains

    def _get_params(self):
        cat = self.combo_category.currentText()
        engine_id = OverlapPhysicsSolver.MATERIAL_DB.get(cat, {}).get("engine_id", 0)
        return {
            "use_physics": self.chk_use_physics.isChecked(),
            "smart_settle": self.chk_smart_settle.isChecked(),
            "category": cat,
            "engine_id": engine_id,
            "tip_tamer": self.sl_tip_tamer.value(),
            "payload_weight": self.sl_pay_weight.value(),
            "payload_lock": self.sl_pay_lock.value(),
            "weight": self.sl_mass.value(),
            "drag": self.sl_drag.value(),
            "gravity": self.sl_grav.value(),
            "smooth": self.sl_smooth.value(),
            "spec1": self.sl_spec1.value(),
            "spec2": self.sl_spec2.value(),
            "spec3": self.sl_spec3.value(),
            "intensity": self.sl_intensity.value(),
            "use_wind": self.chk_wind.isChecked(),
            "wind_dir": [self.sp_wx.value(), self.sp_wy.value(), self.sp_wz.value()],
            "use_wave": self.chk_wave.isChecked(),
            "wave_speed": self.sl_wave_spd.value(),
            "wave_amp": self.sl_wave_amp.value(),
            "wave_len": self.sl_wave_len.value(),
            "col_thick": self.sp_thick.value(),
            "col_frict": self.sl_frict.value(),
            "col_bounce": self.sl_bounce.value() / 100.0,
            "use_floor": self.chk_floor.isChecked(),
            "floor_height": self.sp_floor.value(),
            "loop_sim": self.chk_loop.isChecked(),
            "respect_keys": self.chk_respect_keys.isChecked(),
            "do_smooth": self.chk_smooth.isChecked()
        }

    def _get_colliders(self):
        return [self.list_colliders.item(i).text() for i in range(self.list_colliders.count())]

    def _auto_calc_collider_radius(self):
        colliders = self._get_colliders()
        chains = self._get_active_chains()
        if not colliders or not chains:
            return

        col_sel = om.MSelectionList()
        fn_meshes = []
        for c in colliders:
            if cmds.objExists(c):
                shapes = cmds.listRelatives(c, allDescendents=True, fullPath=True, type="mesh") or []
                if cmds.nodeType(c) == "mesh":
                    shapes.append(cmds.ls(c, long=True)[0])
                for shape in shapes:
                    if not cmds.getAttr(f"{shape}.intermediateObject"):
                        col_sel.add(shape)
                        dag = col_sel.getDagPath(col_sel.length() - 1)
                        if dag.hasFn(om.MFn.kMesh):
                            fn_meshes.append(om.MFnMesh(dag))

        if not fn_meshes:
            return

        min_dist = 999999.0
        total_len = 0.0
        len_count = 0

        for chain in chains:
            valid_c = [c for c in chain if cmds.objExists(c)]
            for idx, ctl in enumerate(valid_c):
                p0 = om.MVector(cmds.xform(ctl, q=True, ws=True, t=True))
                sample_pts = [p0]
                if idx < len(valid_c) - 1:
                    p1 = om.MVector(cmds.xform(valid_c[idx + 1], q=True, ws=True, t=True))
                    seg_len = (p1 - p0).length()
                    if seg_len > 0.001:
                        total_len += seg_len
                        len_count += 1
                        sample_pts.append((p0 + p1) * 0.5)
                        sample_pts.append(p1)

                for sp in sample_pts:
                    mpt = om.MPoint(sp.x, sp.y, sp.z)
                    for fn_mesh in fn_meshes:
                        if fn_mesh.numPolygons > 0:
                            closest_pt, _ = fn_mesh.getClosestPoint(mpt, om.MSpace.kWorld)
                            d = (sp - om.MVector(closest_pt)).length()
                            if d < min_dist:
                                min_dist = d

        avg_len = (total_len / float(len_count)) if len_count > 0 else 5.0
        if min_dist < 999990.0:
            if min_dist <= avg_len * 1.2:
                target_rad = max(avg_len * 0.12, min_dist * 0.90)
            else:
                target_rad = avg_len * 0.25
            auto_radius = max(0.001, round(target_rad, 3))
            self.sp_thick.setValue(auto_radius)
            cmds.inViewMessage(
                amg=f"Auto Collider Radius set to {auto_radius} ({min_dist:.3f} units clearance)",
                pos="midCenter", fade=True
            )

    def _add_colliders(self):
        sel = cmds.ls(sl=True) or []
        existing = set(self._get_colliders())
        added = False
        for item in sel:
            if item not in existing:
                self.list_colliders.addItem(item)
                added = True
        if added:
            self._auto_calc_collider_radius()

    def _remove_collider(self):
        for item in self.list_colliders.selectedItems():
            self.list_colliders.takeItem(self.list_colliders.row(item))

    def _update_progress(self, current, total, status_text):
        pct = int((float(current) / float(max(1, total))) * 100.0)
        self.prog_bar.setValue(pct)
        self.prog_bar.setFormat(f"{pct}% — {status_text}")
        self.prog_bar.repaint()

    def on_preview(self):
        self._update_progress(0, 100, "Starting Preview...")
        self.solver.run_simulation(
            self._get_active_chains(), self._get_colliders(), self._get_params(),
            bake_target="Preview", progress_cb=self._update_progress
        )
        self._update_progress(100, 100, "Preview Ready")

    def on_bake(self):
        target = self.combo_target.currentText()
        step_text = self.combo_step.currentText()
        step = 2 if "2s" in step_text else 4 if "4s" in step_text else 1

        self._update_progress(0, 100, f"Baking to {target}...")
        self.solver.run_simulation(
            self._get_active_chains(), self._get_colliders(), self._get_params(),
            bake_target=target, step=step, progress_cb=self._update_progress
        )
        self._update_progress(100, 100, f"Baked to {target}")
        cmds.inViewMessage(amg=f"Physics Baked to {target}", pos="midCenter", fade=True)

    def on_clear(self):
        self._update_progress(0, 100, "Clearing Layers...")
        self.solver.clear_preview(clear_baked=True, progress_cb=self._update_progress)
        cmds.inViewMessage(amg="Preview & Baked Dynamics Layers Cleared", pos="midCenter", fade=True)

    def closeEvent(self, event):
        self.list_targets.clear()
        super(OverlapWindow, self).closeEvent(event)

def launch_overlap_engine(parent=None):
    win = OverlapWindow(parent)
    win.show()
    return win