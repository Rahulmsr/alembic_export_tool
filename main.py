from __future__ import absolute_import

import maya.cmds as cmds
from PySide2 import QtCore, QtGui, QtWidgets

try:
    from .camera_exporter import CameraExporter
    from .config import ProjectStore, discover_project_names, is_supervisor
    from .exporter import CacheExporter
    from .maya_window import get_maya_window
    from .references import ReferenceLoader
    from .scanner import CacheableScanner, list_scene_cameras
except Exception:
    from camera_exporter import CameraExporter
    from config import ProjectStore, discover_project_names, is_supervisor
    from exporter import CacheExporter
    from maya_window import get_maya_window
    from references import ReferenceLoader
    from scanner import CacheableScanner, list_scene_cameras


try:
    string_types = (basestring,)
except NameError:
    string_types = (str,)


ABC_FLAG_LABELS = (
    ("RENDERABLE_ONLY", "ro (Renderable Only)"),
    ("STRIP_NAMESPACES", "stripNamespaces"),
    ("UV_WRITE", "uvWrite"),
    ("WRITE_COLOR_SETS", "writeColorSets"),
    ("WRITE_FACE_SETS", "writeFaceSets"),
    ("WORLD_SPACE", "worldSpace"),
    ("WRITE_VISIBILITY", "writeVisibility"),
    ("WRITE_UV_SETS", "writeUVSets"),
)


