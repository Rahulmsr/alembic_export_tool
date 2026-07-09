# Abc Cache Exporter - End-User Guide

The Abc Cache Exporter publishes referenced Maya geometry as Alembic (`.abc`) caches and can publish a scene camera as FBX. It finds cacheable references, groups geometry into configurable components, applies optional temporary smoothing, and writes files into the project's cache structure.

## Before you start

Make sure that:

- The Maya scene is saved in the studio project structure. The exporter derives sequence/shot folders from the scene path; an unsaved or unusually located scene cannot be exported.
- Character and prop rigs are loaded Maya references (`.ma` or `.mb`).
- Each cacheable reference contains the configured render geometry set (default: `render_geo_set`).
- The configured project drive is mounted and writable.
- Maya's Alembic and FBX plug-ins are available. The tool attempts to load `AbcExport.mll`, `AbcImport.mll`, `animImportExport.mll`, and `fbxmaya.mll`.

> **Scene change:** Preparing an export switches Maya model panels to the legacy viewport and bounding-box display. Save first if the current viewport setup matters.

## Open the exporter

Add the folder containing `alembic_export_tool` to Python's module search path, then run this in Maya's **Python** Script Editor or a shelf button:

```python
import sys

tools_root = r"D:\pipeline\alembic_export_tool"
if tools_root not in sys.path:
    sys.path.append(tools_root)

from alembic_export_tool import export_abc_cache
export_abc_cache.show_window()
```

The **Abc Cache Exporter** window opens and refreshes the asset list automatically.

## Export tab

![Abc Cache Exporter asset list](screenshots/asset_list.png)

### Project controls

| Control | What it does |
| --- | --- |
| **Project** | Selects `projects/<project>/preference.json`. Changing it reloads variants, Alembic defaults, smooth preferences, cameras, and cacheable assets. |
| **Project Variant** | Adds an optional directory immediately after the drive in the output path. A blank variant adds no directory. |
| **Preference** | Shows the active preference file. Confirm it before publishing. |

At startup, `PIPELINE_PROJECT` selects the project when that environment variable is set. Otherwise the first available project folder is used.

### Frame and camera controls

| Control | What it does |
| --- | --- |
| **Frame Handle** | Extends both sides of the playback range by 0-100 frames. Range `1001-1100` with handle `5` exports `996-1105`. |
| **Camera** | Lists every non-startup camera. Maya's default cameras are excluded. |
| **Export camera FBX** | Publishes the selected camera as `Camera.fbx`, alone or with geometry. |

Camera export creates and bakes `Camera_FBX` over the handled frame range. Transform animation and aperture, focal length, lens squeeze, f-stop, focus distance, shutter angle, and center of interest are transferred.

### Alembic Export Flags

These checkboxes affect the current export. Project defaults are set on the Config tab.

| Flag | Effect |
| --- | --- |
| **ro (Renderable Only)** | Exports only renderable objects. Disable when hidden/non-renderable geometry is required. |
| **stripNamespaces** | Removes Maya namespaces from names stored in the Alembic hierarchy. |
| **uvWrite** | Writes UV coordinates. Keep enabled for textured geometry. |
| **writeColorSets** | Writes Maya color-set/vertex-color data. |
| **writeFaceSets** | Writes face sets, commonly needed for material assignments. |
| **worldSpace** | Stores transforms in world space so the cache lines up with the shot. |
| **writeVisibility** | Writes animated visibility. |
| **writeUVSets** | Writes all UV sets rather than only primary UV data. |

Disabling unused data can reduce cache size, but only do so when the Unreal workflow does not need it.

### Asset / Component list

Top-level rows are referenced asset namespaces. Their children are components that become separate Alembic files.

| Item | Behavior |
| --- | --- |
| **Checkbox** | Includes/excludes an asset or component. A parent controls all children; a partially checked parent means only some children are selected. |
| **Asset / Component** | Shows the namespace and configured component identifier. Selecting a row also selects its member geometry in Maya. |
| **Smooth Value** | Applies 0-100 polygon smooth divisions immediately before export. Temporary smooth nodes are deleted after each cache. |
| **Save** | Supervisor-only. Persists an asset default or component override. |

