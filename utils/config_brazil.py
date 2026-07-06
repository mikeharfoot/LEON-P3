"""
Brazil/Goiás context configuration for the RUSLE pipeline.

Usage:
    Set LEON_CONTEXT=brazil and LEON_P3_BRAZIL_DATA before running rusle.py:
        LEON_CONTEXT=brazil BASE_DIR=/path/to/data python code/rusle.py

Directory layout expected:
    <base>/
        data/                   # slurm_arrays.shp, mapbiomas_c_factor_lookup_L4.csv
        wip/                    # mapbiomas_goias_2023.tif (GEE export), RUSLE output tiles
        base_data/
            GloREDa/            # downloaded for Brazil extent
            OpenLandMap/        # same folder structure as European run (global coverage)
"""

import os


def loadpaths(base):
    """Return path variables for the Brazil/Goiás context.

    Args:
        base: Root directory containing data/, wip/, and base_data/ subdirectories.
    """
    return {
        'data_folder': os.path.join(base, 'data'),
        'wip_folder':  os.path.join(base, 'wip'),
        'base_data':   os.path.join(base, 'base_data'),
    }


def loadvalues():
    """Return value variables for the Brazil/Goiás context.

    GOIAS_BBOX: (lon_min, lat_min, lon_max, lat_max) in EPSG:4326.
    Derived from GADM 4.1 Brazil state boundaries (setup_state_grid.py).
    YEAR: MapBiomas collection year used for C-factor raster.
    """
    return {
        'GOIAS_BBOX': (-53.25, -19.48, -45.90, -12.40),
        'YEAR': int(os.environ.get('YEAR', 2023)),
    }
