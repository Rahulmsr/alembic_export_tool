from __future__ import absolute_import

import os
import re

import maya.cmds as cmds

try:
    from .config import asset_token, render_geo_set
except Exception:
    from config import asset_token, render_geo_set


try:
    string_types = (basestring,)
except NameError:
    string_types = (str,)


def asset_name_from_file(source_file):
    return os.path.splitext(os.path.basename(source_file))[0]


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


class CacheableScanner(object):
    def __init__(self, config_data):
        self.config_data = config_data

    def scan(self):
        rows = []
        camera_token = asset_token(self.config_data, "camera", "camera")
        character_token = asset_token(self.config_data, "character", "char")
        prop_token = asset_token(self.config_data, "prop", "prop")
        render_set = render_geo_set(self.config_data)
        component_identifiers = self.config_data.get("COMPONENT_IDENTIFIERS", {})

        for refnode in reference_nodes():
            try:
                source_file = _reference_filename(refnode)
            except Exception:
                continue

            if matches_token(camera_token, source_file):
                continue
            if not (
                matches_token(character_token, source_file)
                or matches_token(prop_token, source_file)
            ):
                continue

            try:
                namespace = cmds.referenceQuery(refnode, namespace=True)
            except Exception:
                namespace = ""
            namespace_name = namespace[1:] if namespace.startswith(":") else namespace
            set_name = "{0}:{1}".format(namespace_name, render_set)

            try:
                all_members = cmds.sets(set_name, query=True) or []
            except Exception as exc:
                print("Could not read cache set {0}: {1}".format(set_name, exc))
                continue

            groups = classify_members(all_members, component_identifiers)
            asset_name = asset_name_from_file(source_file)

            for group_name, members in groups.items():
                if not members:
                    continue
                rows.append(
                    {
                        "asset_name": asset_name,
                        "display_name": "{0} / {1}".format(asset_name, group_name),
                        "group_name": group_name,
                        "namespace": namespace_name,
                        "source_file": source_file,
                        "reference_node": str(refnode),
                        "members": members,
                    }
                )

        return rows


def classify_members(members, component_identifiers):
    regex_groups = {}
    catchall_groups = []

    for group_name, patterns in component_identifiers.items():
        if isinstance(patterns, string_types):
            patterns = [patterns]
        elif patterns is None:
            patterns = []

        if "*" in patterns:
            catchall_groups.append(group_name)
            patterns = [pattern for pattern in patterns if pattern != "*"]

        active_patterns = "|".join([pattern for pattern in patterns if pattern])
        if active_patterns:
            regex_groups[group_name] = active_patterns

    classified = {}
    for group_name in component_identifiers:
        classified[group_name] = []

    for member in members:
        short_name = str(member).split("|")[-1].split(":")[-1]
        matched = False

        for group_name, pattern in regex_groups.items():
            if re.search(pattern, short_name, re.IGNORECASE):
                classified[group_name].append(member)
                matched = True
                break

        if not matched:
            for group_name in catchall_groups:
                classified[group_name].append(member)

    return classified


def list_scene_cameras():
    cameras = []
    for shape in cmds.ls(type="camera") or []:
        try:
            if cmds.getAttr(shape + ".startupCamera"):
                continue
        except Exception:
            pass

        parents = cmds.listRelatives(shape, parent=True, fullPath=False) or []
        if not parents:
            continue

        transform = parents[0]
        display_name = transform.split("|")[-1]
        cameras.append(
            {
                "display_name": display_name,
                "transform": transform,
                "shape": shape,
                "export_name": "Camera",
            }
        )

    return cameras