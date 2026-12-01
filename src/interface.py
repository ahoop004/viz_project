from math import ceil, floor

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QMainWindow, QPushButton, QScrollArea, QSlider, QWidget,
)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .data_processor import SCALING, VARIABLES
from .point_selection import PointSelection
from .vtk_scatterplot import PALETTES, VTKScatterplot


class Interface(QMainWindow):
    DEFAULT_VARIABLES = ("Age", "BMI", "Waist", "Systolic BP")
    DEFAULT_POINT_SIZE = 6

    def __init__(self, data_processor):
        super().__init__()
        self.data_processor = data_processor
        self.setWindowTitle("NHANES Interactive Explorer")
        self.resize(1100, 750)

        self.vtk_widget = QVTKRenderWindowInteractor(self)
        self.setCentralWidget(self.vtk_widget)
        self.plot = VTKScatterplot(self.vtk_widget)

        controls = self.add_panel("Visualization", Qt.DockWidgetArea.LeftDockWidgetArea)
        numerical = [name for name, var in VARIABLES.items() if var["type"] == "numerical"]
        self.variables = []
        for label in ("X axis", "Y axis", "Z axis", "Color"):
            choices = VARIABLES if label == "Color" else numerical
            self.variables.append(self.add_dropdown(controls, label, choices, self.update_plot))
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

        participants = self.add_panel(
            "Participants", Qt.DockWidgetArea.RightDockWidgetArea, scrollable=True
        )
        self.category_filters = {}
        for name in ("Gender", "Race/ethnicity"):
            dropdown = self.add_dropdown(participants, name, ["Any"], self.update_plot)
            for code, label in VARIABLES[name]["categories"].items():
                dropdown.addItem(label, code)
            self.category_filters[name] = dropdown

        participants.addRow("", QLabel("Minimum / maximum"))
        self.range_filters = {}
        for name in ("Age", "BMI", "Systolic BP", "Diastolic BP"):
            variable = VARIABLES[name]
            low, high, *_ = data_processor.stats[variable["column"]].fillna(0)
            row = QHBoxLayout()
            limits = []
            for bound in ("Minimum", "Maximum"):
                spin = QDoubleSpinBox()
                spin.setDecimals(0 if name == "Age" else 2)
                spin.setRange(floor(low) - 1, ceil(high))
                spin.setSpecialValueText("Any")
                spin.setValue(spin.minimum())
                spin.setAccessibleName(f"{bound} {name}")
                spin.setKeyboardTracking(False)
                spin.valueChanged.connect(self.update_plot)
                row.addWidget(spin)
                limits.append(spin)
            participants.addRow(f"{name} ({variable['unit']})", row)
            self.range_filters[name] = limits

        reset_filters = QPushButton("Reset filters")
        reset_filters.clicked.connect(self.reset_filters)
        participants.addRow(reset_filters)

        info = QLabel()
        info.setWordWrap(True)
        participants.addRow(info)
        self.point_selection = PointSelection(self.plot, info)

    def add_panel(self, title, area, scrollable=False):
        dock = QDockWidget(title, self)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        panel = QWidget()
        layout = QFormLayout(panel)
        if scrollable:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(panel)
            dock.setWidget(scroll)
        else:
            dock.setWidget(panel)
        self.addDockWidget(area, dock)
        return layout

    def add_dropdown(self, layout, label, choices, update):
        dropdown = QComboBox()
        dropdown.addItems(list(choices))
        dropdown.currentTextChanged.connect(update)
        layout.addRow(label, dropdown)
        return dropdown

    def update_plot(self):
        names = [dropdown.currentText() for dropdown in self.variables]
        ranges = {
            name: [None if spin.value() == spin.minimum() else spin.value() for spin in limits]
            for name, limits in self.range_filters.items()
        }
        categories = {name: dropdown.currentData() for name, dropdown in self.category_filters.items()}
        self.filtered_data = self.data_processor.get_filtered_data(ranges, categories)
        columns = [VARIABLES[name]["column"] for name in names]
        data = self.filtered_data.dropna(subset=columns)
        scaling = SCALING[self.scaling.currentText()]
        coordinates = self.data_processor.get_coordinates(data, names[:3], scaling)
        self.plot.update(coordinates, data[columns[-1]], names[:3], scaling)
        self.point_selection.set_displayed_data(data)
        self.statusBar().showMessage(f"Visible participants: {len(data):,}")
        self.update_color()

    def update_color(self):
        name = self.variables[-1].currentText()
        variable = VARIABLES[name]
        self.color_range.setEnabled(variable["type"] == "numerical")
        if self.plot.polydata.GetNumberOfPoints():
            source = self.filtered_data if self.color_range.currentIndex() else self.data_processor.data
            self.plot.update_colors(name, self.palette.currentText(), source[variable["column"]])
        self.plot.render()

    def update_appearance(self):
        properties = self.plot.point_actor.GetProperty()
        properties.SetPointSize(self.point_size.value())
        properties.SetOpacity(self.opacity.value() / 100)
        self.plot.render()

    def reset_visualization(self):
        for dropdown, name in zip(self.variables, self.DEFAULT_VARIABLES):
            with QSignalBlocker(dropdown):
                dropdown.setCurrentText(name)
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
