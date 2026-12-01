VARIABLES = {
    "Age": "RIDAGEYR",
    "BMI": "BMXBMI",
    "Waist": "BMXWAIST",
    "Systolic BP": "SystolicMean",
    "Diastolic BP": "DiastolicMean",
}


class DataProcessor:
    def __init__(self, dataframe):
        self.data = dataframe.copy()

    def get_filtered_data(self, max_age=None, min_age=None):
        result = self.data.copy()
        if min_age is not None:
            result = result[result["RIDAGEYR"] >= min_age]
        if max_age is not None:
            result = result[result["RIDAGEYR"] <= max_age]
        return result

    def get_plot_data(self, x_name, y_name, z_name, color_name, max_age=None, min_age=None):
        names = [x_name, y_name, z_name, color_name]
        unknown = [name for name in names if name not in VARIABLES]
        if unknown:
            raise ValueError(f"Unknown visualization variable(s): {unknown}")

        result = self.get_filtered_data(max_age=max_age, min_age=min_age)
        columns = list(dict.fromkeys(VARIABLES[name] for name in names))
        result = result.dropna(subset=columns)
        return result
