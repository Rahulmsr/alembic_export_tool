from __future__ import absolute_import

import os
import re

import maya.cmds as cmds
import maya.mel as mel

try:
    from .config import asset_token, reference_settings, rig_token
except Exception:
    from config import asset_token, reference_settings, rig_token


def _walk_next(path):
    return next(os.walk(path))


def matches_token(token, value):
    if not token:
        return False
    return re.search(token, value or "") is not None


def _is_shared_reference_node(refnode):
    short_name = str(refnode).split("|")[-1].split(":")[-1]
    return short_name == "sharedReferenceNode"


def _reference_filename(refnode):
    try:
        filename = cmds.referenceQuery(
            refnode, filename=True, withoutCopyNumber=True
        )
    except Exception:
        try:
            filename = cmds.referenceQuery(refnode, filename=True)
        except Exception:
            return ""
    return str(filename or "").replace("\\", "/").strip()


def _is_real_maya_reference_file(filename):
    if not filename:
        return False
    lowered = filename.lower()
    if lowered in ("unknown", "none"):
        return False
    return lowered.endswith((".ma", ".mb"))


def _is_loaded_reference_node(refnode):
    if _is_shared_reference_node(refnode):
        return False
    try:
        if not cmds.referenceQuery(refnode, isLoaded=True):
            return False
    except Exception:
        return False
    return _is_real_maya_reference_file(_reference_filename(refnode))


def reference_nodes():
    nodes = []
    for refnode in cmds.ls(type="reference") or []:
        if _is_loaded_reference_node(refnode):
            nodes.append(refnode)
    return nodes


class ReferenceLoader(object):
    def __init__(self, config_data):
        self.config_data = config_data

    def load_plugins(self):
        for plugin in (
            "AbcExport.mll",
            "AbcImport.mll",
            "animImportExport.mll",
            "fbxmaya.mll",
        ):
            try:
                if not cmds.pluginInfo(plugin, query=True, loaded=True):
                    cmds.loadPlugin(plugin)
            except Exception as exc:
                print("Could not load plugin {0}: {1}".format(plugin, exc))

    def prepare_scene(self):
        self.load_plugins()
        for panel in cmds.getPanel(type="modelPanel"):
            try:
                mel.eval("setRendererInModelPanel $gLegacyViewport {}".format(panel))
                cmds.modelEditor(panel, e=True, displayAppearance="boundingBox")
            except Exception:
                pass

    def load_and_update_references(self):
        self.prepare_scene()
        source_files = []
        reference_nodes_to_load = []
        seen_top_nodes = set()

        for refnode in reference_nodes():
            try:
                top_node = cmds.referenceQuery(
                    refnode, referenceNode=True, topReference=True
                )
                if top_node in seen_top_nodes or not _is_loaded_reference_node(top_node):
                    continue
                source_file = _reference_filename(top_node)
            except Exception:
                continue

            seen_top_nodes.add(top_node)
            source_files.append(source_file)
            reference_nodes_to_load.append(top_node)

        self._load_top_references(source_files, reference_nodes_to_load)
        self._load_child_references()

    def _latest_render_rig_file(self, source_file):
        source_file = str(source_file).replace("\\", "/")
        match = re.search("^(.+/([^/]+/RIG/))[^$]", source_file)
        if not match:
            return None

        file_name = os.path.basename(source_file)
        default_path = match.group(1)
        reference_config = reference_settings(self.config_data)
        revision_folder = reference_config.get("REVISION_FOLDER", "r")
        maya_rig_folder = reference_config.get("MAYA_RIG_FOLDER", "MARIG")
        rh_path = default_path + rig_token(self.config_data, "render", "RH")
        revision_path = "/".join([rh_path, revision_folder]).replace("\\", "/")

        if not os.path.exists(revision_path):
            print("FILE PATH NOT VALID {0}".format(revision_path))
            return None

        dirs = _walk_next(revision_path)[1]
        if not dirs:
            return None

        paths = [os.path.join(revision_path, directory) for directory in dirs]
        latest_version = max(paths, key=os.path.getmtime)
        return "/".join([latest_version, maya_rig_folder, file_name]).replace(
            "\\", "/"
        )

    def _load_top_references(self, source_files, reference_nodes_to_load):
        camera_token = asset_token(self.config_data, "camera", "camera")
        character_token = asset_token(self.config_data, "character", "char")
        prop_token = asset_token(self.config_data, "prop", "prop")

        for index, source_file in enumerate(source_files):
            try:
                if matches_token(camera_token, source_file):
                    cmds.file(
                        source_file,
                        f=True,
                        loadReferenceDepth="asPrefs",
                        loadReference=reference_nodes_to_load[index],
                    )
                    continue

                if matches_token(character_token, source_file) or matches_token(
                    prop_token, source_file
                ):
                    render_rig_file = self._latest_render_rig_file(source_file)
                    if render_rig_file:
                        cmds.file(
                            render_rig_file,
                            loadReferenceDepth="asPrefs",
                            loadReference=reference_nodes_to_load[index],
                        )
            except Exception as exc:
                print("FILE PATH NOT VALID {0}: {1}".format(source_file, exc))

    def _load_child_references(self):
        rh_token = rig_token(self.config_data, "render", "RH")
        background_extra_token = asset_token(
            self.config_data, "background_extra", "bge"
        )

        for refnode in reference_nodes():
            try:
                child_nodes = cmds.referenceQuery(
                    refnode, child=True, referenceNode=True
                ) or []
            except Exception:
                child_nodes = []

            for child_node in child_nodes:
                if not _is_loaded_reference_node(child_node):
                    continue

                try:
                    source_file = _reference_filename(child_node)
                except Exception:
                    continue

                try:
                    if matches_token(rh_token, source_file):
                        cmds.file(
                            source_file,
                            loadReferenceDepth="asPrefs",
                            loadReference=child_node,
                        )
                    elif matches_token(background_extra_token, source_file):
                        render_rig_file = self._latest_render_rig_file(source_file)
                        if render_rig_file:
                            cmds.file(
                                render_rig_file,
                                loadReferenceDepth="asPrefs",
                                loadReference=child_node,
                            )
                except Exception as exc:
                    print("FILE PATH NOT VALID {0}: {1}".format(source_file, exc))