# ARTools/anim/simulation.py
from PySide6 import QtWidgets, QtCore, QtGui
import bpy
from mathutils import Vector, Matrix, Euler, Quaternion
from ARTools import blender_host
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
        self.base_backup = {}

    def _resolve_ctl(self, ctl):
        target = blender_host.object_by_name(ctl)
        if not target:
            return None, None
        return target.id_data, target

    def _get_action_fcurves(self, action):
        if not action:
            return []
        if hasattr(action, "fcurves"):
            return action.fcurves
        if hasattr(action, "layers") and len(action.layers) > 0:
            layer = action.layers[0]
            if len(layer.strips) > 0 and hasattr(layer.strips[0], "channelbags") and len(layer.strips[0].channelbags) > 0:
                return layer.strips[0].channelbags[0].fcurves
        return []

    def _get_rot_deg(self, target):
        if target.rotation_mode == "QUATERNION":
            eul = target.rotation_quaternion.to_euler("XYZ")
        elif target.rotation_mode == "AXIS_ANGLE":
            aa = target.rotation_axis_angle
            eul = Quaternion((aa[1], aa[2], aa[3]), aa[0]).to_euler("XYZ")
        else:
            eul = target.rotation_euler
        return (math.degrees(eul.x), math.degrees(eul.y), math.degrees(eul.z))

    def _set_rot_deg(self, target, rx, ry, rz, can_x=True, can_y=True, can_z=True):
        cur_x, cur_y, cur_z = self._get_rot_deg(target)
        fx = math.radians(rx if can_x else cur_x)
        fy = math.radians(ry if can_y else cur_y)
        fz = math.radians(rz if can_z else cur_z)
        mode = target.rotation_mode if target.rotation_mode not in ("QUATERNION", "AXIS_ANGLE") else "XYZ"
        eul = Euler((fx, fy, fz), mode)
        if target.rotation_mode == "QUATERNION":
            target.rotation_quaternion = eul.to_quaternion()
        elif target.rotation_mode == "AXIS_ANGLE":
            q = eul.to_quaternion()
            axis, angle = q.to_axis_angle()
            target.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
        else:
            target.rotation_euler = eul

    def _key_target(self, arm_obj, target, frame):
        prop = "rotation_quaternion" if target.rotation_mode == "QUATERNION" else "rotation_axis_angle" if target.rotation_mode == "AXIS_ANGLE" else "rotation_euler"
        if arm_obj != target:
            dp = f'pose.bones["{target.name}"].{prop}'
            arm_obj.keyframe_insert(data_path=dp, frame=frame)
        else:
            target.keyframe_insert(data_path=prop, frame=frame)

    def _world_matrix(self, arm_obj, target):
        if arm_obj != target:
            return arm_obj.matrix_world @ target.matrix
        return target.matrix_world.copy()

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

    def clear_preview(self, clear_baked=False, target_chains=None, progress_cb=None):
        controls_to_clear = list(self.base_backup.keys())
        if clear_baked and target_chains:
            for chain in target_chains:
                for ctl in chain:
                    if ctl not in controls_to_clear:
                        controls_to_clear.append(ctl)

        total = max(1, len(controls_to_clear))
        for i, ctl in enumerate(controls_to_clear):
            if progress_cb:
                progress_cb(i + 1, total, f"Clearing {ctl.split(':')[-1]}...")

            arm_obj, target = self._resolve_ctl(ctl)
            if not arm_obj or not target:
                continue

            prop = "rotation_quaternion" if target.rotation_mode == "QUATERNION" else "rotation_axis_angle" if target.rotation_mode == "AXIS_ANGLE" else "rotation_euler"
            default_dp = f'pose.bones["{target.name}"].{prop}' if arm_obj != target else prop

            if ctl in self.base_backup:
                b_data = self.base_backup[ctl]
                dp = b_data.get("dp", default_dp)
                idx_map = b_data.get("curves", {})
                orig_rot = b_data.get("orig_rot", (0.0, 0.0, 0.0))

                if arm_obj.animation_data and arm_obj.animation_data.action:
                    fcurves = self._get_action_fcurves(arm_obj.animation_data.action)
                    for fc in list(fcurves):
                        if fc.data_path == dp:
                            pts = idx_map.get(fc.array_index, None)
                            if not pts:
                                fcurves.remove(fc)
                            else:
                                fc.keyframe_points.clear()
                                fc.keyframe_points.add(len(pts))
                                for k_i, (kf_frame, kf_val) in enumerate(pts):
                                    kp = fc.keyframe_points[k_i]
                                    kp.co = (kf_frame, kf_val)
                                    kp.interpolation = "BEZIER"
                                fc.update()

                locks = target.lock_rotation
                self._set_rot_deg(target, orig_rot[0], orig_rot[1], orig_rot[2], not locks[0], not locks[1], not locks[2])
            elif clear_baked:
                if arm_obj.animation_data and arm_obj.animation_data.action:
                    fcurves = self._get_action_fcurves(arm_obj.animation_data.action)
                    for fc in list(fcurves):
                        if fc.data_path == default_dp:
                            fcurves.remove(fc)
                locks = target.lock_rotation
                self._set_rot_deg(target, 0.0, 0.0, 0.0, not locks[0], not locks[1], not locks[2])

        if clear_baked:
            self.base_backup.clear()
            self.last_baked_layer = None

        blender_host.refresh_blender_viewports(update_depsgraph=True)

    def run_simulation(self, target_chains, colliders, params, bake_target=None, step=1, progress_cb=None):
        if not target_chains:
            return

        valid_chains = []
        for chain in target_chains:
            clean_chain = [c for c in chain if self._resolve_ctl(c)[1] is not None]
            if clean_chain:
                valid_chains.append(clean_chain)
        target_chains = valid_chains
        if not target_chains:
            return

        scene = bpy.context.scene
        orig_time = scene.frame_current
        start = int(scene.frame_start)
        end = int(scene.frame_end)
        up_axis = "z"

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

        self.clear_preview(clear_baked=False)
        target_layer = self.preview_layer if not bake_target or bake_target == "Preview" else None
        if bake_target == "New AnimLayer":
            target_layer = "ARTools_Dynamics"
        elif bake_target == "Current AnimLayer":
            target_layer = "ARTools_Dynamics"

        if bake_target and bake_target != "Preview":
            if self.last_baked_layer and self.last_baked_layer != target_layer:
                for obj in bpy.data.objects:
                    if obj.animation_data and obj.animation_data.nla_tracks:
                        trk = obj.animation_data.nla_tracks.get(self.last_baked_layer)
                        if trk:
                            obj.animation_data.nla_tracks.remove(trk)
            self.last_baked_layer = target_layer

        scene.frame_set(start)
        blender_host.active_view_layer().update()

        ctl_key_map = {}
        for ctl in flat_controls:
            ctl_key_map[ctl] = set([start])
            arm_obj, target = self._resolve_ctl(ctl)
            if not arm_obj or not target:
                continue
            if not arm_obj.animation_data:
                arm_obj.animation_data_create()
            if not arm_obj.animation_data.action:
                arm_obj.animation_data.action = bpy.data.actions.new(name=f"{arm_obj.name}_Action")

            prop = "rotation_quaternion" if target.rotation_mode == "QUATERNION" else "rotation_axis_angle" if target.rotation_mode == "AXIS_ANGLE" else "rotation_euler"
            dp = f'pose.bones["{target.name}"].{prop}' if arm_obj != target else prop
            fcurves = self._get_action_fcurves(arm_obj.animation_data.action)

            if ctl not in self.base_backup:
                self.base_backup[ctl] = {
                    "dp": dp,
                    "orig_rot": self._get_rot_deg(target),
                    "curves": {0: None, 1: None, 2: None, 3: None}
                }
                for fc in fcurves:
                    if fc.data_path == dp and fc.array_index in (0, 1, 2, 3):
                        pts = [(kp.co[0], kp.co[1]) for kp in fc.keyframe_points]
                        self.base_backup[ctl]["curves"][fc.array_index] = pts

            b_curves = self.base_backup[ctl]["curves"]
            for idx_c in (0, 1, 2, 3):
                pts = b_curves.get(idx_c)
                if pts:
                    for kf_frame, _ in pts:
                        kf_t = int(round(kf_frame))
                        if start <= kf_t <= end:
                            ctl_key_map[ctl].add(kf_t)

        raw_rots_all = {ctl: {} for ctl in flat_controls}
        for f in range(start, end + 1):
            scene.frame_set(f)
            for ctl in flat_controls:
                arm_obj, target = self._resolve_ctl(ctl)
                raw_rots_all[ctl][f] = self._get_rot_deg(target) if target else (0.0, 0.0, 0.0)

        anim_cache = {}
        for ctl in flat_controls:
            anim_cache[ctl] = {}
            sorted_keys = sorted(list(ctl_key_map[ctl]))
            raw_rots = raw_rots_all[ctl]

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

        for ctl in flat_controls:
            arm_obj, target = self._resolve_ctl(ctl)
            if arm_obj and arm_obj.animation_data and arm_obj.animation_data.action:
                prop = "rotation_quaternion" if target.rotation_mode == "QUATERNION" else "rotation_axis_angle" if target.rotation_mode == "AXIS_ANGLE" else "rotation_euler"
                dp = f'pose.bones["{target.name}"].{prop}' if arm_obj != target else prop
                for fc in self._get_action_fcurves(arm_obj.animation_data.action):
                    if fc.data_path == dp:
                        for i in range(len(fc.keyframe_points) - 1, -1, -1):
                            if start <= fc.keyframe_points[i].co[0] <= end:
                                fc.keyframe_points.remove(fc.keyframe_points[i])
                        fc.update()

        view_layer = blender_host.active_view_layer()
        states = {}
        scene.frame_set(start)
        view_layer.update()

        for chain in target_chains:
            total_depth = max(1, len(chain))
            for i, ctl in enumerate(chain):
                if ctl in states:
                    continue

                arm_obj, target = self._resolve_ctl(ctl)
                rx, ry, rz = anim_cache[ctl][start]["rot"]
                locks = target.lock_rotation
                can_x, can_y, can_z = not locks[0], not locks[1], not locks[2]
                self._set_rot_deg(target, rx, ry, rz, can_x, can_y, can_z)
                view_layer.update()

                w_mat = self._world_matrix(arm_obj, target)
                base_pos = w_mat.translation.copy()

                child_pos = None
                if arm_obj != target and hasattr(target, "tail"):
                    t_pos = arm_obj.matrix_world @ target.tail
                    if (t_pos - base_pos).length > 0.001:
                        child_pos = t_pos.copy()

                if not child_pos and i < len(chain) - 1:
                    n_arm, n_tgt = self._resolve_ctl(chain[i + 1])
                    if n_tgt:
                        c_pos = self._world_matrix(n_arm, n_tgt).translation.copy()
                        if (c_pos - base_pos).length > 0.001:
                            child_pos = c_pos

                if not child_pos:
                    if i > 0:
                        p_arm, p_tgt = self._resolve_ctl(chain[i - 1])
                        if p_tgt:
                            prev_pos = self._world_matrix(p_arm, p_tgt).translation.copy()
                            extrapolated_vec = base_pos - prev_pos
                            if extrapolated_vec.length > 0.001:
                                child_pos = base_pos + extrapolated_vec
                    if not child_pos:
                        y_axis = Vector((w_mat[0][1], w_mat[1][1], w_mat[2][1])).normalized()
                        child_pos = base_pos + (y_axis * 0.5)

                bone_vec = child_pos - base_pos
                length = bone_vec.length
                local_aim = w_mat.inverted_safe().to_3x3() @ bone_vec

                depth_ratio = (i / float(total_depth - 1)) if total_depth > 1 else 1.0
                omega = (0.18 + (0.62 * (spring_ratio ** 1.25))) / (1.0 + (0.55 * weight_ratio * (0.4 + 0.6 * depth_ratio)))
                sub_spring = omega * omega
                sub_damping = 1.0 - (0.04 + (0.42 * (drag_ratio ** 1.15)))
                wave_rate = 1.0 - (depth_ratio * (0.30 + (0.40 * weight_ratio)))
                chain_falloff = 1.0 - (root_ratio * 0.85 * (1.0 - (depth_ratio * 0.80)))

                states[ctl] = {
                    "sim_tip": child_pos.copy(),
                    "goal_tip": child_pos.copy(),
                    "prev_target": child_pos.copy(),
                    "vel": Vector((0.0, 0.0, 0.0)),
                    "sub_spring": sub_spring,
                    "sub_damping": sub_damping,
                    "wave_rate": wave_rate,
                    "chain_falloff": chain_falloff,
                    "length": max(0.001, length),
                    "local_aim": local_aim,
                    "can_x": can_x,
                    "can_y": can_y,
                    "can_z": can_z,
                    "prev_rot": (rx, ry, rz)
                }

        col_objs = []
        for c in colliders:
            obj = bpy.data.objects.get(c)
            if obj and obj.type == "MESH":
                col_objs.append(obj)

        auto_key_state = scene.tool_settings.use_keyframe_insert_auto
        if auto_key_state:
            scene.tool_settings.use_keyframe_insert_auto = False
        
        base_frames = list(range(start, end + 1))
        sim_schedule = (base_frames[:-1] + base_frames) if (loop_sim and len(base_frames) > 1) else base_frames
        warmup_count = (len(base_frames) - 1) if (loop_sim and len(base_frames) > 1) else 0

        total_steps = max(1, len(sim_schedule))
        for step_idx, f in enumerate(sim_schedule):
            if progress_cb:
                phase = "Simulating" if step_idx >= warmup_count else "Loop Warmup"
                progress_cb(step_idx + 1, total_steps, f"{phase} Frame {f}...")
            is_record_pass = (step_idx >= warmup_count)
            scene.frame_set(f)
            view_layer.update()
            depsgraph = bpy.context.evaluated_depsgraph_get()
            raw_wx, raw_wy, raw_wz = self._apply_wind(f, wind_dir, 0.5) if use_wind else (0.0, 0.0, 0.0)

            for chain in target_chains:
                for ctl in chain:
                    state = states[ctl]
                    arm_obj, target = self._resolve_ctl(ctl)

                    rx, ry, rz = anim_cache[ctl][f]["rot"]
                    self._set_rot_deg(target, rx, ry, rz, state["can_x"], state["can_y"], state["can_z"])
                    view_layer.update()

                    w_mat = self._world_matrix(arm_obj, target)
                    base_pos = w_mat.translation.copy()
                    target_tip = base_pos + (w_mat.to_3x3() @ state["local_aim"])

                    is_key = anim_cache[ctl][f]["is_key"]
                    should_key = ((f - start) % step == 0) or (f == start) or (f == end) or (respect_keys and is_key)

                    if step_idx == 0:
                        state["sim_tip"] = target_tip.copy()
                        state["goal_tip"] = target_tip.copy()
                        state["prev_target"] = target_tip.copy()
                        state["vel"] = Vector((0.0, 0.0, 0.0))
                        state["prev_rot"] = (rx, ry, rz)

                        if is_record_pass and should_key:
                            self._key_target(arm_obj, target, f)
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

                    state["sim_tip"] = Vector((sx, sy, sz))
                    state["goal_tip"] = Vector((gx, gy, gz))
                    state["vel"] = Vector((vx, vy, vz))
                    state["prev_target"] = target_tip.copy()

                    if col_objs:
                        for col_obj in col_objs:
                            eval_col = col_obj.evaluated_get(depsgraph)
                            col_mat = eval_col.matrix_world
                            col_inv = col_mat.inverted_safe()
                            loc_pt = col_inv @ state["sim_tip"]
                            hit, loc_closest, loc_norm, _ = eval_col.closest_point_on_mesh(loc_pt)
                            if hit:
                                closest_pt = col_mat @ loc_closest
                                normal = (col_mat.to_3x3() @ loc_norm).normalized()
                                vec = state["sim_tip"] - closest_pt
                                dist = vec.length
                                dot = vec.dot(normal)

                                if dot < 0.0 or dist < col_thick:
                                    if dot < 0.0:
                                        target_safe = closest_pt + (normal * col_thick)
                                    else:
                                        target_safe = state["sim_tip"] + (normal * (col_thick - dist))

                                    correction = target_safe - state["sim_tip"]
                                    clamp_multiplier = 0.85 if dot < 0.0 else 0.25
                                    max_shift = state["length"] * clamp_multiplier
                                    if correction.length > max_shift:
                                        correction = correction.normalized() * max_shift

                                    state["sim_tip"] += correction

                                    vel_dot = state["vel"].dot(normal)
                                    if vel_dot < 0.0:
                                        v_normal = normal * vel_dot
                                        v_tangent = state["vel"] - v_normal
                                        active_bounce = col_bounce if abs(vel_dot) > 0.5 else 0.0
                                        col_frict = 1.0 - (params.get("col_frict", 30) / 100.0)
                                        state["vel"] = (v_normal * -active_bounce) + (v_tangent * col_frict)

                    aim_vec = target_tip - base_pos
                    sim_vec_aim = state["sim_tip"] - base_pos

                    if aim_vec.length > 0.0001 and sim_vec_aim.length > 0.0001:
                        current_aim = aim_vec.normalized()
                        sim_aim = sim_vec_aim.normalized()
                        world_quat = current_aim.rotation_difference(sim_aim)
                        q_axis, q_angle = world_quat.to_axis_angle()
                        world_quat = Quaternion(q_axis, q_angle * intensity * state["chain_falloff"])

                        rot_3x3 = world_quat.to_matrix() @ w_mat.to_3x3()
                        new_w_mat = rot_3x3.to_4x4()
                        new_w_mat.translation = w_mat.translation

                        if arm_obj != target:
                            local_mat = arm_obj.convert_space(pose_bone=target, matrix=new_w_mat, from_space="WORLD", to_space="LOCAL")
                        else:
                            local_mat = (target.parent.matrix_world.inverted_safe() @ new_w_mat) if target.parent else new_w_mat

                        ro_mode = target.rotation_mode if target.rotation_mode not in ("QUATERNION", "AXIS_ANGLE") else "XYZ"
                        euler = local_mat.to_euler(ro_mode)
                        rx, ry, rz = math.degrees(euler.x), math.degrees(euler.y), math.degrees(euler.z)

                        prx, pry, prz = state["prev_rot"]
                        rx -= round((rx - prx) / 360.0) * 360.0
                        ry -= round((ry - pry) / 360.0) * 360.0
                        rz -= round((rz - prz) / 360.0) * 360.0
                        state["prev_rot"] = (rx, ry, rz)

                        self._set_rot_deg(target, rx, ry, rz, state["can_x"], state["can_y"], state["can_z"])
                        view_layer.update()

                    if is_record_pass and should_key:
                        self._key_target(arm_obj, target, f)

        for ctl in flat_controls:
            arm_obj, target = self._resolve_ctl(ctl)
            if not arm_obj or not arm_obj.animation_data or not arm_obj.animation_data.action:
                continue
            prop = "rotation_quaternion" if target.rotation_mode == "QUATERNION" else "rotation_axis_angle" if target.rotation_mode == "AXIS_ANGLE" else "rotation_euler"
            dp = f'pose.bones["{target.name}"].{prop}' if arm_obj != target else prop
            for fc in self._get_action_fcurves(arm_obj.animation_data.action):
                if fc.data_path == dp:
                    kps = [kp for kp in fc.keyframe_points if start <= kp.co[0] <= end]
                    if params.get("do_smooth", False) and bake_target and len(kps) >= 3:
                        old_vals = [kp.co[1] for kp in kps]
                        for idx in range(1, len(kps) - 1):
                            f_int = int(round(kps[idx].co[0]))
                            if respect_keys and anim_cache.get(ctl, {}).get(f_int, {}).get("is_key", False):
                                continue
                            kps[idx].co[1] = (0.25 * old_vals[idx - 1]) + (0.50 * old_vals[idx]) + (0.25 * old_vals[idx + 1])
                    for kp in kps:
                        kp.handle_left_type = "AUTO_CLAMPED"
                        kp.handle_right_type = "AUTO_CLAMPED"
                    fc.update()

        if progress_cb:
            progress_cb(total_steps, total_steps, "Simulation Complete")

        scene.frame_set(orig_time)
        if auto_key_state:
            scene.tool_settings.use_keyframe_insert_auto = True
        blender_host.refresh_blender_viewports(update_depsgraph=True)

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
        self.prog_bar = QtWidgets.QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setTextVisible(True)
        self.prog_bar.setFormat("Ready")
        self.prog_bar.setFixedHeight(18)
        layout.addWidget(self.prog_bar)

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
            QProgressBar { background: #151A1E; border: 1px solid #3A454D; border-radius: 4px; text-align: center; color: #E8EEF2; font-weight: bold; font-size: 11px; }
            QProgressBar::chunk { background: #2E8C74; border-radius: 3px; }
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
        sel_names = blender_host.selected_object_names()
        if not sel_names:
            return

        pose_bones = []
        sel_objs = []
        for name in sel_names:
            resolved = blender_host.object_by_name(name)
            if not resolved:
                continue
            if ":" in name:
                pose_bones.append(resolved)
            elif getattr(resolved, "type", "") != "ARMATURE":
                sel_objs.append(resolved)

        chains = []
        if pose_bones:
            if len(pose_bones) == 1:
                root_pb = pose_bones[0]
                pose_bones = [root_pb] + list(root_pb.children_recursive)

            def _bone_depth(pb):
                d = 0
                p = pb.parent
                while p:
                    d += 1
                    p = p.parent
                return d

            sorted_pbs = sorted(pose_bones, key=_bone_depth)
            pb_chains = []
            for pb in sorted_pbs:
                placed = False
                for ch in pb_chains:
                    last_pb = ch[-1]
                    if pb.id_data == last_pb.id_data and last_pb in pb.parent_recursive:
                        ch.append(pb)
                        placed = True
                        break
                if not placed:
                    pb_chains.append([pb])

            if len(pb_chains) > 1 and all(len(ch) == 1 for ch in pb_chains):
                pb_chains = [sorted_pbs]

            for ch in pb_chains:
                chains.append([f"{pb.id_data.name}:{pb.name}" for pb in ch])
        elif sel_objs:
            if len(sel_objs) == 1 and sel_objs[0].children_recursive:
                sel_objs = [sel_objs[0]] + list(sel_objs[0].children_recursive)

            def _obj_depth(o):
                d = 0
                p = o.parent
                while p:
                    d += 1
                    p = p.parent
                return d

            sorted_objs = sorted(sel_objs, key=_obj_depth)
            chains.append([o.name for o in sorted_objs])

        for ch in chains:
            short_label = ch[0].split(":")[-1]
            name = f"Chain ({short_label})"
            item = QtWidgets.QListWidgetItem(self.list_targets)
            widget = TargetItemWidget(name)
            item.setSizeHint(widget.sizeHint())
            self.list_targets.addItem(item)
            self.list_targets.setItemWidget(item, widget)
            item.setData(QtCore.Qt.UserRole, ch)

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
            self.setWindowTitle(f"Auto-Overlap — Saved {os.path.basename(path)}")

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
            
            self.setWindowTitle("Auto-Overlap — Global Preset Loaded")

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
        sel = []
        for name in blender_host.selected_object_names():
            if ":" not in name:
                obj = blender_host.object_by_name(name)
                if obj and getattr(obj, "type", "") == "MESH":
                    sel.append(obj.name)
        if sel:
            self.list_colliders.addItems(sel)

    def _remove_collider(self):
        for item in self.list_colliders.selectedItems():
            self.list_colliders.takeItem(self.list_colliders.row(item))

    def _update_progress(self, current, total, status_text):
        pct = int((float(current) / float(max(1, total))) * 100.0)
        self.prog_bar.setValue(pct)
        self.prog_bar.setFormat(f"{pct}% — {status_text}")
        QtWidgets.QApplication.processEvents()

    def on_preview(self):
        self._update_progress(0, 100, "Starting Preview...")
        self.solver.run_simulation(
            self._get_active_chains(), self._get_colliders(), self._get_params(),
            bake_target="Preview", progress_cb=self._update_progress
        )
        self._update_progress(100, 100, "Preview Ready")
        self.setWindowTitle("Auto-Overlap — Preview Active")

    def on_bake(self):
        target = self.combo_target.currentText()
        step_text = self.combo_step.currentText()
        step = 2 if "2s" in step_text else 4 if "4s" in step_text else 1

        self._update_progress(0, 100, f"Baking ({step_text})...")
        self.solver.run_simulation(
            self._get_active_chains(), self._get_colliders(), self._get_params(),
            bake_target=target, step=step, progress_cb=self._update_progress
        )
        self._update_progress(100, 100, f"Baked ({step_text})")
        self.setWindowTitle(f"Auto-Overlap — Baked ({step_text})")

    def on_clear(self):
        self._update_progress(0, 100, "Clearing Simulation...")
        self.solver.clear_preview(
            clear_baked=True, target_chains=self._get_active_chains(),
            progress_cb=self._update_progress
        )
        self._update_progress(100, 100, "Cleared & Restored")
        self.setWindowTitle("Auto-Overlap — Simulation Cleared")

    def closeEvent(self, event):
        self.list_targets.clear()
        super(OverlapWindow, self).closeEvent(event)

def launch_overlap_engine(parent=None):
    win = OverlapWindow(parent)
    win.show()
    return win