def _safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _safe_bool(value, default=True):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class CacheExporterWindow(QtWidgets.QMainWindow):
    def __init__(self, parent=None):
        super(CacheExporterWindow, self).__init__(parent)
        self.store = ProjectStore()
        self.project_names = discover_project_names()
        self.config_data = self.store.read_config()
        self.preferences = self.store.read_smooth_preferences()
        self.rows = []
        self.cameras = []
        self._supervisor = is_supervisor()
        self._updating_table = False

        self.setWindowTitle("Abc Cache Exporter")
        self.resize(980, 620)
        self._build_ui()
        self.refresh_cacheable_assets()

    def _build_ui(self):
        tabs = QtWidgets.QTabWidget()
        self.setCentralWidget(tabs)

        export_page = QtWidgets.QWidget()
        export_layout = QtWidgets.QVBoxLayout(export_page)

        project_controls = QtWidgets.QHBoxLayout()
        self.project_cb = QtWidgets.QComboBox()
        self.project_cb.addItems([str(item) for item in self.project_names])
        project_index = self.project_cb.findText(self.store.project_name)
        if project_index >= 0:
            self.project_cb.setCurrentIndex(project_index)

        self.variant_cb = QtWidgets.QComboBox()
        self.variant_cb.addItems(
            [str(item) for item in self.store.read_project_variants()]
        )
        self.frame_handle_sb = QtWidgets.QSpinBox()
        self.frame_handle_sb.setRange(0, 100)
        self.frame_handle_sb.setValue(0)
        self.camera_cb = QtWidgets.QComboBox()
        self.export_camera_fbx_cb = QtWidgets.QCheckBox("Export camera FBX")
        refresh_btn = QtWidgets.QPushButton("Refresh")
        update_refs_btn = QtWidgets.QPushButton("Update References")
        self.select_all_btn = QtWidgets.QPushButton("Select All")
        export_btn = QtWidgets.QPushButton("Export Selected")

        project_controls.addWidget(QtWidgets.QLabel("Project"))
        project_controls.addWidget(self.project_cb)
        project_controls.addWidget(QtWidgets.QLabel("Project Variant"))
        project_controls.addWidget(self.variant_cb)
        project_controls.addStretch()
        export_layout.addLayout(project_controls)

        export_controls = QtWidgets.QHBoxLayout()
        export_controls.addWidget(QtWidgets.QLabel("Frame Handle"))
        export_controls.addWidget(self.frame_handle_sb)
        export_controls.addWidget(QtWidgets.QLabel("Camera"))
        export_controls.addWidget(self.camera_cb)
        export_controls.addWidget(self.export_camera_fbx_cb)
        export_controls.addStretch()
        export_layout.addLayout(export_controls)

        self.path_label = QtWidgets.QLabel(
            "Preference: {0}".format(self.store.preference_path)
        )
        export_layout.addWidget(self.path_label)

        self.abc_flag_checks = {}
        abc_group = QtWidgets.QGroupBox("Alembic Export Flags")
        abc_layout = QtWidgets.QGridLayout(abc_group)
        flag_defaults = self.config_data.get("ABC_EXPORT_FLAGS", {})
        for index, flag_data in enumerate(ABC_FLAG_LABELS):
            config_key, label = flag_data
            checkbox = QtWidgets.QCheckBox(label)
            checkbox.setChecked(_safe_bool(flag_defaults.get(config_key, True)))
            self.abc_flag_checks[config_key] = checkbox
            abc_layout.addWidget(checkbox, index // 3, index % 3)
        export_layout.addWidget(abc_group)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setColumnCount(4 if self._supervisor else 3)
        labels = ["", "Asset / Component", "Smooth Value"]
        if self._supervisor:
            labels.append("Save")
        self.tree.setHeaderLabels(labels)
        self.tree.setRootIsDecorated(True)
        self.tree.setAllColumnsShowFocus(True)
        self.tree.setColumnWidth(0, 70)
        self.tree.setColumnWidth(1, 420)
        self.tree.setColumnWidth(2, 120)
        export_layout.addWidget(self.tree)

        bottom_buttons = QtWidgets.QHBoxLayout()
        bottom_buttons.addStretch()
        bottom_buttons.addWidget(refresh_btn)
        bottom_buttons.addWidget(update_refs_btn)
        bottom_buttons.addWidget(self.select_all_btn)
        bottom_buttons.addWidget(export_btn)
        export_layout.addLayout(bottom_buttons)

        self.project_cb.activated[str].connect(self.change_project)
        refresh_btn.clicked.connect(self.refresh_cacheable_assets)
        update_refs_btn.clicked.connect(self.update_references)
        self.select_all_btn.clicked.connect(self.toggle_all_publish_items)
        export_btn.clicked.connect(self.export_selected_rows)
        self.tree.itemChanged.connect(self._on_tree_item_changed)
        self.tree.itemSelectionChanged.connect(self._select_tree_item_members)
        tabs.addTab(export_page, "Export")

        if self._supervisor:
            tabs.addTab(self._build_config_page(), "Config")

    def _build_config_page(self):
        page = QtWidgets.QWidget()
        page_layout = QtWidgets.QVBoxLayout(page)

        self.preference_path_label = QtWidgets.QLabel(self.store.preference_path)
        page_layout.addWidget(QtWidgets.QLabel("Preference File"))
        page_layout.addWidget(self.preference_path_label)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        page_layout.addWidget(scroll)

        content = QtWidgets.QWidget()
        self.config_form_layout = QtWidgets.QVBoxLayout(content)
        self.config_form_layout.setContentsMargins(6, 6, 6, 6)
        self.config_form_layout.setSpacing(8)
        scroll.setWidget(content)

        self._build_config_form()

        save_btn = QtWidgets.QPushButton("Save Config")
        page_layout.addWidget(save_btn)
        save_btn.clicked.connect(self.save_config_tab)
        return page

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            elif child_layout is not None:
                self._clear_layout(child_layout)

    def _line_edit(self, value):
        edit = QtWidgets.QLineEdit(str(value if value is not None else ""))
        return edit

    def _form_group(self, title):
        group = QtWidgets.QGroupBox(title)
        layout = QtWidgets.QFormLayout(group)
        layout.setLabelAlignment(QtCore.Qt.AlignRight)
        self.config_form_layout.addWidget(group)
        return group, layout

    def _add_grid_field(self, layout, index, label, widget):
        row = index // 2
        column = (index % 2) * 2
        label_widget = QtWidgets.QLabel(label)
        label_widget.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        layout.addWidget(label_widget, row, column)
        layout.addWidget(widget, row, column + 1)

    def _build_config_form(self):
        self._clear_layout(self.config_form_layout)
        self.config_fields = {}
        self.config_abc_checks = {}
        self.asset_type_fields = {}
        self.rig_type_fields = {}
        self.reference_folder_fields = {}
        self.set_fields = {}
        self.component_identifier_widgets = []

        self._build_project_section()
        self._build_abc_section()
        self._build_cache_section()
        self._build_reference_section()
        self._build_sets_section()
        self._build_component_identifier_section()
        self.config_form_layout.addStretch()

    def _build_project_section(self):
        group = QtWidgets.QGroupBox("Project Info")
        layout = QtWidgets.QGridLayout(group)
        self.config_form_layout.addWidget(group)

        self.project_name_edit = self._line_edit(
            self.config_data.get("PROJECTNAME", "")
        )
        project_drive = self.config_data.get("PROJECTDRIVE", [""])
        if isinstance(project_drive, (list, tuple)):
            project_drive = project_drive[0] if project_drive else ""
        self.project_drive_edit = self._line_edit(project_drive)
        self.project_drive_edit.setFixedWidth(48)
        self.project_drive_edit.setMaxLength(1)
        self.project_drive_edit.setValidator(
            QtGui.QRegExpValidator(QtCore.QRegExp("[A-Za-z]"), self.project_drive_edit)
        )
        self.project_variant_edit_cb = QtWidgets.QComboBox()
        self.project_variant_edit_cb.setEditable(True)
        self.project_variant_edit_cb.addItems(
            [str(item) for item in self.config_data.get("PROJECT_VARIANTS", [""])]
        )
        add_variant_btn = QtWidgets.QPushButton("Add Variant")
        remove_variant_btn = QtWidgets.QPushButton("Remove Variant")
        variant_buttons = QtWidgets.QHBoxLayout()
        variant_buttons.addWidget(self.project_variant_edit_cb)
        variant_buttons.addWidget(add_variant_btn)
        variant_buttons.addWidget(remove_variant_btn)
        add_variant_btn.clicked.connect(self._add_project_variant)
        remove_variant_btn.clicked.connect(self._remove_project_variant)

        layout.addWidget(QtWidgets.QLabel("Project Name"), 0, 0)
        layout.addWidget(self.project_name_edit, 0, 1, 1, 3)
        layout.addWidget(QtWidgets.QLabel("Project Drive"), 1, 0)
        layout.addWidget(self.project_drive_edit, 1, 1)
        layout.addWidget(QtWidgets.QLabel("Project Variants"), 1, 2)
        layout.addLayout(variant_buttons, 1, 3)
        layout.setColumnStretch(3, 1)

    def _build_abc_section(self):
        group = QtWidgets.QGroupBox("ABC_EXPORT_FLAGS")
        layout = QtWidgets.QGridLayout(group)
        flag_defaults = self.config_data.get("ABC_EXPORT_FLAGS", {})
        for index, flag_data in enumerate(ABC_FLAG_LABELS):
            config_key, label = flag_data
            checkbox = QtWidgets.QCheckBox(label)
            checkbox.setChecked(_safe_bool(flag_defaults.get(config_key, True)))
            self.config_abc_checks[config_key] = checkbox
            layout.addWidget(checkbox, index // 3, index % 3)
        self.config_form_layout.addWidget(group)

    def _build_cache_section(self):
        group = QtWidgets.QGroupBox("CACHE")
        layout = QtWidgets.QGridLayout(group)
        self.config_form_layout.addWidget(group)
        cache_data = self.config_data.get("CACHE", {})
        for index, key in enumerate(("ROOT", "FOLDER", "VERSION", "BACKUP_FOLDER")):
            edit = self._line_edit(cache_data.get(key, ""))
            self.config_fields[("CACHE", key)] = edit
            self._add_grid_field(layout, index, key, edit)
        layout.setColumnStretch(1, 1)
        layout.setColumnStretch(3, 1)

    def _build_reference_section(self):
        reference_data = self.config_data.get("REFERENCE", {})
        reference_group = QtWidgets.QGroupBox("REFERENCE")
        reference_layout = QtWidgets.QVBoxLayout(reference_group)
        self.config_form_layout.addWidget(reference_group)

        asset_group = QtWidgets.QGroupBox("ASSET_TYPES")
        asset_layout = QtWidgets.QGridLayout(asset_group)
        for index, item in enumerate(
            sorted(reference_data.get("ASSET_TYPES", {}).items())
        ):
            key, value = item
            edit = self._line_edit(value)
            self.asset_type_fields[key] = edit
            self._add_grid_field(asset_layout, index, key, edit)
        asset_layout.setColumnStretch(1, 1)
        asset_layout.setColumnStretch(3, 1)
        reference_layout.addWidget(asset_group)

        lower_layout = QtWidgets.QVBoxLayout()
        reference_layout.addLayout(lower_layout)

        rig_group = QtWidgets.QGroupBox("RIG_TYPES")
        rig_layout = QtWidgets.QGridLayout(rig_group)
        for index, item in enumerate(
            sorted(reference_data.get("RIG_TYPES", {}).items())
        ):
            key, value = item
            edit = self._line_edit(value)
            self.rig_type_fields[key] = edit
            self._add_grid_field(rig_layout, index, key, edit)
        rig_layout.setColumnStretch(1, 1)
        rig_layout.setColumnStretch(3, 1)
        lower_layout.addWidget(rig_group)

        folders_group = QtWidgets.QGroupBox("Folders")
        folders_layout = QtWidgets.QGridLayout(folders_group)
        for index, key in enumerate(("MAYA_RIG_FOLDER", "REVISION_FOLDER")):
            edit = self._line_edit(reference_data.get(key, ""))
            self.reference_folder_fields[key] = edit
            self._add_grid_field(folders_layout, index, key, edit)
        folders_layout.setColumnStretch(1, 1)
        folders_layout.setColumnStretch(3, 1)
        lower_layout.addWidget(folders_group)

    def _build_sets_section(self):
        group, layout = self._form_group("SETS")
        sets_data = self.config_data.get("SETS", {})
        render_geo = sets_data.get("RENDER_GEO", "render_geo_set")
        edit = self._line_edit(render_geo)
        self.set_fields["RENDER_GEO"] = edit
        layout.addRow("RENDER_GEO", edit)

    def _build_component_identifier_section(self):
        group = QtWidgets.QGroupBox("COMPONENT_IDENTIFIERS")
        layout = QtWidgets.QVBoxLayout(group)
        add_btn = QtWidgets.QPushButton("Add Identifier")
        layout.addWidget(add_btn)
        self.component_identifier_container = QtWidgets.QVBoxLayout()
        layout.addLayout(self.component_identifier_container)
        add_btn.clicked.connect(lambda: self._add_component_identifier_group("", []))
        self.config_form_layout.addWidget(group)

        for name, patterns in sorted(
            self.config_data.get("COMPONENT_IDENTIFIERS", {}).items()
        ):
            self._add_component_identifier_group(name, patterns)

    def _add_project_variant(self):
        text = self.project_variant_edit_cb.currentText()
        existing = [
            self.project_variant_edit_cb.itemText(i)
            for i in range(self.project_variant_edit_cb.count())
        ]
        if text not in existing:
            self.project_variant_edit_cb.addItem(text)
            self.project_variant_edit_cb.setCurrentIndex(
                self.project_variant_edit_cb.findText(text)
            )

    def _remove_project_variant(self):
        index = self.project_variant_edit_cb.currentIndex()
        if index >= 0:
            self.project_variant_edit_cb.removeItem(index)

    def _add_component_identifier_group(self, name, patterns):
        if isinstance(patterns, string_types):
            patterns = [patterns]
        elif patterns is None:
            patterns = []

        group = QtWidgets.QGroupBox(name or "New Identifier")
        layout = QtWidgets.QHBoxLayout(group)
        content_layout = QtWidgets.QVBoxLayout()
        button_layout = QtWidgets.QVBoxLayout()
        layout.addLayout(content_layout, 1)
        layout.addLayout(button_layout)

        name_edit = self._line_edit(name)
        content_layout.addWidget(QtWidgets.QLabel("Identifier Name"))
        content_layout.addWidget(name_edit)

        list_widget = QtWidgets.QListWidget()
        for pattern in patterns:
            item = QtWidgets.QListWidgetItem(str(pattern))
            item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)
            list_widget.addItem(item)
        content_layout.addWidget(list_widget)

        add_btn = QtWidgets.QPushButton("Add Pattern")
        remove_btn = QtWidgets.QPushButton("Remove Selected")
        delete_btn = QtWidgets.QPushButton("Delete Identifier")
        button_layout.addWidget(add_btn)
        button_layout.addWidget(remove_btn)
        button_layout.addStretch()
        button_layout.addWidget(delete_btn)

        def add_pattern():
            item = QtWidgets.QListWidgetItem("")
            item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)
            list_widget.addItem(item)
            list_widget.editItem(item)

        def remove_pattern():
            for item in list_widget.selectedItems():
                list_widget.takeItem(list_widget.row(item))

        def delete_group():
            self.component_identifier_widgets = [
                data
                for data in self.component_identifier_widgets
                if data["group"] != group
            ]
            group.setParent(None)
            group.deleteLater()

        add_btn.clicked.connect(add_pattern)
        remove_btn.clicked.connect(remove_pattern)
        delete_btn.clicked.connect(delete_group)
        name_edit.textChanged.connect(group.setTitle)

        self.component_identifier_widgets.append(
            {"group": group, "name_edit": name_edit, "list_widget": list_widget}
        )
        self.component_identifier_container.addWidget(group)

    def _populate_config_form(self):
        self._build_config_form()

    def change_project(self, project_name):
        self.store = ProjectStore(project_name=project_name)
        self.config_data = self.store.read_config()
        self.preferences = self.store.read_smooth_preferences()
        self.path_label.setText("Preference: {0}".format(self.store.preference_path))
        self.variant_cb.clear()
        self.variant_cb.addItems(
            [str(item) for item in self.store.read_project_variants()]
        )
        self._apply_abc_flag_defaults()
        self._populate_camera_combo()
        if self._supervisor and hasattr(self, "preference_path_label"):
            self.preference_path_label.setText(self.store.preference_path)
            self._populate_config_form()
        self.refresh_cacheable_assets()

    def _apply_abc_flag_defaults(self):
        flag_defaults = self.config_data.get("ABC_EXPORT_FLAGS", {})
        for key, checkbox in self.abc_flag_checks.items():
            checkbox.setChecked(_safe_bool(flag_defaults.get(key, True)))

    def refresh_cacheable_assets(self):
        try:
            self.rows = CacheableScanner(self.config_data).scan()
            self.cameras = list_scene_cameras()
            self.preferences = self.store.read_smooth_preferences()
            self._populate_camera_combo()
            self._populate_asset_table()
            self._update_select_all_button_text()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Refresh Failed", str(exc))

    def update_references(self):
        try:
            ReferenceLoader(self.config_data).load_and_update_references()
            self.refresh_cacheable_assets()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Reference Update Failed", str(exc))

    def _populate_camera_combo(self):
        current = self.camera_cb.currentText() if hasattr(self, "camera_cb") else ""
        self.camera_cb.clear()
        for camera_data in self.cameras:
            self.camera_cb.addItem(camera_data["display_name"])
        if current:
            index = self.camera_cb.findText(current)
            if index >= 0:
                self.camera_cb.setCurrentIndex(index)

    def _selected_camera_data(self):
        index = self.camera_cb.currentIndex()
        if index < 0 or index >= len(self.cameras):
            return None
        return self.cameras[index]

    def _asset_preferences(self, asset_name):
        return self.preferences.get("assets", {}).get(asset_name, {})

    def _parent_smooth_for_row(self, row_data):
        return _safe_int(
            self._asset_preferences(row_data["asset_name"]).get("default", 0)
        )

    def _child_smooth_for_row(self, row_data):
        asset_prefs = self._asset_preferences(row_data["asset_name"])
        groups = asset_prefs.get("groups", {})
        group_name = row_data["group_name"]
        if group_name in groups:
            return _safe_int(groups[group_name]), True
        return self._parent_smooth_for_row(row_data), False

    def _make_tree_item(self, label, data):
        item = QtWidgets.QTreeWidgetItem(["", label, ""])
        flags = item.flags() | QtCore.Qt.ItemIsUserCheckable
        item.setFlags(flags)
        item.setCheckState(0, QtCore.Qt.Checked)
        item.setData(1, QtCore.Qt.UserRole, data)
        return item

    def _smooth_spinbox(self, value, item):
        spinbox = QtWidgets.QSpinBox()
        spinbox.setRange(0, 100)
        spinbox.setValue(_safe_int(value))
        spinbox.valueChanged.connect(
            lambda smooth_value, tree_item=item: self._on_smooth_value_changed(
                tree_item, smooth_value
            )
        )
        return spinbox

    def _populate_asset_table(self):
        self._updating_table = True
        self.tree.clear()

        grouped_rows = []
        grouped_lookup = {}
        for row_data in self.rows:
            key = row_data.get("namespace") or row_data.get("asset_name")
            if key not in grouped_lookup:
                grouped_lookup[key] = []
                grouped_rows.append((key, grouped_lookup[key]))
            grouped_lookup[key].append(row_data)

        for namespace, rows in grouped_rows:
            first_row = rows[0]
            parent_smooth = self._parent_smooth_for_row(first_row)
            parent_data = {
                "type": "asset",
                "asset_name": first_row["asset_name"],
                "namespace": namespace,
                "smooth_value": parent_smooth,
                "saved_smooth_value": parent_smooth,
            }
            parent_item = self._make_tree_item(namespace, parent_data)
            self.tree.addTopLevelItem(parent_item)
            self.tree.setItemWidget(
                parent_item, 2, self._smooth_spinbox(parent_smooth, parent_item)
            )

            if self._supervisor:
                save_btn = QtWidgets.QPushButton("Save")
                save_btn.clicked.connect(
                    lambda checked=False, item=parent_item: self.save_tree_preference(
                        item
                    )
                )
                self.tree.setItemWidget(parent_item, 3, save_btn)

            for row_data in rows:
                smooth_value, has_override = self._child_smooth_for_row(row_data)
                row_data["smooth_value"] = smooth_value
                row_data["saved_smooth_value"] = smooth_value
                child_data = {
                    "type": "component",
                    "row_data": row_data,
                    "smooth_override": has_override,
                    "smooth_value": smooth_value,
                    "saved_smooth_value": smooth_value,
                }
                child_item = self._make_tree_item(row_data["group_name"], child_data)
                parent_item.addChild(child_item)
                self.tree.setItemWidget(
                    child_item, 2, self._smooth_spinbox(smooth_value, child_item)
                )

                if self._supervisor:
                    save_btn = QtWidgets.QPushButton("Save")
                    save_btn.clicked.connect(
                        lambda checked=False, item=child_item: (
                            self.save_tree_preference(item)
                        )
                    )
                    self.tree.setItemWidget(child_item, 3, save_btn)

                self._set_tree_item_override_color(child_item)

            parent_item.setExpanded(True)
            self._set_tree_item_override_color(parent_item)

        self._updating_table = False

    def _tree_item_data(self, item):
        return item.data(1, QtCore.Qt.UserRole) or {}

    def _set_item_smooth_value(self, item, smooth_value):
        data = self._tree_item_data(item)
        data["smooth_value"] = _safe_int(smooth_value)
        if data.get("type") == "component":
            data["row_data"]["smooth_value"] = data["smooth_value"]
        item.setData(1, QtCore.Qt.UserRole, data)

        spinbox = self.tree.itemWidget(item, 2)
        if spinbox:
            previous = spinbox.blockSignals(True)
            spinbox.setValue(data["smooth_value"])
            spinbox.blockSignals(previous)
        self._set_tree_item_override_color(item)

    def _on_smooth_value_changed(self, item, smooth_value):
        if self._updating_table:
            return

        data = self._tree_item_data(item)
        self._set_item_smooth_value(item, smooth_value)

        if data.get("type") == "asset":
            for index in range(item.childCount()):
                child = item.child(index)
                child_data = self._tree_item_data(child)
                if not child_data.get("smooth_override"):
                    self._set_item_smooth_value(child, smooth_value)
        elif data.get("type") == "component":
            data = self._tree_item_data(item)
            data["smooth_override"] = True
            item.setData(1, QtCore.Qt.UserRole, data)
            self._set_tree_item_override_color(item)

    def _on_tree_item_changed(self, item, column):
        if self._updating_table or column != 0:
            return

        self._updating_table = True
        state = item.checkState(0)
        if self._tree_item_data(item).get("type") == "asset":
            for index in range(item.childCount()):
                item.child(index).setCheckState(0, state)
        else:
            parent = item.parent()
            if parent:
                checked = 0
                partial = False
                for index in range(parent.childCount()):
                    child_state = parent.child(index).checkState(0)
                    if child_state == QtCore.Qt.PartiallyChecked:
                        partial = True
                    elif child_state == QtCore.Qt.Checked:
                        checked += 1
                if partial or (0 < checked < parent.childCount()):
                    parent.setCheckState(0, QtCore.Qt.PartiallyChecked)
                elif checked == parent.childCount():
                    parent.setCheckState(0, QtCore.Qt.Checked)
                else:
                    parent.setCheckState(0, QtCore.Qt.Unchecked)
        self._updating_table = False
        self._update_select_all_button_text()

    def _members_for_tree_item(self, item):
        data = self._tree_item_data(item)
        if data.get("type") == "component":
            return list(data["row_data"].get("members", []))
        members = []
        for index in range(item.childCount()):
            members.extend(self._members_for_tree_item(item.child(index)))
        return members

    def _select_tree_item_members(self):
        members = []
        for item in self.tree.selectedItems():
            members.extend(self._members_for_tree_item(item))

        unique_members = []
        for member in members:
            if member not in unique_members:
                unique_members.append(member)

        try:
            if unique_members:
                cmds.select(unique_members, r=True)
            else:
                cmds.select(clear=True)
        except Exception as exc:
            print("Could not select tree item members: {0}".format(exc))

    def _set_tree_item_override_color(self, item):
        data = self._tree_item_data(item)
        overridden = data.get("smooth_value") != data.get("saved_smooth_value")

        color = QtGui.QColor(90, 72, 20) if overridden else QtGui.QColor(36, 36, 36)
        for column in range(self.tree.columnCount()):
            item.setBackground(column, color)

    def save_tree_preference(self, item):
        data = self._tree_item_data(item)
        preferences = self.store.read_smooth_preferences()
        assets = preferences.setdefault("assets", {})

        if data.get("type") == "asset":
            asset_prefs = assets.setdefault(data["asset_name"], {})
            asset_prefs["default"] = data["smooth_value"]
            data["saved_smooth_value"] = data["smooth_value"]
            for index in range(item.childCount()):
                child = item.child(index)
                child_data = self._tree_item_data(child)
                if not child_data.get("smooth_override"):
                    child_data["saved_smooth_value"] = data["smooth_value"]
                    child_data["row_data"]["saved_smooth_value"] = data["smooth_value"]
                    child.setData(1, QtCore.Qt.UserRole, child_data)
                    self._set_tree_item_override_color(child)
        elif data.get("type") == "component":
            row_data = data["row_data"]
            asset_prefs = assets.setdefault(row_data["asset_name"], {})
            groups = asset_prefs.setdefault("groups", {})
            groups[row_data["group_name"]] = data["smooth_value"]
            data["smooth_override"] = True
            data["saved_smooth_value"] = data["smooth_value"]
            row_data["saved_smooth_value"] = data["smooth_value"]
        else:
            return

        item.setData(1, QtCore.Qt.UserRole, data)
        self.store.save_smooth_preferences(preferences)
        self.preferences = preferences
        self._set_tree_item_override_color(item)

    def _all_publish_items_checked(self):
        child_count = 0
        checked_count = 0
        for top_index in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(top_index)
            for child_index in range(parent.childCount()):
                child_count += 1
                if parent.child(child_index).checkState(0) == QtCore.Qt.Checked:
                    checked_count += 1
        return child_count > 0 and checked_count == child_count

    def _update_select_all_button_text(self):
        if hasattr(self, "select_all_btn"):
            text = "Deselect All" if self._all_publish_items_checked() else "Select All"
            self.select_all_btn.setText(text)

    def toggle_all_publish_items(self):
        target_state = (
            QtCore.Qt.Unchecked
            if self._all_publish_items_checked()
            else QtCore.Qt.Checked
        )
        self._updating_table = True
        for top_index in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(top_index)
            parent.setCheckState(0, target_state)
            for child_index in range(parent.childCount()):
                parent.child(child_index).setCheckState(0, target_state)
        self._updating_table = False
        self._update_select_all_button_text()

    def _checked_component_rows(self):
        rows = []
        for top_index in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(top_index)
            for child_index in range(parent.childCount()):
                child = parent.child(child_index)
                if child.checkState(0) == QtCore.Qt.Checked:
                    row_data = self._tree_item_data(child).get("row_data")
                    if row_data:
                        rows.append(row_data)
        return rows

    def _current_abc_flags(self):
        flags = {}
        for key, checkbox in self.abc_flag_checks.items():
            flags[key] = checkbox.isChecked()
        return flags

    def export_selected_rows(self):
        checked_rows = self._checked_component_rows()
        export_camera = self.export_camera_fbx_cb.isChecked()
        if not checked_rows and not export_camera:
            QtWidgets.QMessageBox.information(
                self,
                "No Selection",
                "Check one or more cache items or enable camera FBX export.",
            )
            return

        try:
            ReferenceLoader(self.config_data).prepare_scene()

            if checked_rows:
                exporter = CacheExporter(
                    self.config_data,
                    frame_handle=self.frame_handle_sb.value(),
                    project_variant=self.variant_cb.currentText(),
                    abc_flags=self._current_abc_flags(),
                )

                for row_data in checked_rows:
                    exporter.export_row(row_data)

            if export_camera:
                camera_data = self._selected_camera_data()
                if not camera_data:
                    raise RuntimeError("No exportable camera found in the scene.")
                CameraExporter(
                    self.config_data,
                    frame_handle=self.frame_handle_sb.value(),
                    project_variant=self.variant_cb.currentText(),
                ).export_camera(camera_data)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Export Failed", str(exc))

    def _collect_project_variants(self):
        variants = []
        for index in range(self.project_variant_edit_cb.count()):
            value = self.project_variant_edit_cb.itemText(index)
            if value not in variants:
                variants.append(value)
        current = self.project_variant_edit_cb.currentText()
        if current not in variants:
            variants.append(current)
        return variants

    def _collect_component_identifiers(self):
        data = {}
        for widget_data in self.component_identifier_widgets:
            name = widget_data["name_edit"].text().strip()
            if not name:
                continue
            list_widget = widget_data["list_widget"]
            patterns = []
            for index in range(list_widget.count()):
                pattern = list_widget.item(index).text().strip()
                if pattern:
                    patterns.append(pattern)
            data[name] = patterns
        return data

    def save_config_tab(self):
        smooth_preferences = self.store.read_smooth_preferences()
        config_data = {
            "PROJECTNAME": self.project_name_edit.text().strip()
            or self.store.project_name,
            "PROJECT_VARIANTS": self._collect_project_variants(),
            "PROJECTDRIVE": [self.project_drive_edit.text().strip()],
            "ABC_EXPORT_FLAGS": {},
            "CACHE": {},
            "REFERENCE": {
                "ASSET_TYPES": {},
                "RIG_TYPES": {},
            },
            "SETS": {},
            "COMPONENT_IDENTIFIERS": self._collect_component_identifiers(),
            "SMOOTH_PREFERENCES": smooth_preferences,
        }

        for key, checkbox in self.config_abc_checks.items():
            config_data["ABC_EXPORT_FLAGS"][key] = checkbox.isChecked()
        for key in ("ROOT", "FOLDER", "VERSION", "BACKUP_FOLDER"):
            config_data["CACHE"][key] = (
                self.config_fields[("CACHE", key)].text().strip()
            )
        for key, edit in self.asset_type_fields.items():
            config_data["REFERENCE"]["ASSET_TYPES"][key] = edit.text().strip()
        for key, edit in self.rig_type_fields.items():
            config_data["REFERENCE"]["RIG_TYPES"][key] = edit.text().strip()
        for key, edit in self.reference_folder_fields.items():
            config_data["REFERENCE"][key] = edit.text().strip()
        config_data["SETS"]["RENDER_GEO"] = self.set_fields["RENDER_GEO"].text().strip()

        self.store.save_config(config_data)
        self.config_data = self.store.read_config()
        self.preferences = self.store.read_smooth_preferences()
        self.path_label.setText("Preference: {0}".format(self.store.preference_path))
        if hasattr(self, "preference_path_label"):
            self.preference_path_label.setText(self.store.preference_path)
        self._apply_abc_flag_defaults()
        self._populate_config_form()
        self.variant_cb.clear()
        self.variant_cb.addItems(
            [str(item) for item in self.store.read_project_variants()]
        )
        self.project_names = discover_project_names()
        self.project_cb.clear()
        self.project_cb.addItems([str(item) for item in self.project_names])
        project_index = self.project_cb.findText(self.store.project_name)
        if project_index >= 0:
            self.project_cb.setCurrentIndex(project_index)
        QtWidgets.QMessageBox.information(self, "Saved", "Project config saved.")


def show_window():
    global cache_exporter_window
    try:
        cache_exporter_window.close()
        cache_exporter_window.deleteLater()
    except Exception:
        pass

    cache_exporter_window = CacheExporterWindow(parent=get_maya_window())
    cache_exporter_window.show()
