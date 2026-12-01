from pathlib import Path
import pandas as pd


def load_nhanes_data(data_dir="data"):
    """Load, merge, and clean the NHANES XPT files."""
    data_dir = Path(data_dir)

    demo = pd.read_sas(data_dir / "DEMO_L.xpt", format="xport")
    bmx = pd.read_sas(data_dir / "BMX_L.xpt", format="xport")
    bpxo = pd.read_sas(data_dir / "BPXO_L.xpt", format="xport")

    demo = demo[["SEQN", "RIDAGEYR", "RIAGENDR", "RIDRETH3"]]
    bmx = bmx[["SEQN", "BMXBMI", "BMXWAIST"]]
    bpxo = bpxo[[
        "SEQN", "BPXOSY1", "BPXOSY2", "BPXOSY3",
        "BPXODI1", "BPXODI2", "BPXODI3"
    ]]

    df = demo.merge(bmx, on="SEQN", how="left", validate="one_to_one")
    df = df.merge(bpxo, on="SEQN", how="left", validate="one_to_one")

    numeric_columns = [
        "RIDAGEYR", "BMXBMI", "BMXWAIST",
        "BPXOSY1", "BPXOSY2", "BPXOSY3",
        "BPXODI1", "BPXODI2", "BPXODI3",
    ]
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df["SystolicMean"] = df[["BPXOSY1", "BPXOSY2", "BPXOSY3"]].mean(axis=1)
    df["DiastolicMean"] = df[["BPXODI1", "BPXODI2", "BPXODI3"]].mean(axis=1)

    required = ["RIDAGEYR", "BMXBMI", "BMXWAIST", "SystolicMean"]
    df = df.dropna(subset=required).copy()
    return df


def save_cleaned_data(df, output_path="data/nhanes_cleaned.csv"):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


def load_cleaned_data(path="data/nhanes_cleaned.csv"):
    return pd.read_csv(path)
