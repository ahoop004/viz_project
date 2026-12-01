SCALING = {"Raw": "", "Min-max normalization": "min-max", "Z-score standardization": "z-score"}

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
        "column": "DMDEDUC2", "unit": "", "type": "categorical",
        "categories": {
            1: "Less than 9th grade", 2: "Grades 9–12, no diploma",
            3: "High school / GED or equivalent", 4: "Some college or AA degree",
            5: "College graduate or above", 7: "Refused", 9: "Don't know",
        },
    },
}


class DataProcessor:
    def __init__(self, dataframe):
        self.data = dataframe
        numerical = dataframe[
            [var["column"] for var in VARIABLES.values() if var["type"] == "numerical"]
        ]
        self.stats = numerical.agg(["min", "max", "mean"])
        self.stats.loc["std"] = numerical.std(ddof=0)

    def get_filtered_data(self, ranges, categories):
        result = self.data
        for name, (minimum, maximum) in ranges.items():
            column = VARIABLES[name]["column"]
            if minimum is not None:
                result = result[result[column] >= minimum]
            if maximum is not None:
                result = result[result[column] <= maximum]
        for name, code in categories.items():
            if code is not None:
                result = result[result[VARIABLES[name]["column"]] == code]
        return result

    def get_coordinates(self, data, names, scaling):
        coordinates = []
        for name in names:
            column = VARIABLES[name]["column"]
            values = data[column]
            low, high, mean, std = self.stats[column]
            if scaling == "min-max":
                values = (values - low) / (high - low or 1)
            elif scaling == "z-score":
                values = (values - mean) / (std or 1)
            coordinates.append(values)
        return zip(*coordinates)
