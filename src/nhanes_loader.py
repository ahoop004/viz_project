from pathlib import Path

import pandas as pd

from .data_processor import VARIABLES

SURVEY_COLUMNS = ["WTINT2YR", "WTMEC2YR", "SDMVSTRA", "SDMVPSU"]
REQUIRED_COLUMNS = {"SEQN", *SURVEY_COLUMNS, *(var["column"] for var in VARIABLES.values())}


def load_nhanes_data(data_dir="data"):
    """Load, merge, and clean the NHANES XPT files."""
    data_dir = Path(data_dir)

    demo = pd.read_sas(data_dir / "DEMO_L.xpt", format="xport")
    bmx = pd.read_sas(data_dir / "BMX_L.xpt", format="xport")
    bpxo = pd.read_sas(data_dir / "BPXO_L.xpt", format="xport")

    demo = demo[[
        "SEQN", "RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDEDUC2", "INDFMPIR", *SURVEY_COLUMNS
    ]]
    # Pandas decodes some XPT zeros as this tiny positive value.
    demo = demo.replace(5.397605346934028e-79, 0)
    bmx = bmx[["SEQN", "BMXBMI", "BMXWAIST", "BMXHT", "BMXWT", "BMXHIP", "BMXARMC"]]
    bpxo = bpxo[[
        "SEQN", "BPXOSY1", "BPXOSY2", "BPXOSY3",
        "BPXODI1", "BPXODI2", "BPXODI3"
    ]]

    df = demo.merge(bmx, on="SEQN", how="left", validate="one_to_one")
    df = df.merge(bpxo, on="SEQN", how="left", validate="one_to_one")

    df["SystolicMean"] = df[["BPXOSY1", "BPXOSY2", "BPXOSY3"]].mean(axis=1)
    df["DiastolicMean"] = df[["BPXODI1", "BPXODI2", "BPXODI3"]].mean(axis=1)
    df["PulsePressure"] = df["SystolicMean"] - df["DiastolicMean"]
    df["MeanArterialPressure"] = (df["SystolicMean"] + 2 * df["DiastolicMean"]) / 3
    df["WaistToHeight"] = df["BMXWAIST"] / df["BMXHT"].where(df["BMXHT"] > 0)
    df["WaistToHip"] = df["BMXWAIST"] / df["BMXHIP"].where(df["BMXHIP"] > 0)
    return df


def save_cleaned_data(df, output_path="data/nhanes_cleaned.csv"):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


def load_cleaned_data(path="data/nhanes_cleaned.csv"):
    return pd.read_csv(path)
