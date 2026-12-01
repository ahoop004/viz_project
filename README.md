# MSIM_741_Group_Project

Explore NHANES data in an interactive 3D scatterplot built with VTK.

## Run locally

Use Python 3.12 and a graphical desktop session. From the repository root, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

The first launch reads the bundled NHANES files in `data/` and saves a cleaned
copy to `data/nhanes_cleaned.csv` for subsequent launches.

## Controls

- Press `X`, `Y`, or `Z` to change an axis variable, and `C` to change the color variable.
- Press `F` to toggle the maximum-age filter. Use `[` and `]` to adjust the limit.
- Press `R` to reset the plot settings.
- Click a data point to view participant details.
