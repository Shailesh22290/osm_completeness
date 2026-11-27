"""Compare attribute completeness across cities already processed by completeness.py.

Usage: python compare.py bhopal shinjuku singapore_queenstown
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ATTRS = ["type", "vertical (height or levels)", "material", "roof shape", "age", "address"]

cities = sys.argv[1:]
df = pd.concat([pd.read_csv(Path("outputs") / c / "summary.csv") for c in cities])
df = df[df["attribute"].isin(ATTRS)]

fig, ax = plt.subplots(figsize=(8, 4))
width = 0.8 / len(cities)
x = np.arange(len(ATTRS))
for i, city in enumerate(cities):
    d = df[df["city"] == city].set_index("attribute").reindex(ATTRS)
    err = np.vstack([d["completeness"] - d["ci_low"], d["ci_high"] - d["completeness"]]) * 100
    ax.bar(x + i * width, d["completeness"] * 100, width, yerr=err, capsize=2,
           label=f"{city} (n={int(d['n_buildings'].iloc[0]):,})")
ax.set_xticks(x + width * (len(cities) - 1) / 2, ATTRS, rotation=20, ha="right")
ax.set_ylabel("Buildings with attribute (%)")
ax.set_title("OSM building attribute completeness by city (95% cluster bootstrap CI)")
ax.legend(frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
Path("figures").mkdir(exist_ok=True)
fig.savefig("figures/comparison.png", dpi=200)
df.to_csv("figures/comparison.csv", index=False)
print(df.pivot(index="attribute", columns="city", values="completeness").round(3))