Changing an asset smooth value updates children without their own override. Changing a component creates an override. Unsaved changed rows are highlighted; they affect the current export but are lost on refresh/restart. A supervisor must press that row's **Save** button to make the value persistent.

### Action buttons

| Button | What it does |
| --- | --- |
| **Refresh** | Rescans loaded references, cameras, component membership, and saved smooth preferences. |
| **Update References** | Loads required plug-ins, reloads cameras, and attempts to replace character/prop animation rigs with the latest configured render rig, then refreshes. |
| **Select All / Deselect All** | Toggles every component export checkbox. |
| **Export Selected** | Exports checked components and, when enabled, the selected camera. |

> **Use Update References deliberately.** It can replace loaded character, prop, and background-extra references. Save the scene first.

## Export a cache

1. Save the scene and set the playback range.
2. Choose **Project** and **Project Variant**.
3. Enter the **Frame Handle**.
4. Use **Update References** if the latest render rigs are required; otherwise use **Refresh**.
5. Check the required components.
6. Review **Smooth Value** and **Alembic Export Flags**.
7. If needed, choose a camera and enable **Export camera FBX**.
8. Press **Export Selected**.

Geometry is exported one component at a time. Maya selection is cleared after each cache. If no component is checked and camera export is disabled, nothing is published.

## Config tab (supervisors)

The **Config** tab and smooth **Save** buttons appear only when `SUPERVISOR` is `1`, `true`, `yes`, or `on` before the tool opens:

```python
import os
os.environ["SUPERVISOR"] = "1"

from alembic_export_tool import export_abc_cache
export_abc_cache.show_window()
```

![Abc Cache Exporter configuration](screenshots/settings.png)

Changes are inactive until **Save Config** is pressed. Saving writes the complete configuration to the preference path, reloads the UI, and preserves smooth preferences.

### Project Info

| Setting | Description |
| --- | --- |
| **Project Name** | Project identifier and preference-folder name. A new name writes `projects/<new name>/preference.json`. Use a stable pipeline-safe name without slashes. |
| **Project Drive** | One Windows drive letter, without `:` (for example, `L`). |
| **Project Variants** | Optional output-root choices. Type a value and press **Add Variant**; choose one and press **Remove Variant** to delete it. Keep a blank entry when no variant directory is needed. |

### ABC_EXPORT_FLAGS

