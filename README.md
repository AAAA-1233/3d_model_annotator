# 3D 模型语料标注工具

这是一个使用 PySide6、PyVistaQt 和 trimesh 开发的桌面标注工具，支持在一个项目中导入多个 OBJ/GLB，逐个模型检查、三维查看、多视角截图和人工描述，最后合并导出 JSON/SFT 语料。项目会自动保存，可以关闭后再继续标注。

当前版本支持 OBJ 的 MTL/外部纹理、GLB 内嵌纹理和顶点颜色显示。窗口右侧的“我的项目”会记录新建或打开过的项目，可以双击快速切换。

## 0. 发布包一键启动（Linux）

解压发布包后，进入软件目录并运行：

```bash
./start.sh
```

`start.sh` 会在首次启动时自动创建 `.venv` 并安装依赖，以后会直接启动软件。首次安装需要网络连接。部分 Linux 文件管理器也支持直接双击 `start.sh`；如果没有反应，请右键允许文件作为程序执行，或使用上面的终端命令。

发布包的 `examples/` 目录包含 OBJ 和带纹理 GLB 示例，可以在软件中直接导入测试。

## 1. 运行要求

- Windows 10/11 或带图形桌面的 Linux
- 64 位 Python 3.10–3.12，推荐 Python 3.11
- 可用的 OpenGL 显卡驱动
- 至少 8 GB 内存，处理大模型建议 16 GB 或更高

安装 Python 时，Windows 用户请勾选 **Add Python to PATH**。

## 2. Windows 安装与启动

1. 解压本软件，建议放在纯英文路径，例如 `D:\3d-annotator`。
2. 在解压后的目录空白处按住 Shift 并单击鼠标右键，选择“在此处打开 PowerShell 窗口”或“在终端中打开”。
3. 依次执行：

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

以后再次启动时，只需在软件目录执行：

```powershell
.venv\Scripts\python.exe app.py
```

如果电脑没有 `py` 命令，将第一条命令替换为：

```powershell
python -m venv .venv
```

## 3. Linux 安装与启动

在解压目录打开终端，执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

以后再次启动：

```bash
.venv/bin/python app.py
```

如果 Ubuntu/Debian 提示不能创建虚拟环境，请先执行 `sudo apt install python3-venv`。

## 4. 使用流程

1. 点击“新建项目”，选择保存位置并输入项目名称。已有项目可以用“打开项目”继续标注。
2. 点击“导入一个或多个 OBJ / GLB”，可在文件选择窗口中一次选中多个模型。
3. 在“项目模型”列表中点击一个模型，确认它的顶点数、面片数和包围盒尺寸。
4. 用鼠标左键旋转、滚轮缩放、中键平移，或使用正面、左侧、右侧、背面、俯视按钮。
5. 填写视角名称和描述，点击“保存当前模型的视角”，重复完成该模型的所有视角。
6. 填写当前模型的整体 `object_caption`。
7. 在模型列表切换到下一个模型，重复第 3–6 步。已完成的模型前会显示 `✓`。
8. 所有模型完成后，点击“导出项目合并 JSON”。如有未完成模型，软件会列出具体缺失项。

软件会在当前目录自动创建：

```text
项目名/
├─ project.json                    可继续编辑的项目清单
├─ raw/                            全部原始模型副本
├─ views/                         按 object_id 区分的视角截图
└─ exports/
   ├─ corpus.json                 包含 objects 数组的合并语料
   └─ sft_multiview.json          每个模型一条的多图 SFT 数据
```

`corpus.json` 的顶层是项目信息，`objects` 中每个元素对应一个模型。`sft_multiview.json` 是样本数组，每个模型一条样本；human 消息会按该模型的 `images` 数量自动生成等量 `<image>` 标记。导出 JSON 内的模型和图片路径都相对于 `exports/` 目录，移动整个项目后仍然有效。

## 5. 模型大小建议

第一版建议使用 200 MB 以内、200 万顶点以内的模型。更大的模型可能需要数 GB 内存，加载期间窗口也可能暂时无响应。

OBJ 如果使用 `.mtl` 和外部纹理，请将 OBJ、MTL 和纹理图片保持在原相对路径中。当前版本的主要目标是几何模型标注，不保证完整还原所有复杂材质。

## 6. 常见问题

- `No module named ...`：说明依赖未安装完或启动时用错了 Python，请使用上文 `.venv` 里的 Python 重新安装和启动。
- 窗口黑屏、闪退或 OpenGL 报错：请更新 NVIDIA/AMD/Intel 显卡驱动，并避免通过不支持 OpenGL 的远程桌面运行。
- 安装依赖失败：确认使用 64 位 Python 3.10–3.12，并保持网络可用。
