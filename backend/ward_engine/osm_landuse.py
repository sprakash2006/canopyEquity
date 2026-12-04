"""OpenStreetMap land use on the analysis grid (improvement #6).

The land-cover model sees an airport apron, a railway yard or a dry river
bed as "bare" ground, so it counted them as plantable. This fetches land-use
polygons from Overpass and rasterises two bit flags:

    1 EXCLUDED  land that cannot take new trees: airports, railways, water,
                military areas, cemeteries, landfills, reservoirs
    2 PUBLIC    public open land where planting is easiest to arrange:
                parks, gardens, playgrounds, forests, school, college,
                university and hospital grounds

A pixel can carry both (3); EXCLUDED wins. The mask is cached per grid in
data/cache/ like the road mask. Only the map's bounding box is sent.
"""

from __future__ import annotations

from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import linemerge, polygonize, transform as shp_transform, unary_union

from backend.ward_engine.osm_roads import fetch_mask

EXCLUDED, PUBLIC = 1, 2

EXCLUDED_TAGS = {
    "aeroway": {"aerodrome"},
    "landuse": {"railway", "military", "cemetery", "landfill", "reservoir", "basin"},
    "amenity": {"grave_yard"},
    "natural": {"water"},
    "waterway": {"riverbank"},
    "military": {"base", "barracks", "airfield", "training_area"},
}
PUBLIC_TAGS = {
    "leisure": {"park", "garden", "recreation_ground", "playground", "common"},
    "landuse": {"recreation_ground", "village_green", "forest", "grass", "education"},
    "amenity": {"school", "college", "university", "hospital"},
}


def _statements() -> str:
    parts = []
    for tags in (EXCLUDED_TAGS, PUBLIC_TAGS):
        for key, values in tags.items():
            parts.append(f'wr["{key}"~"^({"|".join(sorted(values))})$"]({{bbox}});')
    return "(" + "".join(parts) + ");out tags geom qt;"


LANDUSE_QUERY = _statements()


def classify(tags: dict) -> int:
    flag = 0
    for value, table in ((EXCLUDED, EXCLUDED_TAGS), (PUBLIC, PUBLIC_TAGS)):
        if any(tags.get(key) in values for key, values in table.items()):
            flag |= value
    return flag


def _ring(points):
    coords = [(p["lon"], p["lat"]) for p in points or [] if "lon" in p]
    return coords if len(coords) >= 2 else None


def element_polygon(el):
    """Polygon (lon/lat) of a closed way or a multipolygon relation, else None."""
    if el.get("type") == "way":
        coords = _ring(el.get("geometry"))
        if not coords or len(coords) < 4 or coords[0] != coords[-1]:
            return None
        poly = Polygon(coords)
        return poly if poly.is_valid else poly.buffer(0)
    if el.get("type") == "relation":
        outer, inner = [], []
        for m in el.get("members", []):
            coords = _ring(m.get("geometry"))
            if m.get("type") == "way" and coords:
                (inner if m.get("role") == "inner" else outer).append(LineString(coords))
        if not outer:
            return None
        shell = unary_union(list(polygonize(linemerge(outer))))
        if shell.is_empty:
            return None
        holes = unary_union(list(polygonize(linemerge(inner)))) if inner else None
        return shell.difference(holes) if holes is not None and not holes.is_empty else shell
    return None


def _landuse_shapes(elements, to_grid, pixel, metres_per_unit=1.0):
    for el in elements:
        flag = classify(el.get("tags", {}))
        if not flag:
            continue
        poly = element_polygon(el)
        if poly is None or poly.is_empty:
            continue
        geom = shp_transform(to_grid, poly)
        for value in (EXCLUDED, PUBLIC):
            if flag & value:
                yield mapping(geom), value


def landuse_mask(reference_path, use_cache: bool = True, log=print):
    """(mask, info). mask is uint8 bit flags (1 excluded, 2 public) on the
    reference grid, or None when OpenStreetMap could not be reached."""
    return fetch_mask(reference_path, "osm_landuse", LANDUSE_QUERY, _landuse_shapes, "areas", use_cache, log)
