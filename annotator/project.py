from __future__ import annotations

import json
import re
import shlex
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import trimesh


@dataclass
class ModelStats:
    vertices: int
    faces: int
    bounds_size: list[float]


@dataclass
class ViewAnnotation:
    view_id: str
    view_name: str
    image: str
    caption: str


@dataclass
class ObjectAnnotation:
    object_id: str
    source_name: str
    model: str
    stats: ModelStats
    object_caption: str = ""
    views: list[ViewAnnotation] = field(default_factory=list)


def inspect_model(path: Path) -> tuple[trimesh.Scene, ModelStats]:
    loaded = trimesh.load(path, force="scene", process=False)
    scene = loaded if isinstance(loaded, trimesh.Scene) else trimesh.Scene(loaded)
    meshes = [g for g in scene.geometry.values() if isinstance(g, trimesh.Trimesh)]
    if not meshes:
        raise ValueError("模型中没有可用的三角网格。")
    combined = scene.to_geometry()
    return scene, ModelStats(
        vertices=int(len(combined.vertices)),
        faces=int(len(combined.faces)),
        bounds_size=[round(float(v), 6) for v in combined.extents],
    )


class AnnotationProject:
    MANIFEST = "project.json"

    def __init__(self, root: Path, name: str):
        self.root = root.resolve()
        self.name = name
        self.raw_dir = self.root / "raw"
        self.views_dir = self.root / "views"
        self.exports_dir = self.root / "exports"
        self.objects: list[ObjectAnnotation] = []
        for directory in (self.raw_dir, self.views_dir, self.exports_dir):
            directory.mkdir(parents=True, exist_ok=True)

    @classmethod
    def create(cls, parent: Path, name: str) -> "AnnotationProject":
        name = name.strip()
        if not name:
            raise ValueError("项目名称不能为空。")
        safe_name = re.sub(r'[<>:"/\\|?*]+', "_", name)
        root = parent.resolve() / safe_name
        if (root / cls.MANIFEST).exists():
            raise ValueError(f"项目已存在：{root}")
        project = cls(root, name)
        project.save()
        return project

    @classmethod
    def open(cls, root: Path) -> "AnnotationProject":
        manifest = root.resolve() / cls.MANIFEST
        if not manifest.exists():
            raise ValueError("所选目录不是标注项目（缺少 project.json）。")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        project = cls(root, data.get("project_name", root.name))
        for item in data.get("objects", []):
            stats = ModelStats(**item["stats"])
            views = [ViewAnnotation(**view) for view in item.get("views", [])]
            project.objects.append(ObjectAnnotation(
                object_id=item["object_id"], source_name=item["source_name"],
                model=item["model"], stats=stats,
                object_caption=item.get("object_caption", ""), views=views,
            ))
        return project

    @property
    def manifest_path(self) -> Path:
        return self.root / self.MANIFEST

    def save(self) -> None:
        data = {
            "version": "2.0",
            "project_name": self.name,
            "objects": [asdict(obj) for obj in self.objects],
        }
        self.manifest_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def get_object(self, object_id: str) -> ObjectAnnotation:
        for obj in self.objects:
            if obj.object_id == object_id:
                return obj
        raise KeyError(object_id)

    def import_model(self, source: Path) -> tuple[ObjectAnnotation, trimesh.Scene]:
        source = source.resolve()
        if source.suffix.lower() not in {".obj", ".glb"}:
            raise ValueError("仅支持 OBJ 或 GLB 文件。")
        scene, stats = inspect_model(source)
        object_id = f"object_{len(self.objects) + 1:04d}"
        if source.suffix.lower() == ".obj":
            target = self._copy_obj_bundle(source, object_id)
        else:
            target = self.raw_dir / f"{object_id}_{source.name}"
            shutil.copy2(source, target)
        obj = ObjectAnnotation(
            object_id=object_id,
            source_name=source.name,
            model=target.relative_to(self.root).as_posix(),
            stats=stats,
        )
        self.objects.append(obj)
        self.save()
        return obj, scene

    def _copy_obj_bundle(self, source: Path, object_id: str) -> Path:
        """复制 OBJ 及其 MTL/纹理资源，并保持资源间的相对路径。"""
        bundle_dir = self.raw_dir / f"{object_id}_assets"
        bundle_dir.mkdir(parents=True, exist_ok=False)
        target = self.raw_dir / f"{object_id}_{source.name}"

        obj_text = source.read_text(encoding="utf-8", errors="ignore")
        material_files: list[Path] = []
        output_lines: list[str] = []
        for line in obj_text.splitlines(keepends=True):
            stripped = line.strip()
            if not stripped.lower().startswith("mtllib "):
                output_lines.append(line)
                continue
            copied_names: list[str] = []
            for name in shlex.split(stripped[7:].strip()):
                material = (source.parent / name).resolve()
                if material.is_file():
                    material_files.append(material)
                    copied_names.append(f"{object_id}_{material.name}")
            output_lines.append(
                f"mtllib {' '.join(copied_names)}\n" if copied_names else line
            )
        obj_text = "".join(output_lines)

        for material in material_files:
            mtl_target = self.raw_dir / f"{object_id}_{material.name}"
            self._copy_mtl_textures(material, mtl_target, bundle_dir)

        target.write_text(obj_text, encoding="utf-8")
        return target

    @staticmethod
    def _copy_mtl_textures(material: Path, target: Path, bundle_dir: Path) -> None:
        text = material.read_text(encoding="utf-8", errors="ignore")
        texture_commands = {
            "map_ka", "map_kd", "map_ks", "map_ke", "map_d", "map_bump",
            "bump", "disp", "decal", "norm", "refl",
        }
        output_lines: list[str] = []
        for line in text.splitlines(keepends=True):
            parts = shlex.split(line.strip(), comments=True)
            if len(parts) < 2 or parts[0].lower() not in texture_commands:
                output_lines.append(line)
                continue
            # MTL 的贴图路径在最后；前面的 -s/-o/-bm 等属于参数。
            texture = (material.parent / parts[-1]).resolve()
            if not texture.is_file():
                output_lines.append(line)
                continue
            try:
                relative = texture.relative_to(material.parent)
            except ValueError:
                relative = Path(texture.name)
            texture_target = bundle_dir / relative
            texture_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(texture, texture_target)
            resource_path = (Path(bundle_dir.name) / relative).as_posix()
            if " " in resource_path:
                resource_path = f'"{resource_path}"'
            output_lines.append(" ".join(parts[:-1] + [resource_path]) + "\n")
        target.write_text("".join(output_lines), encoding="utf-8")

    def load_scene(self, object_id: str) -> trimesh.Scene:
        scene, _ = inspect_model(self.root / self.get_object(object_id).model)
        return scene

    def set_object_caption(self, object_id: str, caption: str) -> None:
        self.get_object(object_id).object_caption = caption.strip()
        self.save()

    def next_view_id(self, object_id: str) -> str:
        obj = self.get_object(object_id)
        return f"view_{len(obj.views) + 1:03d}"

    def add_view(
        self, object_id: str, view_name: str, caption: str, image_path: Path
    ) -> ViewAnnotation:
        obj = self.get_object(object_id)
        annotation = ViewAnnotation(
            view_id=self.next_view_id(object_id),
            view_name=view_name.strip(),
            image=image_path.resolve().relative_to(self.root).as_posix(),
            caption=caption.strip(),
        )
        obj.views.append(annotation)
        self.save()
        return annotation

    def validate_for_export(self) -> None:
        if not self.objects:
            raise ValueError("项目中还没有模型。")
        problems = []
        for obj in self.objects:
            missing = []
            if not obj.views:
                missing.append("没有视角")
            if not obj.object_caption.strip():
                missing.append("没有整体描述")
            if missing:
                problems.append(f"{obj.object_id} {obj.source_name}: {'、'.join(missing)}")
        if problems:
            raise ValueError("以下模型尚未完成：\n" + "\n".join(problems))

    def export(self) -> tuple[Path, Path]:
        self.validate_for_export()
        self.save()
        def from_exports(path: str) -> str:
            return (Path("..") / Path(path)).as_posix()

        exported_objects = []
        for obj in self.objects:
            item = asdict(obj)
            item["model"] = from_exports(obj.model)
            for view in item["views"]:
                view["image"] = from_exports(view["image"])
            exported_objects.append(item)
        corpus: dict[str, Any] = {
            "version": "2.0",
            "project_name": self.name,
            "path_base": "exports_directory",
            "object_count": len(self.objects),
            "objects": exported_objects,
        }
        sft = []
        for obj in self.objects:
            tokens = "\n".join("<image>" for _ in obj.views)
            view_details = "\n".join(
                f"{view.view_name}：{view.caption}" for view in obj.views
            )
            sft.append({
                "object_id": obj.object_id,
                "images": [from_exports(view.image) for view in obj.views],
                "conversations": [
                    {
                        "from": "human",
                        "value": f"{tokens}\n请结合这{len(obj.views)}张多视角图片描述该三维物体。",
                    },
                    {
                        "from": "gpt",
                        "value": f"{obj.object_caption}\n{view_details}",
                    },
                ],
            })
        corpus_path = self.exports_dir / "corpus.json"
        sft_path = self.exports_dir / "sft_multiview.json"
        corpus_path.write_text(json.dumps(corpus, ensure_ascii=False, indent=2), encoding="utf-8")
        sft_path.write_text(json.dumps(sft, ensure_ascii=False, indent=2), encoding="utf-8")
        return corpus_path, sft_path
