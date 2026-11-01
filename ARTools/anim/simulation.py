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
        self.btn_mute.setFixedWidth(50)
        self.btn_mute.setStyleSheet("""
            QPushButton { background: #2A353D; border: 1px solid #3A454D; border-radius: 4px; padding: 4px; color: #FFF; }
            QPushButton:checked { background: #C5534A; color: white; border: 1px solid #A03A3A; }
        """)
        
        layout.addWidget(self.lbl)
        layout.addWidget(self.btn_mute)

class OverlapPhysicsSolver:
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

    def clear_preview(self, clear_baked=False):
        if cmds.objExists(self.preview_layer):
            cmds.delete(self.preview_layer)
        if clear_baked:
            if cmds.objExists("ARTools_Dynamics"):
                cmds.delete("ARTools_Dynamics")
            if self.last_baked_layer and cmds.objExists(self.last_baked_layer):
                cmds.delete(self.last_baked_layer)
            self.last_baked_layer = None

    def run_simulation(self, target_chains, colliders, params, bake_target=None, step=1):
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

        root_ratio = params.get("root_stiff", 55) / 100.0
        spring_ratio = params.get("spring", 45) / 100.0
        drag_ratio = params.get("drag", 65) / 100.0
        weight_ratio = params.get("weight", 35) / 100.0
        grav_ratio = params.get("gravity", 0.0) / 100.0
        
        intensity = params.get("intensity", 100) / 100.0
        loop_sim = params.get("loop_sim", False)
        use_floor = params.get("use_floor", False)
        floor_height = float(params.get("floor_height", 0.0))
        
        col_thick = params.get("col_thick", 1.5)
        col_bounce = params.get("col_bounce", 0.0)
        respect_keys = params.get("respect_keys", True)
        
        use_wind = params.get("use_wind", False)
        wind_dir = params.get("wind_dir", [1.0, 0.0, 0.0])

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
                
                omega = (0.18 + (0.62 * (spring_ratio ** 1.25))) / (1.0 + (0.55 * weight_ratio * (0.4 + 0.6 * depth_ratio)))
                sub_spring = omega * omega
                sub_damping = 1.0 - (0.04 + (0.42 * (drag_ratio ** 1.15)))
                wave_rate = 1.0 - (depth_ratio * (0.30 + (0.40 * weight_ratio)))
                chain_falloff = 1.0 - (root_ratio * 0.85 * (1.0 - (depth_ratio * 0.80)))
                
                states[ctl] = {
                    "sim_tip": child_pos,
                    "goal_tip": child_pos,
                    "prev_target": child_pos,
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
                shapes = cmds.listRelatives(c, shapes=True, fullPath=True, type="mesh") or []
                if cmds.nodeType(c) == "mesh": shapes.append(c)

                live_shapes = []
                for shape in shapes:
                    if not cmds.getAttr(f"{shape}.intermediateObject"):
                        live_shapes.append(shape)

                if live_shapes:
                    col_sel.add(live_shapes[0])
                    col_dags.append(col_sel.getDagPath(col_sel.length() - 1))

        auto_key_state = cmds.autoKeyframe(q=True, state=True)
        if auto_key_state: cmds.autoKeyframe(state=False)
        
        cmds.refresh(suspend=True)
        current_eval = cmds.evaluationManager(q=True, mode=True)[0]
        if current_eval != "off": cmds.evaluationManager(mode="off")
        
        base_frames = list(range(start, end + 1))
        sim_schedule = (base_frames[:-1] + base_frames) if (loop_sim and len(base_frames) > 1) else base_frames
        warmup_count = (len(base_frames) - 1) if (loop_sim and len(base_frames) > 1) else 0

        for step_idx, f in enumerate(sim_schedule):
            is_record_pass = (step_idx >= warmup_count)
            cmds.currentTime(f)
            raw_wx, raw_wy, raw_wz = self._apply_wind(f, wind_dir, 0.5) if use_wind else (0.0, 0.0, 0.0)

            for chain in target_chains:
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
                        state["sim_tip"] = target_tip
                        state["goal_tip"] = target_tip
                        state["prev_target"] = target_tip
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
                    sub_spring = float(state["sub_spring"])
                    sub_damping = float(state["sub_damping"])
                    wave_rate = float(state["wave_rate"])
                    grav_step = grav_ratio * abs(grav_ratio) * bone_len * 0.045
                    wind_scale = (bone_len * 0.025) if use_wind else 0.0
                    wx = raw_wx * wind_scale
                    wy = raw_wy * wind_scale
                    wz = raw_wz * wind_scale
                    max_vel = bone_len * 0.55
                    max_vel_sq = max_vel * max_vel
                    is_z_up = (up_axis == "z")

                    bx, by, bz = base_pos.x, base_pos.y, base_pos.z
                    tx, ty, tz = target_tip.x, target_tip.y, target_tip.z
                    px, py, pz = state["prev_target"].x, state["prev_target"].y, state["prev_target"].z
                    sx, sy, sz = state["sim_tip"].x, state["sim_tip"].y, state["sim_tip"].z
                    gx, gy, gz = state["goal_tip"].x, state["goal_tip"].y, state["goal_tip"].z
                    vx, vy, vz = state["vel"].x, state["vel"].y, state["vel"].z
                    dtx, dty, dtz = tx - px, ty - py, tz - pz

                    for sub in range(1, 5):
                        sub_alpha = sub * 0.25
                        stx = px + (dtx * sub_alpha)
                        sty = py + (dty * sub_alpha)
                        stz = pz + (dtz * sub_alpha)

                        gx += (stx - gx) * wave_rate
                        gy += (sty - gy) * wave_rate
                        gz += (stz - gz) * wave_rate

                        fx = ((gx - sx) * sub_spring) + wx
                        fy = ((gy - sy) * sub_spring) + wy
                        fz = ((gz - sz) * sub_spring) + wz
                        if is_z_up:
                            fz -= grav_step
                        else:
                            fy -= grav_step

                        vx = (vx + fx) * sub_damping
                        vy = (vy + fy) * sub_damping
                        vz = (vz + fz) * sub_damping

                        v_sq = (vx * vx) + (vy * vy) + (vz * vz)
                        if v_sq > max_vel_sq:
                            v_scale = max_vel / math.sqrt(v_sq)
                            vx *= v_scale
                            vy *= v_scale
                            vz *= v_scale

                        sx += vx
                        sy += vy
                        sz += vz

                        dx = sx - bx
                        dy = sy - by
                        dz = sz - bz
                        d_sq = (dx * dx) + (dy * dy) + (dz * dz)
                        if d_sq > 1e-8:
                            d_scale = bone_len / math.sqrt(d_sq)
                            sx = bx + (dx * d_scale)
                            sy = by + (dy * d_scale)
                            sz = bz + (dz * d_scale)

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

                    if use_floor:
                        min_h = floor_height + col_thick
                        floor_frict = 1.0 - (params.get("col_frict", 30) / 100.0)
                        if is_z_up:
                            if sz < min_h:
                                sz = min_h
                                if vz < 0.0:
                                    vz = -vz * col_bounce
                                    vx *= floor_frict
                                    vy *= floor_frict
                        else:
                            if sy < min_h:
                                sy = min_h
                                if vy < 0.0:
                                    vy = -vy * col_bounce
                                    vx *= floor_frict
                                    vz *= floor_frict

                    state["sim_tip"] = om.MVector(sx, sy, sz)
                    state["goal_tip"] = om.MVector(gx, gy, gz)
                    state["vel"] = om.MVector(vx, vy, vz)
                    state["prev_target"] = target_tip
                    
                    if col_dags:
                        for dag in col_dags:
                            if dag.hasFn(om.MFn.kMesh):
                                fn_mesh = om.MFnMesh(dag)
                                if fn_mesh.numPolygons > 0:
                                    pt = om.MPoint(state["sim_tip"])
                                    closest_pt, face_idx = fn_mesh.getClosestPoint(pt, om.MSpace.kWorld)
                                    normal = om.MVector(fn_mesh.getClosestNormal(pt, om.MSpace.kWorld)[0])
                                    
                                    vec = om.MVector(pt) - om.MVector(closest_pt)
                                    dist = vec.length()
                                    dot = (vec.x * normal.x) + (vec.y * normal.y) + (vec.z * normal.z)
                                    
                                    if dot < 0.0 or dist < col_thick:
                                        if dot < 0.0:
                                            target_safe = om.MVector(closest_pt) + (normal * col_thick)
                                        else:
                                            target_safe = state["sim_tip"] + (normal * (col_thick - dist))
                                        
                                        correction = target_safe - state["sim_tip"]
                                        clamp_multiplier = 0.85 if dot < 0.0 else 0.25
                                        max_shift = state["length"] * clamp_multiplier
                                        
                                        if correction.length() > max_shift:
                                            correction = correction.normal() * max_shift
                                            
                                        state["sim_tip"] += correction
                                        
                                        vel_dot = (state["vel"].x * normal.x) + (state["vel"].y * normal.y) + (state["vel"].z * normal.z)
                                        if vel_dot < 0.0:
                                            v_normal = normal * vel_dot
                                            v_tangent = state["vel"] - v_normal
                                            
                                            active_bounce = col_bounce if abs(vel_dot) > 0.5 else 0.0
                                            col_frict = 1.0 - (params.get("col_frict", 30) / 100.0)
                                            state["vel"] = (v_normal * -active_bounce) + (v_tangent * col_frict)
                    
                    current_aim = (target_tip - base_pos).normal()
                    sim_aim = (state["sim_tip"] - base_pos).normal()
                    
                    if current_aim.length() > 0.0001 and sim_aim.length() > 0.0001:
                        world_quat = om.MQuaternion(current_aim, sim_aim)
                        q_axis, q_angle = world_quat.asAxisAngle()
                        world_quat = om.MQuaternion(q_angle * intensity * state["chain_falloff"], q_axis)
                        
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
                        new_vals[idx] = (0.25 * k_vals[idx - 1]) + (0.50 * k_vals[idx]) + (0.25 * k_vals[idx + 1])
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

class OverlapWindow(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(OverlapWindow, self).__init__(parent)
        self.setWindowTitle("Auto-Overlap Physics Engine")
        self.setWindowFlags(QtCore.Qt.Tool)
        self.setMinimumWidth(380)
        self.solver = OverlapPhysicsSolver()
        self.build_ui()
        self.apply_styles()

    def build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(12)

        # --- 0. TARGET CONTROLS ---
        grp_targets = QtWidgets.QGroupBox("Target Chains")
        lay_targets = QtWidgets.QVBoxLayout(grp_targets)
        
        self.list_targets = QtWidgets.QListWidget()
        self.list_targets.setMinimumHeight(100)
        self.list_targets.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.list_targets.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list_targets.customContextMenuRequested.connect(self._show_target_menu)
        lay_targets.addWidget(self.list_targets)
        
        row_tgt_btns = QtWidgets.QHBoxLayout()
        btn_add_tgt = QtWidgets.QPushButton("Add Selected")
        btn_add_tgt.clicked.connect(self._add_target)
        btn_rem_tgt = QtWidgets.QPushButton("Remove")
        btn_rem_tgt.clicked.connect(self._remove_target)
        btn_clr_tgt = QtWidgets.QPushButton("Clear")
        btn_clr_tgt.clicked.connect(self.list_targets.clear)
        
        row_tgt_btns.addWidget(btn_add_tgt)
        row_tgt_btns.addWidget(btn_rem_tgt)
        row_tgt_btns.addWidget(btn_clr_tgt)
        lay_targets.addLayout(row_tgt_btns)
        layout.addWidget(grp_targets, 1)

        # --- PRESETS QUICK-SET ---
        grp_presets = QtWidgets.QGroupBox("Material Presets")
        lay_presets = QtWidgets.QGridLayout(grp_presets)
        
        self.rad_tail = QtWidgets.QRadioButton("Tail / Fleshy")
        self.rad_hair = QtWidgets.QRadioButton("Hair")
        self.rad_cloth = QtWidgets.QRadioButton("Cloth")
        self.rad_metal = QtWidgets.QRadioButton("Heavy Metal")
        self.rad_antenna = QtWidgets.QRadioButton("Antenna")
        self.rad_cape = QtWidgets.QRadioButton("Silk / Cape")
        self.rad_belly = QtWidgets.QRadioButton("Belly / Jiggle")
        self.rad_water = QtWidgets.QRadioButton("Underwater")
        self.rad_tail.setChecked(True)
        
        lay_presets.addWidget(self.rad_tail, 0, 0)
        lay_presets.addWidget(self.rad_hair, 0, 1)
        lay_presets.addWidget(self.rad_cloth, 0, 2)
        lay_presets.addWidget(self.rad_metal, 0, 3)
        lay_presets.addWidget(self.rad_antenna, 1, 0)
        lay_presets.addWidget(self.rad_cape, 1, 1)
        lay_presets.addWidget(self.rad_belly, 1, 2)
        lay_presets.addWidget(self.rad_water, 1, 3)
        layout.addWidget(grp_presets)
        
        self.rad_tail.clicked.connect(lambda: self._apply_preset(55, 45, 65, 35, 0, 30))
        self.rad_hair.clicked.connect(lambda: self._apply_preset(30, 35, 70, 20, 15, 10))
        self.rad_cloth.clicked.connect(lambda: self._apply_preset(15, 20, 82, 15, 35, 60))
        self.rad_metal.clicked.connect(lambda: self._apply_preset(75, 75, 85, 80, 60, 10))
        self.rad_antenna.clicked.connect(lambda: self._apply_preset(70, 80, 30, 15, 0, 10))
        self.rad_cape.clicked.connect(lambda: self._apply_preset(20, 25, 88, 25, 25, 40))
        self.rad_belly.clicked.connect(lambda: self._apply_preset(80, 85, 40, 45, 10, 20))
        self.rad_water.clicked.connect(lambda: self._apply_preset(25, 20, 92, 30, -20, 15))

        # --- 1. SLIDERS (PHYSICS) ---
        grp_phys = QtWidgets.QGroupBox("Physics Control (Hover for Help)")
        lay_phys = QtWidgets.QVBoxLayout(grp_phys)
        
        self.sl_intensity, self.val_intensity = self._add_slider_row(
            lay_phys, "Intensity (%)", 0, 150, 100,
            "Master dial for overall simulation strength. Pick any Material Preset above, then adjust this single slider!"
        )
        
        self.btn_pro_mode = QtWidgets.QPushButton("⚙️ Show Manual Physics Sliders (Pro Mode)")
        self.btn_pro_mode.setCheckable(True)
        self.btn_pro_mode.setToolTip("Toggle manual physics sliders. In Quick Mode, Material Presets + Intensity (%) handle everything automatically.")
        self.btn_pro_mode.toggled.connect(self._toggle_pro_mode)
        lay_phys.addWidget(self.btn_pro_mode)

        self.wid_pro_sliders = QtWidgets.QWidget()
        lay_pro = QtWidgets.QVBoxLayout(self.wid_pro_sliders)
        lay_pro.setContentsMargins(0, 4, 0, 0)
        
        self.sl_root, self.val_root = self._add_slider_row(
            lay_pro, "Root Pinning", 0, 100, 55,
            "Controls how stiffly the base of the chain stays locked to the character while the tip swings freely.\n• Low (0–20): Entire chain swings loosely from the base.\n• High (70–100): Base stays firm; only the tip bends."
        )
        self.sl_spring, self.val_spring = self._add_slider_row(
            lay_pro, "Spring (Stiffness)", 1, 100, 45,
            "Controls how strongly the chain snaps back to its original animated pose.\n• Low (1–20): Soft, lazy follow-through (cloth, ropes).\n• High (60–100): Fast, snappy recovery (ears, antennas, stiff tails)."
        )
        self.sl_drag, self.val_drag = self._add_slider_row(
            lay_pro, "Drag (Damping)", 1, 99, 65,
            "Controls air resistance and how quickly vibrations settle down.\n• Low (1–40): Bouncy, continuous jiggle.\n• High (70–99): Smooth, calm motion that settles quickly without vibrating."
        )
        self.sl_mass, self.val_mass = self._add_slider_row(
            lay_pro, "Weight (Mass)", 1, 100, 35,
            "Controls how heavy the object feels and how much wave lag it carries on stops.\n• Low (1–20): Light feathers, hair, or ribbons.\n• High (50–100): Heavy tails, armor plates, or weapons that lag behind."
        )
        self.sl_grav, self.val_grav = self._add_slider_row(
            lay_pro, "Gravity", -100, 100, 0,
            "Pulls the chain downward toward the floor (positive) or floats it upward (negative).\n• 0: Follows original animation height.\n• Positive (10 to 100): Droops downward under weight.\n• Negative (-10 to -100): Floats upward (underwater hair, balloons)."
        )
        
        self.wid_pro_sliders.setVisible(False)
        lay_phys.addWidget(self.wid_pro_sliders)
        layout.addWidget(grp_phys)

        # --- 2. WIND ENGINE ---
        grp_wind = QtWidgets.QGroupBox("Wind Engine (Turbulence)")
        lay_wind = QtWidgets.QHBoxLayout(grp_wind)
        self.chk_wind = QtWidgets.QCheckBox("Enable Wind")
        self.chk_wind.setToolTip("Adds continuous directional wind and organic sine-wave turbulence to the chain.")
        lay_wind.addWidget(self.chk_wind)
        
        self.sp_wx = QtWidgets.QDoubleSpinBox(); self.sp_wx.setRange(-100, 100); self.sp_wx.setValue(1.0)
        self.sp_wy = QtWidgets.QDoubleSpinBox(); self.sp_wy.setRange(-100, 100); self.sp_wy.setValue(0.0)
        self.sp_wz = QtWidgets.QDoubleSpinBox(); self.sp_wz.setRange(-100, 100); self.sp_wz.setValue(0.0)
        
        lay_wind.addWidget(QtWidgets.QLabel("X:")); lay_wind.addWidget(self.sp_wx)
        lay_wind.addWidget(QtWidgets.QLabel("Y:")); lay_wind.addWidget(self.sp_wy)
        lay_wind.addWidget(QtWidgets.QLabel("Z:")); lay_wind.addWidget(self.sp_wz)
        layout.addWidget(grp_wind)

        # --- 3. COLLIDERS ---
        grp_col = QtWidgets.QGroupBox("Proxy Colliders & Floor")
        lay_col = QtWidgets.QVBoxLayout(grp_col)
        self.list_colliders = QtWidgets.QListWidget()
        self.list_colliders.setMinimumHeight(60)
        self.list_colliders.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        lay_col.addWidget(self.list_colliders)
        
        self.sl_thick, self.val_thick = self._add_slider_row(
            lay_col, "Radius (Padding)", 0, 100, 15,
            "Invisible thickness around collider meshes and floor so controls stop before geometry penetrates."
        )
        self.sl_frict, self.val_frict = self._add_slider_row(
            lay_col, "Surface Friction", 0, 100, 30,
            "Controls how much the chain slows down when sliding across a collider or floor (0 = slippery ice, 100 = sticky)."
        )
        self.sl_bounce, self.val_bounce = self._add_slider_row(
            lay_col, "Bounce", 0, 100, 0,
            "Controls how much the chain rebounds when hitting a collider or floor at high speed."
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
        
        btn_add_col = QtWidgets.QPushButton("Add Selected")
        btn_add_col.clicked.connect(self._add_colliders)
        btn_rem_col = QtWidgets.QPushButton("Remove")
        btn_rem_col.clicked.connect(self._remove_collider)
        btn_clr_col = QtWidgets.QPushButton("Clear")
        btn_clr_col.clicked.connect(self.list_colliders.clear)
        
        row_col_btns = QtWidgets.QHBoxLayout()
        row_col_btns.addWidget(btn_add_col)
        row_col_btns.addWidget(btn_rem_col)
        row_col_btns.addWidget(btn_clr_col)
        lay_col.addLayout(row_col_btns)
        layout.addWidget(grp_col, 1)

        # --- 4. BAKE SETTINGS ---
        grp_bake = QtWidgets.QGroupBox("Bake Settings")
        lay_bake = QtWidgets.QVBoxLayout(grp_bake)
        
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

        # --- 5. ACTION BUTTONS ---
        row_actions = QtWidgets.QHBoxLayout()
        self.btn_preview = QtWidgets.QPushButton("PREVIEW")
        self.btn_preview.setObjectName("ActionBtn")
        self.btn_preview.clicked.connect(self.on_preview)
        
        self.btn_bake = QtWidgets.QPushButton("BAKE")
        self.btn_bake.setObjectName("ActionBtn")
        self.btn_bake.clicked.connect(self.on_bake)
        
        self.btn_clear = QtWidgets.QPushButton("CLEAR")
        self.btn_clear.setObjectName("DangerBtn")
        self.btn_clear.clicked.connect(self.on_clear)

        row_actions.addWidget(self.btn_preview)
        row_actions.addWidget(self.btn_bake)
        row_actions.addWidget(self.btn_clear)
        layout.addLayout(row_actions)

        # --- 6. PRESET MANAGEMENT (SAVE/LOAD STATE) ---
        row_presets_io = QtWidgets.QHBoxLayout()
        btn_save_preset = QtWidgets.QPushButton("💾 Save Preset")
        btn_load_preset = QtWidgets.QPushButton("📂 Load Preset")
        
        btn_save_preset.clicked.connect(self._save_preset)
        btn_load_preset.clicked.connect(self._load_preset)
        
        row_presets_io.addWidget(btn_save_preset)
        row_presets_io.addWidget(btn_load_preset)
        layout.addLayout(row_presets_io)

    def _toggle_pro_mode(self, checked):
        self.wid_pro_sliders.setVisible(checked)
        self.btn_pro_mode.setText("✨ Hide Manual Sliders (Quick AI Mode)" if checked else "⚙️ Show Manual Physics Sliders (Pro Mode)")
        self.adjustSize()
    
    def _add_slider_row(self, parent_layout, name, min_val, max_val, default, tooltip=""):
        row = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel(name)
        lbl.setFixedWidth(110)
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setRange(min_val, max_val)
        slider.setValue(default)
        val_lbl = QtWidgets.QLabel(str(default))
        val_lbl.setFixedWidth(30)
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
            QDialog { background-color: #1E2024; color: #E8EEF2; }
            QToolTip { background-color: #151A1E; color: #E8EEF2; border: 1px solid #4FB8A7; padding: 6px; border-radius: 4px; }
            QGroupBox { border: 1px solid #3A454D; border-radius: 6px; margin-top: 10px; font-weight: bold; color: #8F9CA6; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
            QSlider::groove:horizontal { border: 1px solid #111; height: 6px; background: #111; border-radius: 3px; }
            QSlider::handle:horizontal { background: #4FB8A7; width: 14px; margin: -4px 0; border-radius: 7px; border: 1px solid #000; }
            QListWidget { background: #151A1E; border: 1px solid #3A454D; border-radius: 4px; }
            QPushButton { background: #2A353D; border: 1px solid #3A454D; border-radius: 4px; padding: 6px; color: #FFF; font-weight: bold; }
            QPushButton:hover { background: #34434E; }
            #ActionBtn { background: #2E8C74; }
            #ActionBtn:hover { background: #39A188; }
            #DangerBtn { background: #C5534A; }
            #DangerBtn:hover { background: #D32F2F; }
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
            
            params_data = {
                "root_stiff": self.sl_root.value(),
                "spring": self.sl_spring.value(),
                "drag": self.sl_drag.value(),
                "weight": self.sl_mass.value(),
                "gravity": self.sl_grav.value(),
                "intensity": self.sl_intensity.value(),
                "use_wind": self.chk_wind.isChecked(),
                "wind_x": self.sp_wx.value(),
                "wind_y": self.sp_wy.value(),
                "wind_z": self.sp_wz.value(),
                "col_thick": self.sl_thick.value(),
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
                self.sl_root.setValue(params.get("root_stiff", 50))
                self.sl_spring.setValue(params.get("spring", 30))
                self.sl_drag.setValue(params.get("drag", 85))
                self.sl_mass.setValue(params.get("weight", params.get("mass", 10)))
                self.sl_grav.setValue(params.get("gravity", 0))
                self.sl_intensity.setValue(params.get("intensity", 100))
                
                self.chk_wind.setChecked(params.get("use_wind", False))
                self.sp_wx.setValue(params.get("wind_x", 1.0))
                self.sp_wy.setValue(params.get("wind_y", 0.0))
                self.sp_wz.setValue(params.get("wind_z", 0.0))
                
                self.sl_thick.setValue(params.get("col_thick", 15))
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

    def _apply_preset(self, root, spring, drag, mass, gravity, frict):
        self.sl_root.setValue(root)
        self.sl_spring.setValue(spring)
        self.sl_drag.setValue(drag)
        self.sl_mass.setValue(mass)
        self.sl_grav.setValue(gravity)
        self.sl_frict.setValue(frict)

    def _get_params(self):
        return {
            "root_stiff": self.sl_root.value(),
            "spring": self.sl_spring.value(),
            "drag": self.sl_drag.value(),
            "weight": self.sl_mass.value(),
            "gravity": self.sl_grav.value(),
            "intensity": self.sl_intensity.value(),
            "use_wind": self.chk_wind.isChecked(),
            "wind_dir": [self.sp_wx.value(), self.sp_wy.value(), self.sp_wz.value()],
            "col_thick": self.sl_thick.value() / 10.0,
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

    def _add_colliders(self):
        sel = cmds.ls(sl=True)
        if sel: self.list_colliders.addItems(sel)

    def _remove_collider(self):
        for item in self.list_colliders.selectedItems():
            self.list_colliders.takeItem(self.list_colliders.row(item))

    def on_preview(self):
        self.solver.run_simulation(self._get_active_chains(), self._get_colliders(), self._get_params(), bake_target="Preview")

    def on_bake(self):
        target = self.combo_target.currentText()
        step_text = self.combo_step.currentText()
        step = 2 if "2s" in step_text else 4 if "4s" in step_text else 1
        
        self.solver.run_simulation(self._get_active_chains(), self._get_colliders(), self._get_params(), bake_target=target, step=step)
        cmds.inViewMessage(amg=f"Physics Baked to {target}", pos="midCenter", fade=True)

    def on_clear(self):
        self.solver.clear_preview(clear_baked=True)
        cmds.inViewMessage(amg="Preview & Baked Dynamics Layers Cleared", pos="midCenter", fade=True)

    def closeEvent(self, event):
        self.list_targets.clear()
        super(OverlapWindow, self).closeEvent(event)

def launch_overlap_engine(parent=None):
    win = OverlapWindow(parent)
    win.show()
    return win