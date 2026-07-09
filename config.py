from __future__ import absolute_import

import copy
import json
import os

SCRIPT_LOC = os.path.dirname(__file__)
PROJECTS_ROOT = os.path.join(SCRIPT_LOC, "projects").replace("\\", "/")


DEFAULT_PREFERENCES = {
    "PROJECTNAME": "default",
    "PROJECT_VARIANTS": [""],
    "PROJECTDRIVE": ["L"],
    "REFERENCE": {
        "ASSET_TYPES": {
            "background": "bg",
            "background_extra": "bge",
            "camera": "camera",
            "character": "char",
            "prop": "prop",
        },
        "RIG_TYPES": {"animation": "anim", "render": "render"},
        "REVISION_FOLDER": "r",
        "MAYA_RIG_FOLDER": "rig",
    },
    "CACHE": {
        "ROOT": "seq_name/shot_name/",
        "FOLDER": "cache",
        "VERSION": "001",
        "BACKUP_FOLDER": "backUp",
    },
    "SETS": {"RENDER_GEO": "render_geo_set"},
    "ABC_EXPORT_FLAGS": {
        "RENDERABLE_ONLY": True,
        "STRIP_NAMESPACES": True,
        "UV_WRITE": True,
        "WRITE_COLOR_SETS": True,
        "WRITE_FACE_SETS": True,
        "WORLD_SPACE": True,
        "WRITE_VISIBILITY": True,
        "WRITE_UV_SETS": True,
    },
    "COMPONENT_IDENTIFIERS": {"BODY_COMPONENTS": ["*"]},
    "SMOOTH_PREFERENCES": {"assets": {}},
}


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def is_supervisor():
    return _truthy(os.getenv("SUPERVISOR", ""))


def read_json(path, default=None):
    if default is None:
        default = {}
    if not os.path.isfile(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r") as handle:
            return json.load(handle)
    except Exception as exc:
        print("Could not read JSON {0}: {1}".format(path, exc))
        return copy.deepcopy(default)


def write_json(path, data):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)


def project_name_from_config(config_data):
    project = config_data.get("PROJECTNAME", "default")
    if isinstance(project, (list, tuple)):
        return str(project[0] if project else "default")
    return str(project or "default")


def discover_project_names():
    if not os.path.isdir(PROJECTS_ROOT):
        return []

    project_names = []
    for name in sorted(os.listdir(PROJECTS_ROOT)):
        pref_path = os.path.join(PROJECTS_ROOT, name, "preference.json")
        if os.path.isfile(pref_path):
            project_names.append(name)
    return project_names


def active_project_name(project_name=None):
    if project_name:
        return str(project_name)

    env_project = os.getenv("PIPELINE_PROJECT")
    if env_project:
        return str(env_project)

    projects = discover_project_names()
    if projects:
        return projects[0]

    return "default"


def reference_settings(config_data):
    return config_data.get("REFERENCE", {})


def asset_types(config_data):
    return reference_settings(config_data).get("ASSET_TYPES", {})


def asset_token(config_data, name, default=""):
    return asset_types(config_data).get(name, default)


def rig_token(config_data, name, default=""):
    return reference_settings(config_data).get("RIG_TYPES", {}).get(name, default)


def cache_settings(config_data):
    return config_data.get("CACHE", {})


def render_geo_set(config_data):
    sets_config = config_data.get("SETS", {})
    if isinstance(sets_config, dict):
        return sets_config.get("RENDER_GEO", "render_geo_set")
    if sets_config:
        return sets_config[0]
    return "render_geo_set"


class ProjectStore(object):
    def __init__(self, project_name=None):
        self.project_name = active_project_name(project_name)
        self.project_root = os.path.join(PROJECTS_ROOT, self.project_name).replace(
            "\\", "/"
        )
        self.preference_path = os.path.join(
            self.project_root, "preference.json"
        ).replace("\\", "/")

    def _default_preferences(self):
        data = copy.deepcopy(DEFAULT_PREFERENCES)
        data["PROJECTNAME"] = self.project_name
        return data

    def read_preferences(self):
        preferences = self._default_preferences()
        stored = read_json(self.preference_path, default={})
        preferences.update(stored)
        preferences["PROJECTNAME"] = project_name_from_config(preferences)
        return preferences

    def save_preferences(self, preferences):
        preferences = copy.deepcopy(preferences)
        preferences["PROJECTNAME"] = project_name_from_config(preferences)
        self.project_name = preferences["PROJECTNAME"]
        self.project_root = os.path.join(PROJECTS_ROOT, self.project_name).replace(
            "\\", "/"
        )
        self.preference_path = os.path.join(
            self.project_root, "preference.json"
        ).replace("\\", "/")
        write_json(self.preference_path, preferences)

    def read_config(self):
        return self.read_preferences()

    def save_config(self, config_data):
        current = self.read_preferences()
        current.update(config_data)
        self.save_preferences(current)

    def read_smooth_preferences(self):
        return self.read_preferences().get("SMOOTH_PREFERENCES", {"assets": {}})

    def save_smooth_preferences(self, preferences):
        current = self.read_preferences()
        current["SMOOTH_PREFERENCES"] = preferences
        self.save_preferences(current)

    def read_project_variants(self):
        return self.read_preferences().get("PROJECT_VARIANTS", [""])

    def save_project_variants(self, variants):
        current = self.read_preferences()
        current["PROJECT_VARIANTS"] = variants
        self.save_preferences(current)
