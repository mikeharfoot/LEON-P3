"""
US context configuration for the RUSLE pipeline.

Usage:
    LEON_CONTEXT=us BASE_DIR=/path/to/data SLURM_ARRAY_TASK_ID=$i python code/rusle.py

Directory layout expected:
    <base>/
        data/               # slurm_arrays.shp, cdl_c_factor_lookup.csv
        wip/                # cdl_us_2023.tif (GEE export), RUSLE output tiles
        base_data/
            GloREDa/        # downloaded for US extent
            OpenLandMap/    # not required — fetched from STAC COGs
"""

import os


def loadpaths(base):
    """Return path variables for the US context.

    Args:
        base: Root directory containing data/, wip/, and base_data/ subdirectories.
    """
    return {
        'data_folder': os.path.join(base, 'data'),
        'wip_folder':  os.path.join(base, 'wip'),
        'base_data':   os.path.join(base, 'base_data'),
    }


def loadvalues():
    """Return value variables for the US context.

    YEAR: CDL collection year used for C-factor raster.
    No BBOX here — the AOI is defined by slurm_arrays.shp, generated
    by setup_brazil_grid.py (works for any GADM region; pass the
    relevant US state shapefile via --gadm-path).
    """
    return {
        'YEAR': 2023,
    }
