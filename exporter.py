from __future__ import absolute_import

import os
import shutil

import maya.cmds as cmds

try:
    from .config import cache_settings
except Exception:
    from config import cache_settings


def _walk_next(path):
    return next(os.walk(path))


def build_cache_path(drive, cache_root, project_variant, group_c, group_d, folder, version):
    parts = [drive + ":"]
    if project_variant:
        parts.append(project_variant)
    parts += [cache_root, group_c, group_d, folder, version]
    return "/".join(parts).replace("\\", "/")


def scene_cache_groups(scene_name):
    normalized = (scene_name or "").replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) < 6:
        raise RuntimeError(
            "Scene path does not match expected project structure: {0}".format(
                scene_name or "<unsaved scene>"
            )
        )
    group_c = "/".join(parts[3:5])
    group_d = parts[5].split("_")[-1]
    return group_c, group_d


class CacheExporter(object):
    def __init__(self, config_data, frame_handle=0, project_variant=None, abc_flags=None):
        self.config_data = config_data
        self.frame_handle = frame_handle
        self.project_variant = project_variant
        self.abc_flags = abc_flags or config_data.get("ABC_EXPORT_FLAGS", {})
        self.smooth_nodes = []
        self.cache_path = self._create_cache_path()
        self.backup_path = self._create_backup_path()

    def _create_cache_path(self):
        scene_name = cmds.file(sceneName=True, query=True)
        group_c, group_d = scene_cache_groups(scene_name)
        cache_config = cache_settings(self.config_data)
        path = build_cache_path(
            self.config_data["PROJECTDRIVE"][0],
            cache_config.get("ROOT", "post/Unreal/shots"),
            self.project_variant,
            group_c,
            group_d,
            cache_config.get("FOLDER", "cache"),
            cache_config.get("VERSION", "001"),
        )
        if not os.path.exists(path):
            os.makedirs(path)
        return path

    def _create_backup_path(self):
        cache_config = cache_settings(self.config_data)
        backup_root_name = cache_config.get("BACKUP_FOLDER", "backUp")
        cache_folder_name = cache_config.get("FOLDER", "cache")
        dir_path = "/".join(os.path.dirname(self.cache_path).split("/")[:-1])
        backup_root = "/".join([dir_path, cache_folder_name, backup_root_name])
        version_path = "/".join([backup_root, "001"])

        if not os.path.exists(version_path):
            os.makedirs(version_path)
            return version_path

        dirs = _walk_next(backup_root)[1]
        next_version = "%03d" % (len(dirs) + 1)
        path = "/".join([backup_root, next_version])
        os.makedirs(path)
        return path

    def export_row(self, row_data):
        start_frame = cmds.playbackOptions(ast=True, q=True) - self.frame_handle
        end_frame = cmds.playbackOptions(aet=True, q=True) + self.frame_handle
        cache_name = "{0}_{1}.abc".format(row_data["namespace"], row_data["group_name"])
        output_file = "/".join([self.cache_path, cache_name]).replace("\\", "/")

        try:
            if row_data["smooth_value"]:
                cmds.select(row_data["members"])
                self._add_smooth_to_selected(row_data["smooth_value"])

            if os.path.isfile(output_file):
                shutil.copyfile(output_file, "/".join([self.backup_path, cache_name]))

            self._export_alembic(row_data["members"], output_file, start_frame, end_frame)
        finally:
            if self.smooth_nodes:
                try:
                    cmds.delete(self.smooth_nodes)
                except Exception:
                    pass
                self.smooth_nodes = []
            cmds.select(clear=True)

    def _export_alembic(self, nodes, output_file, start_frame, end_frame):
        job_args = ""
        for node in nodes:
            job_args += " -root {}".format(node if isinstance(node, str) else str(node))

        flag_map = (
            ("RENDERABLE_ONLY", "ro"),
            ("STRIP_NAMESPACES", "stripNamespaces"),
            ("UV_WRITE", "uvWrite"),
            ("WRITE_COLOR_SETS", "writeColorSets"),
            ("WRITE_FACE_SETS", "writeFaceSets"),
            ("WORLD_SPACE", "worldSpace"),
            ("WRITE_VISIBILITY", "writeVisibility"),
            ("WRITE_UV_SETS", "writeUVSets"),
        )
        for config_key, alembic_flag in flag_map:
            if self.abc_flags.get(config_key, True):
                job_args += " -{0}".format(alembic_flag)
        job_args += " -frameRange {0} {1}".format(start_frame, end_frame)
        job_args += " -file {}".format(output_file)

        cmds.AbcExport(jobArg=job_args, verbose=True)
        print("Exported alembic to {0}".format(output_file))

    def _add_smooth_to_selected(self, divisions):
        selected_objects = cmds.ls(selection=True)
        for obj in selected_objects:
            if cmds.objectType(obj) != "transform":
                continue
            if not cmds.listRelatives(obj, shapes=True):
                continue
            try:
                smoothed_obj = cmds.polySmooth(obj, dv=divisions)[0]
                cmds.setAttr(smoothed_obj + ".keepSelectionBorder", 1)
                cmds.setAttr(smoothed_obj + ".smoothUVs", 1)
                cmds.setAttr(smoothed_obj + ".keepBorder", 1)
                cmds.setAttr(smoothed_obj + ".roundness", 1)
                cmds.setAttr(smoothed_obj + ".pushStrength", 0.1)
                cmds.setAttr(smoothed_obj + ".subdivisionType", 2)
                self.smooth_nodes.append(smoothed_obj)
            except Exception:
                pass