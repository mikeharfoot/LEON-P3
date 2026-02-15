import os 
import sys
import pyprojroot
import argparse
import multiprocessing
import re

base_dir = pyprojroot.find_root(pyprojroot.has_dir(".git"))

# load utils
utils_path = os.path.join(base_dir, 'utils')
sys.path.append(utils_path)

import loadpaths
globals().update(loadpaths.loadpaths())  # paths
globals().update(loadpaths.loadvalues())  # values

from osgeo import gdal, osr
from rasterio.warp import transform_bounds   
import rasterio

# --------------------------------------------------------------------
# USER PARAMETERS
# --------------------------------------------------------------------

parser = argparse.ArgumentParser()
parser.add_argument("--year", type=int, required=True)
args = parser.parse_args()
YEAR = args.year

clms_folder = 'CLMS_HRLVLCC_CTY_R10m'
input_folder = os.path.join(base_data, clms_folder, 'S' + str(YEAR))
vrt_path = os.path.join(base_data, clms_folder, f"CLMS_HRLVLCC_CTY_S{YEAR}_R10m_mosaic.vrt")
vrt_clipped_path = os.path.join(base_data, clms_folder, f"CLMS_HRLVLCC_CTY_S{YEAR}_R10m_mosaic_clipped.vrt")
output_tif = os.path.join(base_data, clms_folder, f"CLMS_HRLVLCC_CTY_S{YEAR}_R10m_mosaic_cog.tif")

# Required bounding box (lon_min, lat_min, lon_max, lat_max) in EPSG:4326

bbox = BBOX_4326_EUR

# --------------------------------------------------------------------
# GDAL PARALLEL + MEMORY SETTINGS
# --------------------------------------------------------------------
gdal.SetConfigOption("GDAL_NUM_THREADS", "ALL_CPUS")
gdal.SetConfigOption("GDAL_CACHEMAX", "2048")  # 2GB
gdal.SetConfigOption("VSI_CACHE", "TRUE")
gdal.SetConfigOption("VSI_CACHE_SIZE", str(1024 * 1024 * 256))  # 256MB

# --------------------------------------------------------------------
# 1. Correct projection
# --------------------------------------------------------------------
import re

def fix_crs_to_3035(tif_path, output_folder, target_epsg=3035):
    fname = os.path.basename(tif_path)

    m = re.search(r'_(\d{5})_V01_R00\.tif$', fname)
    if not m:
    
        return None

    source_epsg = int(m.group(1).lstrip("0"))

    # Already correct
    if source_epsg == target_epsg:
        return tif_path

    os.makedirs(output_folder, exist_ok=True)

    # Rename output to declare 3035
    new_fname = re.sub(r'_\d{5}_V01_R00\.tif$', '_03035_V01_R00.tif', fname)
    corrected_path = os.path.join(output_folder, new_fname)

    warp_opts = gdal.WarpOptions(
        srcSRS=f"EPSG:{source_epsg}",
        dstSRS=f"EPSG:{target_epsg}",
        resampleAlg="near",
        multithread=True,
        warpOptions=["NUM_THREADS=ALL_CPUS"],
        creationOptions=["TILED=YES", "COMPRESS=LZW", "BIGTIFF=YES"]
    )

    gdal.Warp(corrected_path, tif_path, options=warp_opts)

    # Remove file !3035
    try:
        os.remove(tif_path)
    except Exception as e:
    

    return corrected_path

#--------------------------------------------------------------------
# 2. Collect TIFFs + Fix CRS
# --------------------------------------------------------------------


tif_list = []
for f in os.listdir(input_folder):
    if not f.lower().endswith(".tif"):
        continue

    tif_path = os.path.join(input_folder, f)
    corrected = fix_crs_to_3035(tif_path, input_folder)   # Fix if needed


    if corrected and "_03035_" in os.path.basename(corrected):
        tif_list.append(corrected)


# --------------------------------------------------------------------
# 3. Build VRT Mosaic (EPSG:3035)
# --------------------------------------------------------------------

gdal.BuildVRT(
    vrt_path,
    tif_list,
    options=gdal.BuildVRTOptions(
        resolution="highest",
        resampleAlg="nearest"
    )
)


# --------------------------------------------------------------------
# 4. Clip VRT (FIXED: clip in EPSG:3035)
# --------------------------------------------------------------------

### convert bbox 4326 → 3035
bbox_3035 = transform_bounds("EPSG:4326", "EPSG:3035", *bbox)


### warp using 3035 bbox 
# The following seems to fail, so we'll use the CLI version below..
warp_options = gdal.WarpOptions(
    format="VRT",
    outputBounds=bbox_3035,
    dstSRS="EPSG:3035",  
    resampleAlg="near",
    multithread=True,
    warpOptions=["NUM_THREADS=ALL_CPUS"]
)
gdal.Warp(
    destNameOrDestDS=vrt_clipped_path,
    srcDSOrSrcDSTab=vrt_path,
    options=warp_options
)


# --------------------------------------------------------------------
# 5. Export Final COG (no TILING_SCHEME)
# --------------------------------------------------------------------

translate_options = gdal.TranslateOptions(
    format="COG",
    creationOptions=[
        "BIGTIFF=YES", 
        "COMPRESS=LZW",
        "BLOCKSIZE=512",
        "OVERVIEWS=IGNORE_EXISTING",
        "OVERVIEW_RESAMPLING=NEAREST",
        "NUM_THREADS=ALL_CPUS"
    ]
)

gdal.Translate(
    destName=output_tif,
    srcDS=vrt_clipped_path,
    options=translate_options
)

