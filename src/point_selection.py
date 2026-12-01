import pandas as pd
import vtk

from .data_processor import VARIABLES


class PointSelection:
    def __init__(self, plot, info_label):
        self.plot = plot
        self.info_label = info_label
        self.selected_seqn = None

        self.picker = vtk.vtkPointPicker()
        self.picker.SetTolerance(0.015)
        self.picker.PickFromListOn()
        self.picker.AddPickList(plot.point_actor)
        plot.interactor.AddObserver("LeftButtonPressEvent", self.on_left_click, 1.0)

        self.highlight_points = vtk.vtkPoints()
        self.highlight_points.InsertNextPoint(0, 0, 0)
        vertices = vtk.vtkCellArray()
        vertices.InsertNextCell(1)
        vertices.InsertCellPoint(0)
        plot.highlight_polydata.SetPoints(self.highlight_points)
        plot.highlight_polydata.SetVerts(vertices)

    def set_displayed_data(self, data):
        self.displayed_data = data.set_index("SEQN")
        if self.selected_seqn in self.displayed_data.index:
            self.show_participant(self.displayed_data.index.get_loc(self.selected_seqn))
        else:
            self.selected_seqn = None
            self.plot.highlight_actor.VisibilityOff()
            self.info_label.setText(
                "Click a point for details." if len(data) else "No participants are visible."
            )

    def on_left_click(self, interactor, event):
        x, y = interactor.GetEventPosition()
        if self.picker.Pick(x, y, 0, self.plot.renderer):
            point_id = self.picker.GetPointId()
            if 0 <= point_id < len(self.displayed_data):
                self.show_participant(point_id)
                self.plot.render()

    def show_participant(self, point_id):
        self.selected_seqn = self.displayed_data.index[point_id]
        row = self.displayed_data.iloc[point_id]
        lines = [f"Participant SEQN: {self.selected_seqn:.0f}"]
        for label, variable in VARIABLES.items():
            value = row[variable["column"]]
            if pd.isna(value):
                detail = "N/A"
            elif variable["type"] == "categorical":
                detail = variable["categories"][value]
            else:
                number = f"{value:.2f}".rstrip("0").rstrip(".")
                detail = f"{number} {variable['unit']}".strip()
            lines.append(f"{label}: {detail}")
        self.info_label.setText("\n".join(lines))

        self.highlight_points.SetPoint(0, self.plot.polydata.GetPoint(point_id))
        self.highlight_points.Modified()
        self.plot.highlight_actor.VisibilityOn()
