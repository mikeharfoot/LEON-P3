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
from rasterio.merge import merge

# ── CLI ─────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--year', type=int, default=2023)
parser.add_argument('--out', type=str, default=None,
                    help='Output figure path (default: print to screen)')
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

src_files = [rasterio.open(t) for t in tiles]
mosaic, transform = merge(src_files, nodata=-9999)
for s in src_files:
    s.close()

data = mosaic[0].astype(np.float32)
data[data == -9999] = np.nan

# ── Plot ─────────────────────────────────────────────────────────────────────

# RUSLE values span several orders of magnitude; log1p scale brings out detail
# in low-erosion areas without clipping high-erosion hotspots.
log_data = np.log1p(np.where(np.isnan(data), np.nan, np.clip(data, 0, None)))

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
