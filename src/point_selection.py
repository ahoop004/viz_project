import pandas as pd
import vtk

class PointSelection:
    def __init__(self, renderer, interactor, polydata, info_text, highlight_actor):
        self.renderer = renderer
        self.interactor = interactor
        self.polydata = polydata
        self.info_text = info_text
        self.highlight_actor = highlight_actor

        self.dataframe = pd.DataFrame()
        self.displayed_rows = []

        self.picker = vtk.vtkPointPicker()
        self.picker.SetTolerance(0.015)
        self.interactor.SetPicker(self.picker)
        self.interactor.AddObserver("LeftButtonPressEvent", self.on_left_click)

        # Reuse the highlight actor's mapper so the selection data is what it renders.
        self.highlight_polydata = vtk.vtkPolyData()
        self.highlight_points = vtk.vtkPoints()
        self.highlight_vertices = vtk.vtkCellArray()
        self.highlight_polydata.SetPoints(self.highlight_points)
        self.highlight_polydata.SetVerts(self.highlight_vertices)

        mapper = self.highlight_actor.GetMapper()
        mapper.SetInputData(self.highlight_polydata)
        mapper.ScalarVisibilityOff()

    def set_displayed_rows(self, row_indices):
        self.displayed_rows = list(row_indices)
        self.clear_highlight()

    def set_dataframe(self, dataframe):
        self.dataframe = dataframe.copy()

    def on_left_click(self, obj, event):
        x, y = self.interactor.GetEventPosition()
        picked = self.picker.Pick(x, y, 0, self.renderer)
        if not picked:
            return

        point_id = self.picker.GetPointId()
        if point_id < 0 or point_id >= len(self.displayed_rows):
            return

        row_index = self.displayed_rows[point_id]
        if row_index not in self.dataframe.index:
            return

        row = self.dataframe.loc[row_index]
        self.show_participant(row, row_index)

        # Use the actual picked point from the current plot.
        point = self.polydata.GetPoint(point_id)
        self.highlight_points.Reset()
        self.highlight_vertices.Reset()
        highlight_id = self.highlight_points.InsertNextPoint(point)
        self.highlight_vertices.InsertNextCell(1)
        self.highlight_vertices.InsertCellPoint(highlight_id)
        self.highlight_polydata.Modified()
        self.highlight_actor.GetMapper().Update()

        # Ensure the highlight is visible above the scatter points.
        self.highlight_actor.GetProperty().SetPointSize(16)
        self.highlight_actor.VisibilityOn()
        self.interactor.GetRenderWindow().Render()

    def show_participant(self, row, row_index):
        fields = [
            ("Age", "RIDAGEYR"),
            ("BMI", "BMXBMI"),
            ("Waist", "BMXWAIST"),
            ("Systolic BP", "SystolicMean"),
            ("Diastolic BP", "DiastolicMean"),
        ]
        lines = [f"Participant row: {row_index}"]
        for label, column in fields:
            value = row.get(column, float("nan"))
            lines.append(f"{label}: {value:.1f}" if pd.notna(value) else f"{label}: N/A")
        self.info_text.SetInput("\\n".join(lines))

    def clear_highlight(self):
        self.highlight_points.Reset()
        self.highlight_vertices.Reset()
        self.highlight_polydata.Modified()
        self.highlight_actor.VisibilityOff()
        self.info_text.SetInput("Click a point to view participant details")
