#!/usr/bin/env python3
"""
Visualise RUSLE output tiles as a single mosaicked map.

Usage:
    BASE_DIR="./" python code/plot_rusle.py
    BASE_DIR="./" python code/plot_rusle.py --year 2023 --out figures/rusle_goias_2023.png
"""

import argparse
import os
import sys
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import rasterio
from rasterio.enums import Resampling
from rasterio.merge import merge

# ── CLI ─────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--year', type=int, default=2023)
parser.add_argument('--out', type=str, default=None,
                    help='Output figure path (default: print to screen)')
parser.add_argument('--max-dim', type=int, default=2000,
                    help='Max mosaic dimension in pixels; tiles are decimated '
                         'to this during merge to bound memory use (default: 2000)')
args = parser.parse_args()

base = os.environ.get('BASE_DIR', os.path.expanduser('~/LEON/P3_Brazil'))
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
log_data = np.log1p(data, out=data)

fig, ax = plt.subplots(figsize=(10, 10))

im = ax.imshow(
    log_data,
    cmap='YlOrRd',
    interpolation='nearest',
    vmin=np.nanpercentile(log_data, 2),
    vmax=np.nanpercentile(log_data, 98),
)

# Colorbar with original (un-logged) tick labels
cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
cbar.set_label('Soil loss (Mg ha⁻¹ yr⁻¹)', fontsize=11)
log_ticks = np.linspace(np.nanpercentile(log_data, 2),
                        np.nanpercentile(log_data, 98), 6)
cbar.set_ticks(log_ticks)
cbar.set_ticklabels([f'{np.expm1(v):.1f}' for v in log_ticks])

ax.set_title(f'RUSLE soil loss — Goiás {args.year}', fontsize=14)
ax.axis('off')

plt.tight_layout()

if args.out:
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    plt.savefig(args.out, dpi=150, bbox_inches='tight')
    print(f"Saved: {args.out}")
else:
    plt.show()
