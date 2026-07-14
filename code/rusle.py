#!/usr/bin/env python3
"""
RUSLE Calculation Pipeline
Calculates soil erosion estimates at agricultural parcel level using RUSLE equation:
A = R × K × LS × C × P

TODO:
    - change the amount per pixel (the total represented by each pixel); so that the total quantity over space is preserved
    - Compute RUSLE with R_max?
"""

import os
import sys
import pyprojroot

base_dir = pyprojroot.find_root(pyprojroot.has_dir(".git"))

# load utils
utils_path = os.path.join(base_dir,'utils')
sys.path.append(utils_path)

LEON_CONTEXT = os.environ.get('LEON_CONTEXT', 'europe')
if LEON_CONTEXT == 'brazil':
    import config_brazil as _cfg
    _base = os.path.expanduser(os.environ.get('BASE_DIR', '~/LEON/P3_Brazil'))
    globals().update(_cfg.loadpaths(_base))
elif LEON_CONTEXT == 'us':
    import config_us as _cfg
    _base = os.path.expanduser(os.environ.get('BASE_DIR', '~/LEON/P3_US'))
    globals().update(_cfg.loadpaths(_base))
else:
    import loadpaths as _cfg
    globals().update(_cfg.loadpaths())
globals().update(_cfg.loadvalues())  # values (no base needed)

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds
from rasterio.warp import reproject, Resampling, calculate_default_transform
from rasterio.transform import from_bounds as transform_from_bounds
from pyproj import Transformer
import logging

# ============================================================================
# CONFIGURATION
# ============================================================================

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Get SLURM array task ID 
TILE_ID = int(os.environ.get('SLURM_ARRAY_TASK_ID', 0))
# TILE_ID = int(32) # problematic

# RUSLE parameters
S_CODE = 2 
P_CODE = 4 
P_FACTOR = 1.0 

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def bbox_4326_to_3035(bbox_4326):
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)
    
    min_lon, min_lat, max_lon, max_lat = bbox_4326
    
    # Transform all four corners
    min_x, min_y = transformer.transform(min_lon, min_lat)
    max_x, max_y = transformer.transform(max_lon, max_lat)
    
    # Also transform the other two corners to get true bounds
    x1, y1 = transformer.transform(min_lon, max_lat)
    x2, y2 = transformer.transform(max_lon, min_lat)
    
    # Get actual min/max from all corners
    actual_min_x = min(min_x, max_x, x1, x2)
    actual_max_x = max(min_x, max_x, x1, x2)
    actual_min_y = min(min_y, max_y, y1, y2)
    actual_max_y = max(min_y, max_y, y1, y2)
    
    return (actual_min_x, actual_min_y, actual_max_x, actual_max_y)


def read_raster_window(file_path, bbox, epsg=4326):
    """
    Read a raster within a bounding box.
    
    Args:
        file_path: Path to raster file
        bbox: tuple (min_x, min_y, max_x, max_y)
        epsg: EPSG code of the bbox coordinate system
    
    Returns:
        tuple: (array, transform, profile)
    """
    try:
        with rasterio.open(file_path) as src:
            # Check if CRS matches
            if src.crs.to_epsg() != epsg:
                logger.warning(f"CRS mismatch in {file_path}: expected {epsg}, got {src.crs.to_epsg()}")
            
            window = from_bounds(*bbox, src.transform)
            arr = src.read(1, window=window)
            
            # Get transform for the window
            window_transform = src.window_transform(window)
            
            profile = src.profile.copy()
            profile.update({
                'height': arr.shape[0],
                'width': arr.shape[1],
                'transform': window_transform
            })
            
            return arr, window_transform, profile
    except Exception as e:
        logger.error(f"Error reading {file_path}: {e}")
        raise


def reproject_to_target(src_array, src_transform, src_crs, 
                        target_profile, resampling=Resampling.bilinear):
    """
    Reproject a raster array to match target profile.

    """
    target_array = np.empty(
        (target_profile['height'], target_profile['width']),
        dtype=src_array.dtype
    )
    
    reproject(
        source=src_array,
        destination=target_array,
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=target_profile['transform'],
        dst_crs=target_profile['crs'],
        resampling=resampling
    )
    
    return target_array


def resample_array(src_array, src_transform, target_shape, target_transform):
    """
    Resample array to match target shape and resolution.

    """
    target_array = np.empty(target_shape, dtype=src_array.dtype)
    
    reproject(
        source=src_array,
        destination=target_array,
        src_transform=src_transform,
        src_crs='EPSG:4326',
        dst_transform=target_transform,
        dst_crs='EPSG:4326',
        resampling=Resampling.bilinear
    )
    
    return target_array


