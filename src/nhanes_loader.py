from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

import pandas as pd

from .data_processor import DERIVED

CATALOG_URL = "https://wwwn.cdc.gov/nchs/nhanes/search/"
CYCLE = "2021-2023"
SURVEY_COLUMNS = ["WTINT2YR", "WTMEC2YR", "SDMVSTRA", "SDMVPSU"]
SYSTOLIC = ["BPXOSY1", "BPXOSY2", "BPXOSY3"]
DIASTOLIC = ["BPXODI1", "BPXODI2", "BPXODI3"]
BUNDLED = {"DEMO_L", "BMX_L", "BPXO_L"}


def download(url):
    with urlopen(url, timeout=20) as response:
        return response.read()


def load_catalog(data_dir, refresh=False):
    variable_path = data_dir / "variables.csv"
    dataset_path = data_dir / "datasets.csv"
    fetch_variables = refresh or not variable_path.exists()
    fetch_datasets = refresh or not dataset_path.exists()

    if fetch_variables:
        url = f"{CATALOG_URL}variablelist.aspx?Cycle={CYCLE}"
        fields = {
            "Variable Name": "code", "Variable Description": "description",
            "Data File Name": "dataset", "Data File Description": "title",
            "Component": "component", "Use Constraints": "access",
        }
        variables = pd.read_html(BytesIO(download(url)), flavor="lxml")[0]
        variables = variables[list(fields)].rename(columns=fields).fillna("")
    else:
        variables = pd.read_csv(variable_path, keep_default_na=False)

    if fetch_datasets:
        url = f"{CATALOG_URL}datapage.aspx?Cycle={CYCLE}"
        listing = pd.read_html(BytesIO(download(url)), flavor="lxml", extract_links="body")[0]
        rows = []
        for (title, _), (_, codebook), (_, xpt) in listing.iloc[:, :3].itertuples(index=False, name=None):
            dataset = Path(urlsplit(xpt or codebook).path).stem
            rows.append((dataset, title, urljoin(url, xpt) if xpt else "", urljoin(url, codebook)))
        datasets = pd.DataFrame(rows, columns=["dataset", "title", "download_url", "codebook_url"])
    else:
        datasets = pd.read_csv(dataset_path, keep_default_na=False)

    data_dir.mkdir(parents=True, exist_ok=True)
    if fetch_variables:
        variables.to_csv(variable_path, index=False)
    if fetch_datasets:
        datasets.to_csv(dataset_path, index=False)
    return variables.to_dict("records"), datasets.set_index("dataset").to_dict("index")


def xpt_path(data_dir, dataset):
    bundled = data_dir.parent / f"{dataset}.xpt"
    if dataset in BUNDLED and bundled.exists():
        return bundled
    return data_dir / "xpt" / f"{dataset}.xpt"


def load_dataset(data_dir, dataset, datasets, loaded):
    if dataset not in loaded:
        path = xpt_path(data_dir, dataset)
        if path.exists():
            frame = pd.read_sas(path, format="xport", encoding="latin-1")
        else:
            try:
                content = download(datasets[dataset]["download_url"])
                frame = pd.read_sas(BytesIO(content), format="xport", encoding="latin-1")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            except (OSError, ValueError, KeyError, EOFError) as exc:
                raise ValueError(f"Could not download {dataset}: {exc}") from exc
        # Some XPT zeros decode as this tiny positive value.
        loaded[dataset] = frame.replace(5.397605346934028e-79, 0)
    return loaded[dataset]


def joined_column(dataset, code):
    if dataset == DERIVED or (dataset in BUNDLED and code != "SEQN"):
        return code
    return f"{dataset}.{code}"


def load_nhanes_data(data_dir, datasets, requested, loaded, unavailable):
    columns = {"DEMO_L": set(SURVEY_COLUMNS)}
    derived = {code for dataset, code in requested if dataset == DERIVED}
    ratios = {"WaistToHeight": "BMXHT", "WaistToHip": "BMXHIP"}
    paired = derived & {"PulsePressure", "MeanArterialPressure"}
    pressure = {
        name: readings for name, readings in (("SystolicMean", SYSTOLIC), ("DiastolicMean", DIASTOLIC))
        if paired or name in derived
    }
    for readings in pressure.values():
        columns.setdefault("BPXO_L", set()).update(readings)
    for code in derived & ratios.keys():
        columns.setdefault("BMX_L", set()).update(("BMXWAIST", ratios[code]))
    for dataset, code in requested:
        if dataset != DERIVED:
            columns.setdefault(dataset, set()).add(code)

    result = None
    for dataset, codes in columns.items():
        if dataset in unavailable:
            continue
        if dataset not in loaded and not xpt_path(data_dir, dataset).exists():
            if not datasets.get(dataset, {}).get("download_url"):
                if dataset in BUNDLED:
                    raise ValueError(f"Missing bundled dataset {dataset}.")
                continue
        frame = load_dataset(data_dir, dataset, datasets, loaded)
        if "SEQN" not in frame or frame["SEQN"].hasnans or not frame["SEQN"].is_unique:
            if dataset in BUNDLED:
                raise ValueError(f"{dataset} must contain one record per SEQN.")
            unavailable[dataset] = "No unique, complete SEQN"
            continue

        part = frame[["SEQN", *sorted(codes.intersection(frame.columns) - {"SEQN"})]]
        part = part.rename(columns={code: joined_column(dataset, code) for code in part if code != "SEQN"})
        if "SEQN" in codes:
            part = part.assign(**{joined_column(dataset, "SEQN"): part["SEQN"]})
        result = part if result is None else result.merge(part, on="SEQN", how="left", validate="one_to_one")

    for name, readings in pressure.items():
        result[name] = result[readings].mean(axis=1)
    if "PulsePressure" in derived:
        result["PulsePressure"] = result["SystolicMean"] - result["DiastolicMean"]
    if "MeanArterialPressure" in derived:
        result["MeanArterialPressure"] = (result["SystolicMean"] + 2 * result["DiastolicMean"]) / 3
    for code in derived & ratios.keys():
        denominator = result[ratios[code]]
        result[code] = result["BMXWAIST"] / denominator.where(denominator > 0)
    return result


def cache_codebook(data_dir, url):
    dataset = Path(urlsplit(url).path).stem
    path = data_dir / "codebooks" / f"{dataset}.htm"
    if not path.exists():
        content = download(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return path
