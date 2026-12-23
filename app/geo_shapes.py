"""Pure-Python point-in-polygon and border-distance engine over Natural Earth GeoJSON.

Zero heavy C dependencies required (works smoothly on Python 3.14+).
"""

import json
import math
import os

DATA_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data', 'countries.geojson'))

_CACHE = None


def _load_shapes():
    """Lazy-load and index country polygons by uppercase cca3."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE

    shapes = {}
    if not os.path.exists(DATA_PATH):
        _CACHE = shapes
        return _CACHE

    with open(DATA_PATH, encoding='utf-8') as f:
        fc = json.load(f)

    for feature in fc.get('features', []):
        props = feature.get('properties') or {}
        iso_a3 = (props.get('ISO_A3') or '').strip().upper()
        adm0_a3 = (props.get('ADM0_A3') or '').strip().upper()
        code = (props.get('cca3') or '').strip().upper()
        if not code:
            code = iso_a3 if iso_a3 and iso_a3 != '-99' else adm0_a3
        if not code or code == '-99':
            continue

        geom = feature.get('geometry') or {}
        gtype = geom.get('type')
        coords = geom.get('coordinates') or []
        if gtype == 'Polygon':
            polys = [coords]
        elif gtype == 'MultiPolygon':
            polys = coords
        else:
            continue

        # Precompute bounding box for fast rejection
        min_lng, min_lat = 180.0, 90.0
        max_lng, max_lat = -180.0, -90.0
        for poly in polys:
            if not poly:
                continue
            for lng, lat in poly[0]:
                if lng < min_lng:
                    min_lng = lng
                if lng > max_lng:
                    max_lng = lng
                if lat < min_lat:
                    min_lat = lat
                if lat > max_lat:
                    max_lat = lat

        entry = {
            'feature': feature,
            'polygons': polys,
            'bbox': (min_lng, min_lat, max_lng, max_lat),
        }
        shapes[code] = entry
        if adm0_a3 and adm0_a3 != '-99' and adm0_a3 not in shapes:
            shapes[adm0_a3] = entry

    _CACHE = shapes
    return _CACHE


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _point_in_ring(lng, lat, ring):
    """Standard ray-casting point-in-polygon check."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (
            lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def _point_in_polygon(lng, lat, poly):
    if not poly or not _point_in_ring(lng, lat, poly[0]):
        return False
    # Exclude interior holes
    for hole in poly[1:]:
        if _point_in_ring(lng, lat, hole):
            return False
    return True


def _point_to_segment_km(lat, lng, lat1, lng1, lat2, lng2):
    """Approximate minimum great-circle distance from point to edge segment."""
    # Equirectangular projection centered on query latitude works well for border proximity
    cos_lat = math.cos(math.radians(lat))
    px = 0.0
    py = 0.0

    def _wrap_dlng(a, b):
        d = a - b
        while d > 180.0:
            d -= 360.0
        while d < -180.0:
            d += 360.0
        return d

    ax = _wrap_dlng(lng1, lng) * cos_lat
    ay = lat1 - lat
    bx = _wrap_dlng(lng2, lng) * cos_lat
    by = lat2 - lat

    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return haversine_km(lat, lng, lat1, lng1)

    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_lat = lat1 + t * (lat2 - lat1)
    proj_lng = lng1 + t * _wrap_dlng(lng2, lng1)
    return haversine_km(lat, lng, proj_lat, proj_lng)


def has_polygon(cca3):
    if not cca3:
        return False
    return cca3.upper() in _load_shapes()


def get_country_geojson(cca3):
    if not cca3:
        return None
    entry = _load_shapes().get(cca3.upper())
    return entry['feature'] if entry else None


def point_in_country(cca3, lat, lng):
    if not cca3:
        return False
    entry = _load_shapes().get(cca3.upper())
    if not entry:
        return False

    min_lng, min_lat, max_lng, max_lat = entry['bbox']
    # Handle normalized longitudes for normal clicks
    if lat < min_lat or lat > max_lat or lng < min_lng or lng > max_lng:
        return False

    return any(_point_in_polygon(lng, lat, poly) for poly in entry['polygons'])


def distance_to_country_border_km(cca3, lat, lng):
    if not cca3:
        return None
    entry = _load_shapes().get(cca3.upper())
    if not entry:
        return None

    best = float('inf')
    for poly in entry['polygons']:
        if not poly:
            continue
        ring = poly[0]
        n = len(ring)
        for i in range(n - 1):
            lng1, lat1 = ring[i][0], ring[i][1]
            lng2, lat2 = ring[i + 1][0], ring[i + 1][1]
            d = _point_to_segment_km(lat, lng, lat1, lng1, lat2, lng2)
            if d < best:
                best = d
    return None if best == float('inf') else round(best, 1)


def evaluate_map_guess(cca3, guess_lat, guess_lng, fallback_lat=None, fallback_lng=None):
    """Evaluate a user's map click against the target country's polygon (or centroid fallback)."""
    # Normalize longitude into [-180, 180]
    norm_lng = ((float(guess_lng) + 180.0) % 360.0) - 180.0
    norm_lat = float(guess_lat)

    if has_polygon(cca3):
        if point_in_country(cca3, norm_lat, norm_lng):
            return {
                'inside': True,
                'distance_km': 0,
                'used_polygon': True,
            }
        dist = distance_to_country_border_km(cca3, norm_lat, norm_lng)
        if dist is not None:
            return {
                'inside': False,
                'distance_km': round(dist),
                'used_polygon': True,
            }

    # Centroid fallback for micro-states not represented at 110m scale
    if fallback_lat is not None and fallback_lng is not None:
        dist = haversine_km(norm_lat, norm_lng, float(fallback_lat), float(fallback_lng))
        return {
            'inside': dist <= 150,
            'distance_km': round(dist),
            'used_polygon': False,
        }

    return {'inside': False, 'distance_km': 9999, 'used_polygon': False}
