from pathlib import Path
from typing import Any


def write_charts(directory: Path, variants: dict[str, dict[str, Any]]) -> bool:
    if not variants:
        return False
    try:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except ImportError:
        return False
    labels = list(variants)
    height = max(3, len(labels) * 0.46 + 1.8)
    figure = Figure(figsize=(7.5, height), layout="constrained")
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    ax.barh(
        labels,
        [variants[name]["task_success"]["rate"] for name in labels],
        color="#176E68",
    )
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("Share of assessed runs")
    ax.set_title("Task success by variant")
    ax.grid(axis="x", alpha=0.2)
    directory.mkdir(parents=True, exist_ok=True)
    figure.savefig(directory / "task-success.png", dpi=150)
    return True
