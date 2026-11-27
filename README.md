# How complete are OpenStreetMap building attributes?

Most cities now have their building footprints in OpenStreetMap (OSM). The attributes that heat,
energy and disaster models need (height, floors, material, age) are often missing.

This repo is a small, reproducible tool that measures the gap for **any place in the world**.
It reports how big the gap is, with honest uncertainty, and **where** in the city it is.

It is applied to three areas with very different mapping histories:
**Huzur (Bhopal, India)**, **Shinjuku (Tokyo, Japan)** and **Queenstown (Singapore)**.

<table>
<tr>
<td><img src="figures/bhopal_zoom_qgis_map.png" alt="Huzur, Bhopal (central detail)"></td>
<td><img src="figures/shinjuku_qgis_map.png" alt="Shinjuku, Tokyo"></td>
<td><img src="figures/singapore_queenstown_qgis_map.png" alt="Queenstown, Singapore"></td>
</tr>
<tr>
<td align="center">Huzur, Bhopal (central detail)</td><td align="center">Shinjuku, Tokyo</td><td align="center">Queenstown, Singapore</td>
</tr>
</table>

*Share of buildings in each 500 m grid cell tagged with `height` or `building:levels`. All three maps
use the **same scale**, classes and style, with OSM building footprints drawn on top. Bhopal is about
30 × 22 km, too large to fit at this scale, so this panel shows its tagged core. The whole city is below.*

![Huzur, Bhopal: whole study area](figures/bhopal_qgis_map.png)
*Huzur, Bhopal, whole study area (29.5 × 21.5 km, 769 cells). Almost every cell is untagged.*

## The solution

The tool is a three-step pipeline. One command per step works for any place OSM can geocode.

