from math import floor, log10

import pandas as pd
from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDockWidget, QDoubleSpinBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea, QSlider, QToolButton,
    QVBoxLayout, QWidget,
)
from superqt import QDoubleRangeSlider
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
        self.filter_values = {}
        self.mapping_filters = {}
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
        self.mapping_rows = []
        for index, label in enumerate(("X axis", "Y axis", "Z axis", "Color")):
            dropdown = self.add_dropdown(
                controls, label, ("None",), lambda _, i=index: self.mapping_changed(i)
            )
            self.variables.append(dropdown)
            row = QWidget()
            layout = QVBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            row.hide()
            controls.addRow(row)
            self.mapping_rows.append(layout)
        self.scaling = self.add_dropdown(controls, "Coordinate scaling", SCALING, self.update_plot)
        reset_ranges = QPushButton("Reset Ranges")
        reset_ranges.clicked.connect(
            lambda: self.reset_filter_values({box.currentData() for box in self.variables} - {None})
        )
        controls.addRow(reset_ranges)
        controls = self.add_section(sections, "Appearance")
        self.palette = self.add_dropdown(controls, "Palette", PALETTES, self.update_color)
        self.color_range = self.add_dropdown(
            controls, "Color range", ("Full dataset", "Filtered dataset"), self.update_color
        )
        self.palette.setEnabled(False)
        self.color_range.setEnabled(False)
        self.uniform_color_button = QPushButton("Choose color…")
        self.uniform_color_button.clicked.connect(self.choose_uniform_color)
        controls.addRow("Point color", self.uniform_color_button)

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
        for text, handler in (
            ("Reset Filters", lambda: self.reset_filter_values(self.filters)),
            ("Clear Filters", self.clear_filters),
        ):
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

        first_load = self.data_processor is None
        previous = {} if first_load else self.data_processor.variables
        if first_load:
            self.data_processor = DataProcessor()
        self.data_processor.set_data(data, variables)
        self.sync_filters(previous)
        self.populate_mappings(self.DEFAULT_VARIABLES if first_load else None)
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
            current = preferred[i] if preferred is not None else dropdown.currentData()
            choices = {
                key: var["name"] for key, var in variables.items()
                if var["type"] == "numerical" or (i == 3 and var["type"] in ("categorical", "ordinal"))
            }
            with QSignalBlocker(dropdown):
                dropdown.clear()
                dropdown.addItem("None", None)
                for key, label in choices.items():
                    dropdown.addItem(label, key)
                dropdown.setCurrentIndex(list(choices).index(current) + 1 if current in choices else 0)
                dropdown.setEnabled(bool(choices))
            self.replace_mapping_filter(i)

    def update_plot(self):
        if self.data_processor is None:
            return
        variables = self.data_processor.variables
        keys = [dropdown.currentData() for dropdown in self.variables]
        ranges, categories = {}, {}
        for key in self.filter_values.keys() & (self.filters.keys() | set(keys)):
            target = ranges if variables[key]["type"] == "numerical" else categories
            target[key] = self.filter_values[key]
        self.filtered_data = self.data_processor.get_filtered_data(ranges, categories)
        spatial = [key for key in keys[:3] if key is not None]
        color = variables.get(keys[-1])
        scaling = SCALING[self.scaling.currentText()]
        titles = []
        if spatial:
            axes = [variables[key] for key in spatial]
            columns = [axis["column"] for axis in axes]
            if color is not None:
                columns.append(color["column"])
            data = self.filtered_data.dropna(subset=columns)
            for axis in axes:
                unit = scaling or axis["unit"]
                titles.append(f"{axis['name']} ({unit})" if unit else axis["name"])
        else:
            data = self.filtered_data.iloc[:0]
        values = None
        if color is not None:
            values = data[color["column"]]
            if "categories" in color:
                values = values.map({code: index for index, code in enumerate(color["categories"])})
        coordinates = self.data_processor.get_coordinates(data, spatial, scaling)
        frame = self.data_processor.get_spatial_bounds(spatial, scaling) if not data.empty else ()
        self.plot.update(coordinates, values, titles, (tuple(keys[:3]), scaling), frame)
        self.point_selection.set_displayed_data(data, variables)
        self.statusBar().showMessage(f"Visible participants: {len(data):,}")
        self.update_color()

    def update_color(self):
        key = self.variables[-1].currentData()
        variable = self.data_processor.variables[key] if key is not None else None
        self.palette.setEnabled(variable is not None)
        self.uniform_color_button.setEnabled(variable is None)
        self.color_range.setEnabled(bool(variable and variable["type"] == "numerical"))
        if variable is not None and self.plot.polydata.GetNumberOfPoints():
            source = self.filtered_data if self.color_range.currentIndex() else self.data_processor.data
            self.plot.update_colors(variable, self.palette.currentText(), source[variable["column"]])
        self.plot.render()

    def choose_uniform_color(self):
        properties = self.plot.point_actor.GetProperty()
        color = QColorDialog.getColor(QColor.fromRgbF(*properties.GetColor()), self, "Point color")
        if color.isValid():
            properties.SetColor(color.redF(), color.greenF(), color.blueF())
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
        self.plot.point_actor.GetProperty().SetColor(*self.plot.DEFAULT_POINT_COLOR)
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

    def numerical_limits(self, key):
        column = self.data_processor.variables[key]["column"]
        return tuple(self.data_processor.stats[column].loc[["min", "max"]].fillna(0))

    def sync_filters(self, previous):
        variables = self.data_processor.variables
        for key, value in list(self.filter_values.items()):
            kind = variables.get(key, {}).get("type")
            old_numerical = previous[key]["type"] == "numerical"
            if kind in (None, "identifier") or (kind == "numerical") != old_numerical:
                del self.filter_values[key]
                continue
            if kind == "numerical":
                low, high = self.numerical_limits(key)
                minimum, maximum = value
                value = (
                    minimum if minimum is not None and low < minimum <= high else None,
                    maximum if maximum is not None and low <= maximum < high else None,
                )
                unrestricted = value == (None, None)
            else:
                codes = variables[key]["categories"].keys()
                value = value.intersection(codes)
                unrestricted = bool(value) and value == codes
            if unrestricted:
                del self.filter_values[key]
            else:
                self.filter_values[key] = value

        for key in list(self.filters):
            row, _ = self.filters.pop(key)
            self.filter_rows.removeRow(row)
            if key in variables and variables[key]["type"] != "identifier":
                self.add_filter(key)
        self.populate_filter_choices()

    def mapping_changed(self, index):
        self.replace_mapping_filter(index)
        self.update_plot()

    def replace_mapping_filter(self, index):
        layout = self.mapping_rows[index]
        if index in self.mapping_filters:
            _, widget, _ = self.mapping_filters.pop(index)
            layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        key = self.variables[index].currentData()
        layout.parentWidget().setVisible(key is not None)
        if key is not None:
            widget, refresh = self.make_filter_controls(key)
            layout.addWidget(widget)
            self.mapping_filters[index] = key, widget, refresh

    def make_filter_controls(self, key):
        variable = self.data_processor.variables[key]
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        if variable["type"] == "numerical":
            low, high = self.numerical_limits(key)
            span = high - low
            scale = span or abs(low)
            decimals = min(12, max(3, 3 - floor(log10(scale)))) if scale else 3
            slider = QDoubleRangeSlider(Qt.Orientation.Horizontal)
            slider.setRange(low, high)
            slider.setSingleStep(span / 1000)
            slider.setTracking(False)
            slider.setAccessibleName(f"{variable['name']} range")
            layout.addWidget(slider)

            inputs = QHBoxLayout()
            spins = []
            for label in ("Minimum", "Maximum"):
                spin = QDoubleSpinBox()
                spin.setDecimals(decimals)
                spin.setRange(low, high)
                spin.setSingleStep(max(10 ** -decimals, span / 100))
                spin.setAccessibleName(f"{label} {variable['name']}")
                spin.setToolTip(label)
                spin.setKeyboardTracking(False)
                inputs.addWidget(spin)
                spins.append(spin)
            if variable["unit"]:
                inputs.addWidget(QLabel(variable["unit"]))
            layout.addLayout(inputs)
            widget.setEnabled(low != high)

            def show_values(values):
                for spin, value in zip(spins, values):
                    with QSignalBlocker(spin):
                        spin.setValue(value)

            def refresh(bounds):
                minimum, maximum = bounds or (None, None)
                with QSignalBlocker(slider):
                    slider.setValue((
                        low if minimum is None else minimum,
                        high if maximum is None else maximum,
                    ))
                show_values(slider.value())

            def slider_bounds(values):
                minimum, maximum = (round(value, decimals) for value in values)
                bottom, top = spins[0].minimum(), spins[0].maximum()
                return (
                    None if minimum == bottom else high if minimum == top else minimum,
                    None if maximum == top else low if maximum == bottom else maximum,
                )

            def preview_slider(values):
                show_values(values)
                self.refresh_filter_controls(key, slider_bounds(values), skip=refresh)

            def commit_slider(values):
                bounds = slider_bounds(values)
                self.set_filter_value(key, None if bounds == (None, None) else bounds)

            def commit_input(index, value):
                spin = spins[index]
                if value == spin.minimum():
                    value = low
                elif value == spin.maximum():
                    value = high
                minimum, maximum = slider.value()
                values = (min(value, maximum), maximum) if index == 0 else (minimum, max(value, minimum))
                commit_slider(values)

            def release_slider():
                with QSignalBlocker(slider):
                    slider.setValue(slider.sliderPosition())
                commit_slider(slider.value())

            # superqt can emit valueChanged before sliderPressed on a groove click.
            commit_timer = QTimer(slider)
            commit_timer.setSingleShot(True)
            commit_timer.timeout.connect(lambda: commit_slider(slider.value()))
            slider.valueChanged.connect(lambda _: commit_timer.start(0))
            slider.sliderPressed.connect(commit_timer.stop)
            slider.sliderPressed.connect(lambda: preview_slider(slider.sliderPosition()))
            slider.sliderMoved.connect(preview_slider)
            slider.sliderReleased.connect(release_slider)
            for index, spin in enumerate(spins):
                spin.valueChanged.connect(lambda value, i=index: commit_input(i, value))
        else:
            checks = {}
            for code, label in variable["categories"].items():
                checkbox = QCheckBox(label)
                layout.addWidget(checkbox)
                checks[code] = checkbox

            def refresh(selected):
                for code, checkbox in checks.items():
                    with QSignalBlocker(checkbox):
                        checkbox.setChecked(selected is None or code in selected)

            def commit_checks():
                selected = frozenset(code for code, checkbox in checks.items() if checkbox.isChecked())
                self.set_filter_value(key, None if selected == checks.keys() else selected)

            for checkbox in checks.values():
                checkbox.toggled.connect(commit_checks)
            buttons = QHBoxLayout()
            for label, selected in (("Select All", None), ("Select None", frozenset())):
                button = QPushButton(label)
                button.clicked.connect(lambda _, value=selected: self.set_filter_value(key, value))
                buttons.addWidget(button)
            layout.addLayout(buttons)

        refresh(self.filter_values.get(key))
        return widget, refresh

    def refresh_filter_controls(self, key, value, skip=None):
        for mapped, _, refresh in self.mapping_filters.values():
            if key == mapped and refresh is not skip:
                refresh(value)
        if key in self.filters:
            _, refresh = self.filters[key]
            if refresh is not skip:
                refresh(value)

    def set_filter_value(self, key, value):
        previous = self.filter_values.get(key)
        if value is None:
            self.filter_values.pop(key, None)
        else:
            self.filter_values[key] = value
        self.refresh_filter_controls(key, value)
        if value != previous:
            self.update_plot()

    def reset_filter_values(self, keys):
        for key in keys:
            self.filter_values.pop(key, None)
            self.refresh_filter_controls(key, None)
        self.update_plot()

    def add_selected_filter(self):
        self.add_filter(self.filter_choice.currentData())
        self.populate_filter_choices()
        self.update_plot()

    def add_filter(self, key):
        if key is None or key in self.filters:
            return
        variable = self.data_processor.variables[key]
        row = QGroupBox(variable["name"])
        layout = QVBoxLayout(row)
        widget, refresh = self.make_filter_controls(key)
        layout.addWidget(widget)
        remove = QPushButton("Remove")
        remove.clicked.connect(lambda: self.remove_filter(key))
        layout.addWidget(remove)
        self.filters[key] = row, refresh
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
