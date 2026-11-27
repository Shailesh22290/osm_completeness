"""Local Moran's I (LISA): *where* are the clusters of high or low completeness?

Global Moran's I (in completeness.py) only says whether completeness is clustered.
LISA tests each grid cell against its neighbours and labels it:
  High-High  well-tagged cell surrounded by well-tagged cells (a local mapping effort)
  Low-Low    untagged cell surrounded by untagged cells
  High-Low / Low-High  outliers
Cells whose pattern could easily arise by chance (p >= 0.05) are "Not significant".

Reads the `grid` layer written by completeness.py, so run that first.
Usage: python lisa.py bhopal shinjuku singapore_queenstown
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from scipy.spatial import cKDTree

COL = "pct_vertical_height_or_levels"
COLOURS = {
    "High-High": "#d7191c",
    "Low-Low": "#2c7bb6",
    "High-Low": "#fdae61",
    "Low-High": "#abd9e9",
    "Not significant": "#eeeeee",
}


def local_morans_i(values, coords, k=8, n_perm=999, alpha=0.05, seed=0):
    """Local Moran's I with row-standardised kNN weights and conditional permutation p-values."""
    n = len(values)
    k = min(k, n - 1)
    _, idx = cKDTree(coords).query(coords, k=k + 1)
    nbrs = idx[:, 1:]
    z = values - values.mean()
    m2 = (z ** 2).sum() / n
    lag = z[nbrs].mean(axis=1)
    I = z * lag / m2

    # Conditional permutation: keep z_i fixed, give cell i k random other cells as neighbours
    rng = np.random.default_rng(seed)
    extreme = np.zeros(n)
    for _ in range(n_perm):
        r = rng.integers(0, n - 1, size=(n, k))
        r = r + (r >= np.arange(n)[:, None])  # skip cell i itself
        I_perm = z * z[r].mean(axis=1) / m2
        extreme += np.where(I >= 0, I_perm >= I, I_perm <= I)
    p = (extreme + 1) / (n_perm + 1)

    quad = np.select(
        [(z > 0) & (lag > 0), (z < 0) & (lag < 0), (z > 0) & (lag < 0), (z < 0) & (lag > 0)],
        ["High-High", "Low-Low", "High-Low", "Low-High"], default="Not significant")
    cluster = np.where(p < alpha, quad, "Not significant")
    return I, p, cluster


def run(name, out_root="outputs"):
    out = Path(out_root) / name
    gpkg = out / f"{name}.gpkg"
    grid = gpd.read_file(gpkg, layer="grid")
    coords = np.column_stack([grid.geometry.centroid.x, grid.geometry.centroid.y])
    I, p, cluster = local_morans_i(grid[COL].to_numpy(), coords)
    grid["lisa_I"], grid["lisa_p"], grid["lisa_cluster"] = I, p, cluster

    counts = grid["lisa_cluster"].value_counts().reindex(COLOURS.keys(), fill_value=0)
    print(f"\n{name} ({len(grid)} cells)\n{counts.to_string()}")
    counts.rename("cells").to_csv(out / "lisa_counts.csv")
    grid[["cell_id", COL, "n_buildings", "lisa_I", "lisa_p", "lisa_cluster", "geometry"]].to_file(
        gpkg, layer="lisa", driver="GPKG")

    fig, ax = plt.subplots(figsize=(7, 7))
    grid.plot(ax=ax, color=grid["lisa_cluster"].map(COLOURS), edgecolor="white", linewidth=0.2)
    ax.legend(handles=[Patch(color=c, label=f"{k} ({counts[k]})") for k, c in COLOURS.items()],
              loc="lower left", frameon=False, fontsize=9,
              title="LISA cluster (p < 0.05)", title_fontsize=9)
    ax.set_axis_off()
    ax.set_title(f"{name}: local clusters of height/floor completeness\n"
                 "(500 m grid, k = 8 neighbours, 999 permutations)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "lisa_map.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    for city in sys.argv[1:]:
        run(city)
