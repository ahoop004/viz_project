from math import ceil, floor, log10

import pandas as pd
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QMainWindow, QPushButton, QScrollArea, QSlider, QToolButton, QVBoxLayout, QWidget,
)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .data_processor import DERIVED, KNOWN_VARIABLES, SCALING, DataProcessor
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
        view_menu = self.menuBar().addMenu("View")
        catalog_dock = self.add_panel("Variable catalog", Qt.DockWidgetArea.LeftDockWidgetArea, self.catalog)

        panel = QWidget()
        sections = QVBoxLayout(panel)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        controls_dock = self.add_panel("Plot controls", Qt.DockWidgetArea.RightDockWidgetArea, scroll)
        for dock in (catalog_dock, controls_dock):
            view_menu.addAction(dock.toggleViewAction())
        self.resizeDocks([catalog_dock, controls_dock], [340, 300], Qt.Orientation.Horizontal)

        controls = self.add_section(sections, "Visualization")
        self.variables = []
        for label in ("X axis", "Y axis", "Z axis", "Color"):
            self.variables.append(self.add_dropdown(controls, label, (), self.update_plot))
        self.scaling = self.add_dropdown(controls, "Coordinate scaling", SCALING, self.update_plot)
        controls = self.add_section(sections, "Appearance")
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

        controls = self.add_section(sections, "Filters")
        self.filters = {}
        self.filter_choice = QComboBox()
        controls.addRow("Variable", self.filter_choice)
        self.add_filter_button = QPushButton("Add Filter")
        self.add_filter_button.setEnabled(False)
        self.add_filter_button.clicked.connect(self.add_selected_filter)
        controls.addRow(self.add_filter_button)
        self.filter_rows = QFormLayout()
        controls.addRow(self.filter_rows)
        buttons = QHBoxLayout()
        for text, handler in (("Reset Filters", self.reset_filters), ("Clear Filters", self.clear_filters)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        controls.addRow(buttons)

        controls = self.add_section(sections, "Selected participant")
        info = QLabel()
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.PlainText)
        controls.addRow(info)
        self.point_selection = PointSelection(self.plot, info)
        sections.addStretch()

    def add_panel(self, title, area, panel):
        dock = QDockWidget(title, self)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        dock.setWidget(panel)
        self.addDockWidget(area, dock)
        return dock

    def add_section(self, sections, title):
        button = QToolButton()
        button.setText(title)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setCheckable(True)
        button.setChecked(True)
        button.setArrowType(Qt.ArrowType.DownArrow)
        body = QWidget()
        button.toggled.connect(body.setVisible)
        button.toggled.connect(
            lambda expanded: button.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        )
        sections.addWidget(button)
        sections.addWidget(body)
        form = QFormLayout(body)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        return form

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

        if self.data_processor is None:
            self.data_processor = DataProcessor()
        self.data_processor.set_data(data, variables)
        self.sync_filters()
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
        ranges, categories = {}, {}
        for key, (_, widgets) in self.filters.items():
            if len(widgets) == 2:
                ranges[key] = self.filter_value(widgets)
            else:
                categories[key] = self.filter_value(widgets)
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

    def populate_filter_choices(self):
        previous = self.filter_choice.currentData()
        self.filter_choice.clear()
        index = 0
        for key, variable in self.data_processor.variables.items():
            if key not in self.filters and variable["type"] != "identifier":
                if key == previous:
                    index = self.filter_choice.count()
                self.filter_choice.addItem(variable["name"], key)
        self.filter_choice.setCurrentIndex(index)
        available = self.filter_choice.count() > 0
        self.filter_choice.setEnabled(available)
        self.add_filter_button.setEnabled(available)

    def filter_value(self, widgets):
        if len(widgets) == 2:
            return tuple(None if spin.value() == spin.minimum() else spin.value() for spin in widgets)
        return widgets[0].currentData()

    def sync_filters(self):
        previous = self.filters.copy()
        for key, (row, widgets) in previous.items():
            value = self.filter_value(widgets)
            self.filter_rows.removeRow(row)
            del self.filters[key]
            var = self.data_processor.variables.get(key)
            if var and var["type"] != "identifier" and (var["type"] == "numerical") == (len(widgets) == 2):
                self.add_filter(key, value)
        self.populate_filter_choices()

    def add_selected_filter(self):
        self.add_filter(self.filter_choice.currentData())
        self.populate_filter_choices()

    def add_filter(self, key, value=None):
        if key is None or key in self.filters:
            return
        variable = self.data_processor.variables[key]
        title = variable["name"]
        unit = variable["unit"]
        row = QGroupBox(f"{title} ({unit})" if unit else title)
        form = QFormLayout(row)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        widgets = []
        if variable["type"] == "numerical":
            low, high, *_ = self.data_processor.stats[variable["column"]].fillna(0)
            magnitude = max(abs(low), abs(high))
            decimals = min(12, max(2, 3 - floor(log10(magnitude)))) if magnitude else 2
            scale = 10 ** decimals
            lower = (floor(low * scale) - 1) / scale
            upper = ceil(high * scale) / scale
            for label, saved in zip(("Minimum", "Maximum"), value or (None, None)):
                spin = QDoubleSpinBox()
                spin.setDecimals(decimals)
                spin.setRange(lower, upper)
                spin.setSingleStep(max(1 / scale, (high - low) / 100))
                spin.setSpecialValueText("Any")
                spin.setValue(saved if saved is not None and lower < saved <= upper else lower)
                spin.setKeyboardTracking(False)
                spin.valueChanged.connect(self.update_plot)
                form.addRow(label, spin)
                widgets.append(spin)
        else:
            dropdown = QComboBox()
            dropdown.addItem("Any")
            for code, label in variable["categories"].items():
                dropdown.addItem(label, code)
                if code == value:
                    dropdown.setCurrentIndex(dropdown.count() - 1)
            dropdown.currentIndexChanged.connect(self.update_plot)
            form.addRow(dropdown)
            widgets.append(dropdown)
        remove = QPushButton("Remove")
        remove.clicked.connect(lambda: self.remove_filter(key))
        form.addRow(remove)
        self.filters[key] = row, widgets
        self.filter_rows.addRow(row)

    def remove_filter(self, key):
        row, _ = self.filters.pop(key)
        self.filter_rows.removeRow(row)
        self.populate_filter_choices()
        self.update_plot()

    def clear_filters(self):
        for row, _ in self.filters.values():
            self.filter_rows.removeRow(row)
        self.filters.clear()
        if self.data_processor is not None:
            self.populate_filter_choices()
        self.update_plot()

    def reset_filters(self):
        for _, widgets in self.filters.values():
            for widget in widgets:
                with QSignalBlocker(widget):
                    if isinstance(widget, QDoubleSpinBox):
                        widget.setValue(widget.minimum())
                    else:
                        widget.setCurrentIndex(0)
        self.update_plot()
