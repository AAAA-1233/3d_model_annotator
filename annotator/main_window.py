from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pyvista as pv
import trimesh
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QSizePolicy, QSplitter, QTextEdit, QVBoxLayout, QWidget,
)
from pyvistaqt import QtInteractor

from .project import AnnotationProject, ObjectAnnotation


def compact_text(text: str, limit: int = 82) -> str:
    text = str(text)
    if len(text) <= limit:
        return text
    head = max(12, limit // 2 - 2)
    tail = max(12, limit - head - 3)
    return f"{text[:head]}...{text[-tail:]}"


class MainWindow(QMainWindow):
    CONTROL_MIN_WIDTH = 360
    CONTROL_MAX_WIDTH = 470
    CONTROL_START_WIDTH = 420
    PROJECT_DOCK_MIN_WIDTH = 240
    PROJECT_DOCK_MAX_WIDTH = 340
    VIEWER_MIN_WIDTH = 620

    def __init__(self):
        super().__init__()
        self.project: AnnotationProject | None = None
        self.current_object_id: str | None = None
        self.setWindowTitle("3D 模型语料标注工具")
        self.resize(1380, 860)
        self._build_ui()
        self._build_project_dock()
        self._set_project_enabled(False)

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        controls = QWidget()
        controls.setMinimumWidth(self.CONTROL_MIN_WIDTH)
        controls.setMaximumWidth(self.CONTROL_MAX_WIDTH)
        controls.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        form = QVBoxLayout(controls)

        project_row = QHBoxLayout()
        new_button = QPushButton("新建项目")
        new_button.clicked.connect(self.new_project)
        open_button = QPushButton("打开项目")
        open_button.clicked.connect(self.open_project)
        project_row.addWidget(new_button)
        project_row.addWidget(open_button)
        form.addLayout(project_row)
        self.project_label = QLabel("请先新建或打开一个标注项目")
        self.project_label.setWordWrap(True)
        self.project_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        form.addWidget(self.project_label)

        self.import_button = QPushButton("导入一个或多个 OBJ / GLB")
        self.import_button.clicked.connect(self.import_models)
        form.addWidget(self.import_button)
        form.addWidget(QLabel("项目模型（点击切换）"))
        self.model_list = QListWidget()
        self.model_list.setFixedHeight(145)
        self.model_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.model_list.setWordWrap(True)
        self.model_list.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.model_list.currentItemChanged.connect(self.change_object)
        form.addWidget(self.model_list)

        self.model_label = QLabel("尚未选择模型")
        self.model_label.setWordWrap(True)
        self.model_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        form.addWidget(self.model_label)
        self.stats_label = QLabel("顶点: -   面片: -   尺寸: -")
        self.stats_label.setWordWrap(True)
        self.stats_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        form.addWidget(self.stats_label)

        form.addWidget(QLabel("固定视角"))
        camera_row = QHBoxLayout()
        for text, key in [("正面", "front"), ("左侧", "left"), ("右侧", "right"), ("背面", "back"), ("俯视", "top")]:
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, k=key, n=text: self.set_camera(k, n))
            camera_row.addWidget(button)
        form.addLayout(camera_row)

        fields = QFormLayout()
        self.view_name = QLineEdit("自定义视角")
        self.view_caption = QTextEdit()
        self.view_caption.setPlaceholderText("描述当前视角的外观、结构和特征……")
        self.view_caption.setFixedHeight(85)
        self.view_caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        fields.addRow("视角名称", self.view_name)
        fields.addRow("视角描述", self.view_caption)
        form.addLayout(fields)
        self.save_view_button = QPushButton("保存当前模型的视角")
        self.save_view_button.clicked.connect(self.save_view)
        form.addWidget(self.save_view_button)
        self.view_list = QListWidget()
        self.view_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view_list.setWordWrap(True)
        self.view_list.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        form.addWidget(self.view_list, 1)

        form.addWidget(QLabel("当前模型的 object_caption"))
        self.object_caption = QTextEdit()
        self.object_caption.setPlaceholderText("描述当前选中的整个三维物体……")
        self.object_caption.setFixedHeight(85)
        self.object_caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.object_caption.textChanged.connect(self.caption_changed)
        form.addWidget(self.object_caption)
        self.export_button = QPushButton("导出项目合并 JSON")
        self.export_button.clicked.connect(self.export_json)
        form.addWidget(self.export_button)

        viewer = QWidget()
        viewer.setMinimumWidth(self.VIEWER_MIN_WIDTH)
        viewer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        viewer_layout = QVBoxLayout(viewer)
        viewer_layout.setContentsMargins(0, 0, 0, 0)
        self.plotter = QtInteractor(viewer)
        self.plotter.set_background("#30343b")
        self.plotter.add_axes()
        viewer_layout.addWidget(self.plotter.interactor)
        splitter.addWidget(controls)
        splitter.addWidget(viewer)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([self.CONTROL_START_WIDTH, 960])
        self.main_splitter = splitter
        self.setCentralWidget(splitter)
        self.statusBar().showMessage("请新建或打开项目")

    def _build_project_dock(self) -> None:
        dock = QDockWidget("我的项目", self)
        dock.setObjectName("projectLibraryDock")
        panel = QWidget()
        layout = QVBoxLayout(panel)
        hint = QLabel("新建或打开过的项目会显示在这里，双击即可切换。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.project_list = QListWidget()
        self.project_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.project_list.setWordWrap(True)
        self.project_list.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.project_list.itemDoubleClicked.connect(self.open_project_item)
        layout.addWidget(self.project_list, 1)
        locate_button = QPushButton("添加已有项目")
        locate_button.clicked.connect(self.open_project)
        layout.addWidget(locate_button)
        dock.setWidget(panel)
        dock.setMinimumWidth(self.PROJECT_DOCK_MIN_WIDTH)
        dock.setMaximumWidth(self.PROJECT_DOCK_MAX_WIDTH)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.refresh_project_library()

    def _known_projects(self) -> list[str]:
        settings = QSettings("VideoCorpusStudio", "3DModelAnnotator")
        return list(settings.value("known_projects", [], type=list))

    def _remember_project(self, root: Path) -> None:
        path = str(root.resolve())
        projects = [item for item in self._known_projects() if item != path]
        projects.insert(0, path)
        QSettings("VideoCorpusStudio", "3DModelAnnotator").setValue(
            "known_projects", projects
        )
        self.refresh_project_library()

    def refresh_project_library(self) -> None:
        self.project_list.clear()
        for path_text in self._known_projects():
            root = Path(path_text)
            valid = (root / AnnotationProject.MANIFEST).is_file()
            name = root.name
            if valid:
                try:
                    data = json.loads(
                        (root / AnnotationProject.MANIFEST).read_text(encoding="utf-8")
                    )
                    name = data.get("project_name", name)
                except Exception:
                    pass
            status = "●" if valid else "!"
            item = QListWidgetItem(f"{status} {compact_text(name, 42)}\n{compact_text(str(root), 64)}")
            item.setData(Qt.UserRole, path_text)
            item.setToolTip(str(root))
            if not valid:
                item.setToolTip("项目路径已不存在或缺少 project.json")
            self.project_list.addItem(item)

    def open_project_item(self, item: QListWidgetItem) -> None:
        root = Path(item.data(Qt.UserRole))
        try:
            self.set_project(AnnotationProject.open(root))
        except Exception as exc:
            self._error("打开项目失败", exc)

    def _set_project_enabled(self, enabled: bool) -> None:
        for widget in (
            self.import_button, self.model_list, self.view_name, self.view_caption,
            self.save_view_button, self.object_caption, self.export_button,
        ):
            widget.setEnabled(enabled)

    def new_project(self) -> None:
        parent = QFileDialog.getExistingDirectory(self, "选择项目保存位置", str(Path.home()))
        if not parent:
            return
        name, ok = QInputDialog.getText(self, "新建项目", "项目名称：")
        if not ok:
            return
        try:
            self.set_project(AnnotationProject.create(Path(parent), name))
        except Exception as exc:
            self._error("新建项目失败", exc)

    def open_project(self) -> None:
        root = QFileDialog.getExistingDirectory(self, "选择包含 project.json 的项目目录", str(Path.home()))
        if not root:
            return
        try:
            self.set_project(AnnotationProject.open(Path(root)))
        except Exception as exc:
            self._error("打开项目失败", exc)

    def set_project(self, project: AnnotationProject) -> None:
        self.project = project
        self.current_object_id = None
        self.project_label.setText(f"项目：{project.name}\n{project.root}")
        self._remember_project(project.root)
        self._set_project_enabled(True)
        self.refresh_model_list()
        self.plotter.clear()
        self.plotter.add_axes()
        self.statusBar().showMessage(f"已打开项目，共 {len(project.objects)} 个模型")
        if self.model_list.count():
            self.model_list.setCurrentRow(0)

    def refresh_model_list(self, select_id: str | None = None) -> None:
        if not self.project:
            return
        selected = select_id or self.current_object_id
        self.model_list.blockSignals(True)
        self.model_list.clear()
        selected_row = -1
        for row, obj in enumerate(self.project.objects):
            mark = "✓" if obj.views and obj.object_caption else "•"
            item = QListWidgetItem(
                f"{mark} {obj.object_id}  {compact_text(obj.source_name, 58)}  ({len(obj.views)} 视角)"
            )
            item.setData(Qt.UserRole, obj.object_id)
            item.setToolTip(obj.source_name)
            self.model_list.addItem(item)
            if obj.object_id == selected:
                selected_row = row
        self.model_list.blockSignals(False)
        if selected_row >= 0:
            self.model_list.setCurrentRow(selected_row)

    def import_models(self) -> None:
        if not self.project:
            return
        filenames, _ = QFileDialog.getOpenFileNames(
            self, "选择一个或多个模型", str(Path.home()), "3D 模型 (*.obj *.glb)"
        )
        if not filenames:
            return
        imported, failures = [], []
        for index, filename in enumerate(filenames, 1):
            self.statusBar().showMessage(f"正在导入 {index}/{len(filenames)}: {Path(filename).name}")
            QApplication.processEvents()
            try:
                obj, _ = self.project.import_model(Path(filename))
                imported.append(obj.object_id)
            except Exception as exc:
                failures.append(f"{Path(filename).name}: {exc}")
        self.refresh_model_list(imported[-1] if imported else None)
        if imported:
            self.model_list.setCurrentRow(len(self.project.objects) - 1)
        message = f"成功导入 {len(imported)} 个模型。"
        if failures:
            message += "\n\n失败：\n" + "\n".join(failures)
            QMessageBox.warning(self, "导入完成", message)
        else:
            self.statusBar().showMessage(message)

    def change_object(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if not current or not self.project:
            return
        if previous and self.current_object_id:
            self.project.set_object_caption(self.current_object_id, self.object_caption.toPlainText())
        object_id = current.data(Qt.UserRole)
        try:
            self.current_object_id = object_id
            obj = self.project.get_object(object_id)
            self._show_scene(self.project.load_scene(object_id))
            self._show_object_data(obj)
            self.statusBar().showMessage(f"当前模型：{obj.object_id} {obj.source_name}")
        except Exception as exc:
            self._error("模型加载失败", exc)

    def _show_object_data(self, obj: ObjectAnnotation) -> None:
        assert self.project is not None
        model_path = self.project.root / obj.model
        self.model_label.setText(
            f"{obj.object_id}  {compact_text(obj.source_name, 62)}\n"
            f"模型文件：{compact_text(obj.model, 72)}"
        )
        self.model_label.setToolTip(str(model_path))
        dims = " × ".join(f"{v:g}" for v in obj.stats.bounds_size)
        self.stats_label.setText(f"顶点: {obj.stats.vertices:,}   面片: {obj.stats.faces:,}   包围盒: {dims}")
        self.object_caption.blockSignals(True)
        self.object_caption.setPlainText(obj.object_caption)
        self.object_caption.blockSignals(False)
        self.view_list.clear()
        for view in obj.views:
            item = QListWidgetItem(
                f"{view.view_id}  {compact_text(view.view_name, 24)}  -  {compact_text(view.caption, 70)}"
            )
            item.setToolTip(f"{view.view_name}\n{view.caption}")
            self.view_list.addItem(item)

    def _show_scene(self, scene: trimesh.Scene) -> None:
        self.plotter.clear()
        self.plotter.add_axes()
        for node_name in scene.graph.nodes_geometry:
            transform, geometry_name = scene.graph[node_name]
            mesh = scene.geometry[geometry_name].copy()
            mesh.apply_transform(transform)
            if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces):
                continue
            faces = np.column_stack((np.full(len(mesh.faces), 3), mesh.faces)).ravel()
            poly = pv.PolyData(np.asarray(mesh.vertices), faces)
            texture = None
            uv = getattr(mesh.visual, "uv", None)
            material = getattr(mesh.visual, "material", None)
            image = getattr(material, "image", None)
            if image is None:
                image = getattr(material, "baseColorTexture", None)
            if uv is not None and image is not None and len(uv) == len(mesh.vertices):
                uv_array = np.asarray(uv, dtype=float).copy()
                # VTK/PyVista 与常见 OBJ/GLTF 图像原点方向相反。
                uv_array[:, 1] = 1.0 - uv_array[:, 1]
                poly.active_texture_coordinates = uv_array
                image_array = np.asarray(
                    image.convert("RGB") if hasattr(image, "convert") else image
                )
                texture = pv.numpy_to_texture(image_array)
            color = "#d8c7a5"
            try:
                color = tuple(int(v) for v in mesh.visual.main_color[:3])
            except Exception:
                pass
            if texture is not None:
                self.plotter.add_mesh(poly, texture=texture, smooth_shading=True)
            else:
                vertex_colors = getattr(mesh.visual, "vertex_colors", None)
                if vertex_colors is not None and len(vertex_colors) == len(mesh.vertices):
                    poly.point_data["RGBA"] = np.asarray(vertex_colors, dtype=np.uint8)
                    self.plotter.add_mesh(
                        poly, scalars="RGBA", rgba=True, smooth_shading=True
                    )
                else:
                    self.plotter.add_mesh(poly, color=color, smooth_shading=True)
        self.plotter.reset_camera()
        self.plotter.render()

    def set_camera(self, key: str, name: str) -> None:
        if not self.current_object_id:
            return
        directions = {
            "front": ((0, 1, 0), (0, 0, 1)), "back": ((0, -1, 0), (0, 0, 1)),
            "left": ((-1, 0, 0), (0, 0, 1)), "right": ((1, 0, 0), (0, 0, 1)),
            "top": ((0, 0, 1), (0, 1, 0)),
        }
        direction, viewup = directions[key]
        self.plotter.view_vector(direction, viewup=viewup)
        self.plotter.reset_camera()
        self.view_name.setText(name)

    def caption_changed(self) -> None:
        if self.project and self.current_object_id:
            self.project.set_object_caption(self.current_object_id, self.object_caption.toPlainText())

    def save_view(self) -> None:
        if not self.project or not self.current_object_id:
            self._error("无法保存", ValueError("请先选择模型。"))
            return
        name, caption = self.view_name.text().strip(), self.view_caption.toPlainText().strip()
        if not name or not caption:
            self._error("无法保存", ValueError("请填写视角名称和视角描述。"))
            return
        try:
            view_id = self.project.next_view_id(self.current_object_id)
            image_path = self.project.views_dir / f"{self.current_object_id}_{view_id}.png"
            self.plotter.screenshot(str(image_path), return_img=False)
            item = self.project.add_view(self.current_object_id, name, caption, image_path)
            view_item = QListWidgetItem(
                f"{item.view_id}  {compact_text(item.view_name, 24)}  -  {compact_text(item.caption, 70)}"
            )
            view_item.setToolTip(f"{item.view_name}\n{item.caption}")
            self.view_list.addItem(view_item)
            self.view_caption.clear()
            self.refresh_model_list(self.current_object_id)
            self.statusBar().showMessage(f"已保存 {item.image}")
        except Exception as exc:
            self._error("保存失败", exc)

    def export_json(self) -> None:
        if not self.project:
            return
        try:
            if self.current_object_id:
                self.project.set_object_caption(self.current_object_id, self.object_caption.toPlainText())
            corpus, sft = self.project.export()
            QMessageBox.information(
                self, "导出完成",
                f"已合并导出 {len(self.project.objects)} 个模型：\n{corpus}\n{sft}",
            )
        except Exception as exc:
            self._error("导出失败", exc)

    def _error(self, title: str, exc: Exception) -> None:
        QMessageBox.critical(self, title, str(exc))

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.project and self.current_object_id:
            self.project.set_object_caption(self.current_object_id, self.object_caption.toPlainText())
        self.plotter.close()
        super().closeEvent(event)
