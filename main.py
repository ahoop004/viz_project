import os
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.data_processor import DataProcessor
from src.interface import Interface
from src.nhanes_loader import (
    REQUIRED_COLUMNS,
    load_nhanes_data,
    load_cleaned_data,
    save_cleaned_data,
)


def main():
    data_dir = Path(__file__).resolve().parent / "data"
    csv_path = data_dir / "nhanes_cleaned.csv"

    dataframe = load_cleaned_data(csv_path) if csv_path.exists() else None
    if dataframe is None or not REQUIRED_COLUMNS.issubset(dataframe.columns):
        dataframe = load_nhanes_data(data_dir)
        save_cleaned_data(dataframe, csv_path)

    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    app = QApplication([])
    window = Interface(DataProcessor(dataframe))
    window.show()
    window.vtk_widget.Initialize()
    window.reset_visualization()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
