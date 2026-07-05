"""
OpenLandMap COG URL registry for the RUSLE pipeline.

Returns direct URLs to Cloud Optimized GeoTIFFs hosted on OpenGeoHub S3.
rasterio opens these URLs and issues HTTP range requests so only the data
covering the bounding box is transferred — no full global download needed.

URLs were resolved from the OpenLandMap STAC catalog at:
  https://s3.eu-central-1.wasabisys.com/stac/openlandmap/catalog.json
Each URL points to the mean (m) layer at the resolution and depth used
by the European RUSLE run, ensuring cross-context consistency.

To update a URL: browse the catalog, navigate to the relevant collection
and item, and replace the href for the matching asset key below.
"""

# Direct COG URLs keyed by the variable name used in rusle.py.
# Resolution and depth match the local file convention:
#   soil texture / SOC  → 120 m, 0–30 cm, mean
#   LS factor           → 60 m
COG_URLS = {
    'clay': (
        'https://s3.opengeohub.org/global-soil/global_soil_props_v20250523/'
        'clay.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_'
        '20200101_20221231_g_epsg.4326_v20250523.tif'
    ),
    'soc': (
        'https://s3.opengeohub.org/global-soil/global_soil_props_v20250204_mosaics/'
        'oc_iso.10694.1995.wpml_m_120m_b0cm..30cm_'
        '20200101_20221231_g_epsg.4326_v20250204.tif'
    ),
    'sand': (
        'https://s3.opengeohub.org/global-soil/global_soil_props_v20250523/'
        'sand.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_'
        '20200101_20221231_g_epsg.4326_v20250523.tif'
    ),
    'silt': (
        'https://s3.opengeohub.org/global-soil/global_soil_props_v20250523/'
        'silt.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_'
        '20200101_20221231_g_epsg.4326_v20250523.tif'
    ),
    'ls': (
        'https://s3.opengeohub.org/global/dtm/v3/'
        'ls.factor_edtm_m_60m_s_20000101_20221231_go_epsg.4326_v20241230.tif'
    ),
}


def get_cog_url(layer_key):
    """Return the COG URL for an OpenLandMap layer.

    The URL can be passed directly to rasterio.open() for windowed
    reading via HTTP range requests.

    Args:
        layer_key: One of 'clay', 'soc', 'sand', 'silt', 'ls'

    Returns:
        str: HTTPS URL to the COG asset
    """
    if layer_key not in COG_URLS:
        raise KeyError(
            f"Unknown layer '{layer_key}'. Available keys: {list(COG_URLS)}"
        )
    return COG_URLS[layer_key]
