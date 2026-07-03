#!/usr/bin/env python3
"""
Generate slurm_arrays.shp for the Brazil/Goiás RUSLE run.

Creates a tile grid over Goiás state in EPSG:4326, with a `grid_id`
attribute matching the SLURM_ARRAY_TASK_ID convention in rusle.py.

Usage:
    # Default: 2x2 grid using hardcoded Goiás bounds
    python code/setup_brazil_grid.py --output ~/LEON/P3_Brazil/data/slurm_arrays.shp

    # With GADM shapefile to compute exact bounds
    python code/setup_brazil_grid.py \\
        --gadm-path /path/to/gadm41_BRA_1.shp \\
        --output ~/LEON/P3_Brazil/data/slurm_arrays.shp

    # Single tile (whole state at once, ~13 GB peak RAM — use with caution)
    python code/setup_brazil_grid.py --nx 1 --ny 1 \\
        --output ~/LEON/P3_Brazil/data/slurm_arrays.shp

GADM download:
    GADM 4.1 Brazil can be downloaded from https://gadm.org (file: gadm41_BRA_1.shp).
    If --gadm-path is not provided, hardcoded bounds are used.
"""

import argparse
import os
import sys
import numpy as np
import geopandas as gpd
from shapely.geometry import box

# Fallback Goiás bounds (EPSG:4326) — verified against GADM 4.1
# Replace by passing --gadm-path for an exact match.
_GOIAS_BBOX = (-53.25, -19.48, -45.90, -12.40)  # lon_min, lat_min, lon_max, lat_max


def get_goias_bbox(gadm_path=None):
    """Return (lon_min, lat_min, lon_max, lat_max) for Goiás state."""
    if gadm_path:
        if not os.path.exists(gadm_path):
            sys.exit(f"GADM file not found: {gadm_path}")
        gdf = gpd.read_file(gadm_path)
        # GADM 4.1 uses NAME_1 for state names
        name_col = next((c for c in ['NAME_1', 'name_1', 'NAME1'] if c in gdf.columns), None)
        if name_col is None:
            sys.exit("Cannot find state-name column in GADM file.")
        goias = gdf[gdf[name_col] == 'Goiás']
        if len(goias) == 0:
            sys.exit("Goiás not found in GADM file — check NAME_1 values.")
        bounds = goias.total_bounds  # (minx, miny, maxx, maxy)
        return tuple(bounds)
    else:
        print("No GADM path provided — using hardcoded Goiás bounds.")
        return _GOIAS_BBOX


def make_tile_grid(bbox, nx, ny):
    """Create an nx×ny regular tile grid within bbox.

    Returns a GeoDataFrame with columns: grid_id (int), geometry (Polygon).
    Tiles are numbered row-major (left→right, top→bottom).
    """
    lon_min, lat_min, lon_max, lat_max = bbox
    lon_edges = np.linspace(lon_min, lon_max, nx + 1)
    lat_edges = np.linspace(lat_min, lat_max, ny + 1)

    tiles = []
    for row in range(ny):
        for col in range(nx):
            geom = box(lon_edges[col], lat_edges[row],
                       lon_edges[col + 1], lat_edges[row + 1])
            tiles.append({'grid_id': row * nx + col, 'geometry': geom})

    return gpd.GeoDataFrame(tiles, crs='EPSG:4326')


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--gadm-path', type=str, default=None,
                        help='Path to GADM 4.1 BRA_1 shapefile (optional)')
    parser.add_argument('--nx', type=int, default=2,
                        help='Number of columns in tile grid (default: 2)')
    parser.add_argument('--ny', type=int, default=2,
                        help='Number of rows in tile grid (default: 2)')
    parser.add_argument('--output', type=str, required=True,
                        help='Output path for slurm_arrays.shp')
    args = parser.parse_args()

    bbox = get_goias_bbox(args.gadm_path)
    lon_min, lat_min, lon_max, lat_max = bbox
    print(f"Goiás bbox: lon [{lon_min:.4f}, {lon_max:.4f}], lat [{lat_min:.4f}, {lat_max:.4f}]")

    grid = make_tile_grid(bbox, args.nx, args.ny)
    n_tiles = len(grid)
    print(f"Created {n_tiles} tiles ({args.nx} × {args.ny})")
    for _, row in grid.iterrows():
        b = row.geometry.bounds
        print(f"  tile {row['grid_id']}: lon [{b[0]:.4f}, {b[2]:.4f}], lat [{b[1]:.4f}, {b[3]:.4f}]")

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    grid.to_file(args.output)
    print(f"Saved: {args.output}")
    print(f"\nNext: run rusle.py for each tile 0–{n_tiles - 1}:")
    print(f"  for i in $(seq 0 {n_tiles - 1}); do")
    print(f"    LEON_CONTEXT=brazil SLURM_ARRAY_TASK_ID=$i python code/rusle.py")
    print(f"  done")


if __name__ == '__main__':
    main()
