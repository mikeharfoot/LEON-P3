#!/usr/bin/env python3
"""
Export USDA Cropland Data Layer (CDL) for a US state via Google Earth Engine.

Exports the annual crop cover classification for a given year as a GeoTIFF
to Google Drive, clipped to the bounding box of an existing slurm_arrays.shp
tile grid (generate one first with code/setup_state_grid.py).

Exports in EPSG:4326 at 30 m so that rusle.py can read it without CRS
conversion (no EPSG:3035 reprojection needed for the US context).

Usage:
    ee.Authenticate()   # run once to set up credentials
    python code/export_cdl_gee.py --year 2023 \\
        --grid-path ~/LEON/P3_US/data/slurm_arrays.shp
    python code/export_cdl_gee.py --year 2023 \\
        --grid-path ~/LEON/P3_US/data/slurm_arrays.shp --test-region

After export completes in GEE:
    Download the exported file from Google Drive and place it at:
        <wip_folder>/cdl_us_2023.tif
    (wip_folder is defined in utils/config_us.py; rusle.py's US branch
    expects this exact filename regardless of which year/state you export —
    same hardcoded-filename convention as mapbiomas_goias_2023.tif for Brazil)
"""

import argparse
import os
import sys

try:
    import ee
except ImportError:
    sys.exit("earthengine-api not installed. Run: pip install earthengine-api")

try:
    import geopandas as gpd
except ImportError:
    sys.exit("geopandas not installed. Run: pip install geopandas")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CDL_COLLECTION = 'USDA/NASS/CDL'
CDL_BAND = 'cropland'

# Half-width (degrees) of the test tile, centred on the full AOI's centroid.
TEST_HALF_WIDTH_DEG = 0.25


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_full_bbox(grid_path):
    """Return (lon_min, lat_min, lon_max, lat_max) covering all tiles in grid_path."""
    grid_path = os.path.expanduser(grid_path)
    if not os.path.exists(grid_path):
        sys.exit(f"Grid file not found: {grid_path}\n"
                  f"Generate it first with code/setup_state_grid.py.")
    gdf = gpd.read_file(grid_path)
    return tuple(gdf.total_bounds)


def get_test_bbox(full_bbox):
    """Return a small test bbox centred on the full AOI's centroid."""
    lon_min, lat_min, lon_max, lat_max = full_bbox
    lon_c = (lon_min + lon_max) / 2
    lat_c = (lat_min + lat_max) / 2
    return (lon_c - TEST_HALF_WIDTH_DEG, lat_c - TEST_HALF_WIDTH_DEG,
            lon_c + TEST_HALF_WIDTH_DEG, lat_c + TEST_HALF_WIDTH_DEG)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--year', type=int, required=True,
                        help='CDL classification year (e.g. 2023)')
    parser.add_argument('--grid-path', type=str,
                        default=os.path.expanduser('~/LEON/P3_US/data/slurm_arrays.shp'),
                        help='Path to slurm_arrays.shp defining the export AOI '
                             '(default: ~/LEON/P3_US/data/slurm_arrays.shp)')
    parser.add_argument('--test-region', action='store_true',
                        help='Export a small test tile instead of the full AOI')
    parser.add_argument('--drive-folder', type=str, default='LEON_P3_US',
                        help='Google Drive folder for export (default: LEON_P3_US)')
    parser.add_argument('--scale', type=int, default=30,
                        help='Export resolution in metres (default: 30)')
    parser.add_argument('--project', type=str, default=None,
                        help='Google Cloud project ID with Earth Engine API enabled')
    args = parser.parse_args()

    full_bbox = get_full_bbox(args.grid_path)
    bbox = get_test_bbox(full_bbox) if args.test_region else full_bbox

    ee.Initialize(project=args.project)
    lon_min, lat_min, lon_max, lat_max = bbox
    region = ee.Geometry.BBox(lon_min, lat_min, lon_max, lat_max)

    cdl = (
        ee.ImageCollection(CDL_COLLECTION)
        .filterDate(f'{args.year}-01-01', f'{args.year + 1}-01-01')
        .first()
        .select(CDL_BAND)
    )
    # The asset carries a 'cropland_class_names' property (the full class-name
    # list) that some CDL years store as a malformed String instead of the
    # List<String> the export's category-table writer expects, which fails
    # export with "Invalid type. Expected type: List<String>." select()
    # preserves inherited image properties, but arithmetic ops don't — this
    # no-op multiply drops the bad metadata while leaving pixel values intact.
    cdl = cdl.multiply(1).toInt().rename(CDL_BAND)

    tag = 'test' if args.test_region else 'us'
    description = f'cdl_{tag}_{args.year}'
    filename = f'cdl_{tag}_{args.year}'

    task = ee.batch.Export.image.toDrive(
        image=cdl,
        description=description,
        folder=args.drive_folder,
        fileNamePrefix=filename,
        region=region,
        scale=args.scale,
        crs='EPSG:4326',
        maxPixels=1e10,
        fileFormat='GeoTIFF',
    )

    task.start()
    print(f"Export task submitted: {description}")
    print(f"  Asset:  {CDL_COLLECTION} ({args.year})")
    print(f"  Band:   {CDL_BAND}")
    print(f"  Region: lon [{lon_min:.4f}, {lon_max:.4f}], lat [{lat_min:.4f}, {lat_max:.4f}]")
    print(f"  Scale:  {args.scale} m  |  CRS: EPSG:4326")
    print(f"  Output: Google Drive / {args.drive_folder} / {filename}.tif")
    print()
    print("Monitor progress at https://code.earthengine.google.com/tasks")
    print("Once complete, download and place at: <wip_folder>/cdl_us_2023.tif")
    print("(rusle.py's US branch expects this exact filename)")


if __name__ == '__main__':
    main()
