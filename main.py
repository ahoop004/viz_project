from pathlib import Path

from src.data_processor import DataProcessor
from src.interface import Interface
from src.nhanes_loader import (
    load_nhanes_data,
    load_cleaned_data,
    save_cleaned_data,
)
from src.point_selection import PointSelection
from src.vtk_scatterplot import VTKScatterplot


def main():
    data_dir = Path(__file__).resolve().parent / "data"
    csv_path = data_dir / "nhanes_cleaned.csv"

    if csv_path.exists():
        dataframe = load_cleaned_data(csv_path)
    else:
        dataframe = load_nhanes_data(data_dir)
        save_cleaned_data(dataframe, csv_path)

    processor = DataProcessor(dataframe)
    plot = VTKScatterplot()

    selection = PointSelection(
        plot.renderer,
        plot.interactor,
        plot.polydata,
        plot.info_text,
        plot.highlight_actor,
    )

    interface = Interface(processor, plot)
    interface.set_point_selection(selection)
    interface.update_plot()
    plot.start()


if __name__ == "__main__":
    main()
