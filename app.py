import sys

from PySide6.QtWidgets import QApplication

from annotator.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("3D 模型语料标注工具")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
