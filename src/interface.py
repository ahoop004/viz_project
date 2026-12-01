from math import ceil, floor

import pandas as pd
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QMainWindow, QPushButton, QScrollArea, QSlider, QWidget,
)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .data_processor import DERIVED, KNOWN_VARIABLES, SCALING, VARIABLES, DataProcessor
from .nhanes_loader import joined_column, load_nhanes_data
from .point_selection import PointSelection
from .variable_tree import VariableTree
from .vtk_scatterplot import PALETTES, VTKScatterplot


class Interface(QMainWindow):
    DEFAULT_VARIABLES = (
        ("DEMO_L", "RIDAGEYR"), ("BMX_L", "BMXBMI"), ("BMX_L", "BMXWAIST"), (DERIVED, "SystolicMean")
    )
    DEFAULT_POINT_SIZE = 6

    def __init__(self, data_dir):
        super().__init__()
        self.data_processor = None
        self.data_dir = data_dir
        self.loaded = {}
        self.setWindowTitle("NHANES Interactive Explorer")
        self.resize(1300, 750)

        self.vtk_widget = QVTKRenderWindowInteractor(self)
        self.setCentralWidget(self.vtk_widget)
        self.plot = VTKScatterplot(self.vtk_widget)

        self.catalog = VariableTree(data_dir)
        self.catalog.apply_button.clicked.connect(self.apply_selection)
        self.add_panel("Variable catalog", Qt.DockWidgetArea.LeftDockWidgetArea, self.catalog)

        panel = QWidget()
        controls = QFormLayout(panel)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        self.add_panel("Visualization and participants", Qt.DockWidgetArea.RightDockWidgetArea, scroll)
        self.variables = []
        for label in ("X axis", "Y axis", "Z axis", "Color"):
            self.variables.append(self.add_dropdown(controls, label, (), self.update_plot))
        self.scaling = self.add_dropdown(controls, "Scaling", SCALING, self.update_plot)
        self.palette = self.add_dropdown(controls, "Palette", PALETTES, self.update_color)
        self.color_range = self.add_dropdown(
            controls, "Color range", ("Full dataset", "Filtered dataset"), self.update_color
        )

        self.point_size = QSlider(Qt.Orientation.Horizontal)
        self.point_size.setRange(1, 14)
        self.point_size.valueChanged.connect(self.update_appearance)
        controls.addRow("Point size", self.point_size)

        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(1, 100)
        self.opacity.valueChanged.connect(self.update_appearance)
        controls.addRow("Opacity (%)", self.opacity)

        reset_camera = QPushButton("Reset camera")
        reset_camera.clicked.connect(self.plot.reset_camera)
        controls.addRow(reset_camera)

        reset_visualization = QPushButton("Reset visualization settings")
        reset_visualization.clicked.connect(self.reset_visualization)
        controls.addRow(reset_visualization)

        controls.addRow(QLabel("Cohort filters"))
        self.category_filters = {}
        for name in ("Gender", "Race/ethnicity"):
            dropdown = self.add_dropdown(controls, name, ["Any"], self.update_plot)
            for code, label in VARIABLES[name]["categories"].items():
                dropdown.addItem(label, code)
            self.category_filters[name] = dropdown

        controls.addRow("", QLabel("Minimum / maximum"))
        self.range_filters = {}
        for name in ("Age", "BMI", "Systolic BP", "Diastolic BP"):
            variable = VARIABLES[name]
            row = QHBoxLayout()
            limits = []
            for bound in ("Minimum", "Maximum"):
                spin = QDoubleSpinBox()
                spin.setDecimals(0 if name == "Age" else 2)
                spin.setRange(-1, 0)
                spin.setSpecialValueText("Any")
                spin.setValue(spin.minimum())
                spin.setAccessibleName(f"{bound} {name}")
                spin.setKeyboardTracking(False)
                spin.valueChanged.connect(self.update_plot)
                row.addWidget(spin)
                limits.append(spin)
            controls.addRow(f"{name} ({variable['unit']})", row)
            self.range_filters[name] = limits

        reset_filters = QPushButton("Reset filters")
        reset_filters.clicked.connect(self.reset_filters)
        controls.addRow(reset_filters)

        info = QLabel()
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.PlainText)
        controls.addRow(info)
        self.point_selection = PointSelection(self.plot, info)

    def add_panel(self, title, area, panel):
        dock = QDockWidget(title, self)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setWidget(panel)
        self.addDockWidget(area, dock)

    def add_dropdown(self, layout, label, choices, update):
        dropdown = QComboBox()
        dropdown.addItems(list(choices))
        dropdown.currentTextChanged.connect(update)
        layout.addRow(label, dropdown)
        return dropdown

    def apply_selection(self):
        checked = self.catalog.checked()
        try:
            data = load_nhanes_data(
                self.data_dir, self.catalog.datasets, checked, self.loaded, self.catalog.unavailable
            )
        except (OSError, ValueError, KeyError, EOFError) as exc:
            self.catalog.message.setText(str(exc))
            self.catalog.update_statuses()
            return

        variables = {}
        skipped = []
        for key in checked:
            column = joined_column(*key)
            if column not in data:
                skipped.append(f"{key[0]}.{key[1]}")
                continue
            kind, unit = self.catalog.variable_type(key)
            known = KNOWN_VARIABLES.get(key, {})
            variable = {
                "name": known.get("name", f"{key[1]} ({key[0]})"),
                "column": column, "unit": unit, "type": kind,
            }
            if kind == "numerical":
                data[column] = pd.to_numeric(data[column], errors="coerce")
            elif kind in ("categorical", "ordinal"):
                labels = known.get("categories", {}).copy()
                for value in sorted(data[column].dropna().unique()):
                    labels.setdefault(value, f"{value:g}" if pd.api.types.is_number(value) else str(value))
                variable["categories"] = labels
            variables[key] = variable

        initial = self.data_processor is None
        if initial:
            self.data_processor = DataProcessor()
        self.data_processor.set_data(data, variables)
        if initial:
            for name, limits in self.range_filters.items():
                low, high, *_ = self.data_processor.stats[VARIABLES[name]["column"]].fillna(0)
                for spin in limits:
                    with QSignalBlocker(spin):
                        spin.setRange(floor(low) - 1, ceil(high))
                        spin.setValue(spin.minimum())
        self.populate_mappings()
        self.update_plot()
        self.catalog.update_statuses()
        self.catalog.show_details(self.catalog.tree.currentItem())
        if skipped:
            names = ", ".join(skipped[:3])
            extra = f" and {len(skipped) - 3} more" if len(skipped) > 3 else ""
            self.catalog.message.setText(f"Could not use {names}{extra} in participant-level plots.")
        elif self.catalog.datasets:
            self.catalog.message.clear()

    def populate_mappings(self, preferred=None):
        variables = self.data_processor.variables
        for i, dropdown in enumerate(self.variables):
            current = preferred[i] if preferred else dropdown.currentData()
            choices = {
                key: var["name"] for key, var in variables.items()
                if var["type"] == "numerical" or (i == 3 and var["type"] in ("categorical", "ordinal"))
            }
            selected = current if current in choices else self.DEFAULT_VARIABLES[i]
            with QSignalBlocker(dropdown):
                dropdown.clear()
                for key, label in choices.items():
                    dropdown.addItem(label, key)
                dropdown.setCurrentIndex(list(choices).index(selected) if selected in choices else 0)
                dropdown.setEnabled(bool(choices))

    def update_plot(self):
        if self.data_processor is None:
            return
        variables = self.data_processor.variables
        keys = [dropdown.currentData() for dropdown in self.variables]
        ranges = {
            name: [None if spin.value() == spin.minimum() else spin.value() for spin in limits]
            for name, limits in self.range_filters.items()
        }
        categories = {name: dropdown.currentData() for name, dropdown in self.category_filters.items()}
        self.filtered_data = self.data_processor.get_filtered_data(ranges, categories)
        if all(keys):
            mappings = [variables[key] for key in keys]
            data = self.filtered_data.dropna(subset=[var["column"] for var in mappings])
            scaling = SCALING[self.scaling.currentText()]
            coordinates = self.data_processor.get_coordinates(data, keys[:3], scaling)
            color = mappings[-1]
            values = data[color["column"]]
            if "categories" in color:
                values = values.map({code: index for index, code in enumerate(color["categories"])})
            titles = []
            for var in mappings[:3]:
                unit = scaling or var["unit"]
                titles.append(f"{var['name']} ({unit})" if unit else var["name"])
            self.plot.update(coordinates, values, titles)
        else:
            data = self.filtered_data.iloc[:0]
            self.plot.update((), data["SEQN"], ())
        self.point_selection.set_displayed_data(data, variables)
        self.statusBar().showMessage(f"Visible participants: {len(data):,}")
        self.update_color()

    def update_color(self):
        key = self.variables[-1].currentData()
        variable = self.data_processor.variables[key] if key else None
        self.color_range.setEnabled(bool(variable and variable["type"] == "numerical"))
        if self.plot.polydata.GetNumberOfPoints():
            source = self.filtered_data if self.color_range.currentIndex() else self.data_processor.data
            self.plot.update_colors(variable, self.palette.currentText(), source[variable["column"]])
        self.plot.render()

    def update_appearance(self):
        properties = self.plot.point_actor.GetProperty()
        properties.SetPointSize(self.point_size.value())
        properties.SetOpacity(self.opacity.value() / 100)
        self.plot.render()

    def reset_visualization(self):
        if self.data_processor is not None:
            self.populate_mappings(self.DEFAULT_VARIABLES)
        for dropdown, value in (
            (self.scaling, "Raw"), (self.palette, "Viridis"), (self.color_range, "Full dataset")
        ):
            with QSignalBlocker(dropdown):
                dropdown.setCurrentText(value)
        with QSignalBlocker(self.point_size), QSignalBlocker(self.opacity):
            self.point_size.setValue(self.DEFAULT_POINT_SIZE)
            self.opacity.setValue(100)
        self.update_appearance()
        self.update_plot()

    def reset_filters(self):
        for dropdown in self.category_filters.values():
            with QSignalBlocker(dropdown):
                dropdown.setCurrentIndex(0)
        for limits in self.range_filters.values():
            for spin in limits:
                with QSignalBlocker(spin):
                    spin.setValue(spin.minimum())
        self.update_plot()
