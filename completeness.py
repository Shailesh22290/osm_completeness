"""How complete are OpenStreetMap building attributes in a city?

Downloads OSM buildings for a place, measures which attributes are filled in,
aggregates to a square grid, and reports:
  - city-level completeness per attribute with 95% spatial (cluster) bootstrap CIs
  - Moran's I for the grid completeness of vertical info (height or levels)
Writes a GeoPackage (open it in QGIS), a CSV summary and two figures.

Usage:
  python completeness.py --place "Bhopal, Madhya Pradesh, India" --name bhopal
"""
import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import osmnx as ox
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import box

# Attribute -> OSM tag(s). An attribute counts as present if any tag is filled.
ATTRIBUTES = {
    "type": ["building"],          # anything more specific than building=yes
    "levels": ["building:levels"],
    "height": ["height"],
    "vertical (height or levels)": ["height", "building:levels"],
    "material": ["building:material"],
    "roof shape": ["roof:shape"],
    "age": ["start_date", "building:start_date"],
    "name": ["name"],
    "address": ["addr:housenumber"],
}


def download_buildings(place: str, osm_id: str | None = None) -> gpd.GeoDataFrame:
    if osm_id:
        # e.g. "R19910126": an exact OSM boundary, for names the geocoder resolves wrongly
        boundary = ox.geocode_to_gdf(osm_id, by_osmid=True).geometry.iloc[0]
        gdf = ox.features_from_polygon(boundary, tags={"building": True})
    else:
        gdf = ox.features_from_place(place, tags={"building": True})
    gdf = gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    return gdf.to_crs(gdf.estimate_utm_crs())


