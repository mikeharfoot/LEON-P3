#!/usr/bin/env python3
"""
Visualise RUSLE output tiles as a single mosaicked map.

Usage:
    BASE_DIR="./" python code/plot_rusle.py
    BASE_DIR="./" python code/plot_rusle.py --year 2023 --out figures/rusle_goias_2023.png

    # Overlay the state/province outline (requires a GADM level-1 shapefile)
    BASE_DIR="./" python code/plot_rusle.py --year 2023 \\
        --state-name "Goiás" --gadm-path /path/to/gadm41_BRA_1.shp \\
        --out figures/rusle_goias_2023.png
"""

import argparse
import os
import sys
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import geopandas as gpd
import rasterio
from rasterio.enums import Resampling
from rasterio.merge import merge
from rasterio.transform import array_bounds

# ── CLI ─────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--year', type=int, default=2023)
parser.add_argument('--out', type=str, default=None,
                    help='Output figure path (default: print to screen)')
parser.add_argument('--max-dim', type=int, default=2000,
                    help='Max mosaic dimension in pixels; tiles are decimated '
                         'to this during merge to bound memory use (default: 2000)')
parser.add_argument('--state-name', type=str, default=None,
                    help='State/province name for the plot title and boundary '
                         'overlay (e.g. "Goiás", "Iowa") — used with --gadm-path')
parser.add_argument('--gadm-path', type=str, default=None,
                    help='Path to a GADM level-1 shapefile; if given together '
                         'with --state-name, overlays that state\'s outline')
args = parser.parse_args()

if bool(args.state_name) != bool(args.gadm_path):
    sys.exit("--state-name and --gadm-path must be given together.")

base = os.path.expanduser(os.environ.get('BASE_DIR', '~/LEON/P3_Brazil'))
tile_dir = os.path.join(base, 'wip', f'RUSLE_{args.year}')

# ── Find tiles ───────────────────────────────────────────────────────────────

tiles = sorted(
    os.path.join(tile_dir, f)
    for f in os.listdir(tile_dir)
    if f.endswith('.tif')
)

if not tiles:
    sys.exit(f"No tiles found in {tile_dir}")

print(f"Mosaicking {len(tiles)} tile(s) from {tile_dir}")

# ── Mosaic ───────────────────────────────────────────────────────────────────

# Full-res mosaic of 4 tiles is ~2.9GB, and the plotting pipeline below used to
# make 5+ full-size copies of it (astype/clip/where/log1p/nanpercentile sort),
# peaking past 20GB and getting OOM-killed. This is only ever rendered to a
# 10x10in PNG, so decimate to --max-dim during the merge itself (a windowed,
# resampled read) instead of loading native 30m resolution into memory.
src_files = [rasterio.open(t) for t in tiles]
native_res = src_files[0].res[0]
bounds = [s.bounds for s in src_files]
span_deg = max(
    max(b.right for b in bounds) - min(b.left for b in bounds),
    max(b.top for b in bounds) - min(b.bottom for b in bounds),
)
target_res = max(native_res, span_deg / args.max_dim)

mosaic, transform = merge(
    src_files, nodata=-9999, res=(target_res, target_res),
    resampling=Resampling.average,
)
for s in src_files:
    s.close()

data = mosaic[0]
data[data == -9999] = np.nan

# ── Plot ─────────────────────────────────────────────────────────────────────

# RUSLE values span several orders of magnitude; log1p scale brings out detail
# in low-erosion areas without clipping high-erosion hotspots.
np.clip(data, 0, None, out=data, where=~np.isnan(data))

# ── Soil-loss category stats (Mg ha⁻¹ yr⁻¹, on the pre-log data) ─────────────

valid = ~np.isnan(data)
n_valid = int(valid.sum())
below = int(((data < 2) & valid).sum())
mid = int(((data >= 2) & (data < 11) & valid).sum())
above = int(((data >= 11) & valid).sum())

stats_rows = [
    ('< 2', below),
    ('2 - 11', mid),
    ('> 11', above),
]
print(f"\nSoil loss categories ({n_valid} valid pixels):")
print(f"{'Range (Mg/ha/yr)':<18}{'Pixels':>10}{'% of area':>12}")
for label, count in stats_rows:
    pct = 100 * count / n_valid if n_valid else float('nan')
    print(f"{label:<18}{count:>10}{pct:>11.1f}%")

log_data = np.log1p(data, out=data)

# Geographic extent (lon/lat) so the state outline below lines up with pixels
left, bottom, right, top = array_bounds(*log_data.shape, transform)

fig, ax = plt.subplots(figsize=(10, 10))

im = ax.imshow(
    log_data,
    cmap='YlOrRd',
    interpolation='nearest',
    vmin=np.nanmin(log_data),
    vmax=np.nanmax(log_data),
    extent=(left, right, bottom, top),
)

if args.state_name:
    gadm = gpd.read_file(args.gadm_path)
    name_col = next((c for c in ['NAME_1', 'name_1', 'NAME1'] if c in gadm.columns), None)
    if name_col is None:
        sys.exit("Cannot find state-name column in GADM file.")
    state = gadm[gadm[name_col] == args.state_name]
    if len(state) == 0:
        sys.exit(f"{args.state_name!r} not found in GADM file — check {name_col} values.")
    state.to_crs('EPSG:4326').boundary.plot(ax=ax, edgecolor='black', linewidth=1.2)
    # boundary.plot() autoscales the axes to the state polygon; restore the
    # mosaic's own extent so the image isn't cropped/rescaled around it.
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)

# Colorbar with original (un-logged) tick labels
cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
cbar.set_label('Soil loss (Mg ha⁻¹ yr⁻¹)', fontsize=11)
log_ticks = np.linspace(np.nanmin(log_data), np.nanmax(log_data), 6)
cbar.set_ticks(log_ticks)
cbar.set_ticklabels([f'{np.expm1(v):.1f}' for v in log_ticks])

region_label = f'{args.state_name} ' if args.state_name else ''
ax.set_title(f'RUSLE soil loss — {region_label}{args.year}', fontsize=14)
ax.axis('off')

plt.tight_layout()

if args.out:
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    plt.savefig(args.out, dpi=150, bbox_inches='tight')
    print(f"Saved: {args.out}")
else:
    plt.show()
