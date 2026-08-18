#!/usr/bin/env bash

set -u

# 始终从脚本所在目录启动，支持从文件管理器双击运行。
APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$APP_DIR/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"
REQUIREMENTS="$APP_DIR/requirements.txt"

pause_on_error() {
    local exit_code=$?
    if (( exit_code != 0 )); then
        echo
        echo "启动失败（错误码：$exit_code）。请查看上面的错误信息。"
        if [[ -t 0 ]]; then
            read -r -p "按回车键关闭窗口……" _
        fi
    fi
    exit "$exit_code"
}
trap pause_on_error EXIT

cd -- "$APP_DIR"

if [[ ! -f "$APP_DIR/app.py" || ! -f "$REQUIREMENTS" ]]; then
    echo "错误：脚本必须放在 3D 语料建设软件目录内。"
    exit 1
fi

if [[ ! -x "$PYTHON_BIN" ]]; then
    echo "首次启动：正在创建 Python 虚拟环境……"
    if ! command -v python3 >/dev/null 2>&1; then
        echo "错误：未找到 python3，请先安装 Python 3.10–3.12。"
        exit 1
    fi
    python3 -m venv "$VENV_DIR"
fi

# 用标记记录依赖文件内容；requirements.txt 改动后自动重新安装。
REQ_HASH="$VENV_DIR/.requirements.sha256"
CURRENT_HASH="$(sha256sum "$REQUIREMENTS" | awk '{print $1}')"
INSTALLED_HASH=""
if [[ -f "$REQ_HASH" ]]; then
    INSTALLED_HASH="$(<"$REQ_HASH")"
fi

if [[ "$CURRENT_HASH" != "$INSTALLED_HASH" ]]; then
    echo "正在检查并安装运行依赖（首次运行可能需要几分钟）……"
    "$PYTHON_BIN" -m pip install -r "$REQUIREMENTS"
    printf '%s\n' "$CURRENT_HASH" > "$REQ_HASH"
fi

echo "正在启动 3D 模型语料标注工具……"
"$PYTHON_BIN" "$APP_DIR/app.py"

trap - EXIT
