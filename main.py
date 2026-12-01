import os
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.interface import Interface
from src.nhanes_loader import CYCLE


def main():
    data_dir = Path(__file__).resolve().parent / "data" / CYCLE
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    app = QApplication([])
    window = Interface(data_dir)
    window.show()
    window.vtk_widget.Initialize()
    window.reset_visualization()
    window.apply_selection()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
