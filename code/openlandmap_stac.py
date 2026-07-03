"""
OpenLandMap STAC utilities for the RUSLE pipeline.

Queries the OpenLandMap STAC catalog and returns COG URLs for each
required layer. rasterio can open these URLs directly and perform
windowed reads via HTTP range requests, so only the data covering
the bounding box is transferred — no full global download needed.

The layer IDs below match the item IDs in the STAC catalog and the
directory names used in the local OpenLandMap file convention.
"""

import logging
import pystac_client

logger = logging.getLogger(__name__)

STAC_URL = "https://stac.openlandmap.org"

LAYER_IDS = {
    'clay': 'clay.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
    'soc':  'oc_iso.10694.1995.wpml_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250204',
    'sand': 'sand.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
    'silt': 'silt.tot_iso.11277.2020.wpct_m_120m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250523',
    'ls':   'ls.factor_edtm_m_60m_s_20000101_20221231_go_epsg.4326_v20241230',
}

_catalog = None


def _get_catalog():
    global _catalog
    if _catalog is None:
        _catalog = pystac_client.Client.open(STAC_URL)
    return _catalog


def get_cog_url(layer_key):
    """Return the COG asset URL for an OpenLandMap layer.

    The URL can be passed directly to rasterio.open() for windowed
    reading; rasterio handles HTTP range requests transparently.

    Args:
        layer_key: One of 'clay', 'soc', 'sand', 'silt', 'ls'

    Returns:
        str: HTTPS URL to the COG asset
    """
    if layer_key not in LAYER_IDS:
        raise KeyError(
            f"Unknown layer '{layer_key}'. Available keys: {list(LAYER_IDS)}"
        )

    layer_id = LAYER_IDS[layer_key]
    catalog = _get_catalog()

    results = catalog.search(ids=[layer_id])
    items = list(results.items())

    if not items:
        raise ValueError(
            f"Layer '{layer_id}' not found in the OpenLandMap STAC catalog at "
            f"{STAC_URL}. Browse {STAC_URL}/collections to find the current item "
            f"ID and update LAYER_IDS in this file."
        )

    item = items[0]

    # Try asset keys in order of likelihood; fall back to the first available asset
    for key in ('data', 'cog', layer_key, 'image'):
        if key in item.assets:
            url = item.assets[key].href
            logger.info(f"OpenLandMap STAC | {layer_key} → {url}")
            return url

    first_key = next(iter(item.assets))
    url = item.assets[first_key].href
    logger.warning(
        f"OpenLandMap STAC | {layer_key}: no standard asset key found, "
        f"using '{first_key}' → {url}"
    )
    return url