| Step | Script | What it does | Output |
|---|---|---|---|
| 1 | [completeness.py](completeness.py) | Downloads all building polygons for a place, checks which attributes are filled, aggregates to a grid, computes bootstrap CIs and global Moran's I | `summary.csv`, `morans_i.txt`, `completeness_bar.png`, `vertical_map.png`, `<name>.gpkg` |
| 2 | [lisa.py](lisa.py) | Finds *where* the clusters of well-tagged and untagged cells are (local Moran's I) | `lisa_map.png`, `lisa_counts.csv`, `lisa` layer in the GeoPackage |
| 3 | [compare.py](compare.py) | Puts several processed cities side by side | `figures/comparison.png`, `figures/comparison.csv` |

What makes it more than a tag count:

- **Cluster bootstrap CIs.** Neighbouring buildings are usually mapped by the same people, so they are
  not independent. The tool resamples whole grid cells, not single buildings. This gives realistic
  intervals; treating buildings as independent makes them far too narrow.
- **Spatial diagnosis.** Global Moran's I says whether completeness is clustered. LISA then labels
  each cell High-High, Low-Low or outlier, so you can see which neighbourhoods a model trained on OSM
  labels would actually learn from.
- **GIS-ready output.** Everything is also written to a GeoPackage (`buildings`, `grid`, `lisa`
  layers), so you can open it straight in QGIS or ArcGIS. The maps above were made that way.

## Findings

| | Huzur, Bhopal | Shinjuku, Tokyo | Queenstown, Singapore |
|---|---|---|---|
| Buildings in OSM | 159,584 | 52,910 | 3,636 |
| Height or floors | **1.1%** (95% CI 0.2–2.6) | **27.9%** (20.7–36.0) | **40.3%** (34.0–48.2) |
| Building type (more than `yes`) | 1.2% | 25.1% | 50.1% |
| Address | 0.02% | 0.9% | 65.9% |
| Material / roof shape / age | ≈ 0% | ≈ 0% | 0.2–3.2% |
| Grid cells (500 m, ≥ 20 buildings) | 769 | 90 | 57 |
| Moran's I, height/floors | 0.41 (p = 0.001) | 0.61 (p = 0.001) | −0.06 (p = 0.77) |
| LISA High-High / Low-Low cells | 11 / 0 | 19 / 32 | 2 / 0 |

![Attribute completeness compared across the three areas](figures/comparison.png)

1. **Footprints are not attributes.** Even in the best case (Queenstown), fewer than half of the
   buildings have height or floors. Material, roof shape and construction year are almost never
   tagged in any of the three areas.
2. **Bhopal is nearly empty, and what exists is local.** Only 50 of 769 cells contain any building
   with floors or height. LISA finds two small High-High clusters (north-east and centre); the rest of
   the city is not significantly different from zero. The citywide number reflects a few mapping
   efforts, which is also why the confidence interval is wide.
3. **Shinjuku is split in two.** LISA marks a High-High block in the west (19 cells) and a Low-Low
   block in the east (32 cells). A model trained on the well-tagged half would be applied to a very
   different half.
4. **Queenstown is high and even.** Completeness is high almost everywhere, so there is no
   significant clustering (Moran's I −0.06).

<table>
<tr>
<td><img src="outputs/shinjuku/lisa_map.png" alt="LISA clusters, Shinjuku"></td>
<td><img src="outputs/bhopal/lisa_map.png" alt="LISA clusters, Bhopal"></td>
</tr>
<tr>
<td align="center">LISA clusters, Shinjuku</td><td align="center">LISA clusters, Bhopal</td>
</tr>
</table>

**Why it matters:** any model that learns building attributes from OSM labels inherits this
spatial bias. Its training data come from a few well-mapped neighbourhoods, but it is applied everywhere else.

## Applications

- **Before training a model on OSM tags:** check how many labels exist and where they cluster, and
  choose a spatial train/test split instead of a random one.
- **Urban heat, energy and seismic risk models:** know how much of the building stock has height
  data and where you have to fall back on estimates.
- **Mapping campaigns (HOT, local OSM communities, city GIS teams):** the Low-Low cells are a
  ready-made list of where tagging effort is most needed.
- **Comparing cities or tracking progress:** rerun the same commands later or for another city and
  compare like with like, with confidence intervals.

## How to use it

### 1. Install

```bash
git clone https://github.com/shailesh22290/osm_completeness.git
cd osm_completeness
python -m venv .venv
.venv/Scripts/activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

### 2. Analyse a city

```bash
python completeness.py --place "Huzur, Bhopal, Madhya Pradesh, India" --name bhopal
```

| Option | Default | Meaning |
|---|---|---|
| `--place` | required | Any place name that OSM's geocoder (Nominatim) can find |
| `--name` | required | Short name for the output folder `outputs/<name>/` |
| `--cell` | `500` | Grid cell size in metres |
| `--min-buildings` | `20` | Drop cells with fewer buildings than this |
| `--osm-id` | none | Use an exact OSM boundary (e.g. `R19910126`) when the place name geocodes to the wrong area |
| `--out` | `outputs` | Output root folder |

For example, `"Queenstown, Singapore"` geocodes to the small NUS / one-north polygon, so pass the
planning-area relation instead:

```bash
python completeness.py --place "Queenstown, Singapore" --osm-id R19910126 --name singapore_queenstown
python completeness.py --place "Shinjuku, Tokyo, Japan" --name shinjuku
```

### 3. Find the clusters and compare

```bash
python lisa.py bhopal shinjuku singapore_queenstown
python compare.py bhopal shinjuku singapore_queenstown
```

### 4. Read the results

`outputs/<name>/` contains:

- `summary.csv`: completeness per attribute with 95% CI and building count
- `morans_i.txt`: global Moran's I and its permutation p-value
- `lisa_counts.csv`: number of High-High / Low-Low / outlier cells
- `completeness_bar.png`, `vertical_map.png`, `lisa_map.png`: quick-look figures
- `<name>.gpkg`: layers `buildings`, `grid` and `lisa`, for QGIS or any GIS. It is not in the
  repo because of its size; step 2 recreates it.

To make your own map, open the GeoPackage in QGIS and style the `grid` layer on
`pct_vertical_height_or_levels`.

## Method

1. Download building polygons with [OSMnx](https://github.com/gboeing/osmnx) and project them to local UTM.
2. Mark each attribute present if any of its tags is filled (`building` counts only if it is more
   specific than `yes`). Attribute → tags: height `height`; floors `building:levels`; material
   `building:material`; roof `roof:shape`; age `start_date`, `building:start_date`; address `addr:housenumber`.
3. Aggregate to a square grid (default 500 m) and drop cells with fewer than 20 buildings.
4. **Uncertainty:** 95% CIs from a cluster bootstrap that resamples grid cells.
5. **Global clustering:** Moran's I on grid-level completeness (k = 8 nearest neighbours,
   row-standardised, 999 permutations).
6. **Local clusters (LISA):** local Moran's I per cell with conditional permutations (999),
   labelled High-High, Low-Low, High-Low or Low-High at p < 0.05.

## Limitations

- OSM changes daily; these numbers are for data downloaded in November 2026.
- "Present" means a tag exists, not that its value is correct.
- Results depend on the 500 m cell size and the 20-building threshold (modifiable areal unit problem).
- The three areas differ in size (3,636 to 159,584 buildings), so Queenstown has few cells and low
  power for clustering tests.

## Next steps

- Check which incomplete buildings have usable street-level imagery (Mapillary), to separate
  *missing* from *recoverable*.
- Compare tagged values against official data (PLATEAU for Japan, HDB records for Singapore).
- Relate completeness to neighbourhood characteristics.

## Data and licence

Data © OpenStreetMap contributors, ODbL. Code under the licence in [LICENSE](LICENSE).
