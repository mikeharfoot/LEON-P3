#!/usr/bin/env python3
"""
Export MapBiomas Collection 9 land cover for Goiás state via Google Earth Engine.

Exports the annual land use/land cover classification for a given year
as a GeoTIFF to Google Drive, clipped to the Goiás bounding box.

Exports in EPSG:4326 at 30 m so that rusle.py can read it without
CRS conversion (no EPSG:3035 reprojection needed for Brazil).

Usage:
    ee.Authenticate()   # run once to set up credentials
    python code/export_mapbiomas_gee.py --year 2023
    python code/export_mapbiomas_gee.py --year 2023 --test-region

After export completes in GEE (~15 min for Goiás):
    Download the exported file from Google Drive and place it at:
        <wip_folder>/mapbiomas_goias_2023.tif
    (wip_folder is defined in utils/config_brazil.py)
"""

import argparse
import sys

try:
    import ee
except ImportError:
    sys.exit("earthengine-api not installed. Run: pip install earthengine-api")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAPBIOMAS_ASSET = (
    'projects/mapbiomas-public/assets/brazil/lulc/collection9/'
    'mapbiomas_collection90_integration_v1'
)

# Goiás state bounding box (lon_min, lat_min, lon_max, lat_max) EPSG:4326
# Must match GOIAS_BBOX in utils/config_brazil.py
GOIAS_BBOX = (-53.25, -19.48, -45.90, -12.40)

# Test region: small tile in central Goiás (around Goiânia) — ~50 × 50 km
TEST_BBOX = (-49.40, -16.90, -48.90, -16.40)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--year', type=int, required=True,
                        help='MapBiomas classification year (e.g. 2023)')
    parser.add_argument('--test-region', action='store_true',
                        help='Export a small test tile instead of full Goiás')
    parser.add_argument('--drive-folder', type=str, default='LEON_P3_Brazil',
                        help='Google Drive folder for export (default: LEON_P3_Brazil)')
    parser.add_argument('--scale', type=int, default=30,
                        help='Export resolution in metres (default: 30)')
    parser.add_argument('--project', type=str, default=None,
                        help='Google Cloud project ID with Earth Engine API enabled')
    args = parser.parse_args()

    ee.Initialize(project=args.project)

    bbox = TEST_BBOX if args.test_region else GOIAS_BBOX
    lon_min, lat_min, lon_max, lat_max = bbox
    region = ee.Geometry.BBox(lon_min, lat_min, lon_max, lat_max)

    band_name = f'classification_{args.year}'
    mapbiomas = ee.Image(MAPBIOMAS_ASSET).select([band_name])

    tag = 'test' if args.test_region else 'goias'
    description = f'mapbiomas_{tag}_{args.year}'
    filename = f'mapbiomas_{tag}_{args.year}'

    task = ee.batch.Export.image.toDrive(
        image=mapbiomas,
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
    print(f"  Asset:  {MAPBIOMAS_ASSET}")
    print(f"  Band:   {band_name}")
    print(f"  Region: lon [{lon_min}, {lon_max}], lat [{lat_min}, {lat_max}]")
    print(f"  Scale:  {args.scale} m  |  CRS: EPSG:4326")
    print(f"  Output: Google Drive / {args.drive_folder} / {filename}.tif")
    print()
    print("Monitor progress at https://code.earthengine.google.com/tasks")
    print(f"Once complete, download and place at: <wip_folder>/{filename}.tif")


if __name__ == '__main__':
    main()