def attribute_presence(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    out = {}
    for attr, tags in ATTRIBUTES.items():
        present = np.zeros(len(gdf), dtype=bool)
        for tag in tags:
            if tag in gdf.columns:
                col = gdf[tag]
                ok = col.notna()
                if tag == "building":
                    ok &= col.astype(str).str.lower() != "yes"
                present |= ok.to_numpy()
        out[attr] = present
    return pd.DataFrame(out, index=gdf.index)


def make_grid(gdf: gpd.GeoDataFrame, cell: float) -> gpd.GeoDataFrame:
    xmin, ymin, xmax, ymax = gdf.total_bounds
    xs = np.arange(xmin, xmax + cell, cell)
    ys = np.arange(ymin, ymax + cell, cell)
    cells = [box(x, y, x + cell, y + cell) for x in xs[:-1] for y in ys[:-1]]
    return gpd.GeoDataFrame({"cell_id": range(len(cells))}, geometry=cells, crs=gdf.crs)


def cluster_bootstrap(presence: pd.DataFrame, cluster: pd.Series, n_boot=1000, seed=0):
    """95% CI for each attribute's completeness, resampling grid cells (not buildings),
    because buildings in the same area are mapped by the same people and are not independent."""
    rng = np.random.default_rng(seed)
    sums = presence.groupby(cluster).sum()
    counts = cluster.value_counts().reindex(sums.index)
    ids = np.arange(len(sums))
    boots = []
    for _ in range(n_boot):
        pick = rng.choice(ids, size=len(ids), replace=True)
        boots.append(sums.iloc[pick].sum() / counts.iloc[pick].sum())
    boots = pd.DataFrame(boots)
    return boots.quantile(0.025), boots.quantile(0.975)


def morans_i(values: np.ndarray, coords: np.ndarray, k=8, n_perm=999, seed=0):
    """Moran's I with row-standardised k-nearest-neighbour weights and a permutation p-value."""
    n = len(values)
    k = min(k, n - 1)
    _, idx = cKDTree(coords).query(coords, k=k + 1)
    nbrs = idx[:, 1:]
    z = values - values.mean()
    denom = (z ** 2).sum()

    def stat(zz):
        # I = (n / W) * sum_i z_i * lag_i / sum z^2; row-standardised weights give W = n
        return (zz * zz[nbrs].mean(axis=1)).sum() / denom

    observed = stat(z)
    rng = np.random.default_rng(seed)
    perms = np.array([stat(rng.permutation(z)) for _ in range(n_perm)])
    p = (np.sum(perms >= observed) + 1) / (n_perm + 1)
    return observed, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--place", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--cell", type=float, default=500, help="grid cell size in metres")
    ap.add_argument("--min-buildings", type=int, default=20,
                    help="ignore grid cells with fewer buildings")
    ap.add_argument("--osm-id", help="use this OSM boundary instead of geocoding --place, e.g. R19910126")
    ap.add_argument("--out", default="outputs")
    args = ap.parse_args()
    ox.settings.requests_timeout = 600  # large areas can exceed the default 180 s

    out = Path(args.out) / args.name
    out.mkdir(parents=True, exist_ok=True)

    print(f"Downloading buildings for {args.place} ...")
    bld = download_buildings(args.place, args.osm_id)
    pres = attribute_presence(bld)
    print(f"{len(bld):,} buildings")

    # Grid aggregation
    grid = make_grid(bld, args.cell)
    centroids = gpd.GeoDataFrame(geometry=bld.geometry.centroid, crs=bld.crs)
    joined = gpd.sjoin(centroids, grid, how="left", predicate="within")
    joined = joined[~joined.index.duplicated()]
    cell_of = joined["cell_id"]
    per_cell = pres.groupby(cell_of).mean().add_prefix("pct_")
    per_cell["n_buildings"] = cell_of.value_counts()
    grid = grid.merge(per_cell, left_on="cell_id", right_index=True, how="inner")
    grid = grid[grid["n_buildings"] >= args.min_buildings]

    # City-level completeness with cluster bootstrap CIs
    lo, hi = cluster_bootstrap(pres, cell_of)
    summary = pd.DataFrame({
        "completeness": pres.mean(),
        "ci_low": lo,
        "ci_high": hi,
    })
    summary.index.name = "attribute"
    summary.insert(0, "city", args.name)
    summary["n_buildings"] = len(bld)
    summary.to_csv(out / "summary.csv")
    print(summary.round(3).to_string())

    # Spatial autocorrelation of vertical-info completeness
    col = "pct_vertical (height or levels)"
    coords = np.column_stack([grid.geometry.centroid.x, grid.geometry.centroid.y])
    if len(grid) > 10:
        I, p = morans_i(grid[col].to_numpy(), coords)
        print(f"Moran's I (vertical completeness, {len(grid)} cells): {I:.3f}, p = {p:.3f}")
        (out / "morans_i.txt").write_text(f"I={I:.4f}\np={p:.4f}\ncells={len(grid)}\n")

    # Outputs for QGIS
    keep = [c for c in ["building", "building:levels", "height", "building:material",
                        "roof:shape", "start_date", "name"] if c in bld.columns]
    bld_out = bld[keep + ["geometry"]].join(pres.add_prefix("has_"))
    bld_out = bld_out.reset_index(drop=True)
    bld_out.columns = [c.replace(":", "_").replace(" ", "_").replace("(", "").replace(")", "")
                       for c in bld_out.columns]
    bld_out.to_file(out / f"{args.name}.gpkg", layer="buildings", driver="GPKG")
    g = grid.copy()
    g.columns = [c.replace(" ", "_").replace("(", "").replace(")", "") for c in g.columns]
    g.to_file(out / f"{args.name}.gpkg", layer="grid", driver="GPKG")

    # Figure 1: completeness per attribute with CIs
    s = summary.sort_values("completeness")
    fig, ax = plt.subplots(figsize=(6, 4))
    err = np.vstack([s["completeness"] - s["ci_low"], s["ci_high"] - s["completeness"]])
    ax.barh(s.index, s["completeness"] * 100, xerr=err * 100, color="#4C72B0", capsize=3)
    ax.set_xlabel("Buildings with attribute (%)")
    ax.set_title(f"OSM building attribute completeness: {args.name}\n(n = {len(bld):,}, 95% cluster bootstrap CI)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "completeness_bar.png", dpi=200)

    # Figure 2: map of vertical completeness
    fig, ax = plt.subplots(figsize=(6, 6))
    grid.plot(column=col, ax=ax, cmap="viridis", vmin=0, vmax=1, legend=True,
              legend_kwds={"label": "Share with height or levels", "shrink": 0.7})
    ax.set_axis_off()
    ax.set_title(f"{args.name}: vertical attribute completeness ({int(args.cell)} m grid)")
    fig.tight_layout()
    fig.savefig(out / "vertical_map.png", dpi=200)
    print(f"Saved outputs to {out}")


if __name__ == "__main__":
    main()
