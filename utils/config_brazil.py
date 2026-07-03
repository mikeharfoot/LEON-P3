"""
Brazil/Goiás context configuration for the RUSLE pipeline.

Usage:
    Set LEON_CONTEXT=brazil before running rusle.py.
    Edit the paths in loadpaths() to match your local data layout.

Directory layout expected:
    <base>/
        data/                   # slurm_arrays.shp, mapbiomas_c_factor_lookup_L4.csv
        wip/                    # mapbiomas_goias_2023.tif (GEE export), RUSLE output tiles
        base_data/
            GloREDa/            # downloaded for Brazil extent
            OpenLandMap/        # same folder structure as European run (global coverage)
"""

import os


def loadpaths():
    """Return path variables for the Brazil/Goiás context.

    Edit BASE to point to your local data root, or override each path
    individually. BASE may also be set via the environment variable
    LEON_P3_BRAZIL_DATA.
    """
    base = os.environ.get(
        'LEON_P3_BRAZIL_DATA',
        os.path.expanduser('~/LEON/P3_Brazil')
    )
    return {
        'data_folder': os.path.join(base, 'data'),
        'wip_folder':  os.path.join(base, 'wip'),
        'base_data':   os.path.join(base, 'base_data'),
    }


def loadvalues():
    """Return value variables for the Brazil/Goiás context.

    GOIAS_BBOX: (lon_min, lat_min, lon_max, lat_max) in EPSG:4326.
    Derived from GADM 4.1 Brazil state boundaries (setup_brazil_grid.py).
    YEAR: MapBiomas collection year used for C-factor raster.
    """
    return {
        'GOIAS_BBOX': (-53.25, -19.48, -45.90, -12.40),
        'YEAR': 2023,
    }
