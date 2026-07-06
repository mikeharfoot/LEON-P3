#!/usr/bin/env python3
"""
Generate slurm_arrays.shp for a RUSLE run over a given state/province.

Creates a tile grid over the requested region in EPSG:4326, with a `grid_id`
attribute matching the SLURM_ARRAY_TASK_ID convention in rusle.py.

Usage:
    # Brazil/Goiás, hardcoded fallback bounds
    python code/setup_state_grid.py --state-name "Goiás" \\
        --output ~/LEON/P3_Brazil/data/slurm_arrays.shp

    # US/Iowa, with GADM shapefile to compute exact bounds
    python code/setup_state_grid.py --state-name Iowa \\
        --gadm-path /path/to/gadm41_USA_1.shp \\
        --output ~/LEON/P3_US/data/slurm_arrays.shp

    # Single tile (whole state at once, high peak RAM — use with caution)
    python code/setup_state_grid.py --state-name "Goiás" --nx 1 --ny 1 \\
        --output ~/LEON/P3_Brazil/data/slurm_arrays.shp

GADM download:
    GADM 4.1 shapefiles can be downloaded from https://gadm.org
    (e.g. gadm41_BRA_1.shp, gadm41_USA_1.shp). If --gadm-path is not
    provided, a hardcoded fallback bbox is used for the states listed in
    _FALLBACK_BBOXES below — pass --gadm-path for an exact match.
"""

import argparse
import os
import sys
import numpy as np
import geopandas as gpd
from shapely.geometry import box

# Fallback bounds (EPSG:4326) for states without a --gadm-path.
# lon_min, lat_min, lon_max, lat_max
_FALLBACK_BBOXES = {
    'Goiás': (-53.25, -19.48, -45.90, -12.40),        # verified against GADM 4.1
    'Iowa':  (-96.6397, 40.3755, -90.1401, 43.5012),  # approximate; pass --gadm-path for exact match
}


def get_state_bbox(state_name, gadm_path=None):
    """Return (lon_min, lat_min, lon_max, lat_max) for the requested state."""
    if gadm_path:
        gadm_path = os.path.expanduser(gadm_path)
        if not os.path.exists(gadm_path):
            sys.exit(f"GADM file not found: {gadm_path}")
        gdf = gpd.read_file(gadm_path)
        # GADM 4.1 uses NAME_1 for state/province names
        name_col = next((c for c in ['NAME_1', 'name_1', 'NAME1'] if c in gdf.columns), None)
        if name_col is None:
            sys.exit("Cannot find state-name column in GADM file.")
        state = gdf[gdf[name_col] == state_name]
        if len(state) == 0:
            sys.exit(f"{state_name!r} not found in GADM file — check {name_col} values.")
        bounds = state.total_bounds  # (minx, miny, maxx, maxy)
        return tuple(bounds)
    elif state_name in _FALLBACK_BBOXES:
        print(f"No GADM path provided — using hardcoded {state_name} bounds.")
        return _FALLBACK_BBOXES[state_name]
    else:
        sys.exit(f"No hardcoded bounds for {state_name!r} — pass --gadm-path, "
                  f"or add an entry to _FALLBACK_BBOXES.")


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
    parser.add_argument('--state-name', type=str, required=True,
                        help='State/province name to match against GADM NAME_1 '
                             '(e.g. "Goiás", "Iowa")')
    parser.add_argument('--gadm-path', type=str, default=None,
                        help='Path to a GADM 4.1 level-1 shapefile (optional)')
    parser.add_argument('--nx', type=int, default=2,
                        help='Number of columns in tile grid (default: 2)')
    parser.add_argument('--ny', type=int, default=2,
                        help='Number of rows in tile grid (default: 2)')
    parser.add_argument('--output', type=str, required=True,
                        help='Output path for slurm_arrays.shp')
    args = parser.parse_args()
    args.output = os.path.expanduser(args.output)

    bbox = get_state_bbox(args.state_name, args.gadm_path)
    lon_min, lat_min, lon_max, lat_max = bbox
    print(f"{args.state_name} bbox: lon [{lon_min:.4f}, {lon_max:.4f}], lat [{lat_min:.4f}, {lat_max:.4f}]")

    grid = make_tile_grid(bbox, args.nx, args.ny)
    n_tiles = len(grid)
    print(f"Created {n_tiles} tiles ({args.nx} × {args.ny})")
    for _, row in grid.iterrows():
        b = row.geometry.bounds
        print(f"  tile {row['grid_id']}: lon [{b[0]:.4f}, {b[2]:.4f}], lat [{b[1]:.4f}, {b[3]:.4f}]")

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    grid.to_file(args.output)
    print(f"Saved: {args.output}")
    print(f"\nNext: run rusle.py for each tile 0–{n_tiles - 1}, with LEON_CONTEXT")
    print(f"set to match this region's config (e.g. brazil, us):")
    print(f"  for i in $(seq 0 {n_tiles - 1}); do")
    print(f"    LEON_CONTEXT=<context> SLURM_ARRAY_TASK_ID=$i python code/rusle.py")
    print(f"  done")


if __name__ == '__main__':
    main()
