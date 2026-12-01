class Interface:
    VARIABLE_NAMES = ["Age", "BMI", "Waist", "Systolic BP", "Diastolic BP"]

    def __init__(self, data_processor, plot):
        self.data_processor = data_processor
        self.plot = plot

        self.x_name = "Age"
        self.y_name = "BMI"
        self.z_name = "Waist"
        self.color_name = "Systolic BP"

        self.max_age = None
        self.age_filter_enabled = False
        self.point_selection = None

        self.setup_controls()

    def setup_controls(self):
        self.plot.interactor.AddObserver("KeyPressEvent", self.on_key_press)

    def set_point_selection(self, selection):
        self.point_selection = selection
        selection.set_dataframe(self.data_processor.data)
        self.update_plot()

    def update_plot(self):
        max_age = self.max_age if self.age_filter_enabled else None
        filtered_data = self.data_processor.get_plot_data(
            self.x_name, self.y_name, self.z_name, self.color_name, max_age
        )

        self.plot.update(
            filtered_data, self.x_name, self.y_name, self.z_name, self.color_name
        )

        if self.point_selection is not None:
            self.point_selection.set_displayed_rows(filtered_data.index.tolist())

    def on_key_press(self, obj, event):
        key = obj.GetKeySym().lower()

        if key == "r":
            self.reset()
        elif key in ("x", "y", "z"):
            self._cycle_axis(key)
        elif key == "c":
            self._cycle_color()
        elif key == "f":
            self.age_filter_enabled = not self.age_filter_enabled
            if self.age_filter_enabled and self.max_age is None:
                self.max_age = 40
            self.update_plot()
        elif key in ("bracketleft", "bracketright") and self.age_filter_enabled:
            step = -5 if key == "bracketleft" else 5
            self.max_age = max(18, min(80, (self.max_age or 40) + step))
            self.update_plot()

    def _cycle_axis(self, axis):
        current = getattr(self, f"{axis}_name")
        idx = self.VARIABLE_NAMES.index(current)
        setattr(self, f"{axis}_name", self.VARIABLE_NAMES[(idx + 1) % len(self.VARIABLE_NAMES)])
        self.update_plot()

    def _cycle_color(self):
        idx = self.VARIABLE_NAMES.index(self.color_name)
        self.color_name = self.VARIABLE_NAMES[(idx + 1) % len(self.VARIABLE_NAMES)]
        self.update_plot()

    def reset(self):
        self.x_name = "Age"
        self.y_name = "BMI"
        self.z_name = "Waist"
        self.color_name = "Systolic BP"
        self.max_age = None
        self.age_filter_enabled = False
        self.update_plot()
