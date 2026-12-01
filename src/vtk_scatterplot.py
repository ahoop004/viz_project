from textwrap import fill

import vtk
from matplotlib import colormaps

PALETTES = {
    "Rainbow": "rainbow", "Viridis": "viridis", "Plasma": "plasma",
    "Grayscale": "gray", "Coolwarm": "coolwarm",
}


class VTKScatterplot:
    def __init__(self, widget):
        self.widget = widget
        self.renderer = vtk.vtkRenderer()
        self.renderer.SetBackground(0.08, 0.10, 0.14)

        self.render_window = widget.GetRenderWindow()
        self.render_window.AddRenderer(self.renderer)

        self.interactor = self.render_window.GetInteractor()
        self.interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())

        self.polydata = vtk.vtkPolyData()
        self.points = vtk.vtkPoints()
        self.vertices = vtk.vtkCellArray()
        self.scalars = vtk.vtkFloatArray()
        self.scalars.SetName("ColorValue")

        self.polydata.SetPoints(self.points)
        self.polydata.SetVerts(self.vertices)
        self.polydata.GetPointData().SetScalars(self.scalars)

        self.lookup_table = vtk.vtkLookupTable()

        self.mapper = vtk.vtkPolyDataMapper()
        self.mapper.SetInputData(self.polydata)
        self.mapper.SetLookupTable(self.lookup_table)
        self.mapper.SetScalarModeToUsePointData()
        self.mapper.SetColorModeToMapScalars()
        self.mapper.ScalarVisibilityOn()
        self.mapper.UseLookupTableScalarRangeOn()

        self.point_actor = vtk.vtkActor()
        self.point_actor.SetMapper(self.mapper)
        self.renderer.AddActor(self.point_actor)

        self.axes = vtk.vtkCubeAxesActor()
        self.axes.SetCamera(self.renderer.GetActiveCamera())
        self.axes.SetFlyModeToClosestTriad()
        self.axes.SetScreenSize(8)
        self.renderer.AddActor(self.axes)

        self.scalar_bar = vtk.vtkScalarBarActor()
        self.scalar_bar.SetLookupTable(self.lookup_table)
        self.scalar_bar.SetNumberOfLabels(5)
        self.scalar_bar.SetLabelFormat("%.4g")
        self.scalar_bar.SetWidth(0.12)
        self.scalar_bar.SetUnconstrainedFontSize(True)
        for prop in (
            self.scalar_bar.GetTitleTextProperty(),
            self.scalar_bar.GetLabelTextProperty(),
            self.scalar_bar.GetAnnotationTextProperty(),
        ):
            prop.SetFontSize(11)
            prop.BoldOff()
            prop.ItalicOff()
            prop.ShadowOff()
        self.renderer.AddViewProp(self.scalar_bar)
        self.set_default_view()

        self.highlight_polydata = vtk.vtkPolyData()
        self.highlight_mapper = vtk.vtkPolyDataMapper()
        self.highlight_mapper.SetInputData(self.highlight_polydata)
        self.highlight_mapper.ScalarVisibilityOff()

        self.highlight_actor = vtk.vtkActor()
        self.highlight_actor.SetMapper(self.highlight_mapper)
        self.highlight_actor.GetProperty().SetColor(1.0, 1.0, 0.0)
        self.highlight_actor.GetProperty().SetPointSize(16)
        self.highlight_actor.GetProperty().SetRepresentationToPoints()
        self.highlight_actor.VisibilityOff()
        self.renderer.AddActor(self.highlight_actor)

    def update(self, coordinates, color_values, titles):
        self.points.Reset()
        self.vertices.Reset()
        self.scalars.Reset()

        for point, color_value in zip(coordinates, color_values):
            point_id = self.points.InsertNextPoint(point)
            self.vertices.InsertNextCell(1)
            self.vertices.InsertCellPoint(point_id)
            self.scalars.InsertNextValue(float(color_value))

        self.points.Modified()
        self.vertices.Modified()
        self.scalars.Modified()
        self.polydata.DeleteCells()
        self.polydata.Modified()

        self.axes.SetVisibility(not color_values.empty)
        self.scalar_bar.SetVisibility(not color_values.empty)
        if color_values.empty:
            return

        previous_axes = (self.axes.GetXTitle(), self.axes.GetYTitle(), self.axes.GetZTitle())
        bounds = self.polydata.GetBounds()
        self.axes.SetBounds(bounds)
        x_title, y_title, z_title = titles
        self.axes.SetXTitle(x_title)
        self.axes.SetYTitle(y_title)
        self.axes.SetZTitle(z_title)
        if previous_axes != tuple(titles):
            self.frame_camera(bounds)
        else:
            self.renderer.ResetCameraClippingRange(bounds)

    def update_colors(self, variable, palette, values):
        categories = variable.get("categories", {})
        table = self.lookup_table
        count = len(categories) or 256
        cmap = colormaps[PALETTES[palette]].resampled(count)
        table.ResetAnnotations()
        table.SetIndexedLookup(bool(categories))
        table.SetNumberOfTableValues(count)
        for index in range(count):
            table.SetTableValue(index, *cmap(index))

        if categories:
            for index, label in enumerate(categories.values()):
                table.SetAnnotation(vtk.vtkVariant(float(index)), label)
        else:
            table.SetRange(float(values.min()), float(values.max()))

        name, unit = variable["name"], variable["unit"]
        self.scalar_bar.SetTitle(fill(f"{name} ({unit})" if unit else name, width=17))
        height = min(0.82, 0.12 + 0.035 * len(categories)) if categories else 0.5
        self.scalar_bar.SetPosition(0.86, 0.08 if categories else 0.25)
        self.scalar_bar.SetHeight(height)
        self.scalar_bar.SetDrawTickLabels(not categories)
        self.scalar_bar.SetDrawAnnotations(bool(categories))

    def render(self):
        self.widget.Render()

    def reset_camera(self):
        if not self.polydata.GetNumberOfPoints():
            return
        self.set_default_view()
        self.frame_camera(self.polydata.GetBounds())
        self.render()

    def set_default_view(self):
        camera = self.renderer.GetActiveCamera()
        camera.SetPosition(1.4, -1.8, 1.05)
        camera.SetFocalPoint(0, 0, 0)
        camera.SetViewUp(0, 0, 1)
        camera.SetWindowCenter(0.18, 0)

    def frame_camera(self, bounds):
        self.renderer.ResetCamera(bounds)
        self.renderer.GetActiveCamera().Zoom(0.88)
