#!/usr/bin/env python3

import os
import sys
import argparse
import numpy as np
import pandas as pd

import pyprojroot
import rasterio
from rasterio.windows import Window
from rasterio.transform import from_origin

from dask.distributed import Client, LocalCluster
import dask.array as da

# --------------------------------------------------------------
# Load utilities / 
# --------------------------------------------------------------
base_dir = pyprojroot.find_root(pyprojroot.has_dir(".git"))
sys.path.append(os.path.join(base_dir, "utils"))
import loadpaths
globals().update(loadpaths.loadpaths())


def start_cluster():
    n_workers = min(16, int(os.getenv("SLURM_CPUS_PER_TASK", "16")))
    cluster = LocalCluster(
        n_workers=n_workers,
        threads_per_worker=1,
        memory_limit="6GB",
        dashboard_address=None,
    )
    return Client(cluster)


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    args = parser.parse_args()
    YEAR = args.year

    client = start_cluster()
    print(client)

    # ----------------------------------------------------------
    # Load mapping table
    # ----------------------------------------------------------
    table_csv = os.path.join(data_folder, "Crop_classification_merged.csv")
    table = pd.read_csv(table_csv)
    table = table.dropna(subset=["class_clms", "id"])
    table["class_clms"] = table["class_clms"].astype(int)
    table["id"] = table["id"].astype(int)

    max_id = int(table["id"].max())
    classes = table["class_clms"].values
    ids = table["id"].values

    # ----------------------------------------------------------
    # Input and output file paths
    # ----------------------------------------------------------
    IN_RASTER = os.path.join(
        base_data,
        f"CLMS_HRLVLCC_CTY_R10m/CLMS_HRLVLCC_CTY_S{YEAR}_R10m_mosaic_cog.tif"
    )

    OUT_RASTER = os.path.join(
        base_data,
        f"CLMS_HRLVLCC_CTY_R10m/CLMS_HRLVLCC_CTY_S{YEAR}_3035_reclass.tif"
    )

    # ----------------------------------------------------------
    # Open input raster
    # ----------------------------------------------------------
    with rasterio.open(IN_RASTER) as src:

        meta = src.meta.copy()
        meta.update({
            "dtype": "uint8",
            "count": 1,
            "nodata": 0,
            "compress": "lzw",
        })

        # Build LUT
        lut_len = np.iinfo(src.dtypes[0]).max + 1
        lut = np.zeros(lut_len, dtype="uint8")
        for old, new in zip(classes, ids):
            if 0 <= old < lut_len:
                lut[old] = new

        # ------------------------------------------------------
        # Create output raster
        # ------------------------------------------------------
        with rasterio.open(OUT_RASTER, "w", **meta) as dst:

            block_h, block_w = 1024, 1024

            for row in range(0, src.height, block_h):
                for col in range(0, src.width, block_w):

                    # Correct window definition (use row, col offsets)
                    win = Window(
                        col,
                        row,
                        min(block_w, src.width - col),
                        min(block_h, src.height - row)
                    )

                    # Read block
                    block = src.read(1, window=win)

                    # Reclassify via LUT
                    block2 = lut[block]

                    # Enforce valid ID range
                    block2[block2 <= 1] = 0
                    block2[block2 > max_id] = 0

                    # Write to output
                    dst.write(block2.astype("uint8"), 1, window=win)

    print(f"Done → {OUT_RASTER}")


if __name__ == "__main__":
    main()