def calculate_k_factor(silt, sand, clay, soc, s_code=2, p_code=4):
    """
    Calculate K-factor (soil erodibility) following Wischmeier and Smith.
    
    Args:
        silt: Silt content (%)
        sand: Sand content (%)
        clay: Clay content (%)
        soc: Soil organic carbon (g/kg)
        s_code: Structure code
        p_code: Permeability code
    
    Returns:
        np.ndarray: K-factor values
    """
    # Calculate M parameter (Wischmeier & Smith 1978): M = (%silt + %very
    # fine sand) x (100 - %clay). Very fine sand isn't available separately
    # from OpenLandMap's total sand fraction, so approximate it as sand/3,
    # the standard fallback when only bulk sand % is available. No division
    # by 100 belongs here -- the "/100" that turns "100K" into K is applied
    # once, below, on the full right-hand side.
    M = (silt + sand / 3) * (100 - clay)
    M = np.where(M < 0, np.nan, M)  # nodata pixels can produce negative M; exclude them
    
    # Convert SOC from g/kg to %
    soc_perc = soc / 10
    
    
    # Convert SOC to OM (organic matter)
    conversion_factor = 1 / 0.58
    OM = soc_perc * conversion_factor
    
    # Calculate K-factor
    K = ((2.1e-4 * np.power(M, 1.14) * (12 - OM) + 
          3.25 * (s_code - 2) + 
          2.5 * (p_code - 3)) / 100) * 0.1317
    
    # Handle negative values and set reasonable bounds
    K = np.clip(K, 0, None)
    
    return K


def map_crop_to_cfactor(crop_cover, crop_class_df):
    """
    Map crop cover IDs to C-factor values.

    """
    # Create lookup dictionary
    c_factor_dict = dict(zip(crop_class_df['id'], crop_class_df['c-factor']))
    
    # Initialize output with NaN
    c_factor = np.full_like(crop_cover, np.nan, dtype=np.float32)
    
    # Map values
    for crop_id, c_val in c_factor_dict.items():
        c_factor[crop_cover == crop_id] = c_val
    
    return c_factor


# ============================================================================
# MAIN PROCESSING PIPELINE
# ============================================================================

