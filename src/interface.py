from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QFormLayout, QLabel, QMainWindow, QPushButton,
    QSlider, QSpinBox, QWidget,
)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .data_processor import VARIABLES
from .point_selection import PointSelection
from .vtk_scatterplot import VTKScatterplot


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
        self.variables = []
        for label in ("X axis", "Y axis", "Z axis", "Color"):
            dropdown = QComboBox()
            dropdown.addItems(list(VARIABLES))
            dropdown.currentTextChanged.connect(self.update_plot)
            controls.addRow(label, dropdown)
            self.variables.append(dropdown)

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

        participants = self.add_panel("Participants", Qt.DockWidgetArea.RightDockWidgetArea)
        ages = data_processor.data[VARIABLES["Age"]]
        youngest, oldest = int(ages.min()), int(ages.max())
        self.min_age = QSpinBox()
        self.min_age.setRange(youngest, oldest)
        self.min_age.setValue(youngest)
        self.min_age.valueChanged.connect(self.update_plot)
        participants.addRow("Minimum age", self.min_age)

        self.max_age = QSpinBox()
        self.max_age.setRange(youngest, oldest)
        self.max_age.setValue(oldest)
        self.max_age.valueChanged.connect(self.update_plot)
        participants.addRow("Maximum age", self.max_age)

        reset_filters = QPushButton("Reset filters")
        reset_filters.clicked.connect(self.reset_filters)
        participants.addRow(reset_filters)

        info = QLabel()
        info.setWordWrap(True)
        participants.addRow(info)
        self.point_selection = PointSelection(self.plot, info)

    def add_panel(self, title, area):
        dock = QDockWidget(title, self)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        panel = QWidget()
        layout = QFormLayout(panel)
        dock.setWidget(panel)
        self.addDockWidget(area, dock)
        return layout

    def update_plot(self):
        names = [dropdown.currentText() for dropdown in self.variables]
        data = self.data_processor.get_plot_data(
            *names, min_age=self.min_age.value(), max_age=self.max_age.value()
        )
        self.plot.update(data, *names)
        self.point_selection.set_displayed_data(data)
        self.statusBar().showMessage(f"Visible participants: {len(data):,}")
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
        with QSignalBlocker(self.point_size), QSignalBlocker(self.opacity):
            self.point_size.setValue(self.DEFAULT_POINT_SIZE)
            self.opacity.setValue(100)
        self.update_appearance()
        self.update_plot()

    def reset_filters(self):
        with QSignalBlocker(self.min_age), QSignalBlocker(self.max_age):
            self.min_age.setValue(self.min_age.minimum())
            self.max_age.setValue(self.max_age.maximum())
        self.update_plot()
