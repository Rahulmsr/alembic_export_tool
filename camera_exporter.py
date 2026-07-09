from __future__ import absolute_import

import os

import maya.cmds as cmds

try:
    from .exporter import build_cache_path, scene_cache_groups
    from .config import cache_settings
except Exception:
    from exporter import build_cache_path, scene_cache_groups
    from config import cache_settings


CAMERA_ATTRS = (
    "horizontalFilmAperture",
    "verticalFilmAperture",
    "focalLength",
    "lensSqueezeRatio",
    "fStop",
    "focusDistance",
    "shutterAngle",
    "centerOfInterest",
)


class CameraExporter(object):
    def __init__(self, config_data, frame_handle=0, project_variant=None):
        self.config_data = config_data
        self.frame_handle = frame_handle
        self.project_variant = project_variant
        self.cache_path = self._create_cache_path()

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

    def export_camera(self, camera_data):
        camera_transform = camera_data["transform"]
        camera_shape = camera_data["shape"]
        export_name = camera_data.get("export_name") or "Camera"
        new_camera = None

        try:
            new_camera = cmds.camera(name=export_name + "_FBX")[0]
            for attr in CAMERA_ATTRS:
                source_attr = camera_shape + "." + attr
                target_attr = new_camera + "." + attr
                try:
                    cmds.connectAttr(source_attr, target_attr, force=True)
                except Exception:
                    try:
                        cmds.setAttr(target_attr, cmds.getAttr(source_attr))
                    except Exception:
                        pass

            start_frame = cmds.playbackOptions(ast=True, q=True) - self.frame_handle
            end_frame = cmds.playbackOptions(aet=True, q=True) + self.frame_handle
            parent_constraint = cmds.parentConstraint(camera_transform, new_camera, mo=False)
            scale_constraint = cmds.scaleConstraint(camera_transform, new_camera, mo=False)
            cmds.bakeResults(new_camera, simulation=True, t=(start_frame, end_frame))
            cmds.delete(parent_constraint, scale_constraint)

            output_path = os.path.join(self.cache_path, export_name + ".fbx").replace(
                "\\", "/"
            )
            cmds.select(new_camera, r=True)
            cmds.file(
                output_path,
                force=True,
                options="v=0;",
                typ="FBX export",
                pr=True,
                es=True,
            )
            print("Exported camera FBX to {0}".format(output_path))
            return output_path
        finally:
            try:
                cmds.select(clear=True)
            except Exception:
                pass
            keep_export_camera = self.config_data.get("CAMERA", {}).get(
                "KEEP_EXPORT_CAMERA", True
            )
            if not keep_export_camera and new_camera and cmds.objExists(new_camera):
                try:
                    cmds.delete(new_camera)
                except Exception:
                    pass