def main():
    
    
    # ------------------------------------------------------------------------
    # 1. LOAD GRID AND EXTRACT BBOX
    # ------------------------------------------------------------------------
    
    
    slurm_grid_path = os.path.join(data_folder, 'slurm_arrays.shp')
    if not os.path.exists(slurm_grid_path):
        logger.error(f"Grid file not found: {slurm_grid_path}")
        sys.exit(1)
    
    slurm_grid = gpd.read_file(slurm_grid_path)
    row_grid = slurm_grid[slurm_grid['grid_id'] == TILE_ID]
    
    if len(row_grid) == 0:
        logger.error(f"No grid found for TILE_ID: {TILE_ID}")
        sys.exit(1)
    
    BBOX = row_grid.geometry.bounds.iloc[0]
    grid_min_lon, grid_min_lat, grid_max_lon, grid_max_lat = BBOX
    
    
    # Check if output already exists
    output_dir = os.path.join(wip_folder, f'RUSLE_{YEAR}')
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"RUSLE_{YEAR}_tile_{TILE_ID}.tif")
    
    if os.path.exists(output_path):
        
        sys.exit(0)
    
    # ------------------------------------------------------------------------
    # 2. CALCULATE R-FACTOR (Rainfall Erosivity)
    # ------------------------------------------------------------------------
    
    
    gloreda_dir = os.path.join(base_data, "GloREDa")
    tifs = [os.path.join(gloreda_dir, f) for f in os.listdir(gloreda_dir) 
            if f.lower().endswith(".tif")]
    
    if len(tifs) == 0:
        logger.error(f"No GloREDa TIF files found in {gloreda_dir}")
        sys.exit(1)
    
    
    
    stack = []
    for f in tifs:
        arr, _, _ = read_raster_window(f, BBOX, epsg=4326)
        stack.append(arr)
    
    stack = np.stack(stack, axis=0)
    R = np.nanmean(stack, axis=0)
    
    # Get transform for R
    with rasterio.open(tifs[0]) as src:
        window = from_bounds(*BBOX, src.transform)
        R_transform = src.window_transform(window)
        R_profile = src.profile.copy()
    
    
    
    del stack  
    
    # ------------------------------------------------------------------------
    # 3. CALCULATE K-FACTOR (Soil Erodibility)
    # ------------------------------------------------------------------------
    
    
    # Read soil properties
    if LEON_CONTEXT in ('brazil', 'us'):
        from openlandmap_stac import get_cog_url
        clay_path = get_cog_url('clay')
        soc_path  = get_cog_url('soc')
        sand_path = get_cog_url('sand')
        silt_path = get_cog_url('silt')
    else:
        olm_dir = os.path.join(base_data, 'OpenLandMap')
        clay_path = os.path.join(olm_dir,
            'clay.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
            'mosaic.tif')
        soc_path = os.path.join(olm_dir,
            'oc_iso.10694.1995.wpml_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250204',
            'oc_iso.10694.1995.wpml_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250204.tif')
        sand_path = os.path.join(olm_dir,
            'sand.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
            'mosaic.tif')
        silt_path = os.path.join(olm_dir,
            'silt.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
            'mosaic.tif')
    
    silt, silt_transform, _ = read_raster_window(silt_path, BBOX, epsg=4326)
    sand, sand_transform, _ = read_raster_window(sand_path, BBOX, epsg=4326)
    clay, clay_transform, _ = read_raster_window(clay_path, BBOX, epsg=4326)
    soc, soc_transform, _ = read_raster_window(soc_path, BBOX, epsg=4326)
    
    # SOC comes with a scale factor of 0.1; so needs conversion
    soc = soc * 0.1


    
     # Resample silt/sand/clay to match SOC's finer resolution (30m)
    if silt.shape != soc.shape:
        
        silt = resample_array(silt, silt_transform, soc.shape, soc_transform)
        sand = resample_array(sand, sand_transform, soc.shape, soc_transform)
        clay = resample_array(clay, clay_transform, soc.shape, soc_transform)
        
    
    # Mask all soil properties to valid SOC pixels only (ignore ocean/nodata)
    
    soc_valid_mask = ~np.isnan(soc)
    silt = np.where(soc_valid_mask, silt, np.nan)
    sand = np.where(soc_valid_mask, sand, np.nan)
    clay = np.where(soc_valid_mask, clay, np.nan)
    
        
    K = calculate_k_factor(silt, sand, clay, soc, S_CODE, P_CODE)
    K_transform = soc_transform  # Use SOC transform 
    
    
    
    del silt, sand, clay, soc  

    # Save K-factor to WIP folder
    
    k_output_dir = os.path.join(wip_folder, 'K_factor')
    os.makedirs(k_output_dir, exist_ok=True)
    k_output_path = os.path.join(k_output_dir, f'K_{YEAR}_tile_{TILE_ID}.tif')
    
    k_profile = {
        'driver': 'GTiff',
        'dtype': 'float32',
        'nodata': -9999,
        'width': K.shape[1],
        'height': K.shape[0],
        'count': 1,
        'crs': 'EPSG:4326',
        'transform': K_transform,
        'compress': 'lzw'
    }
    
    K_output = np.where(np.isnan(K), -9999, K).astype(np.float32)
    
    with rasterio.open(k_output_path, 'w', **k_profile) as dst:
        dst.write(K_output, 1)
        dst.set_band_description(1, 'K-factor (Mg h MJ-1 mm-1)')
    
    
    
    # ------------------------------------------------------------------------
    # 4. READ LS-FACTOR (Slope Length and Steepness)
    # ------------------------------------------------------------------------
    
    
    if LEON_CONTEXT in ('brazil', 'us'):
        from openlandmap_stac import get_cog_url
        ls_path = get_cog_url('ls')
    else:
        olm_dir = os.path.join(base_data, 'OpenLandMap')
        ls_path = os.path.join(olm_dir,
            'ls.factor_edtm_m_60m_s_20000101_20221231_go_epsg.4326_v20241230',
            'mosaic.tif')
    
    LS, LS_transform, _ = read_raster_window(ls_path, BBOX, epsg=4326)

    if LEON_CONTEXT in ('brazil', 'us'):
        # The GEDTM30 LS-factor COGs are distributed as UInt16 with a x1000
        # scale (true range 0-13; see openlandmap/GEDTM30 parametrization/
        # scaling.csv: "ls.factor,Float32,0,13,1000,UInt16,0,13000,65535").
        # Not applied to the European branch above pending verification of
        # whether the local mosaic.tif was already built with this correction.
        LS = LS / 1000.0


    # ------------------------------------------------------------------------
    # 5. READ C-FACTOR (Cover Management) and Create Reference
    # ------------------------------------------------------------------------
    
    
    if LEON_CONTEXT == 'brazil':
        # MapBiomas Collection 9 — exported from GEE in EPSG:4326
        crop_cover_path = os.path.join(wip_folder, "mapbiomas_goias_2023.tif")
        crop_cover, crop_transform, crop_profile = read_raster_window(
            crop_cover_path, BBOX, epsg=4326
        )
        crop_class_path = os.path.join(data_folder, 'mapbiomas_c_factor_lookup_L4.csv')
    elif LEON_CONTEXT == 'us':
        # USDA CDL — exported from GEE in EPSG:4326
        crop_cover_path = os.path.join(wip_folder, "cdl_us_2023.tif")
        crop_cover, crop_transform, crop_profile = read_raster_window(
            crop_cover_path, BBOX, epsg=4326
        )
        crop_class_path = os.path.join(data_folder, 'cdl_c_factor_lookup.csv')
    else:
        # European CLMS — EPSG:3035 (requires CRS conversion)
        BBOX_3035 = bbox_4326_to_3035(BBOX)
        crop_cover_path = os.path.join(wip_folder, "cropcover_2023.tif")
        crop_cover, crop_transform, crop_profile = read_raster_window(
            crop_cover_path, BBOX_3035, epsg=3035
        )
        crop_class_path = os.path.join(data_folder, 'Crop_classification_merged.csv')

    # Load crop classification (normalise column names for cross-context compatibility)
    crop_class = pd.read_csv(crop_class_path)
    crop_class.columns = crop_class.columns.str.lower()
    
    # Map crop IDs to C-factor
    C = map_crop_to_cfactor(crop_cover, crop_class)
    
    
    del crop_cover  
    
    # ------------------------------------------------------------------------
    # 6. REPROJECT & CALCULATE RUSLE
    # ------------------------------------------------------------------------
    
    
    # Prepare target profile from C
    target_profile = crop_profile.copy()
    target_profile.update({
        'dtype': 'float32',
        'nodata': -9999,
        'compress': 'lzw'
    })
    
    # Create mask where C has valid data (only once)
    valid_mask = ~np.isnan(C)
    
    
    # Initialize result array
    A = np.ones_like(C, dtype=np.float32)
    
    # Process R-factor
    
    R_reproj = reproject_to_target(
        R, R_transform, 'EPSG:4326', 
        target_profile, Resampling.bilinear
    )
    del R  
    A *= np.where(valid_mask, R_reproj, 1.0)
    del R_reproj  
    
    
    # Process K-factor
    
    K_reproj = reproject_to_target(
        K, K_transform, 'EPSG:4326',
        target_profile, Resampling.bilinear
    )
    del K  
    A *= np.where(valid_mask, K_reproj, 1.0)
    del K_reproj  
    
    
    # Process LS-factor
    
    LS_reproj = reproject_to_target(
        LS, LS_transform, 'EPSG:4326',
        target_profile, Resampling.bilinear
    )
    del LS  
    A *= np.where(valid_mask, LS_reproj, 1.0)
    del LS_reproj  
    
    
    # Multiply by C-factor and P-factor
    
    A *= C * P_FACTOR
    
    # Apply final mask and clean up
    A = np.where(valid_mask, A, np.nan)
    del valid_mask, C  
    
    # Replace any inf or extreme values
    A = np.where(np.isinf(A), np.nan, A)
    A = np.where(A < 0, np.nan, A)
    
    
    
    # ------------------------------------------------------------------------
    # 7. SAVE RESULTS
    # ------------------------------------------------------------------------
    
    
    # Update profile for output
    target_profile.update({
        'dtype': 'float32',
        'nodata': -9999,
        'compress': 'lzw',
        'count': 1
    })
    
    # Convert NaN to nodata value
    A_output = np.where(np.isnan(A), -9999, A).astype(np.float32)
    
    with rasterio.open(output_path, 'w', **target_profile) as dst:
        dst.write(A_output, 1)
        dst.set_band_description(1, 'RUSLE Soil Loss (Mg/ha/year)')
    
    
    


# ============================================================================
# init / exec
# ============================================================================

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error(f"Fatal error in TILE_ID {TILE_ID}: {e}", exc_info=True)
        sys.exit(1)