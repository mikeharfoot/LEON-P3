
import os
import sys
import pyprojroot
import pandas as pd
import rasterio
from rasterio.features import rasterize
import geopandas as gpd
import argparse
from rasterio.transform import from_origin

# --------------------------------------------------------------
# Load project root + utils 
# --------------------------------------------------------------
base_dir = pyprojroot.find_root(pyprojroot.has_dir(".git"))
utils_path = os.path.join(base_dir, 'utils/')
sys.path.append(utils_path)

import loadpaths
globals().update(loadpaths.loadpaths())

def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    args = parser.parse_args()
    YEAR = args.year

    print(f"Processing YEAR = {YEAR}")

    # ----------------------------------------------------------
    # Load class table
    # ----------------------------------------------------------
    classes_csv = os.path.join(data_folder, 'Crop_classification_merged.csv')
    classes = pd.read_csv(classes_csv)

    # ----------------------------------------------------------
    # Paths
    # ----------------------------------------------------------
    REF = os.path.join(
        base_data,
        f"CLMS_HRLVLCC_CTY_R10m/S{YEAR}/"
        f"CLMS_HRLVLCC_CTY_S{YEAR}_R10m_E73N22_03035_V01_R00.tif"
    )

    VEC = os.path.join(
        base_data,
        f"UKCEH_LandCover_plus/lccm_{YEAR}_3035.gpkg"
    )

    OUT = os.path.join(
        base_data,
        f"UKCEH_LandCover_plus/lccm_{YEAR}_3035.tif"
    )

    print("REF =", REF)
    print("VEC =", VEC)
    print("OUT =", OUT)

    # ----------------------------------------------------------
    # Load reference raster (for CRS + resolution only)
    # ----------------------------------------------------------
    with rasterio.open(REF) as src:
        meta = src.meta.copy()
        ref_transform = src.transform
        ref_res_x = ref_transform.a
        ref_res_y = -ref_transform.e  # positive pixel height
        crs = src.crs

    # ----------------------------------------------------------
    # Load vector data
    # ----------------------------------------------------------
    gdf = gpd.read_file(VEC)

    if gdf.crs != crs:
        gdf = gdf.to_crs(crs)

    # ----------------------------------------------------------
    # Merge classes table: class_ukceh → id
    # ----------------------------------------------------------
    gdf = gdf.merge(classes[['class_ukceh', 'id']],
                    left_on='crop_code',
                    right_on='class_ukceh',
                    how='left')

    gdf = gdf.dropna(subset=['id'])
    gdf['id'] = gdf['id'].astype('uint8')

    # ----------------------------------------------------------
    # Compute new raster bbox from vector layer
    # ----------------------------------------------------------
    xmin, ymin, xmax, ymax = gdf.total_bounds

    # Compute raster dimensions based on REF resolution
    width = int((xmax - xmin) / ref_res_x)
    height = int((ymax - ymin) / ref_res_y)

    # New transform anchored at top-left (xmin, ymax)
    new_transform = from_origin(xmin, ymax, ref_res_x, ref_res_y)

    print(f"Raster dims (height, width): {height}, {width}")

    # ----------------------------------------------------------
    # Prepare rasterization shapes
    # ----------------------------------------------------------
    shapes = [(geom, cls_id) for geom, cls_id in zip(gdf.geometry, gdf['id'])]

    # ----------------------------------------------------------
    # Update metadata
    # ----------------------------------------------------------
    meta.update({
        "height": height,
        "width": width,
        "transform": new_transform,
        "dtype": "uint8",
        "count": 1,
        "nodata": 0,
        "compress": "lzw"
    })

    # ----------------------------------------------------------
    # Rasterize and mask values <= 1
    # ----------------------------------------------------------
    with rasterio.open(OUT, "w", **meta) as dst:

        burned = rasterize(
            shapes=shapes,
            out_shape=(height, width),
            transform=new_transform,
            fill=0,
            dtype="uint8"
        )

        # CRUCIAL STEP: mask out values <= 1 (keep only 2..255)
        burned_masked = burned.copy()
        burned_masked[burned_masked <= 1] = 0

        dst.write(burned_masked, 1)

    print(f"Raster complete → {OUT}")


if __name__ == "__main__":
    main()
