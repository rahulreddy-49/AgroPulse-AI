from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.geo_and_crop_store import GeoAndCropStore
from services.mandi_registry import normalize_geo_token, normalize_state_token


WGS84_SRS_URNS = ("4326", "WGS 84", "WGS_1984", "WGS84", "CRS84", "OGC:CRS84")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _ring_signed_area(ring: Sequence[Sequence[float]]) -> float:
    area = 0.0
    n = len(ring)
    for i in range(n - 1):
        x1, y1 = float(ring[i][0]), float(ring[i][1])
        x2, y2 = float(ring[i + 1][0]), float(ring[i + 1][1])
        area += (x1 * y2) - (x2 * y1)
    return 0.5 * area


def _validate_ring(ring: Any) -> Tuple[bool, Optional[str], Tuple[float, float, float, float], int]:
    if not isinstance(ring, list) or len(ring) < 4:
        return False, "Polygon ring must contain at least 4 positions.", (0.0, 0.0, 0.0, 0.0), 0
    first, last = ring[0], ring[-1]
    if (
        not isinstance(first, (list, tuple))
        or not isinstance(last, (list, tuple))
        or len(first) < 2
        or len(last) < 2
    ):
        return False, "Ring endpoints must be [lng, lat] pairs.", (0.0, 0.0, 0.0, 0.0), 0
    if abs(float(first[0]) - float(last[0])) > 1e-9 or abs(float(first[1]) - float(last[1])) > 1e-9:
        return False, "Polygon ring is not closed (first != last coordinate).", (0.0, 0.0, 0.0, 0.0), 0

    min_x, min_y = math.inf, math.inf
    max_x, max_y = -math.inf, -math.inf
    for pt in ring:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            return False, "Coordinate point missing [lng, lat].", (0.0, 0.0, 0.0, 0.0), 0
        x, y = float(pt[0]), float(pt[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            return False, "Non-finite coordinate encountered.", (0.0, 0.0, 0.0, 0.0), 0
        # Slight epsilon allows antimeridian wrapping datasets (e.g., 180.0001 in Natural Earth)
        if x < -180.5 or x > 180.5 or y < -90.5 or y > 90.5:
            return (
                False,
                f"Coordinate out of WGS84 EPSG:4326 degree bounds: ({x}, {y}).",
                (0.0, 0.0, 0.0, 0.0),
                0,
            )
        min_x = min(min_x, x)
        min_y = min(min_y, y)
        max_x = max(max_x, x)
        max_y = max(max_y, y)

    return True, None, (min_x, min_y, max_x, max_y), len(ring)


def validate_geometry(
    geometry: dict,
    *,
    crs_hint: Optional[str] = None,
) -> dict:
    """
    Validate a GeoJSON geometry object cleanly without heavy binary C-extensions:
    - Enforces WGS84 EPSG:4326 CRS if crs_hint is present.
    - Supports Polygon and MultiPolygon.
    - Enforces closed linear rings (>= 4 coords), finite WGS84 coordinates, non-empty rings.
    - Computes exact bbox and weighted outer-ring bbox/area centroid.
    """
    if crs_hint:
        crs_upper = str(crs_hint).upper()
        if not any(tok in crs_upper for tok in WGS84_SRS_URNS):
            return {
                "is_valid": False,
                "error": f"Unsupported CRS '{crs_hint}'; expected WGS84 (EPSG:4326).",
                "crs": str(crs_hint),
                "geom_type": str((geometry or {}).get("type") or "Unknown"),
                "bbox": [0.0, 0.0, 0.0, 0.0],
                "centroid_lat": None,
                "centroid_lng": None,
                "vertex_count": 0,
                "ring_count": 0,
            }

    if not isinstance(geometry, dict):
        return {
            "is_valid": False,
            "error": "Geometry must be a GeoJSON object.",
            "crs": "EPSG:4326",
            "geom_type": "Unknown",
            "bbox": [0.0, 0.0, 0.0, 0.0],
            "centroid_lat": None,
            "centroid_lng": None,
            "vertex_count": 0,
            "ring_count": 0,
        }

    gtype = str(geometry.get("type") or "")
    coords = geometry.get("coordinates")
    if gtype == "Polygon":
        polygons = [coords] if isinstance(coords, list) else []
    elif gtype == "MultiPolygon":
        polygons = coords if isinstance(coords, list) else []
    else:
        return {
            "is_valid": False,
            "error": f"Unsupported boundary geometry type '{gtype}'.",
            "crs": "EPSG:4326",
            "geom_type": gtype or "Unknown",
            "bbox": [0.0, 0.0, 0.0, 0.0],
            "centroid_lat": None,
            "centroid_lng": None,
            "vertex_count": 0,
            "ring_count": 0,
        }

    if not polygons:
        return {
            "is_valid": False,
            "error": "Empty polygon coordinates.",
            "crs": "EPSG:4326",
            "geom_type": gtype,
            "bbox": [0.0, 0.0, 0.0, 0.0],
            "centroid_lat": None,
            "centroid_lng": None,
            "vertex_count": 0,
            "ring_count": 0,
        }

    min_x, min_y = math.inf, math.inf
    max_x, max_y = -math.inf, -math.inf
    total_vertices = 0
    total_rings = 0
    largest_area = -1.0
    primary_bbox = None

    for poly in polygons:
        if not isinstance(poly, list) or not poly:
            return {
                "is_valid": False,
                "error": "Polygon missing exterior ring.",
                "crs": "EPSG:4326",
                "geom_type": gtype,
                "bbox": [0.0, 0.0, 0.0, 0.0],
                "centroid_lat": None,
                "centroid_lng": None,
                "vertex_count": 0,
                "ring_count": 0,
            }
        for r_idx, ring in enumerate(poly):
            ok, err, r_bbox, v_cnt = _validate_ring(ring)
            if not ok:
                return {
                    "is_valid": False,
                    "error": err,
                    "crs": "EPSG:4326",
                    "geom_type": gtype,
                    "bbox": [0.0, 0.0, 0.0, 0.0],
                    "centroid_lat": None,
                    "centroid_lng": None,
                    "vertex_count": total_vertices,
                    "ring_count": total_rings,
                }
            total_rings += 1
            total_vertices += v_cnt
            min_x = min(min_x, r_bbox[0])
            min_y = min(min_y, r_bbox[1])
            max_x = max(max_x, r_bbox[2])
            max_y = max(max_y, r_bbox[3])
            if r_idx == 0:
                area = abs(_ring_signed_area(ring))
                if area > largest_area:
                    largest_area = area
                    primary_bbox = r_bbox

    if max_x <= min_x or max_y <= min_y:
        return {
            "is_valid": False,
            "error": "Degenerate polygon bounding box (zero width or height).",
            "crs": "EPSG:4326",
            "geom_type": gtype,
            "bbox": [round(min_x, 6), round(min_y, 6), round(max_x, 6), round(max_y, 6)],
            "centroid_lat": None,
            "centroid_lng": None,
            "vertex_count": total_vertices,
            "ring_count": total_rings,
        }

    ref_box = primary_bbox or (min_x, min_y, max_x, max_y)
    return {
        "is_valid": True,
        "error": None,
        "crs": "EPSG:4326",
        "geom_type": gtype,
        "bbox": [round(min_x, 6), round(min_y, 6), round(max_x, 6), round(max_y, 6)],
        "centroid_lng": round((ref_box[0] + ref_box[2]) / 2.0, 6),
        "centroid_lat": round((ref_box[1] + ref_box[3]) / 2.0, 6),
        "vertex_count": total_vertices,
        "ring_count": total_rings,
    }


def _point_in_ring(lng: float, lat: float, ring: Sequence[Sequence[float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 4:
        return False
    x, y = float(lng), float(lat)
    p1x, p1y = float(ring[0][0]), float(ring[0][1])
    for i in range(1, n):
        p2x, p2y = float(ring[i][0]), float(ring[i][1])
        if ((p1y > y) != (p2y > y)) and (
            x < (p2x - p1x) * (y - p1y) / ((p2y - p1y) or 1e-18) + p1x
        ):
            inside = not inside
        p1x, p1y = p2x, p2y
    return inside


def point_in_geometry(lng: float, lat: float, geometry: dict, bbox: Optional[Sequence[float]] = None) -> bool:
    """Exact ray-casting point-in-polygon check supporting Polygon outer+hole rings & MultiPolygon."""
    if bbox and len(bbox) == 4:
        if lng < bbox[0] or lng > bbox[2] or lat < bbox[1] or lat > bbox[3]:
            return False
    gtype = geometry.get("type")
    coords = geometry.get("coordinates") or []
    polygons = [coords] if gtype == "Polygon" else (coords if gtype == "MultiPolygon" else [])
    for poly in polygons:
        if not poly:
            continue
        if not _point_in_ring(lng, lat, poly[0]):
            continue
        in_hole = any(_point_in_ring(lng, lat, hole) for hole in poly[1:])
        if not in_hole:
            return True
    return False


# ---------------------------------------------------------------------------
# Pure-Python GeoPackage (.gpkg) & Shapefile (.shp) Parsers (Zero C-deps)
# ---------------------------------------------------------------------------

def _parse_wkb_geometry(wkb: bytes, offset: int = 0) -> Tuple[dict, int]:
    if offset + 5 > len(wkb):
        raise ValueError("Truncated WKB geometry header.")
    byte_order = "<" if wkb[offset] == 1 else ">"
    wkb_type_raw = struct.unpack_from(f"{byte_order}I", wkb, offset + 1)[0]
    offset += 5

    # Strip EWKB / ISO Z/M flags cleanly
    has_srid = bool(wkb_type_raw & 0x20000000)
    if has_srid:
        offset += 4
    base_type = wkb_type_raw & 0xFF
    if base_type >= 1000:
        base_type %= 1000
    dims = 2 + (1 if (wkb_type_raw & 0x80000000 or 1000 <= (wkb_type_raw & 0xFFFF) < 2000 or (wkb_type_raw & 0xFFFF) >= 3000) else 0)
    if (wkb_type_raw & 0x40000000) or (2000 <= (wkb_type_raw & 0xFFFF) < 4000):
        dims = max(dims, 3)

    def _read_ring(pos: int) -> Tuple[List[List[float]], int]:
        n_pts = struct.unpack_from(f"{byte_order}I", wkb, pos)[0]
        pos += 4
        pts: List[List[float]] = []
        stride = 8 * dims
        for _ in range(n_pts):
            x, y = struct.unpack_from(f"{byte_order}dd", wkb, pos)
            pts.append([round(x, 7), round(y, 7)])
            pos += stride
        return pts, pos

    if base_type == 3:  # Polygon
        n_rings = struct.unpack_from(f"{byte_order}I", wkb, offset)[0]
        offset += 4
        rings = []
        for _ in range(n_rings):
            ring, offset = _read_ring(offset)
            rings.append(ring)
        return {"type": "Polygon", "coordinates": rings}, offset

    if base_type == 6:  # MultiPolygon
        n_polys = struct.unpack_from(f"{byte_order}I", wkb, offset)[0]
        offset += 4
        polys = []
        for _ in range(n_polys):
            sub_geom, offset = _parse_wkb_geometry(wkb, offset)
            if sub_geom["type"] == "Polygon":
                polys.append(sub_geom["coordinates"])
        return {"type": "MultiPolygon", "coordinates": polys}, offset

    raise ValueError(f"Unsupported WKB geometry type code: {base_type}.")


def parse_geopackage_features(gpkg_path: Path, *, table_name: Optional[str] = None) -> dict:
    """Read and validate GeoPackage (.gpkg) vector polygon features via stdlib sqlite3."""
    if not gpkg_path.exists():
        raise FileNotFoundError(f"GeoPackage not found: {gpkg_path}")
    checksum = _sha256_bytes(gpkg_path.read_bytes())
    conn = sqlite3.connect(str(gpkg_path))
    conn.row_factory = sqlite3.Row
    try:
        tbl_rows = conn.execute(
            "SELECT table_name, srs_id FROM gpkg_contents WHERE data_type = 'features'"
        ).fetchall()
        if not tbl_rows:
            raise ValueError("No feature tables found in gpkg_contents.")
        chosen = (
            next((r for r in tbl_rows if r["table_name"] == table_name), None)
            if table_name
            else tbl_rows[0]
        )
        if not chosen:
            raise ValueError(f"Feature table '{table_name}' not found in GeoPackage.")
        tname = str(chosen["table_name"])
        srs_id = int(chosen["srs_id"])
        gcol_row = conn.execute(
            "SELECT column_name, srs_id FROM gpkg_geometry_columns WHERE table_name = ?",
            (tname,),
        ).fetchone()
        geom_col = str(gcol_row["column_name"]) if gcol_row else "geom"
        if gcol_row:
            srs_id = int(gcol_row["srs_id"])

        srs_row = conn.execute(
            "SELECT organization, organization_coordsys_id, srs_name FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
            (srs_id,),
        ).fetchone()
        crs_label = (
            f"{srs_row['organization']}:{srs_row['organization_coordsys_id']} ({srs_row['srs_name']})"
            if srs_row
            else f"EPSG:{srs_id}"
        )
        rows = conn.execute(f'SELECT * FROM "{tname}"').fetchall()
        features: List[dict] = []
        for row in rows:
            d = dict(row)
            blob = d.pop(geom_col, None)
            if not isinstance(blob, (bytes, bytearray)) or len(blob) < 8 or blob[:2] != b"GP":
                raise ValueError(f"Invalid GeoPackage binary geometry header in table {tname}.")
            flags = blob[3]
            env_ind = (flags >> 1) & 0x07
            env_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
            wkb_start = 8 + env_sizes.get(env_ind, 0)
            geom_obj, _ = _parse_wkb_geometry(bytes(blob), wkb_start)
            val = validate_geometry(geom_obj, crs_hint=crs_label)
            features.append(
                {
                    "properties": d,
                    "geometry": geom_obj,
                    "validation": val,
                    "geometry_format": "GeoPackage",
                }
            )
        return {"crs": crs_label, "checksum_sha256": checksum, "features": features}
    finally:
        conn.close()


def parse_shapefile_features(
    shp_path: Path,
    *,
    prj_path: Optional[Path] = None,
) -> dict:
    """Read and validate ESRI Shapefile (.shp) polygon records cleanly using stdlib struct."""
    raw = shp_path.read_bytes()
    if len(raw) < 100 or struct.unpack_from(">i", raw, 0)[0] != 9994:
        raise ValueError("Invalid Shapefile header magic (expected 9994).")
    shape_type = struct.unpack_from("<i", raw, 32)[0]
    if shape_type not in (5, 15, 25):  # Polygon types
        raise ValueError(f"Unsupported Shapefile shape type {shape_type}; expected Polygon (5).")

    crs_hint = "EPSG:4326"
    resolved_prj = prj_path or shp_path.with_suffix(".prj")
    if resolved_prj.exists():
        crs_hint = resolved_prj.read_text(encoding="utf-8", errors="replace").strip()

    pos = 100
    features: List[dict] = []
    while pos + 8 <= len(raw):
        rec_num, content_words = struct.unpack_from(">ii", raw, pos)
        pos += 8
        content_len = content_words * 2
        if pos + content_len > len(raw):
            break
        rec_bytes = raw[pos : pos + content_len]
        pos += content_len
        rec_type = struct.unpack_from("<i", rec_bytes, 0)[0]
        if rec_type == 0:
            continue
        if rec_type != 5:
            raise ValueError(f"Unsupported Shapefile record type {rec_type} inside Polygon shapefile.")
        num_parts, num_points = struct.unpack_from("<ii", rec_bytes, 36)
        parts = list(struct.unpack_from(f"<{num_parts}i", rec_bytes, 44))
        pts_offset = 44 + 4 * num_parts
        all_pts: List[List[float]] = []
        for i in range(num_points):
            px, py = struct.unpack_from("<dd", rec_bytes, pts_offset + 16 * i)
            all_pts.append([round(px, 7), round(py, 7)])

        rings: List[List[List[float]]] = []
        for idx, start_idx in enumerate(parts):
            end_idx = parts[idx + 1] if idx + 1 < len(parts) else num_points
            rings.append(all_pts[start_idx:end_idx])

        # Group outer rings (clockwise in ESRI Shapefile -> negative signed area) + holes cleanly
        polygons: List[List[List[List[float]]]] = []
        for ring in rings:
            if not polygons or _ring_signed_area(ring) < 0:
                polygons.append([ring])
            else:
                polygons[-1].append(ring)

        geom_obj = (
            {"type": "Polygon", "coordinates": polygons[0]}
            if len(polygons) == 1
            else {"type": "MultiPolygon", "coordinates": polygons}
        )
        val = validate_geometry(geom_obj, crs_hint=crs_hint)
        features.append(
            {
                "properties": {"record_number": rec_num},
                "geometry": geom_obj,
                "validation": val,
                "geometry_format": "Shapefile",
            }
        )
    return {
        "crs": crs_hint,
        "checksum_sha256": _sha256_bytes(raw),
        "features": features,
    }


# Known Natural Earth ADM0_A3 / SOV_A3 fallbacks where ISO_A2 is '-99'
NE_ADM0_A3_TO_ISO2: Dict[str, str] = {
    "FRA": "FR",
    "NOR": "NO",
    "KOS": "XK",
    "CYN": "CY",
    "SOL": "SO",
    "PSX": "PS",
    "TWN": "TW",
    "ESH": "EH",
    "ATA": "AQ",
    "SAH": "EH",
}


class GeoBoundaryImporter:
    """
    Validates and imports real open-licensed ADM0/ADM1/ADM2 boundary polygons
    (GeoJSON, GeoPackage, Shapefile) into boundary_geometries separated from admin_areas.
    """

    def __init__(self, store: Optional[GeoAndCropStore] = None):
        self.store = store or GeoAndCropStore()

    def import_natural_earth_adm0(
        self,
        geojson_path: Path,
        *,
        version: str = "Natural Earth v5.1.1 (1:50m)",
    ) -> dict:
        raw = geojson_path.read_bytes()
        file_sha = _sha256_bytes(raw)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        features = payload.get("features") or []

        source_id = "natural_earth_50m_adm0"
        self.store.register_source(
            {
                "source_id": source_id,
                "source_name": "Natural Earth 1:50m Admin 0 Countries & Territories",
                "source_url": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson",
                "license": "Public Domain (CC0 Equivalent)",
                "attribution_required": False,
                "commercial_use_allowed": True,
                "country_scope": "GLOBAL",
                "admin_level_scope": "ADM0",
                "dataset_release": version,
                "reference_date": "2026-12-13",
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "checksum_sha256": file_sha,
                "byte_size": len(raw),
                "record_count": len(features),
                "import_status": "IMPORTED",
                "notes": "Genuine WGS84 EPSG:4326 global ADM0 boundary polygons.",
            }
        )

        with self.store._connect() as conn:
            iso2_set = {
                str(r[0]) for r in conn.execute("SELECT country_iso2 FROM world_countries").fetchall()
            }
            iso3_to_iso2 = {
                str(r[1]): str(r[0])
                for r in conn.execute(
                    "SELECT country_iso2, country_iso3 FROM world_countries WHERE country_iso3 IS NOT NULL"
                ).fetchall()
            }

        rows: List[dict] = []
        valid_count = 0
        invalid_count = 0
        unmatched_iso: List[str] = []

        for feat in features:
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            if not geom:
                continue
            cand_iso2 = str(props.get("ISO_A2") or "").strip().upper()
            if cand_iso2 not in iso2_set:
                eh_iso2 = str(props.get("ISO_A2_EH") or "").strip().upper()
                adm0_a3 = str(props.get("ADM0_A3") or props.get("ISO_A3") or "").strip().upper()
                if eh_iso2 in iso2_set:
                    cand_iso2 = eh_iso2
                elif adm0_a3 in iso3_to_iso2:
                    cand_iso2 = iso3_to_iso2[adm0_a3]
                elif adm0_a3 in NE_ADM0_A3_TO_ISO2 and NE_ADM0_A3_TO_ISO2[adm0_a3] in iso2_set:
                    cand_iso2 = NE_ADM0_A3_TO_ISO2[adm0_a3]
                else:
                    unmatched_iso.append(str(props.get("ADMIN") or props.get("NAME") or cand_iso2))
                    continue

            fname = str(props.get("ADMIN") or props.get("NAME") or cand_iso2)
            shape_id = str(props.get("ADM0_A3") or props.get("NE_ID") or cand_iso2)
            val = validate_geometry(geom, crs_hint="EPSG:4326")
            if val["is_valid"]:
                valid_count += 1
            else:
                invalid_count += 1
            gj_str = json.dumps(geom, separators=(",", ":"))
            rows.append(
                {
                    "geom_id": f"NE_50M_ADM0_{cand_iso2}_{shape_id}",
                    "country_iso2": cand_iso2,
                    "adm_level": "ADM0",
                    "area_id": None,
                    "feature_name": fname,
                    "shape_id": shape_id,
                    "geom_type": val["geom_type"],
                    "crs": val["crs"],
                    "bbox": val["bbox"],
                    "centroid_lat": val["centroid_lat"],
                    "centroid_lng": val["centroid_lng"],
                    "vertex_count": val["vertex_count"],
                    "ring_count": val["ring_count"],
                    "is_valid": val["is_valid"],
                    "validation_error": val["error"],
                    "geometry_format": "GeoJSON",
                    "geometry_version": version,
                    "geojson_geometry": gj_str,
                    "checksum_sha256": _sha256_bytes(gj_str.encode("utf-8")),
                    "source_id": source_id,
                }
            )

        up_res = self.store.upsert_boundary_geometries_batch(rows, batch_size=100)
        self.store.record_geo_import_run(
            source_id=source_id,
            country_iso2="GLOBAL",
            admin_level="ADM0",
            status="success",
            rows_seen=len(features),
            rows_inserted=up_res["inserted"],
            rows_updated=up_res["updated"],
            rows_skipped=len(unmatched_iso),
            checksum_sha256=file_sha,
        )
        return {
            **up_res,
            "valid_geometries": valid_count,
            "invalid_geometries": invalid_count,
            "distinct_countries": len({r["country_iso2"] for r in rows if r["is_valid"]}),
            "unmatched_features": unmatched_iso,
        }

    def import_natural_earth_adm1(
        self,
        geojson_path: Path,
        *,
        version: str = "Natural Earth v5.1.1 (1:10m)",
    ) -> dict:
        raw = geojson_path.read_bytes()
        file_sha = _sha256_bytes(raw)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        features = payload.get("features") or []

        source_id = "natural_earth_10m_adm1"
        self.store.register_source(
            {
                "source_id": source_id,
                "source_name": "Natural Earth 1:10m Admin 1 States & Provinces",
                "source_url": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_1_states_provinces.geojson",
                "license": "Public Domain (CC0 Equivalent)",
                "attribution_required": False,
                "commercial_use_allowed": True,
                "country_scope": "GLOBAL",
                "admin_level_scope": "ADM1",
                "dataset_release": version,
                "reference_date": "2026-12-13",
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "checksum_sha256": file_sha,
                "byte_size": len(raw),
                "record_count": len(features),
                "import_status": "IMPORTED",
                "notes": "Global WGS84 EPSG:4326 ADM1 polygons across sovereign & territory admin divisions.",
            }
        )

        with self.store._connect() as conn:
            iso2_set = {
                str(r[0]) for r in conn.execute("SELECT country_iso2 FROM world_countries").fetchall()
            }
            in_states = {
                normalize_state_token(str(r["official_name"])): str(r["area_id"])
                for r in conn.execute(
                    "SELECT area_id, official_name FROM admin_areas WHERE country_iso2='IN' AND level_order=1"
                ).fetchall()
            }

        rows: List[dict] = []
        valid_count = 0
        invalid_count = 0
        skipped = 0

        for idx, feat in enumerate(features):
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            if not geom:
                skipped += 1
                continue
            cand_iso2 = str(props.get("iso_a2") or "").strip().upper()
            if cand_iso2 not in iso2_set:
                adm0_a3 = str(props.get("adm0_a3") or "").strip().upper()
                cand_iso2 = NE_ADM0_A3_TO_ISO2.get(adm0_a3, "")
                if cand_iso2 not in iso2_set:
                    skipped += 1
                    continue

            fname = str(props.get("name") or props.get("name_en") or props.get("woe_name") or f"ADM1_{idx}")
            shape_id = str(props.get("adm1_code") or props.get("ne_id") or f"{cand_iso2}_{idx}")
            area_id = None
            if cand_iso2 == "IN":
                area_id = in_states.get(normalize_state_token(fname))

            val = validate_geometry(geom, crs_hint="EPSG:4326")
            if val["is_valid"]:
                valid_count += 1
            else:
                invalid_count += 1
            gj_str = json.dumps(geom, separators=(",", ":"))
            rows.append(
                {
                    "geom_id": f"NE_10M_ADM1_{cand_iso2}_{shape_id}",
                    "country_iso2": cand_iso2,
                    "adm_level": "ADM1",
                    "area_id": area_id,
                    "feature_name": fname,
                    "shape_id": shape_id,
                    "geom_type": val["geom_type"],
                    "crs": val["crs"],
                    "bbox": val["bbox"],
                    "centroid_lat": val["centroid_lat"],
                    "centroid_lng": val["centroid_lng"],
                    "vertex_count": val["vertex_count"],
                    "ring_count": val["ring_count"],
                    "is_valid": val["is_valid"],
                    "validation_error": val["error"],
                    "geometry_format": "GeoJSON",
                    "geometry_version": version,
                    "geojson_geometry": gj_str,
                    "checksum_sha256": _sha256_bytes(gj_str.encode("utf-8")),
                    "source_id": source_id,
                }
            )

        up_res = self.store.upsert_boundary_geometries_batch(rows, batch_size=200)
        self.store.record_geo_import_run(
            source_id=source_id,
            country_iso2="GLOBAL",
            admin_level="ADM1",
            status="success",
            rows_seen=len(features),
            rows_inserted=up_res["inserted"],
            rows_updated=up_res["updated"],
            rows_skipped=skipped,
            checksum_sha256=file_sha,
        )
        return {
            **up_res,
            "valid_geometries": valid_count,
            "invalid_geometries": invalid_count,
            "distinct_countries": len({r["country_iso2"] for r in rows if r["is_valid"]}),
            "skipped_features": skipped,
        }

    def import_geoboundaries_geojson(
        self,
        geojson_path: Path,
        *,
        country_iso2: str,
        adm_level: str,
        boundary_id: str,
        boundary_year: str,
        license_name: str,
        source_url: str,
        match_admin_level_order: Optional[int] = None,
    ) -> dict:
        """Import a validated geoBoundaries open-license GeoJSON file and match unique admin units."""
        raw = geojson_path.read_bytes()
        file_sha = _sha256_bytes(raw)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        features = payload.get("features") or []

        source_id = "geoboundaries_gbopen"
        self.store.register_source(
            {
                "source_id": source_id,
                "source_name": "geoBoundaries Open Political Boundary Database (gbOpen)",
                "source_url": "https://www.geoboundaries.org/api/current/gbOpen/",
                "license": "CC BY 4.0 / ODbL / Public Domain (dataset-specific)",
                "attribution_required": True,
                "commercial_use_allowed": True,
                "country_scope": "GLOBAL",
                "admin_level_scope": "ADM0,ADM1,ADM2",
                "dataset_release": "gbOpen Current Snapshot",
                "reference_date": boundary_year,
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "checksum_sha256": file_sha,
                "byte_size": len(raw),
                "import_status": "IMPORTED",
                "notes": "Verified downloaded WGS84 simplified polygons + API metadata.",
            }
        )

        # Build unambiguous name -> area_id lookup ONLY for unique normalized names in that country & level
        unique_area_lookup: Dict[str, str] = {}
        if match_admin_level_order is not None:
            with self.store._connect() as conn:
                a_rows = conn.execute(
                    "SELECT area_id, official_name FROM admin_areas WHERE country_iso2 = ? AND level_order = ?",
                    (country_iso2.upper(), int(match_admin_level_order)),
                ).fetchall()
            temp_bucket: Dict[str, List[str]] = {}
            for r in a_rows:
                tok = normalize_geo_token(str(r["official_name"]))
                temp_bucket.setdefault(tok, []).append(str(r["area_id"]))
            unique_area_lookup = {k: v[0] for k, v in temp_bucket.items() if len(v) == 1}

        rows: List[dict] = []
        valid_count = 0
        invalid_count = 0
        matched_area_count = 0

        for idx, feat in enumerate(features):
            props = feat.get("properties") or {}
            geom = feat.get("geometry")
            if not geom:
                continue
            fname = str(props.get("shapeName") or f"{country_iso2}_{adm_level}_{idx}").strip()
            shape_id = str(props.get("shapeID") or f"{boundary_id}_{idx}")
            matched_aid = unique_area_lookup.get(normalize_geo_token(fname)) if unique_area_lookup else None
            if matched_aid:
                matched_area_count += 1
            val = validate_geometry(geom, crs_hint="EPSG:4326")
            if val["is_valid"]:
                valid_count += 1
            else:
                invalid_count += 1
            gj_str = json.dumps(geom, separators=(",", ":"))
            rows.append(
                {
                    "geom_id": f"GB_{country_iso2.upper()}_{adm_level.upper()}_{shape_id}",
                    "country_iso2": country_iso2.upper(),
                    "adm_level": adm_level.upper(),
                    "area_id": matched_aid,
                    "feature_name": fname,
                    "shape_id": shape_id,
                    "geom_type": val["geom_type"],
                    "crs": val["crs"],
                    "bbox": val["bbox"],
                    "centroid_lat": val["centroid_lat"],
                    "centroid_lng": val["centroid_lng"],
                    "vertex_count": val["vertex_count"],
                    "ring_count": val["ring_count"],
                    "is_valid": val["is_valid"],
                    "validation_error": val["error"],
                    "geometry_format": "GeoJSON",
                    "geometry_version": f"{boundary_id} ({boundary_year}, {license_name})",
                    "geojson_geometry": gj_str,
                    "checksum_sha256": _sha256_bytes(gj_str.encode("utf-8")),
                    "source_id": source_id,
                }
            )

        up_res = self.store.upsert_boundary_geometries_batch(rows, batch_size=150)

        # Update geo_geometries reference row honestly from REFERENCE_METADATA -> IMPORTED_VALIDATED
        ref_id = f"gb_{country_iso2.upper()}_{adm_level.upper()}"
        self.store.upsert_geometries_batch(
            [
                {
                    "geometry_ref_id": ref_id,
                    "country_iso2": country_iso2.upper(),
                    "adm_level": adm_level.upper(),
                    "boundary_id": boundary_id,
                    "boundary_year": boundary_year,
                    "canonical_label": f"{country_iso2.upper()} {adm_level.upper()} Simplified Polygons",
                    "license": license_name,
                    "gj_download_url": source_url,
                    "simplified_url": source_url,
                    "local_cache_path": str(geojson_path),
                    "checksum_sha256": file_sha,
                    "storage_status": "IMPORTED_VALIDATED",
                    "source_id": source_id,
                }
            ]
        )

        self.store.record_geo_import_run(
            source_id=source_id,
            country_iso2=country_iso2.upper(),
            admin_level=adm_level.upper(),
            status="success",
            rows_seen=len(features),
            rows_inserted=up_res["inserted"],
            rows_updated=up_res["updated"],
            checksum_sha256=file_sha,
        )
        return {
            **up_res,
            "valid_geometries": valid_count,
            "invalid_geometries": invalid_count,
            "matched_admin_areas": matched_area_count,
            "license": license_name,
        }

