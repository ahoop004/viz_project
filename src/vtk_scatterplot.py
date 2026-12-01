from .data_processor import VARIABLES
import vtk


class VTKScatterplot:
    def __init__(self):
        self.renderer = vtk.vtkRenderer()
        self.renderer.SetBackground(0.08, 0.10, 0.14)

        self.render_window = vtk.vtkRenderWindow()
        self.render_window.SetWindowName("NHANES Interactive Explorer")
        self.render_window.SetSize(1100, 750)
        self.render_window.AddRenderer(self.renderer)

        self.interactor = vtk.vtkRenderWindowInteractor()
        self.interactor.SetRenderWindow(self.render_window)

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
        self.point_actor.GetProperty().SetPointSize(6)
        self.renderer.AddActor(self.point_actor)

        self.axes = vtk.vtkCubeAxesActor()
        self.axes.SetCamera(self.renderer.GetActiveCamera())
        self.axes.SetFlyModeToClosestTriad()
        self.axes.SetXTitle("X")
        self.axes.SetYTitle("Y")
        self.axes.SetZTitle("Z")
        self.axes.SetBounds(0, 1, 0, 1, 0, 1)
        # self.axes.SetLabelFormat("%-#6.1f")
        self.renderer.AddActor(self.axes)

        self.scalar_bar = vtk.vtkScalarBarActor()
        self.scalar_bar.SetLookupTable(self.lookup_table)
        self.scalar_bar.SetTitle("Color value")
        self.scalar_bar.SetNumberOfLabels(5)
        self.renderer.AddViewProp(self.scalar_bar)

        self.info_text = vtk.vtkTextActor()
        self.info_text.SetInput("Click a point to view participant details")
        self.info_text.GetTextProperty().SetFontSize(16)
        self.info_text.GetTextProperty().SetColor(1.0, 1.0, 1.0)
        self.info_text.SetPosition(15, 15)
        self.renderer.AddViewProp(self.info_text)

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

        self._camera_initialized = False

    def update(self, dataframe, x_name, y_name, z_name, color_name):
        x_col = VARIABLES[x_name]
        y_col = VARIABLES[y_name]
        z_col = VARIABLES[z_name]
        color_col = VARIABLES[color_name]

        plot_columns = [x_col, y_col, z_col, color_col]
        data = dataframe.dropna(subset=plot_columns)

        self.points.Reset()
        self.vertices.Reset()
        self.scalars.Reset()

        for row in data[plot_columns].itertuples(index=False, name=None):
            x, y, z, color_value = row
            point_id = self.points.InsertNextPoint(float(x), float(y), float(z))
            self.vertices.InsertNextCell(1)
            self.vertices.InsertCellPoint(point_id)
            self.scalars.InsertNextValue(float(color_value))

        self.polydata.SetPoints(self.points)
        self.polydata.SetVerts(self.vertices)
        self.polydata.GetPointData().SetScalars(self.scalars)
        self.polydata.Modified()

        if len(data):
            scalar_min = float(data[color_col].min())
            scalar_max = float(data[color_col].max())
            if scalar_min == scalar_max:
                scalar_max = scalar_min + 1.0
            self.mapper.SetScalarRange(scalar_min, scalar_max)
            self.lookup_table.SetRange(scalar_min, scalar_max)
            self.lookup_table.Build()

            bounds = self.polydata.GetBounds()
            self.axes.SetBounds(bounds)
            self.axes.SetXTitle(x_name)
            self.axes.SetYTitle(y_name)
            self.axes.SetZTitle(z_name)
            self.scalar_bar.SetTitle(color_name)

            if not self._camera_initialized:
                self.renderer.ResetCamera()
                self._camera_initialized = True
        else:
            self.info_text.SetInput("No participants match the current selection.")

        self.render_window.Render()

    def render(self):
        self.render_window.Render()

    def start(self):
        self.render_window.Render()
        self.interactor.Initialize()
        self.interactor.Start()