Sets project defaults for the eight Export-tab flags. Artists can still change them for the current export. See [Alembic Export Flags](#alembic-export-flags).

### CACHE

| Setting | Description |
| --- | --- |
| **ROOT** | Base path below drive/variant and above scene-derived sequence/shot directories. Forward slashes are recommended. |
| **FOLDER** | Cache directory name, normally `cache`. |
| **VERSION** | Active publish version, normally zero-padded (`001`). It is not incremented automatically. |
| **BACKUP_FOLDER** | Folder for historical copies of Alembics that are about to be overwritten, normally `backUp`. |

### REFERENCE / ASSET_TYPES

These are regular-expression tokens matched **case-sensitively** against referenced file paths.

| Setting | Used for |
| --- | --- |
| **background** | Identifies background references. |
| **background_extra** | Identifies background-extra child references eligible for render-rig updates. |
| **camera** | Identifies camera references; excludes them from geometry scanning and reloads them during updates. |
| **character** | Identifies cacheable/updateable character references. |
| **prop** | Identifies cacheable/updateable prop references. |

Use specific tokens that cannot accidentally match unrelated paths. These are regex values, so escape special characters when they must be literal.

### REFERENCE / RIG_TYPES

| Setting | Used for |
| --- | --- |
| **animation** | Token representing animation rigs in the naming convention. Stored for pipeline configuration. |
| **render** | Token used to locate render-rig directories and recognize render-rig child references during **Update References**. |

### REFERENCE / Folders

| Setting | Used for |
| --- | --- |
| **MAYA_RIG_FOLDER** | Maya-file subfolder inside a render-rig revision. |
| **REVISION_FOLDER** | Folder containing render-rig revisions. The most recently modified revision directory is chosen. |

Reference updating expects the source path to contain an asset `RIG` directory. It combines the render token, revision folder, latest revision, Maya rig folder, and original filename. A different studio structure produces `FILE PATH NOT VALID`.

### SETS

| Setting | Description |
| --- | --- |
| **RENDER_GEO** | Maya set name inside each cacheable reference, without namespace. For namespace `hero`, the exporter queries `hero:<value>`. Only its members are considered. |

### COMPONENT_IDENTIFIERS

Identifiers split the render set into named rows/files. Each has:

- **Identifier Name** - component/cache group name, such as `BODY_COMPONENTS`.
- Editable Python regular-expression patterns matched case-insensitively against each member's short node name.
- Optional `*`, making that identifier a catch-all for otherwise unmatched members.

Use **Add Identifier**, **Add Pattern**, **Remove Selected**, and **Delete Identifier** to manage groups.

| Identifier | Example patterns | Result |
| --- | --- | --- |
| `EYE_COMPONENTS` | `eye_\w+`, `\w+_eye`, `\w+_eye_\w+` | Captures common eye naming styles. |
| `BODY_COMPONENTS` | `*` | Receives members not matched by a regex group. |

Classification rules:

- Each member goes to the **first** matching regex group.
- A member matching no regex is added to every group containing `*`.
- An unmatched member with no catch-all is omitted.
- Empty identifier names/patterns are discarded on save.
- Invalid regex makes refresh fail; test complex expressions before rollout.

## Output paths, names, and backups

The output directory is:

```text
<PROJECTDRIVE>:/<PROJECT_VARIANT>/<CACHE.ROOT>/<scene groups>/<CACHE.FOLDER>/<CACHE.VERSION>
```

The blank variant is omitted. Scene groups come from the saved Maya scene path and depend on the studio hierarchy.

Files are named:

```text
<reference_namespace>_<component_identifier>.abc
Camera.fbx
```

Example: `hero_BODY_COMPONENTS.abc`, `hero_EYE_COMPONENTS.abc`, and `Camera.fbx`.

Before overwriting an Alembic, the old file is copied to an incrementing backup directory:

```text
.../<CACHE.FOLDER>/<BACKUP_FOLDER>/001/
.../<CACHE.FOLDER>/<BACKUP_FOLDER>/002/
```

A new backup version is created when a geometry export begins. Only pre-existing Alembics are copied; camera FBX files are not backed up by this mechanism.

## Troubleshooting

### The asset list is empty

- Confirm character/prop references are loaded `.ma` or `.mb` files.
- Confirm paths match the configured character/prop tokens.
- Confirm each reference contains `<namespace>:<SETS.RENDER_GEO>`.
- Press **Refresh** after changing references.

### Refresh Failed

- Check for invalid regex in **COMPONENT_IDENTIFIERS** or **ASSET_TYPES**.
- Confirm the render set exists and contains valid members.
- Review Maya's Script Editor for the named set/path.

### Scene path does not match expected project structure

Save the scene in the required studio sequence/shot hierarchy. The exporter needs enough path segments to derive cache groups.

### Reference Update Failed / FILE PATH NOT VALID

Check the source `RIG` structure, render rig token, `REVISION_FOLDER`, `MAYA_RIG_FOLDER`, and that at least one revision contains a rig with the original filename.

### No exportable camera found

Create/load a non-startup camera, press **Refresh**, select it, and retry.

### Smooth values reset after refresh

Temporary values are session-only. A supervisor must press the row's **Save** button to persist an asset default or component override.

### The cache is in the wrong folder

Verify **Project**, **Project Variant**, saved scene path, **PROJECTDRIVE**, and all **CACHE** values. The displayed preference path is the quickest way to spot the wrong project.
