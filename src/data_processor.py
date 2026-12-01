SCALING = {"Raw": "", "Min-max normalization": "min-max", "Z-score standardization": "z-score"}
DERIVED = "Derived Variables"

VARIABLES = {
    "Age": {"column": "RIDAGEYR", "unit": "years", "type": "numerical"},
    "BMI": {"column": "BMXBMI", "unit": "kg/m²", "type": "numerical"},
    "Waist": {"column": "BMXWAIST", "unit": "cm", "type": "numerical"},
    "Systolic BP": {"column": "SystolicMean", "unit": "mmHg", "type": "numerical"},
    "Diastolic BP": {"column": "DiastolicMean", "unit": "mmHg", "type": "numerical"},
    "Height": {"column": "BMXHT", "unit": "cm", "type": "numerical"},
    "Weight": {"column": "BMXWT", "unit": "kg", "type": "numerical"},
    "Hip circumference": {"column": "BMXHIP", "unit": "cm", "type": "numerical"},
    "Arm circumference": {"column": "BMXARMC", "unit": "cm", "type": "numerical"},
    "Income-to-poverty ratio": {"column": "INDFMPIR", "unit": "", "type": "numerical"},
    "Pulse pressure": {"column": "PulsePressure", "unit": "mmHg", "type": "numerical"},
    "Estimated mean arterial pressure": {
        "column": "MeanArterialPressure", "unit": "mmHg", "type": "numerical",
    },
    "Waist-to-height ratio": {"column": "WaistToHeight", "unit": "", "type": "numerical"},
    "Waist-to-hip ratio": {"column": "WaistToHip", "unit": "", "type": "numerical"},
    "Gender": {
        "column": "RIAGENDR", "unit": "", "type": "categorical",
        "categories": {1: "Male", 2: "Female"},
    },
    "Race/ethnicity": {
        "column": "RIDRETH3", "unit": "", "type": "categorical",
        "categories": {
            1: "Mexican American", 2: "Other Hispanic", 3: "Non-Hispanic White",
            4: "Non-Hispanic Black", 6: "Non-Hispanic Asian", 7: "Other race / multiracial",
        },
    },
    "Education level": {
        "column": "DMDEDUC2", "unit": "", "type": "ordinal",
        "categories": {
            1: "Less than 9th grade", 2: "Grades 9–12, no diploma",
            3: "High school / GED or equivalent", 4: "Some college or AA degree",
            5: "College graduate or above", 7: "Refused", 9: "Don't know",
        },
    },
}

DERIVED_DESCRIPTIONS = {
    "SystolicMean": "Mean of the available systolic blood pressure readings.",
    "DiastolicMean": "Mean of the available diastolic blood pressure readings.",
    "PulsePressure": "Mean systolic minus mean diastolic blood pressure.",
    "MeanArterialPressure": "(Mean systolic + 2 × mean diastolic blood pressure) / 3.",
    "WaistToHeight": "Waist circumference divided by height.",
    "WaistToHip": "Waist circumference divided by hip circumference.",
}
KNOWN_VARIABLES = {}
for name, variable in VARIABLES.items():
    code = variable["column"]
    dataset = DERIVED if code in DERIVED_DESCRIPTIONS else "BMX_L" if code.startswith("BMX") else "DEMO_L"
    KNOWN_VARIABLES[dataset, code] = {"name": name, **variable}


class DataProcessor:
    def set_data(self, dataframe, variables):
        self.data = dataframe
        self.variables = variables
        columns = {var["column"] for var in variables.values() if var["type"] == "numerical"}
        numerical = dataframe[sorted(columns)]
        self.stats = numerical.agg(["min", "max", "mean"]) if columns else numerical.iloc[:0]
        if columns:
            self.stats.loc["std"] = numerical.std(ddof=0)

    def get_filtered_data(self, ranges, categories):
        result = self.data
        for key, (minimum, maximum) in ranges.items():
            column = self.variables[key]["column"]
            if minimum is not None:
                result = result[result[column] >= minimum]
            if maximum is not None:
                result = result[result[column] <= maximum]
        for key, selected in categories.items():
            variable = self.variables[key]
            if selected is not None and (not selected or selected != variable["categories"].keys()):
                result = result[result[variable["column"]].isin(selected)]
        return result

    def get_coordinates(self, data, keys, scaling):
        coordinates = []
        for key in keys:
            column = self.variables[key]["column"]
            values = data[column]
            low, high, mean, std = self.stats[column]
            if scaling == "min-max":
                values = (values - low) / (high - low or 1)
            elif scaling == "z-score":
                values = (values - mean) / (std or 1)
            coordinates.append(values)
        padding = (0,) * (3 - len(coordinates))
        return (point + padding for point in zip(*coordinates))

    def get_spatial_bounds(self, keys, scaling):
        limits = self.stats.loc[["min", "max"]]
        minimum, maximum = self.get_coordinates(limits, keys, scaling)
        return tuple(value for bounds in zip(minimum, maximum) for value in bounds)
