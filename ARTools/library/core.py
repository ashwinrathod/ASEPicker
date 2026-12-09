# ARTools/anim/library/core.py
import os
import json
import hashlib
import pickle
import shutil
import time
import datetime
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from maya import cmds

class LibraryCore:
    def __init__(self, root_path=None):
        self.data_root = root_path
        self.cache_data = None
        self.index_data = None
        self._last_sync_ts = 0.0
        self._last_manifest_mtime = 0.0
        self._last_events_mtime = 0.0
        self._init_cache_paths()

    def _init_cache_paths(self):
        if not self.data_root:
            self.cache_dir = None
            self.thumb_cache_dir = None
            self.cache_file = None
            self.server_index_dir = None
            self.server_manifest_file = None
            self.server_events_dir = None
            return

        safe_hash = hashlib.md5(self.data_root.encode('utf-8')).hexdigest()[:8]
        lib_name = os.path.basename(os.path.normpath(self.data_root))

        module_dir = os.path.dirname(os.path.abspath(__file__))
        artools_dir = os.path.dirname(module_dir)
        parent_dir = os.path.dirname(artools_dir)

        self.cache_dir = os.path.join(parent_dir, "ARTools_Data", "Library_Cache")
        self.thumb_cache_dir = os.path.join(self.cache_dir, "Thumbs")
        if not os.path.isdir(self.cache_dir):
            os.makedirs(self.cache_dir, exist_ok=True)
        if not os.path.isdir(self.thumb_cache_dir):
            os.makedirs(self.thumb_cache_dir, exist_ok=True)

        self.cache_file = os.path.join(self.cache_dir, f"{lib_name}_{safe_hash}_index.art")
        self.server_index_dir = os.path.join(self.data_root, ".artools_index")
        self.server_manifest_file = os.path.join(self.server_index_dir, "manifest.bin")
        self.server_events_dir = os.path.join(self.server_index_dir, "events")

    def _sanitize_name(self, name):
        return "".join([c for c in str(name or "") if c.isalnum() or c in (' ', '_', '-')]).strip()

    def _is_version_name(self, name):
        return bool(re.match(r"^V\d+$", str(name or ""), re.IGNORECASE))

    def _version_number(self, name):
        match = re.match(r"^V(\d+)$", str(name or ""), re.IGNORECASE)
        return int(match.group(1)) if match else 0

    def _has_item_files(self, path):
        return os.path.exists(os.path.join(path, "anim.json")) and os.path.exists(os.path.join(path, "meta.json"))

    def _has_version_children(self, path):
        if not os.path.isdir(path):
            return False
        for d in os.listdir(path):
            full = os.path.join(path, d)
            if os.path.isdir(full) and self._is_version_name(d) and self._has_item_files(full):
                return True
        return False

    def _empty_index(self):
        return {
            "schema": 2,
            "built_at": time.time(),
            "items": {},
            "structure": {},
            "folder_meta": {},
            "tags": {}
        }

    def _is_server_writable(self):
        if not self.data_root or not os.path.isdir(self.data_root):
            return False
        if self.server_index_dir and os.path.isdir(self.server_index_dir):
            return os.access(self.server_index_dir, os.W_OK)
        return os.access(self.data_root, os.W_OK)

    def _write_pickle_atomic(self, target_path, payload):
        parent = os.path.dirname(target_path)
        if not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{target_path}.{uuid.uuid4().hex[:8]}.tmp"
        with open(tmp_path, "wb") as f:
            pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
        if os.path.isfile(tmp_path):
            os.replace(tmp_path, target_path)

    def _write_json_atomic(self, target_path, payload):
        parent = os.path.dirname(target_path)
        if not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{target_path}.{uuid.uuid4().hex[:8]}.tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        if os.path.isfile(tmp_path):
            os.replace(tmp_path, target_path)

    def _ensure_tree_path(self, tree, rel_path):
        clean = (rel_path or "").replace("\\", "/").strip("/")
        if not clean:
            return
        cur = tree
        for part in clean.split("/"):
            if part not in cur:
                cur[part] = {}
            cur = cur[part]

    def _remove_tree_path(self, tree, rel_path):
        clean = (rel_path or "").replace("\\", "/").strip("/")
        if not clean:
            return
        parts = clean.split("/")
        cur = tree
        for part in parts[:-1]:
            if part not in cur:
                return
            cur = cur[part]
        cur.pop(parts[-1], None)

    def _rename_tree_path(self, tree, old_rel, new_name):
        clean = (old_rel or "").replace("\\", "/").strip("/")
        if not clean:
            return
        parts = clean.split("/")
        cur = tree
        for part in parts[:-1]:
            if part not in cur:
                return
            cur = cur[part]
        if parts[-1] in cur:
            cur[new_name] = cur.pop(parts[-1])

    def _apply_event_to_index(self, idx, ev):
        ev_type = ev.get("type", "")
        pl = ev.get("payload", {})
        items = idx.setdefault("items", {})
        structure = idx.setdefault("structure", {})
        fmeta = idx.setdefault("folder_meta", {})
        tags = idx.setdefault("tags", {})

        if ev_type == "upsert_item":
            item_id = pl.get("item_id", "")
            rec = pl.get("record")
            if item_id and isinstance(rec, dict):
                items[item_id] = rec
                self._ensure_tree_path(structure, rec.get("rel_path", ""))
        elif ev_type == "delete_item":
            item_id = pl.get("item_id", "")
            items.pop(item_id, None)
            tags.pop(item_id, None)
        elif ev_type == "rename_item":
            old_id = pl.get("old_id", "")
            new_id = pl.get("new_id", "")
            rec = pl.get("record")
            items.pop(old_id, None)
            if new_id and isinstance(rec, dict):
                items[new_id] = rec
            if old_id in tags:
                tags[new_id] = tags.pop(old_id)
        elif ev_type == "move_item":
            old_id = pl.get("old_id", "")
            new_id = pl.get("new_id", "")
            rec = pl.get("record")
            items.pop(old_id, None)
            if new_id and isinstance(rec, dict):
                items[new_id] = rec
                self._ensure_tree_path(structure, rec.get("rel_path", ""))
            if old_id in tags:
                tags[new_id] = tags.pop(old_id)
        elif ev_type == "create_folder":
            self._ensure_tree_path(structure, pl.get("rel_path", ""))
        elif ev_type == "delete_folder":
            rel = pl.get("rel_path", "").replace("\\", "/").strip("/")
            if rel:
                self._remove_tree_path(structure, rel)
                prefix = rel + "/"
                for k in [x for x in items.keys() if x == rel or x.startswith(prefix)]:
                    items.pop(k, None)
                    tags.pop(k, None)
                for k in [x for x in fmeta.keys() if x == rel or x.startswith(prefix)]:
                    fmeta.pop(k, None)
        elif ev_type == "rename_folder":
            old_rel = pl.get("old_rel", "").replace("\\", "/").strip("/")
            new_name = pl.get("new_name", "")
            new_rel = pl.get("new_rel", "").replace("\\", "/").strip("/")
            if old_rel and new_name and new_rel:
                self._rename_tree_path(structure, old_rel, new_name)
                prefix = old_rel + "/"
                for k in list(items.keys()):
                    if k.startswith(prefix):
                        rec = items.pop(k)
                        new_k = new_rel + k[len(old_rel):]
                        old_rp = rec.get("rel_path", "")
                        rec["rel_path"] = new_rel if old_rp == old_rel else (new_rel + old_rp[len(old_rel):])
                        items[new_k] = rec
                        if k in tags:
                            tags[new_k] = tags.pop(k)
                for k in list(fmeta.keys()):
                    if k == old_rel or k.startswith(prefix):
                        new_k = new_rel if k == old_rel else (new_rel + k[len(old_rel):])
                        fmeta[new_k] = fmeta.pop(k)
        elif ev_type == "folder_meta":
            rel = pl.get("rel_path", "").replace("\\", "/").strip("/")
            data = pl.get("data", {})
            if rel and isinstance(data, dict):
                cur_m = fmeta.get(rel, {})
                cur_m.update(data)
                fmeta[rel] = cur_m
        elif ev_type == "update_tags":
            item_id = pl.get("item_id", "").replace("\\", "/").strip("/")
            t_list = pl.get("tags", [])
            if item_id:
                if t_list:
                    tags[item_id] = list(t_list)
                else:
                    tags.pop(item_id, None)
                if item_id in items and isinstance(items[item_id].get("meta"), dict):
                    items[item_id]["meta"]["tags"] = list(t_list)

    def _emit_server_event(self, event_type, payload):
        if not self._is_server_writable():
            return
        if not os.path.isdir(self.server_events_dir):
            os.makedirs(self.server_events_dir, exist_ok=True)

        now_ts = time.time()
        ev = {"ts": now_ts, "type": event_type, "payload": payload}
        fname = f"{int(now_ts * 1000)}_{uuid.uuid4().hex[:8]}.json"
        self._write_json_atomic(os.path.join(self.server_events_dir, fname), ev)

        if self.index_data is not None:
            self._apply_event_to_index(self.index_data, ev)
            self.cache_data = self.index_data["items"]
            self._save_cache()

        self._last_sync_ts = max(self._last_sync_ts, now_ts)
        if os.path.isdir(self.server_events_dir):
            self._last_events_mtime = os.path.getmtime(self.server_events_dir)
            self._maybe_compact_server_events()

    def _maybe_compact_server_events(self):
        if self.index_data is None or not self._is_server_writable():
            return
        if not os.path.isdir(self.server_events_dir):
            return
        ev_files = [e.name for e in os.scandir(self.server_events_dir) if e.is_file() and e.name.endswith(".json")]
        if len(ev_files) < 50:
            return

        compact_ts = time.time()
        self.index_data["built_at"] = compact_ts
        self._write_pickle_atomic(self.server_manifest_file, self.index_data)
        self._last_manifest_mtime = os.path.getmtime(self.server_manifest_file)
        for name in ev_files:
            full = os.path.join(self.server_events_dir, name)
            if os.path.isfile(full):
                os.remove(full)
        self._last_events_mtime = os.path.getmtime(self.server_events_dir)

    def has_warm_cache(self):
        if self.index_data is not None:
            return True
        if self.cache_file and os.path.isfile(self.cache_file) and os.path.getsize(self.cache_file) > 0:
            return True
        if self.server_manifest_file and os.path.isfile(self.server_manifest_file) and os.path.getsize(self.server_manifest_file) > 0:
            return True
        return False

    def load_fast_local_cache(self):
        if self.index_data is not None:
            return self.cache_data
        if self.cache_file and os.path.isfile(self.cache_file) and os.path.getsize(self.cache_file) > 0:
            with open(self.cache_file, "rb") as f:
                loaded = pickle.load(f)
            if isinstance(loaded, dict) and loaded.get("schema") == 2 and "items" in loaded:
                self.index_data = loaded
                self.cache_data = self.index_data["items"]
                self._last_sync_ts = float(self.index_data.get("built_at", 0.0))
                return self.cache_data
        if self.server_manifest_file and os.path.isfile(self.server_manifest_file) and os.path.getsize(self.server_manifest_file) > 0:
            with open(self.server_manifest_file, "rb") as f:
                loaded = pickle.load(f)
            if isinstance(loaded, dict) and loaded.get("schema") == 2 and "items" in loaded:
                self.index_data = loaded
                self.cache_data = self.index_data["items"]
                self._last_sync_ts = float(self.index_data.get("built_at", 0.0))
                self._last_manifest_mtime = os.path.getmtime(self.server_manifest_file)
                self._save_cache()
                return self.cache_data
        return None

    def get_cached_library(self, force_rebuild=False):
        if not self.cache_file:
            return {}
        if not force_rebuild:
            loaded = self.load_fast_local_cache()
            if loaded is not None:
                return loaded
        return self.rebuild_cache()

    def build_index_snapshot(self):
        idx = self._empty_index()
        if not self.data_root or not os.path.isdir(self.data_root):
            return idx

        structure = idx["structure"]
        item_jobs = []
        fmeta_jobs = []

        stack = [(self.data_root, "", structure)]
        while stack:
            cur_dir, cur_rel, cur_tree = stack.pop()
            if not os.access(cur_dir, os.R_OK):
                continue

            sub_entries = []
            file_names = set()
            with os.scandir(cur_dir) as it:
                for entry in it:
                    ename = entry.name
                    if ename.startswith(".") or ename in ("preview_sequence", "__pycache__"):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        sub_entries.append((ename, entry.path))
                    else:
                        file_names.add(ename)

            has_legacy = ("anim.json" in file_names and "meta.json" in file_names)
            ver_dirs = []
            normal_dirs = []
            for dname, dpath in sub_entries:
                if self._is_version_name(dname) and os.path.isfile(os.path.join(dpath, "anim.json")):
                    ver_dirs.append(dname)
                else:
                    normal_dirs.append((dname, dpath))

            if (has_legacy or ver_dirs) and cur_rel:
                name = os.path.basename(cur_dir)
                cat_path = os.path.dirname(cur_rel).replace("\\", "/")
                if cat_path == ".":
                    cat_path = ""
                versions = []
                if has_legacy:
                    versions.append("V1")
                for vd in ver_dirs:
                    versions.append(f"V{self._version_number(vd)}")
                versions = sorted(set(versions), key=self._version_number)
                cur_ver = versions[-1] if versions else "V1"
                is_legacy = bool(has_legacy and not ver_dirs)
                meta_dir = cur_dir if is_legacy else os.path.join(cur_dir, cur_ver)
                item_id = os.path.join(cat_path, name).replace("\\", "/").strip("/")
                item_jobs.append((item_id, name, cat_path, versions, cur_ver, is_legacy, os.path.join(meta_dir, "meta.json")))
                continue

            if cur_rel and "_folder_meta.json" in file_names:
                fmeta_jobs.append((cur_rel, os.path.join(cur_dir, "_folder_meta.json")))

            for dname, dpath in sorted(normal_dirs, key=lambda x: x[0]):
                child_rel = f"{cur_rel}/{dname}" if cur_rel else dname
                sub_is_item = False
                if os.path.isfile(os.path.join(dpath, "anim.json")) and os.path.isfile(os.path.join(dpath, "meta.json")):
                    sub_is_item = True
                elif self._has_version_children(dpath):
                    sub_is_item = True

                if sub_is_item:
                    stack.append((dpath, child_rel, cur_tree))
                else:
                    cur_tree[dname] = {}
                    stack.append((dpath, child_rel, cur_tree[dname]))

        def _read_item_meta(job):
            item_id, name, cat_path, versions, cur_ver, is_legacy, meta_path = job
            meta = {}
            updated_at = 0.0
            if os.path.isfile(meta_path) and os.path.getsize(meta_path) > 0:
                updated_at = os.path.getmtime(meta_path)
                with open(meta_path, "r") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    meta = loaded
            meta["version"] = cur_ver
            return item_id, {
                "name": name,
                "rel_path": cat_path,
                "versions": versions,
                "current_version": cur_ver,
                "meta": meta,
                "updated_at": float(meta.get("created_at", updated_at)),
                "is_legacy": is_legacy
            }

        def _read_fmeta(job):
            rel_p, fm_path = job
            if os.path.isfile(fm_path) and os.path.getsize(fm_path) > 0:
                with open(fm_path, "r") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    return rel_p, loaded
            return rel_p, {}

        with ThreadPoolExecutor(max_workers=8) as pool:
            for item_id, rec in pool.map(_read_item_meta, item_jobs):
                idx["items"][item_id] = rec
            for rel_p, fm in pool.map(_read_fmeta, fmeta_jobs):
                if fm:
                    idx["folder_meta"][rel_p] = fm

        tag_file = os.path.join(self.data_root, "tags.json")
        if os.path.isfile(tag_file) and os.path.getsize(tag_file) > 0:
            with open(tag_file, "r") as f:
                loaded_tags = json.load(f)
            if isinstance(loaded_tags, dict):
                idx["tags"] = {k.replace("\\", "/").strip("/"): v for k, v in loaded_tags.items() if k.replace("\\", "/").strip("/") in idx["items"]}

        idx["built_at"] = time.time()
        return idx

    def commit_index_snapshot(self, idx, write_server=True):
        self.index_data = idx
        self.cache_data = idx["items"]
        self._last_sync_ts = float(idx.get("built_at", time.time()))
        self._save_cache()
        if write_server and self._is_server_writable():
            self._write_pickle_atomic(self.server_manifest_file, self.index_data)
            self._last_manifest_mtime = os.path.getmtime(self.server_manifest_file)
            if os.path.isdir(self.server_events_dir):
                for entry in os.scandir(self.server_events_dir):
                    if entry.is_file() and entry.name.endswith(".json"):
                        os.remove(entry.path)
                self._last_events_mtime = os.path.getmtime(self.server_events_dir)

    def rebuild_cache(self):
        if not self.data_root or not self.cache_file:
            return {}
        idx = self.build_index_snapshot()
        self.commit_index_snapshot(idx, write_server=True)
        return self.cache_data

    def compute_server_sync(self, force=False):
        if not self.data_root or not os.path.isdir(self.data_root):
            return False, None, 0.0, 0.0, 0.0

        manifest_mtime = os.path.getmtime(self.server_manifest_file) if (self.server_manifest_file and os.path.isfile(self.server_manifest_file)) else 0.0
        events_mtime = os.path.getmtime(self.server_events_dir) if (self.server_events_dir and os.path.isdir(self.server_events_dir)) else 0.0

        if not force and self.index_data is not None and manifest_mtime == self._last_manifest_mtime and events_mtime == self._last_events_mtime:
            return False, None, manifest_mtime, events_mtime, self._last_sync_ts

        changed = False
        cur_sync_ts = self._last_sync_ts
        working = None

        if manifest_mtime > self._last_manifest_mtime and self.server_manifest_file and os.path.isfile(self.server_manifest_file) and os.path.getsize(self.server_manifest_file) > 0:
            with open(self.server_manifest_file, "rb") as f:
                loaded = pickle.load(f)
            if isinstance(loaded, dict) and loaded.get("schema") == 2 and "items" in loaded:
                working = loaded
                cur_sync_ts = float(working.get("built_at", 0.0))
                changed = True

        if working is None and self.index_data is not None:
            working = pickle.loads(pickle.dumps(self.index_data, protocol=pickle.HIGHEST_PROTOCOL))

        if working is None:
            working = self.build_index_snapshot()
            cur_sync_ts = float(working.get("built_at", time.time()))
            changed = True
            return True, working, manifest_mtime, events_mtime, cur_sync_ts

        if self.server_events_dir and os.path.isdir(self.server_events_dir):
            ev_entries = sorted(
                [e.path for e in os.scandir(self.server_events_dir) if e.is_file() and e.name.endswith(".json")]
            )
            max_ts = cur_sync_ts
            for ev_path in ev_entries:
                if os.path.getsize(ev_path) <= 0:
                    continue
                with open(ev_path, "r") as f:
                    ev = json.load(f)
                ev_ts = float(ev.get("ts", 0.0))
                if ev_ts > cur_sync_ts:
                    self._apply_event_to_index(working, ev)
                    if ev_ts > max_ts:
                        max_ts = ev_ts
                    changed = True
            cur_sync_ts = max_ts

        if changed:
            working["built_at"] = max(float(working.get("built_at", 0.0)), cur_sync_ts)
        return changed, working, manifest_mtime, events_mtime, cur_sync_ts

    def apply_server_sync_result(self, updated_index, manifest_mtime, events_mtime, sync_ts):
        self._last_manifest_mtime = manifest_mtime
        self._last_events_mtime = events_mtime
        self._last_sync_ts = sync_ts
        if updated_index is not None:
            self.index_data = updated_index
            self.cache_data = updated_index["items"]
            self._save_cache()

    def _save_cache(self):
        if self.cache_file and self.index_data is not None:
            self._write_pickle_atomic(self.cache_file, self.index_data)

    def _build_item_record(self, rel_path, name):
        versions = self.list_item_versions(rel_path, name)
        if not versions:
            return None
        current_version = versions[-1]
        container = self.get_item_container_path(rel_path, name)
        is_legacy = bool(self._has_item_files(container) and not self._has_version_children(container))
        meta = self.load_item_meta(rel_path, name, version=current_version)
        return {
            "name": name,
            "rel_path": (rel_path or "").replace("\\", "/").strip("/"),
            "versions": versions,
            "current_version": current_version,
            "meta": meta,
            "updated_at": float(meta.get("created_at", time.time())),
            "is_legacy": is_legacy
        }

    def _update_cache_item(self, rel_path, name):
        clean_rel = (rel_path or "").replace("\\", "/").strip("/")
        item_id = os.path.join(clean_rel, name).replace("\\", "/").strip("/")
        rec = self._build_item_record(clean_rel, name)
        if rec is None:
            self._emit_server_event("delete_item", {"item_id": item_id})
        else:
            self._emit_server_event("upsert_item", {"item_id": item_id, "record": rec})

    def _remove_cache_item(self, rel_path, name):
        clean_rel = (rel_path or "").replace("\\", "/").strip("/")
        item_id = os.path.join(clean_rel, name).replace("\\", "/").strip("/")
        self._emit_server_event("delete_item", {"item_id": item_id})

    def _remove_cache_folder(self, rel_path):
        clean_rel = (rel_path or "").replace("\\", "/").strip("/")
        if clean_rel:
            self._emit_server_event("delete_folder", {"rel_path": clean_rel})
    
    def get_item_container_path(self, relative_path, item_name):
        if not self.data_root:
            return ""
        safe_name = self._sanitize_name(item_name)
        if relative_path:
            return os.path.join(self.data_root, relative_path, safe_name)
        return os.path.join(self.data_root, safe_name)

    def list_item_versions(self, relative_path, item_name):
        container = self.get_item_container_path(relative_path, item_name)
        if not container or not os.path.exists(container):
            return []

        versions = []
        if self._has_item_files(container):
            versions.append("V1")

        for d in os.listdir(container):
            full = os.path.join(container, d)
            if os.path.isdir(full) and self._is_version_name(d) and self._has_item_files(full):
                versions.append(f"V{self._version_number(d)}")

        versions = sorted(set(versions), key=self._version_number)
        return versions

    def latest_item_version(self, relative_path, item_name):
        versions = self.list_item_versions(relative_path, item_name)
        return versions[-1] if versions else "V1"

    def _migrate_legacy_item(self, relative_path, item_name):
        container = self.get_item_container_path(relative_path, item_name)
        if not container or not os.path.exists(container) or not self._has_item_files(container):
            return container

        version_dir = os.path.join(container, "V1")
        if not os.path.exists(version_dir):
            os.makedirs(version_dir)

        for entry in os.listdir(container):
            if entry == "V1":
                continue
            source = os.path.join(container, entry)
            if entry in ("anim.json", "meta.json", "thumbnail.jpg", "preview_sequence") or entry.startswith("preview."):
                shutil.move(source, os.path.join(version_dir, entry))

        return version_dir

    def get_global_tags(self):
        if self.index_data is not None:
            return dict(self.index_data.get("tags", {}))
        if not self.data_root:
            return {}
        tag_file = os.path.join(self.data_root, "tags.json")
        if os.path.isfile(tag_file) and os.path.getsize(tag_file) > 0:
            with open(tag_file, 'r') as f:
                return json.load(f)
        return {}

    def update_global_tags(self, rel_path, tags):
        clean_id = (rel_path or "").replace("\\", "/").strip("/")
        current_tags = self.get_global_tags()
        if tags:
            current_tags[clean_id] = list(tags)
        else:
            current_tags.pop(clean_id, None)
        if self.data_root and self._is_server_writable():
            tag_file = os.path.join(self.data_root, "tags.json")
            self._write_json_atomic(tag_file, current_tags)
        self._emit_server_event("update_tags", {"item_id": clean_id, "tags": list(tags or [])})

    def get_structure(self):
        if self.index_data is not None:
            return self.index_data.get("structure", {})
        if not self.data_root or not os.path.isdir(self.data_root):
            return {}
        return self.build_index_snapshot().get("structure", {})

    def get_items_in_path(self, relative_path):
        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        if self.cache_data is not None:
            return sorted([c["name"] for c in self.cache_data.values() if c.get("rel_path", "") == clean_rel])
        if not self.data_root:
            return []
        target_root = os.path.join(self.data_root, clean_rel) if clean_rel else self.data_root
        if not os.path.isdir(target_root):
            return []
        found_items = []
        for entry in os.scandir(target_root):
            if entry.is_dir(follow_symlinks=False) and not entry.name.startswith("."):
                if self._has_item_files(entry.path) or self._has_version_children(entry.path):
                    found_items.append(entry.name)
        return sorted(found_items)

    def get_item_path(self, relative_path, item_name, version=None):
        container = self.get_item_container_path(relative_path, item_name)
        if not container:
            return ""

        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        item_id = os.path.join(clean_rel, self._sanitize_name(item_name)).replace("\\", "/").strip("/")
        if self.cache_data is not None and item_id in self.cache_data:
            rec = self.cache_data[item_id]
            if rec.get("is_legacy", False) and version in (None, "", "V1"):
                return container
            target_version = version or rec.get("current_version", "V1")
            return os.path.join(container, target_version)

        if self._has_item_files(container) and not self._has_version_children(container):
            if version in (None, "", "V1"):
                return container

        target_version = version or self.latest_item_version(relative_path, item_name)
        return os.path.join(container, target_version)

    def load_item_data(self, relative_path, item_name, version=None):
        path = self.get_item_path(relative_path, item_name, version=version)
        if not path: return None, None
        
        anim_path = os.path.join(path, "anim.json")
        meta_path = os.path.join(path, "meta.json")
        
        if not os.path.exists(anim_path) or not os.path.exists(meta_path):
            return None, None
            
        try:
            with open(anim_path, 'r') as f: anim_data = json.load(f)
            with open(meta_path, 'r') as f: metadata = json.load(f)
            metadata["version"] = version or os.path.basename(path) if self._is_version_name(os.path.basename(path)) else "V1"
            return anim_data, metadata
        except Exception as e:
            print(f"Load Error {path}: {e}")
            return None, None

    def load_item_meta(self, relative_path, item_name, version=None):
        path = self.get_item_path(relative_path, item_name, version=version)
        if not path: return {}

        meta_path = os.path.join(path, "meta.json")
        if not os.path.exists(meta_path): return {}

        with open(meta_path, 'r') as f: metadata = json.load(f)
        base = os.path.basename(path)
        metadata["version"] = version or base if self._is_version_name(base) else "V1"
        return metadata if isinstance(metadata, dict) else {}
    def save_item(self, name, relative_path, anim_data, metadata, thumb_source=None, preview_source=None, version_mode="replace", version=None):
        if not self.data_root: return None
        safe_name = self._sanitize_name(name)
        if not safe_name:
            return None

        container_path = self.get_item_container_path(relative_path, safe_name)
        if not os.path.exists(container_path):
            os.makedirs(container_path)

        existing_versions = self.list_item_versions(relative_path, safe_name)
        if self._has_item_files(container_path) and not self._has_version_children(container_path):
            self._migrate_legacy_item(relative_path, safe_name)
            existing_versions = self.list_item_versions(relative_path, safe_name)

        if version_mode == "new_version":
            next_num = self._version_number(existing_versions[-1]) + 1 if existing_versions else 1
            version_name = f"V{next_num}"
        else:
            version_name = version or (existing_versions[-1] if existing_versions else "V1")

        folder_path = os.path.join(container_path, version_name)
        if not os.path.exists(folder_path):
            os.makedirs(folder_path)

        with open(os.path.join(folder_path, "anim.json"), 'w') as f: json.dump(anim_data, f, indent=4)

        metadata["created_at"] = time.time()
        metadata["created_date"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        metadata["author"] = os.getenv('USERNAME') or os.getenv('USER') or 'Unknown'
        metadata["version"] = version_name
        metadata["version_index"] = self._version_number(version_name)
        
        with open(os.path.join(folder_path, "meta.json"), 'w') as f: json.dump(metadata, f, indent=4)

        # --- CRITICAL FIX: Prevent SameFileError when overwriting versions ---
        if thumb_source and os.path.exists(thumb_source):
            dest_thumb = os.path.join(folder_path, "thumbnail.jpg")
            if os.path.normpath(os.path.abspath(thumb_source)) != os.path.normpath(os.path.abspath(dest_thumb)):
                shutil.copy2(thumb_source, dest_thumb)
        
        if preview_source and os.path.exists(preview_source):
            ext = os.path.splitext(preview_source)[1]
            dest_preview = os.path.join(folder_path, f"preview{ext}")
            if os.path.normpath(os.path.abspath(preview_source)) != os.path.normpath(os.path.abspath(dest_preview)):
                shutil.copy2(preview_source, dest_preview)

        self._update_cache_item(relative_path, safe_name)

        return folder_path

    def _rewrite_version_metadata(self, version_path, version_name):
        meta_path = os.path.join(version_path, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path, 'r') as f:
                metadata = json.load(f)
            metadata["version"] = version_name
            metadata["version_index"] = self._version_number(version_name)
            with open(meta_path, 'w') as f:
                json.dump(metadata, f, indent=4)

    def delete_item_version(self, relative_path, item_name, version):
        container = self.get_item_container_path(relative_path, item_name)
        if not container or not os.path.exists(container):
            return False

        versions = self.list_item_versions(relative_path, item_name)
        if version not in versions:
            return False

        if len(versions) <= 1:
            return self.delete_item(relative_path, item_name)

        version_path = self.get_item_path(relative_path, item_name, version)
        if not version_path or not os.path.exists(version_path):
            return False

        shutil.rmtree(version_path)
        removed_index = self._version_number(version)

        for version_name in sorted(self.list_item_versions(relative_path, item_name), key=self._version_number):
            version_index = self._version_number(version_name)
            if version_index > removed_index:
                source = os.path.join(container, version_name)
                target_name = f"V{version_index - 1}"
                target = os.path.join(container, target_name)
                os.rename(source, target)
                self._rewrite_version_metadata(target, target_name)

        self._update_cache_item(relative_path, item_name)

        return True

    def delete_item(self, relative_path, item_name):
        path = self.get_item_container_path(relative_path, item_name)
        if path and os.path.exists(path):
            try: 
                shutil.rmtree(path)
                self._remove_cache_item(relative_path, item_name)
                return True
            except: return False
        return False
    
    def delete_folder(self, relative_path):
        if not self.data_root: return False
        path = os.path.join(self.data_root, relative_path)
        if os.path.exists(path):
            try: 
                shutil.rmtree(path)
                self._remove_cache_folder(relative_path)
                return True
            except: return False
        return False

    def rename_item(self, relative_path, old_name, new_name):
        safe_new = self._sanitize_name(new_name)
        if not safe_new:
            return False

        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        path = self.get_item_container_path(clean_rel, old_name)
        new_path = self.get_item_container_path(clean_rel, safe_new)

        if path and os.path.exists(path) and not os.path.exists(new_path):
            os.rename(path, new_path)
            old_id = os.path.join(clean_rel, old_name).replace("\\", "/").strip("/")
            new_id = os.path.join(clean_rel, safe_new).replace("\\", "/").strip("/")
            rec = self._build_item_record(clean_rel, safe_new)
            self._emit_server_event("rename_item", {"old_id": old_id, "new_id": new_id, "record": rec})
            return True
        return False

    def move_item(self, old_rel_path, new_rel_path, item_name):
        old_rel = (old_rel_path or "").replace("\\", "/").strip("/")
        new_rel = (new_rel_path or "").replace("\\", "/").strip("/")
        if old_rel == new_rel:
            return False

        old_root = self.get_item_container_path(old_rel, item_name)
        target_root = self.get_item_container_path(new_rel, item_name)
        if not old_root or not os.path.exists(old_root) or os.path.exists(target_root):
            return False

        parent_dir = os.path.dirname(target_root)
        if not os.path.isdir(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
        shutil.move(old_root, target_root)

        old_id = os.path.join(old_rel, item_name).replace("\\", "/").strip("/")
        new_id = os.path.join(new_rel, item_name).replace("\\", "/").strip("/")
        rec = self._build_item_record(new_rel, item_name)
        self._emit_server_event("move_item", {"old_id": old_id, "new_id": new_id, "record": rec})
        return True

    def get_selection_sets(self, relative_path):
        if not self.data_root: return {}
        path = os.path.join(self.data_root, relative_path if relative_path else "", "selection_sets.json")
        if os.path.exists(path):
            with open(path, 'r') as f: return json.load(f)
        return {}

    def save_selection_set(self, relative_path, set_name, controls):
        if not self.data_root: return False
        folder = os.path.join(self.data_root, relative_path if relative_path else "")
        if not os.path.exists(folder): os.makedirs(folder)
        path = os.path.join(folder, "selection_sets.json")
        sets = self.get_selection_sets(relative_path)
        sets[set_name] = controls
        with open(path, 'w') as f: json.dump(sets, f, indent=4)
        return True

    def delete_selection_set(self, relative_path, set_name):
        sets = self.get_selection_sets(relative_path)
        if set_name in sets:
            del sets[set_name]
            path = os.path.join(self.data_root, relative_path if relative_path else "", "selection_sets.json")
            with open(path, 'w') as f: json.dump(sets, f, indent=4)
            return True
        return False

    def rename_selection_set(self, relative_path, old_name, new_name):
        sets = self.get_selection_sets(relative_path)
        if old_name in sets and new_name not in sets:
            sets[new_name] = sets.pop(old_name)
            path = os.path.join(self.data_root, relative_path if relative_path else "", "selection_sets.json")
            with open(path, 'w') as f: json.dump(sets, f, indent=4)
            return True
        return False

    def get_resolved_sets(self, relative_path):
        local_sets = self.get_selection_sets(relative_path)
        use_inherited = local_sets.get("__use_inherited__", False)
        
        ancestor_list = []
        has_ancestor_sets = False
        
        if relative_path:
            parts = [p for p in relative_path.replace("\\", "/").split("/") if p]
            # Build from root down to immediate parent
            for i in range(len(parts)):
                parent_path = "/".join(parts[:i])
                parent_name = parts[i-1] if i > 0 else "Library Root"
                parent_sets = self.get_selection_sets(parent_path)
                valid = {k: v for k, v in parent_sets.items() if k != "__use_inherited__"}
                if valid:
                    has_ancestor_sets = True
                    if use_inherited: ancestor_list.append((parent_name, valid))
                    
        valid_local = {k: v for k, v in local_sets.items() if k != "__use_inherited__"}
        return valid_local, ancestor_list, use_inherited, has_ancestor_sets

    def set_inheritance_flag(self, relative_path, state):
        sets = self.get_selection_sets(relative_path)
        if state: sets["__use_inherited__"] = True
        elif "__use_inherited__" in sets: del sets["__use_inherited__"]
            
        folder = os.path.join(self.data_root, relative_path if relative_path else "")
        if not os.path.exists(folder): os.makedirs(folder)
        path = os.path.join(folder, "selection_sets.json")
        with open(path, 'w') as f: json.dump(sets, f, indent=4)

    # =====================================================================
    # VISUAL FOLDER META ENGINE (COLORS, ICONS, PINS)
    # =====================================================================
    
    def get_folder_meta(self, relative_path):
        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        if self.index_data is not None:
            return dict(self.index_data.get("folder_meta", {}).get(clean_rel, {}))
        if not self.data_root:
            return {}
        meta_file = os.path.join(self.data_root, clean_rel, "_folder_meta.json")
        if os.path.isfile(meta_file) and os.path.getsize(meta_file) > 0:
            with open(meta_file, 'r') as f:
                return json.load(f)
        return {}

    def set_folder_meta(self, relative_path, data):
        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        if not self.data_root or not clean_rel:
            return
        folder = os.path.join(self.data_root, clean_rel)
        if not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        meta_file = os.path.join(folder, "_folder_meta.json")

        current = self.get_folder_meta(clean_rel)
        current.update(data)
        self._write_json_atomic(meta_file, current)
        self._emit_server_event("folder_meta", {"rel_path": clean_rel, "data": current})

    def set_folder_meta_recursive(self, relative_path, data):
        clean_rel = (relative_path or "").replace("\\", "/").strip("/")
        if not self.data_root or not clean_rel or not isinstance(data, dict):
            return

        struct = self.get_structure()
        node = struct
        for part in clean_rel.split("/"):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return

        if not isinstance(node, dict) or not node:
            return

        stack = [(clean_rel, node)]
        while stack:
            cur_rel, cur_dict = stack.pop()
            for child_name, child_dict in cur_dict.items():
                child_rel = f"{cur_rel}/{child_name}"
                self.set_folder_meta(child_rel, data)
                if isinstance(child_dict, dict) and child_dict:
                    stack.append((child_rel, child_dict))

    def get_global_pinned_folders(self):
        if self.index_data is not None:
            fmeta = self.index_data.get("folder_meta", {})
            return sorted([p for p, m in fmeta.items() if isinstance(m, dict) and m.get("pin_global")])
        return []

    def create_folder(self, parent_rel, folder_name):
        if not self.data_root:
            return False
        safe_name = self._sanitize_name(folder_name)
        if not safe_name:
            return False
        clean_parent = (parent_rel or "").replace("\\", "/").strip("/")
        new_rel = f"{clean_parent}/{safe_name}" if clean_parent else safe_name
        target = os.path.join(self.data_root, new_rel)
        if not os.path.exists(target):
            os.makedirs(target, exist_ok=True)
            self._emit_server_event("create_folder", {"rel_path": new_rel})
            return True
        return False

    def rename_folder(self, old_rel, new_name):
        if not self.data_root or not old_rel:
            return False
        safe_new = self._sanitize_name(new_name)
        if not safe_new:
            return False
        clean_old = old_rel.replace("\\", "/").strip("/")
        old_path = os.path.join(self.data_root, clean_old)
        parent = os.path.dirname(old_path)
        new_path = os.path.join(parent, safe_new)

        if os.path.isdir(old_path) and not os.path.exists(new_path):
            os.rename(old_path, new_path)
            parent_rel = os.path.dirname(clean_old).replace("\\", "/").strip("/")
            new_rel = f"{parent_rel}/{safe_new}" if parent_rel else safe_new
            self._emit_server_event("rename_folder", {"old_rel": clean_old, "new_name": safe_new, "new_rel": new_rel})
            return True
        return False

    def delete_folder(self, rel_path):
        if not self.data_root or not rel_path:
            return False
        clean_rel = rel_path.replace("\\", "/").strip("/")
        target = os.path.join(self.data_root, clean_rel)
        if os.path.isdir(target):
            shutil.rmtree(target)
            self._remove_cache_folder(clean_rel)
            return True
        return False