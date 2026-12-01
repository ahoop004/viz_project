import vtk

from .data_processor import VARIABLES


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
        self.lookup_table.SetNumberOfTableValues(256)
        self.lookup_table.SetHueRange(0.667, 0.0)
        self.lookup_table.SetSaturationRange(1.0, 1.0)
        self.lookup_table.SetValueRange(1.0, 1.0)
        self.lookup_table.Build()

        self.mapper = vtk.vtkPolyDataMapper()
        self.mapper.SetInputData(self.polydata)
        self.mapper.SetLookupTable(self.lookup_table)
        self.mapper.SetScalarModeToUsePointData()
        self.mapper.SetColorModeToMapScalars()
        self.mapper.ScalarVisibilityOn()

        self.point_actor = vtk.vtkActor()
        self.point_actor.SetMapper(self.mapper)
        self.renderer.AddActor(self.point_actor)

        self.axes = vtk.vtkCubeAxesActor()
        self.axes.SetCamera(self.renderer.GetActiveCamera())
        self.axes.SetFlyModeToClosestTriad()
        self.renderer.AddActor(self.axes)

        self.scalar_bar = vtk.vtkScalarBarActor()
        self.scalar_bar.SetLookupTable(self.lookup_table)
        self.scalar_bar.SetNumberOfLabels(5)
        self.renderer.AddViewProp(self.scalar_bar)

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

    def update(self, data, x_name, y_name, z_name, color_name):
        plot_columns = [VARIABLES[name] for name in (x_name, y_name, z_name, color_name)]
        color_col = plot_columns[-1]

        self.points.Reset()
        self.vertices.Reset()
        self.scalars.Reset()

        for row in data[plot_columns].itertuples(index=False, name=None):
            x, y, z, color_value = row
            point_id = self.points.InsertNextPoint(float(x), float(y), float(z))
            self.vertices.InsertNextCell(1)
            self.vertices.InsertCellPoint(point_id)
            self.scalars.InsertNextValue(float(color_value))

        self.points.Modified()
        self.vertices.Modified()
        self.scalars.Modified()
        self.polydata.DeleteCells()
        self.polydata.Modified()

        self.axes.SetVisibility(not data.empty)
        self.scalar_bar.SetVisibility(not data.empty)
        if data.empty:
            return

        scalar_min = float(data[color_col].min())
        scalar_max = float(data[color_col].max())
        if scalar_min == scalar_max:
            scalar_max = scalar_min + 1.0
        self.mapper.SetScalarRange(scalar_min, scalar_max)
        self.lookup_table.SetRange(scalar_min, scalar_max)
        self.lookup_table.Build()

        previous_axes = (self.axes.GetXTitle(), self.axes.GetYTitle(), self.axes.GetZTitle())
        bounds = self.polydata.GetBounds()
        self.axes.SetBounds(bounds)
        self.axes.SetXTitle(x_name)
        self.axes.SetYTitle(y_name)
        self.axes.SetZTitle(z_name)
        self.scalar_bar.SetTitle(color_name)
        if previous_axes != (x_name, y_name, z_name):
            self.renderer.ResetCamera(bounds)

    def render(self):
        self.widget.Render()

    def reset_camera(self):
        camera = self.renderer.GetActiveCamera()
        camera.SetPosition(0, 0, 1)
        camera.SetFocalPoint(0, 0, 0)
        camera.SetViewUp(0, 1, 0)
        self.renderer.ResetCamera(self.polydata.GetBounds())
        self.render()
