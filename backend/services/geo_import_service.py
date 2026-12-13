import csv
from datetime import datetime, timezone
import hashlib
import importlib.resources as importlib_resources
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.crop_discovery_service import CropDiscoveryService
from services.geo_and_crop_store import GeoAndCropStore
from services.global_geo_registry import (
    COUNTRY_ADMIN_LEVEL_SCHEMAS,
    DEFAULT_GLOBAL_ADMIN_SCHEMA,
)
from services.mandi_registry import (
    LOCATIONS_JSON_PATH,
    MandiRegistry,
    mandi_registry,
    normalize_district_token,
    normalize_geo_token,
    normalize_state_token,
)
from services.market_repository import MarketRepository


# Authoritative UN / ISO 3166-1 territory parent attribution for dependent/non-sovereign ISO codes.
# Derived strictly from ISO 3166 / GeoNames territory status; never fabricates sovereign claims.
DEPENDENT_TERRITORY_PARENTS: Dict[str, Tuple[str, str]] = {
    # British Overseas Territories & Crown Dependencies
    "AI": ("GB", "dependent_territory"),
    "BM": ("GB", "dependent_territory"),
    "FK": ("GB", "dependent_territory"),
    "GG": ("GB", "dependent_territory"),
    "GI": ("GB", "dependent_territory"),
    "GS": ("GB", "dependent_territory"),
    "IM": ("GB", "dependent_territory"),
    "IO": ("GB", "dependent_territory"),
    "JE": ("GB", "dependent_territory"),
    "KY": ("GB", "dependent_territory"),
    "MS": ("GB", "dependent_territory"),
    "PN": ("GB", "dependent_territory"),
    "SH": ("GB", "dependent_territory"),
    "TC": ("GB", "dependent_territory"),
    "VG": ("GB", "dependent_territory"),
    # US Insular Areas & Territories
    "AS": ("US", "dependent_territory"),
    "GU": ("US", "dependent_territory"),
    "MP": ("US", "dependent_territory"),
    "PR": ("US", "dependent_territory"),
    "UM": ("US", "dependent_territory"),
    "VI": ("US", "dependent_territory"),
    # French Overseas Departments / Collectivities / Territories
    "BL": ("FR", "dependent_territory"),
    "GF": ("FR", "dependent_territory"),
    "GP": ("FR", "dependent_territory"),
    "MF": ("FR", "dependent_territory"),
    "MQ": ("FR", "dependent_territory"),
    "NC": ("FR", "dependent_territory"),
    "PF": ("FR", "dependent_territory"),
    "PM": ("FR", "dependent_territory"),
    "RE": ("FR", "dependent_territory"),
    "TF": ("FR", "dependent_territory"),
    "WF": ("FR", "dependent_territory"),
    "YT": ("FR", "dependent_territory"),
    # Dutch Caribbean constituent countries & special municipalities
    "AW": ("NL", "dependent_territory"),
    "BQ": ("NL", "dependent_territory"),
    "CW": ("NL", "dependent_territory"),
    "SX": ("NL", "dependent_territory"),
    # Danish Realm autonomous territories
    "FO": ("DK", "dependent_territory"),
    "GL": ("DK", "dependent_territory"),
    # Norwegian dependent/special territories
    "BV": ("NO", "dependent_territory"),
    "SJ": ("NO", "dependent_territory"),
    # Australian external territories
    "CC": ("AU", "dependent_territory"),
    "CX": ("AU", "dependent_territory"),
    "HM": ("AU", "dependent_territory"),
    "NF": ("AU", "dependent_territory"),
    # New Zealand Realm associated/dependent territories
    "CK": ("NZ", "dependent_territory"),
    "NU": ("NZ", "dependent_territory"),
    "TK": ("NZ", "dependent_territory"),
    # Finnish autonomous region
    "AX": ("FI", "dependent_territory"),
    # Chinese Special Administrative Regions
    "HK": ("CN", "special_territory"),
    "MO": ("CN", "special_territory"),
    # Special / Disputed / Non-Self-Governing ISO / GeoNames entries
    "AQ": (None, "special_territory"),  # Antarctica Treaty System
    "EH": (None, "special_territory"),  # Western Sahara
    "PS": (None, "special_territory"),  # State of Palestine (UN Observer)
    "TW": (None, "special_territory"),  # Taiwan
    "XK": (None, "disputed_or_former"), # Kosovo (temporary user-assigned code)
    "AN": ("NL", "disputed_or_former"), # Former Netherlands Antilles
    "CS": (None, "disputed_or_former"), # Former Serbia and Montenegro
}


def _slug(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (val or "").strip().lower()).strip("_")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def parse_geonames_country_info(text: str) -> Dict[str, dict]:
    """Parse tab-separated GeoNames countryInfo.txt cleanly (CC BY 4.0)."""
    parsed: Dict[str, dict] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 17:
            continue
        iso2 = cols[0].strip().upper()
        if len(iso2) != 2:
            continue
        parsed[iso2] = {
            "country_iso2": iso2,
            "country_iso3": cols[1].strip().upper() or None,
            "numeric_code": cols[2].strip() or None,
            "fips": cols[3].strip() or None,
            "common_name": cols[4].strip(),
            "capital": cols[5].strip() or None,
            "continent": cols[8].strip() or None,
            "currency_code": cols[10].strip() or None,
            "geoname_id": cols[16].strip() or None,
        }
    return parsed


class GeoImportService:
    """
    Idempotent, transactional importer for global ISO countries/territories,
    country-specific administrative depth schemas, India official LGD administrative
    & electoral layers, geoBoundaries metadata references, and agricultural markets.
    """

    def __init__(
        self,
        *,
        store: Optional[GeoAndCropStore] = None,
        repository: Optional[MarketRepository] = None,
        mandis: Optional[MandiRegistry] = None,
    ):
        self.repository = repository or MarketRepository()
        self.store = store or GeoAndCropStore(db_path=self.repository.db_path)
        self.mandis = mandis or mandi_registry

    def import_admin_level_definitions(self) -> int:
        total = 0
        for iso2, spec in COUNTRY_ADMIN_LEVEL_SCHEMAS.items():
            total += self.store.upsert_admin_level_definitions(iso2, spec["levels"])
        total += self.store.upsert_admin_level_definitions("DEFAULT", DEFAULT_GLOBAL_ADMIN_SCHEMA)
        return total

    def import_world_countries(
        self,
        *,
        geonames_country_info_path: Optional[Path] = None,
    ) -> dict:
        tab_path = importlib_resources.files("tzdata").joinpath("zoneinfo/iso3166.tab")
        iana_raw = tab_path.read_text(encoding="utf-8")
        iana_rows: Dict[str, str] = {}
        for line in iana_raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "\t" not in line:
                continue
            code, name = line.split("\t", 1)
            code = code.strip().upper()
            if len(code) == 2 and name.strip():
                iana_rows[code] = name.strip()

        self.store.register_source(
            {
                "source_id": "iana_tzdata_iso3166",
                "source_name": "IANA TZ Database iso3166.tab",
                "source_url": "https://www.iana.org/time-zones",
                "license": "Public Domain (RFC 6557)",
                "attribution_required": False,
                "commercial_use_allowed": True,
                "country_scope": "GLOBAL",
                "admin_level_scope": "ADM0",
                "dataset_release": "tzdata python package",
                "checksum_sha256": hashlib.sha256(iana_raw.encode("utf-8")).hexdigest().upper(),
                "byte_size": len(iana_raw.encode("utf-8")),
                "record_count": len(iana_rows),
                "import_status": "IMPORTED",
                "notes": "Baseline 249 ISO 3166-1 alpha-2 country & territory codes.",
            }
        )

        gn_map: Dict[str, dict] = {}
        if geonames_country_info_path and geonames_country_info_path.exists():
            gn_text = geonames_country_info_path.read_text(encoding="utf-8", errors="replace")
            gn_map = parse_geonames_country_info(gn_text)
            self.store.register_source(
                {
                    "source_id": "geonames_country_info",
                    "source_name": "GeoNames countryInfo.txt",
                    "source_url": "https://download.geonames.org/export/dump/countryInfo.txt",
                    "license": "Creative Commons Attribution 4.0 (CC BY 4.0)",
                    "attribution_required": True,
                    "commercial_use_allowed": True,
                    "country_scope": "GLOBAL",
                    "admin_level_scope": "ADM0",
                    "dataset_release": "GeoNames live dump",
                    "downloaded_at": datetime.now(timezone.utc).isoformat(),
                    "checksum_sha256": _file_sha256(geonames_country_info_path),
                    "byte_size": geonames_country_info_path.stat().st_size,
                    "record_count": len(gn_map),
                    "import_status": "IMPORTED",
                    "notes": "Official ISO alpha-3, numeric code, capitals, currencies & GeoNames IDs.",
                }
            )

        all_codes = sorted(set(iana_rows.keys()) | set(gn_map.keys()))
        country_payloads: List[dict] = []
        for iso2 in all_codes:
            iana_name = iana_rows.get(iso2)
            gn = gn_map.get(iso2, {})
            parent_iso, sov_override = DEPENDENT_TERRITORY_PARENTS.get(iso2, (None, None))
            if sov_override:
                sov_class = sov_override
            elif iso2 in iana_rows:
                sov_class = "sovereign_state"
            else:
                sov_class = "disputed_or_former"

            official = iana_name or gn.get("common_name") or iso2
            common = gn.get("common_name") or official
            alt_names = list(dict.fromkeys(x for x in (official, common) if x))
            has_full_iso = bool(gn.get("country_iso3") and gn.get("numeric_code"))
            ver_status = (
                "VERIFIED"
                if (iso2 in iana_rows and has_full_iso)
                else ("PARTIALLY_VERIFIED" if iso2 in iana_rows or gn else "SOURCE_UNAVAILABLE")
            )
            country_payloads.append(
                {
                    "country_iso2": iso2,
                    "country_iso3": gn.get("country_iso3"),
                    "numeric_code": gn.get("numeric_code"),
                    "official_name": official,
                    "common_name": common,
                    "alt_names": alt_names,
                    "sovereignty_class": sov_class,
                    "parent_country_iso2": parent_iso,
                    "continent": gn.get("continent"),
                    "capital": gn.get("capital"),
                    "currency_code": gn.get("currency_code"),
                    "geoname_id": gn.get("geoname_id"),
                    "source_id": "geonames_country_info" if gn else "iana_tzdata_iso3166",
                    "verification_status": ver_status,
                }
            )

        counts = self.store.upsert_countries_batch(country_payloads)
        self.store.record_geo_import_run(
            source_id="geonames_country_info" if gn_map else "iana_tzdata_iso3166",
            country_iso2="GLOBAL",
            admin_level="ADM0",
            status="success",
            rows_seen=len(country_payloads),
            rows_inserted=counts["inserted"],
            rows_updated=counts["updated"],
        )
        return {**counts, "iana_count": len(iana_rows), "geonames_count": len(gn_map)}

    def import_geoboundaries_metadata(self, *, gb_adm1_json_path: Path) -> int:
        raw_text = gb_adm1_json_path.read_text(encoding="utf-8")
        arr = json.loads(raw_text)
        self.store.register_source(
            {
                "source_id": "geoboundaries_gbopen",
                "source_name": "geoBoundaries Open Political Boundary Database (gbOpen)",
                "source_url": "https://www.geoboundaries.org/api/current/gbOpen/ALL/ADM1/",
                "license": "Dataset-specific (CC BY 4.0 / CC BY 2.5 IN / ODbL 1.0)",
                "attribution_required": True,
                "commercial_use_allowed": True,
                "country_scope": "GLOBAL",
                "admin_level_scope": "ADM1",
                "dataset_release": "current gbOpen snapshot",
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "checksum_sha256": _file_sha256(gb_adm1_json_path),
                "byte_size": gb_adm1_json_path.stat().st_size,
                "record_count": len(arr) if isinstance(arr, list) else 0,
                "import_status": "IMPORTED_METADATA_ONLY",
                "notes": "Geometry references & licenses stored cleanly outside admin_areas without bulk MultiPolygon duplication.",
            }
        )
        # Map ISO3 -> ISO2 using loaded world_countries
        with self.store._connect() as conn:
            iso3_to_2 = {
                str(r["country_iso3"]).upper(): str(r["country_iso2"]).upper()
                for r in conn.execute("SELECT country_iso2, country_iso3 FROM world_countries WHERE country_iso3 IS NOT NULL").fetchall()
            }

        geom_rows: List[dict] = []
        for item in (arr if isinstance(arr, list) else []):
            iso3 = str(item.get("boundaryISO") or "").upper()
            iso2 = iso3_to_2.get(iso3, iso3[:2])
            adm = str(item.get("boundaryType") or "ADM1").upper()
            bid = str(item.get("boundaryID") or f"{iso3}_{adm}")
            yr = str(item.get("boundaryYearRepresented") or "")
            storage = "OUTDATED" if (iso3 == "IND" and yr and yr < "2019") else "REMOTE_REFERENCE_VERIFIED"
            geom_rows.append(
                {
                    "geometry_ref_id": f"gb_{iso2}_{adm}",
                    "country_iso2": iso2,
                    "adm_level": adm,
                    "boundary_id": bid,
                    "boundary_year": yr,
                    "canonical_label": str(item.get("boundaryCanonical") or ""),
                    "license": str(item.get("boundaryLicense") or "Verify release"),
                    "gj_download_url": str(item.get("gjDownloadURL") or ""),
                    "simplified_url": str(item.get("simplifiedGeometryGeoJSON") or ""),
                    "storage_status": storage,
                    "source_id": "geoboundaries_gbopen",
                }
            )
        inserted = self.store.upsert_geometries_batch(geom_rows)
        self.store.record_geo_import_run(
            source_id="geoboundaries_gbopen",
            country_iso2="GLOBAL",
            admin_level="ADM1",
            status="success",
            rows_seen=len(geom_rows),
            rows_inserted=inserted,
        )
        return inserted

    def import_india_lgd_csv_directory(
        self,
        *,
        csv_dir: Path,
        target_village_state_code: str = "36",  # Telangana priority for deep Village & GP graph
        release_tag: str = "08Dec2026",
    ) -> dict:
        """
        Transactional idempotent import of official India LGD CSV snapshots:
        - National: States/UTs, Districts, Subdistricts/Tehsils/Taluks/Mandals, CD Blocks,
          District Panchayats, Urban Local Bodies, Traditional/PESA/Autonomous Councils,
          Parliamentary Constituencies, Assembly Constituencies.
        - Telangana priority (State Code '36'): Villages, Gram Panchayats, Intermediate Panchayats,
          and many-to-many Village <-> GP & Village <-> Subdistrict relationships.
        """
        src_id = f"india_lgd_{release_tag.lower()}"
        self.store.register_source(
            {
                "source_id": src_id,
                "source_name": f"India Local Government Directory (LGD) Snapshot {release_tag}",
                "source_url": "https://lgdirectory.gov.in/ (parsed open mirror: ramSeraph/opendata lgd-latest)",
                "license": "Government Open Data License - India (GODL-India)",
                "attribution_required": True,
                "commercial_use_allowed": True,
                "country_scope": "IN",
                "admin_level_scope": "State/District/Subdistrict/Block/ULB/TraditionalLB + Telangana Villages/GPs + Electoral",
                "dataset_release": release_tag,
                "reference_date": "2026-12-08",
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "import_status": "IMPORTED",
                "notes": "Official LGD codes imported idempotently; national non-Telangana villages (~600k) deferred for on-demand batch import.",
            }
        )

        def _read_csv(filename: str) -> List[dict]:
            p = csv_dir / filename
            if not p.exists():
                return []
            with p.open("r", encoding="utf-8", errors="replace") as f:
                return list(csv.DictReader(f))

        all_areas: List[dict] = []
        all_rels: List[dict] = []
        stats: Dict[str, int] = {}

        # 1. States & UTs
        states_rows = _read_csv(f"states.{release_tag}.csv")
        for r in states_rows:
            scode = str(r.get("State Code") or "").strip()
            sname = " ".join(str(r.get("State Name (In English)") or "").split())
            if not scode or not sname:
                continue
            loc_name = " ".join(str(r.get("State Name (In Local)") or "").split())
            kind = "union_territory" if str(r.get("State or UT") or "").strip().upper() == "U" else "state"
            all_areas.append(
                {
                    "area_id": f"IN_LGD_ST_{scode}",
                    "country_iso2": "IN",
                    "level_order": 1,
                    "level_code": "state_ut",
                    "parent_area_id": None,
                    "official_name": sname,
                    "local_code": scode,
                    "census_2001_code": (r.get("Census 2001 Code") or "").strip() or None,
                    "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                    "alt_names": [loc_name] if loc_name and loc_name.lower() != sname.lower() else [],
                    "local_body_type": kind,
                    "boundary_version": f"LGD_v{r.get('State Version') or 1}",
                    "source_date": "2026-12-08",
                    "geometry_ref_id": "gb_IN_ADM1",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        stats["states_uts"] = len(states_rows)

        # 2. Districts
        dist_rows = _read_csv(f"districts.{release_tag}.csv")
        for r in dist_rows:
            scode = str(r.get("State Code") or "").strip()
            dcode = str(r.get("District Code") or "").strip()
            dname = " ".join(str(r.get("District Name(In English)") or "").split())
            if not dcode or not dname:
                continue
            all_areas.append(
                {
                    "area_id": f"IN_LGD_DT_{dcode}",
                    "country_iso2": "IN",
                    "level_order": 2,
                    "level_code": "district",
                    "parent_area_id": f"IN_LGD_ST_{scode}" if scode else None,
                    "official_name": dname,
                    "local_code": dcode,
                    "census_2001_code": (r.get("Census 2001 Code") or "").strip() or None,
                    "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                    "source_date": "2026-12-08",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        stats["districts"] = len(dist_rows)

        # 3. Subdistricts / Tehsils / Taluks / Mandals
        sub_rows = _read_csv(f"subdistricts.{release_tag}.csv")
        for r in sub_rows:
            dcode = str(r.get("District Code") or "").strip()
            sdcode = str(r.get("Sub-district Code") or "").strip()
            sdname = " ".join(str(r.get("Sub-district Name") or "").split())
            if not sdcode or not sdname:
                continue
            all_areas.append(
                {
                    "area_id": f"IN_LGD_SD_{sdcode}",
                    "country_iso2": "IN",
                    "level_order": 3,
                    "level_code": "subdistrict",
                    "parent_area_id": f"IN_LGD_DT_{dcode}" if dcode else None,
                    "official_name": sdname,
                    "local_code": sdcode,
                    "census_2001_code": (r.get("Census 2001 Code") or "").strip() or None,
                    "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                    "boundary_version": f"LGD_v{r.get('Sub-district Version') or 1}",
                    "source_date": "2026-12-08",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        stats["subdistricts"] = len(sub_rows)

        # 4. Development Blocks
        blk_rows = _read_csv(f"blocks.{release_tag}.csv")
        for r in blk_rows:
            dcode = str(r.get("District Code") or "").strip()
            bcode = str(r.get("Development Block Code") or "").strip()
            bname = " ".join(str(r.get("Development Block Name (In English)") or "").split())
            if not bcode or not bname:
                continue
            loc = " ".join(str(r.get("Development Block Name (In Local)") or "").split())
            all_areas.append(
                {
                    "area_id": f"IN_LGD_BLK_{bcode}",
                    "country_iso2": "IN",
                    "level_order": 4,
                    "level_code": "block",
                    "parent_area_id": f"IN_LGD_DT_{dcode}" if dcode else None,
                    "official_name": bname,
                    "local_code": bcode,
                    "alt_names": [loc] if loc and loc.lower() != bname.lower() else [],
                    "boundary_version": f"LGD_v{r.get('Development Block Version') or 1}",
                    "source_date": "2026-12-08",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        stats["blocks"] = len(blk_rows)

        # 5. District Panchayats, Urban Local Bodies, Traditional Local Bodies
        dp_rows = _read_csv(f"district_panchayats.{release_tag}.csv")
        for r in dp_rows:
            dcode = str(r.get("Disrict Code") or r.get("District Code") or "").strip()
            dpcode = str(r.get("District Panchayat Code") or "").strip()
            dpname = " ".join(str(r.get("District Panchayat") or "").split())
            if dpcode and dpname:
                all_areas.append(
                    {
                        "area_id": f"IN_LGD_DP_{dpcode}",
                        "country_iso2": "IN",
                        "level_order": 5,
                        "level_code": "district_panchayat",
                        "parent_area_id": f"IN_LGD_DT_{dcode}" if dcode else None,
                        "official_name": dpname,
                        "local_code": dpcode,
                        "local_body_type": "district_panchayat",
                        "source_date": "2026-12-08",
                        "source_id": src_id,
                        "verification_status": "VERIFIED",
                    }
                )
        stats["district_panchayats"] = len(dp_rows)

        ulb_rows = _read_csv(f"urban_local_bodies.{release_tag}.csv")
        for r in ulb_rows:
            scode = str(r.get("State Code") or "").strip()
            ucode = str(r.get("Local Body Code") or "").strip()
            uname = " ".join(str(r.get("Local Body Name (In English)") or "").split())
            if ucode and uname:
                all_areas.append(
                    {
                        "area_id": f"IN_LGD_ULB_{ucode}",
                        "country_iso2": "IN",
                        "level_order": 5,
                        "level_code": "urban_local_body",
                        "parent_area_id": f"IN_LGD_ST_{scode}" if scode else None,
                        "official_name": uname,
                        "local_code": ucode,
                        "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                        "local_body_type": f"ulb_type_{r.get('Localbody Type Code') or ''}".strip("_"),
                        "boundary_version": f"LGD_v{r.get('Local Body Version') or 1}",
                        "source_date": "2026-12-08",
                        "source_id": src_id,
                        "verification_status": "VERIFIED",
                    }
                )
        stats["urban_local_bodies"] = len(ulb_rows)

        tlb_rows = _read_csv(f"traditional_local_bodies.{release_tag}.csv")
        for r in tlb_rows:
            scode = str(r.get("State Code") or "").strip()
            tcode = str(r.get("Local Body Code") or "").strip()
            tname = " ".join(str(r.get("Local Body Name (In English)") or "").split())
            if tcode and tname:
                all_areas.append(
                    {
                        "area_id": f"IN_LGD_TLB_{tcode}",
                        "country_iso2": "IN",
                        "level_order": 5,
                        "level_code": "traditional_local_body",
                        "parent_area_id": f"IN_LGD_ST_{scode}" if scode else None,
                        "official_name": tname,
                        "local_code": tcode,
                        "local_body_type": str(r.get("Local Body Level") or "traditional_council"),
                        "source_date": "2026-12-08",
                        "source_id": src_id,
                        "verification_status": "VERIFIED",
                    }
                )
        stats["traditional_local_bodies"] = len(tlb_rows)

        # 6. Telangana Deep Village + PRI + Many-to-Many GP Relationships (bounded state_code=36)
        pri_p = csv_dir / f"pri_local_bodies.{release_tag}.csv"
        tg_pri_ids: set[str] = set()
        if pri_p.exists():
            tg_pri_cnt = 0
            with pri_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    if str(r.get("State Code") or "").strip() != target_village_state_code:
                        continue
                    lbcode = str(r.get("Localbody Code") or "").strip()
                    lbname = " ".join(str(r.get("Localbody Name (In English)") or "").split())
                    tname = str(r.get("Localbody Type Name") or "PRI Local Body").strip()
                    pcode = str(r.get("Parent Localbody Code") or "").strip()
                    if not lbcode or not lbname:
                        continue
                    aid = f"IN_LGD_PRI_{lbcode}"
                    tg_pri_ids.add(aid)
                    all_areas.append(
                        {
                            "area_id": aid,
                            "country_iso2": "IN",
                            "level_order": 5,
                            "level_code": "gram_panchayat" if "gram" in tname.lower() else "panchayat_body",
                            "parent_area_id": f"IN_LGD_PRI_{pcode}" if (pcode and pcode != "0") else f"IN_LGD_ST_{target_village_state_code}",
                            "official_name": lbname,
                            "local_code": lbcode,
                            "local_body_type": tname,
                            "boundary_version": f"LGD_v{r.get('Localbody Version') or 1}",
                            "source_date": "2026-12-08",
                            "source_id": src_id,
                            "verification_status": "VERIFIED",
                        }
                    )
                    tg_pri_cnt += 1
            stats["telangana_pri_local_bodies"] = tg_pri_cnt

        vil_p = csv_dir / f"villages.{release_tag}.csv"
        tg_vil_ids: set[str] = set()
        if vil_p.exists():
            tg_vil_cnt = 0
            with vil_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    if str(r.get("State Code") or "").strip() != target_village_state_code:
                        continue
                    vcode = str(r.get("Village Code") or "").strip()
                    vname = " ".join(str(r.get("Village Name (In English)") or "").split())
                    sdcode = str(r.get("Sub-District Code") or "").strip()
                    if not vcode or not vname:
                        continue
                    aid = f"IN_LGD_VIL_{vcode}"
                    tg_vil_ids.add(aid)
                    all_areas.append(
                        {
                            "area_id": aid,
                            "country_iso2": "IN",
                            "level_order": 5,
                            "level_code": "village",
                            "parent_area_id": f"IN_LGD_SD_{sdcode}" if sdcode else f"IN_LGD_ST_{target_village_state_code}",
                            "official_name": vname,
                            "local_code": vcode,
                            "census_2001_code": (r.get("Census 2001 Code") or "").strip() or None,
                            "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                            "local_body_type": str(r.get("Village Category") or r.get("Village Status") or ""),
                            "boundary_version": f"LGD_v{r.get('Village Version') or 1}",
                            "source_date": "2026-12-08",
                            "source_id": src_id,
                            "verification_status": "VERIFIED",
                        }
                    )
                    tg_vil_cnt += 1
            stats["telangana_villages"] = tg_vil_cnt

        gpm_p = csv_dir / f"gp_mapping.{release_tag}.csv"
        if gpm_p.exists():
            tg_rel_cnt = 0
            with gpm_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    if str(r.get("State Code") or "").strip() != target_village_state_code:
                        continue
                    vcode = str(r.get("Village Code") or "").strip()
                    lbcode = str(r.get("Local Body Code") or "").strip()
                    if not vcode or not lbcode:
                        continue
                    v_aid = f"IN_LGD_VIL_{vcode}"
                    p_aid = f"IN_LGD_PRI_{lbcode}"
                    if v_aid in tg_vil_ids and p_aid in tg_pri_ids:
                        all_rels.append(
                            {
                                "child_area_id": v_aid,
                                "parent_area_id": p_aid,
                                "relationship_type": "village_to_gram_panchayat",
                                "source_id": src_id,
                                "verification_status": "VERIFIED",
                            }
                        )
                        tg_rel_cnt += 1
            stats["telangana_village_gp_links"] = tg_rel_cnt

        up_res = self.store.upsert_admin_areas_batch(all_areas, relationships=all_rels, batch_size=2000)

        # 7. Separate Electoral Constituencies Layer (Parliament + Assembly)
        electoral_rows: List[dict] = []
        seen_elec: set[str] = set()
        for r in _read_csv(f"parliament_constituencies.{release_tag}.csv"):
            pcode = str(r.get("Parliament Constituency Code") or "").strip()
            pname = " ".join(str(r.get("Parliament Constituency Name") or "").split())
            scode = str(r.get("State Code") or "").strip()
            sname = " ".join(str(r.get("State Name") or "").split())
            if not pcode or not pname:
                continue
            cid = f"IN_PC_{scode}_{pcode}"
            if cid in seen_elec:
                continue
            seen_elec.add(cid)
            electoral_rows.append(
                {
                    "constituency_id": cid,
                    "country_iso2": "IN",
                    "state_name": sname,
                    "state_code": scode,
                    "constituency_type": "parliamentary",
                    "official_name": pname,
                    "official_code": pcode,
                    "official_authority": "Election Commission of India / LGD Registry",
                    "boundary_version": f"LGD_{release_tag}",
                    "effective_dates": "2026-12-08",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        pc_count = len(electoral_rows)

        for r in _read_csv(f"assembly_constituencies.{release_tag}.csv"):
            acode = str(r.get("Assembly Constituency Code") or "").strip()
            aname = " ".join(str(r.get("Assembly Constituency Name") or "").split())
            scode = str(r.get("State Code") or "").strip()
            sname = " ".join(str(r.get("State Name") or "").split())
            if not acode or not aname:
                continue
            cid = f"IN_AC_{scode}_{acode}"
            if cid in seen_elec:
                continue
            seen_elec.add(cid)
            electoral_rows.append(
                {
                    "constituency_id": cid,
                    "country_iso2": "IN",
                    "state_name": sname,
                    "state_code": scode,
                    "constituency_type": "assembly",
                    "official_name": aname,
                    "official_code": acode,
                    "official_authority": "Election Commission of India / LGD Registry",
                    "boundary_version": f"LGD_{release_tag}",
                    "effective_dates": "2026-12-08",
                    "source_id": src_id,
                    "verification_status": "VERIFIED",
                }
            )
        ac_count = len(electoral_rows) - pc_count
        elec_res = self.store.upsert_electoral_batch(electoral_rows)
        stats["parliament_constituencies"] = pc_count
        stats["assembly_constituencies"] = ac_count

        self.store.record_geo_import_run(
            source_id=src_id,
            country_iso2="IN",
            admin_level="ALL_LGD_AND_TG_DEEP",
            status="success",
            rows_seen=len(all_areas) + len(electoral_rows),
            rows_inserted=up_res["inserted"] + elec_res["inserted"],
            rows_updated=up_res["updated"] + elec_res["updated"],
        )
        return {
            "admin_import": up_res,
            "electoral_import": elec_res,
            "breakdown": stats,
        }

    def sync_international_seed_and_markets(self) -> dict:
        """
        Import non-India seeded administrative locations (PARTIALLY_VERIFIED) and
        connect ALL seeded + observed AGMARKNET markets cleanly into agricultural_markets.
        """
        wl = json.loads(LOCATIONS_JSON_PATH.read_text(encoding="utf-8"))
        self.store.register_source(
            {
                "source_id": "agropulse_world_locations_seed",
                "source_name": "AgroPulse-AI worldLocations.json",
                "source_url": "local://frontend/src/data/worldLocations.json",
                "license": "Internal Project Seed Data",
                "attribution_required": False,
                "commercial_use_allowed": True,
                "country_scope": "IN,US,BR,FR,AU,KE",
                "admin_level_scope": "Level 1..2 seed hubs",
                "import_status": "IMPORTED",
                "notes": "Seeded agricultural trading hubs; district centroids explicitly flagged.",
            }
        )
        self.store.register_source(
            {
                "source_id": "data_gov_in_agmarknet",
                "source_name": "data.gov.in AGMARKNET Daily & Historical Markets",
                "source_url": "https://api.data.gov.in/",
                "license": "Government Open Data License - India (GODL-India)",
                "attribution_required": True,
                "commercial_use_allowed": True,
                "country_scope": "IN",
                "admin_level_scope": "Mandis / APMCs linked to LGD Districts",
                "import_status": "IMPORTED",
                "notes": "Verified agricultural market yards with preserved raw AGMARKNET names and zero fabricated coords.",
            }
        )

        # 1. Seeded non-India admin units
        country_name_iso = {
            "United States": "US",
            "Brazil": "BR",
            "France": "FR",
            "Australia": "AU",
            "Kenya": "KE",
        }
        non_in_areas: List[dict] = []
        for c_obj in wl.get("countries", []):
            cname = str(c_obj.get("name") or "")
            iso2 = country_name_iso.get(cname)
            if not iso2:
                continue
            lvl1_code = COUNTRY_ADMIN_LEVEL_SCHEMAS[iso2]["levels"][0]["code"]
            lvl2_code = COUNTRY_ADMIN_LEVEL_SCHEMAS[iso2]["levels"][1]["code"]
            for st in c_obj.get("states", []):
                sname = str(st.get("name") or "").strip()
                s_id = f"{iso2}_SEED_L1_{_slug(sname)}"
                non_in_areas.append(
                    {
                        "area_id": s_id,
                        "country_iso2": iso2,
                        "level_order": 1,
                        "level_code": lvl1_code,
                        "parent_area_id": None,
                        "official_name": sname,
                        "source_id": "agropulse_world_locations_seed",
                        "verification_status": "PARTIALLY_VERIFIED",
                    }
                )
                for dist in st.get("districts", []):
                    dname = str(dist.get("name") or "").strip()
                    non_in_areas.append(
                        {
                            "area_id": f"{iso2}_SEED_L2_{_slug(sname)}_{_slug(dname)}",
                            "country_iso2": iso2,
                            "level_order": 2,
                            "level_code": lvl2_code,
                            "parent_area_id": s_id,
                            "official_name": dname,
                            "centroid_lat": float(dist["lat"]) if dist.get("lat") is not None else None,
                            "centroid_lng": float(dist["lng"]) if dist.get("lng") is not None else None,
                            "source_id": "agropulse_world_locations_seed",
                            "verification_status": "PARTIALLY_VERIFIED",
                        }
                    )
        seed_admin_res = self.store.upsert_admin_areas_batch(non_in_areas)

        # 2. Index LGD India states & districts for safe market -> admin_area linking
        with self.store._connect() as conn:
            in_states_rows = conn.execute(
                "SELECT area_id, official_name FROM admin_areas WHERE country_iso2='IN' AND level_order=1"
            ).fetchall()
            in_dist_rows = conn.execute(
                "SELECT area_id, parent_area_id, official_name FROM admin_areas WHERE country_iso2='IN' AND level_order=2"
            ).fetchall()
            obs_mkts = conn.execute(
                """
                SELECT
                    state,
                    district,
                    market,
                    canonical_market_id,
                    COUNT(*) AS obs_cnt
                FROM market_observations
                WHERE verification_status = 'verified_official'
                GROUP BY state, district, market
                """
            ).fetchall()

        state_norm_to_id = {
            normalize_state_token(str(r["official_name"])): str(r["area_id"])
            for r in in_states_rows
        }
        dist_lookup: Dict[Tuple[str, str], str] = {}
        for r in in_dist_rows:
            pid = str(r["parent_area_id"] or "")
            dnorm = normalize_geo_token(str(r["official_name"]))
            dist_lookup[(pid, dnorm)] = str(r["area_id"])

        def _find_in_admin_id(state_str: str, dist_str: str) -> Optional[str]:
            snorm = normalize_state_token(state_str)
            s_aid = state_norm_to_id.get(snorm)
            if not s_aid:
                return None
            dnorm = normalize_district_token(snorm, dist_str)
            return dist_lookup.get((s_aid, dnorm)) or s_aid

        obs_by_canon_id: Dict[str, int] = {}
        for r in obs_mkts:
            cmid = r["canonical_market_id"]
            if cmid:
                obs_by_canon_id[cmid] = obs_by_canon_id.get(cmid, 0) + int(r["obs_cnt"])

        # Build unified agricultural_markets payloads (seeded + observed AGMARKNET)
        market_payloads: Dict[str, dict] = {}
        for m in self.mandis.get_all_mandis():
            iso2 = "IN" if m.country == "India" else country_name_iso.get(m.country, "IN")
            obs_n = obs_by_canon_id.get(m.market_id, 0)
            adm_aid = (
                _find_in_admin_id(m.state, m.district)
                if iso2 == "IN"
                else f"{iso2}_SEED_L2_{_slug(m.state)}_{_slug(m.district)}"
            )
            market_payloads[m.market_id] = {
                "market_id": m.market_id,
                "country_iso2": iso2,
                "admin_area_id": adm_aid,
                "admin_level_1": m.state,
                "admin_level_2": m.district,
                "market_name": m.market_name,
                "market_type": "rythu_bazar" if "rythu" in m.market_name.lower() else "apmc_mandi",
                "aliases": list(m.aliases),
                "lat": m.lat,
                "lng": m.lng,
                "coordinate_granularity": m.coordinate_granularity,
                "is_seed": True,
                "agmarknet_verified": obs_n > 0,
                "observation_count": obs_n,
                "source_id": "agropulse_world_locations_seed",
                "verification_status": "VERIFIED" if obs_n > 0 else "PARTIALLY_VERIFIED",
            }

        for r in obs_mkts:
            st = str(r["state"])
            dist = str(r["district"])
            mkt = str(r["market"])
            cnt = int(r["obs_cnt"])
            cmid = r["canonical_market_id"]
            if cmid and cmid in market_payloads:
                continue
            obs_mid = f"IN_AGMARKNET_{_slug(st)}_{_slug(dist)}_{_slug(mkt)}"
            market_payloads[obs_mid] = {
                "market_id": obs_mid,
                "country_iso2": "IN",
                "admin_area_id": _find_in_admin_id(st, dist),
                "admin_level_1": st,
                "admin_level_2": dist,
                "market_name": mkt,
                "market_type": "apmc_mandi",
                "aliases": [mkt],
                "lat": None,  # Never invent coordinates
                "lng": None,
                "coordinate_granularity": "none",
                "is_seed": False,
                "agmarknet_verified": True,
                "observation_count": cnt,
                "source_id": "data_gov_in_agmarknet",
                "verification_status": "VERIFIED",
            }

        mkt_res = self.store.upsert_markets_batch(list(market_payloads.values()))
        return {"seed_non_india_admin": seed_admin_res, "markets_import": mkt_res}

    def import_india_lgd_multi_district_links(
        self,
        *,
        csv_dir: Path,
        release_tag: str = "08Dec2026",
    ) -> dict:
        """
        Capture secondary cross-district memberships for LGD Development Blocks and
        District Panchayats without creating duplicate area rows.
        """
        src_id = f"india_lgd_{release_tag.lower()}"
        rels: List[dict] = []

        blk_p = csv_dir / f"blocks.{release_tag}.csv"
        seen_primary_blk: Dict[str, str] = {}
        multi_blk = 0
        if blk_p.exists():
            with blk_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    dcode = str(r.get("District Code") or "").strip()
                    bcode = str(r.get("Development Block Code") or "").strip()
                    if not dcode or not bcode:
                        continue
                    if bcode not in seen_primary_blk:
                        seen_primary_blk[bcode] = dcode
                    elif seen_primary_blk[bcode] != dcode:
                        rels.append(
                            {
                                "child_area_id": f"IN_LGD_BLK_{bcode}",
                                "parent_area_id": f"IN_LGD_DT_{dcode}",
                                "relationship_type": "block_secondary_district",
                                "source_id": src_id,
                                "verification_status": "VERIFIED",
                            }
                        )
                        multi_blk += 1

        dp_p = csv_dir / f"district_panchayats.{release_tag}.csv"
        seen_primary_dp: Dict[str, str] = {}
        multi_dp = 0
        if dp_p.exists():
            with dp_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    dcode = str(r.get("Disrict Code") or r.get("District Code") or "").strip()
                    dpcode = str(r.get("District Panchayat Code") or "").strip()
                    if not dcode or not dpcode:
                        continue
                    if dpcode not in seen_primary_dp:
                        seen_primary_dp[dpcode] = dcode
                    elif seen_primary_dp[dpcode] != dcode:
                        rels.append(
                            {
                                "child_area_id": f"IN_LGD_DP_{dpcode}",
                                "parent_area_id": f"IN_LGD_DT_{dcode}",
                                "relationship_type": "dp_secondary_district",
                                "source_id": src_id,
                                "verification_status": "VERIFIED",
                            }
                        )
                        multi_dp += 1

        if rels:
            self.store.upsert_admin_areas_batch([], relationships=rels)
        return {"block_secondary_links": multi_blk, "dp_secondary_links": multi_dp}

    def import_india_ulb_wards_csv(
        self,
        *,
        csv_path: Path,
        release_tag: str = "08Dec2026",
        batch_size: int = 4000,
    ) -> dict:
        """Import official all-India LGD Urban Local Body Wards (level 6) linked to ULBs."""
        src_id = f"india_lgd_{release_tag.lower()}"
        if not csv_path.exists():
            return {"inserted": 0, "updated": 0, "wards_seen": 0}

        with self.store._connect() as conn:
            ulb_ids = {
                str(r[0])
                for r in conn.execute(
                    "SELECT area_id FROM admin_areas WHERE country_iso2='IN' AND level_code='urban_local_body'"
                ).fetchall()
            }

        ward_areas: List[dict] = []
        seen_ids: set[str] = set()
        skipped_missing_parent = 0
        with csv_path.open("r", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                wcode = str(r.get("Ward Code") or "").strip()
                wname = " ".join(str(r.get("Ward Name") or "").split())
                lcode = str(r.get("Local Body Code") or "").strip()
                scode = str(r.get("State Code") or "").strip()
                if not wcode or not wname:
                    continue
                aid = f"IN_LGD_WRD_{wcode}"
                if aid in seen_ids:
                    continue
                seen_ids.add(aid)
                ulb_aid = f"IN_LGD_ULB_{lcode}" if lcode else ""
                if ulb_aid and ulb_aid in ulb_ids:
                    parent_aid = ulb_aid
                elif scode:
                    parent_aid = f"IN_LGD_ST_{scode}"
                    skipped_missing_parent += 1
                else:
                    parent_aid = None
                    skipped_missing_parent += 1
                ward_num = " ".join(str(r.get("Ward Number") or "").split())
                ward_areas.append(
                    {
                        "area_id": aid,
                        "country_iso2": "IN",
                        "level_order": 6,
                        "level_code": "ward",
                        "parent_area_id": parent_aid,
                        "official_name": wname,
                        "local_code": wcode,
                        "alt_names": [f"Ward {ward_num}"] if ward_num else [],
                        "local_body_type": "ulb_ward",
                        "source_date": "2026-12-08",
                        "source_id": src_id,
                        "verification_status": "VERIFIED",
                    }
                )

        res = self.store.upsert_admin_areas_batch(ward_areas, batch_size=batch_size)
        self.store.record_geo_import_run(
            source_id=src_id,
            country_iso2="IN",
            admin_level="ULB_WARDS_ALL_INDIA",
            status="success",
            rows_seen=len(ward_areas),
            rows_inserted=res["inserted"],
            rows_updated=res["updated"],
            rows_skipped=skipped_missing_parent,
        )
        return {**res, "wards_seen": len(ward_areas), "fallback_state_parent": skipped_missing_parent}

    def import_india_states_villages_and_pri(
        self,
        *,
        csv_dir: Path,
        state_codes: Sequence[str],
        release_tag: str = "08Dec2026",
        batch_size: int = 4000,
    ) -> dict:
        """
        Bounded nationwide expansion beyond Telangana: imports official LGD PRI bodies,
        Gram Panchayats, Villages, and many-to-many Village <-> GP relationships for
        selected LGD state codes without overflowing memory or transaction size.
        """
        src_id = f"india_lgd_{release_tag.lower()}"
        target_set = {str(s).strip() for s in state_codes if str(s).strip()}
        if not target_set:
            return {"states": [], "pri_rows": 0, "village_rows": 0, "gp_links": 0}

        areas: List[dict] = []
        pri_ids: set[str] = set()
        pri_p = csv_dir / f"pri_local_bodies.{release_tag}.csv"
        pri_cnt = 0
        if pri_p.exists():
            with pri_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    sc = str(r.get("State Code") or "").strip()
                    if sc not in target_set:
                        continue
                    lbcode = str(r.get("Localbody Code") or "").strip()
                    lbname = " ".join(str(r.get("Localbody Name (In English)") or "").split())
                    tname = str(r.get("Localbody Type Name") or "PRI Local Body").strip()
                    pcode = str(r.get("Parent Localbody Code") or "").strip()
                    if not lbcode or not lbname:
                        continue
                    aid = f"IN_LGD_PRI_{lbcode}"
                    pri_ids.add(aid)
                    areas.append(
                        {
                            "area_id": aid,
                            "country_iso2": "IN",
                            "level_order": 5,
                            "level_code": "gram_panchayat" if "gram" in tname.lower() else "panchayat_body",
                            "parent_area_id": f"IN_LGD_PRI_{pcode}" if (pcode and pcode != "0") else f"IN_LGD_ST_{sc}",
                            "official_name": lbname,
                            "local_code": lbcode,
                            "local_body_type": tname,
                            "boundary_version": f"LGD_v{r.get('Localbody Version') or 1}",
                            "source_date": "2026-12-08",
                            "source_id": src_id,
                            "verification_status": "VERIFIED",
                        }
                    )
                    pri_cnt += 1

        vil_ids: set[str] = set()
        vil_p = csv_dir / f"villages.{release_tag}.csv"
        vil_cnt = 0
        if vil_p.exists():
            with vil_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    sc = str(r.get("State Code") or "").strip()
                    if sc not in target_set:
                        continue
                    vcode = str(r.get("Village Code") or "").strip()
                    vname = " ".join(str(r.get("Village Name (In English)") or "").split())
                    sdcode = str(r.get("Sub-District Code") or "").strip()
                    if not vcode or not vname:
                        continue
                    aid = f"IN_LGD_VIL_{vcode}"
                    vil_ids.add(aid)
                    areas.append(
                        {
                            "area_id": aid,
                            "country_iso2": "IN",
                            "level_order": 5,
                            "level_code": "village",
                            "parent_area_id": f"IN_LGD_SD_{sdcode}" if sdcode else f"IN_LGD_ST_{sc}",
                            "official_name": vname,
                            "local_code": vcode,
                            "census_2001_code": (r.get("Census 2001 Code") or "").strip() or None,
                            "census_2011_code": (r.get("Census 2011 Code") or "").strip() or None,
                            "local_body_type": str(r.get("Village Category") or r.get("Village Status") or ""),
                            "boundary_version": f"LGD_v{r.get('Village Version') or 1}",
                            "source_date": "2026-12-08",
                            "source_id": src_id,
                            "verification_status": "VERIFIED",
                        }
                    )
                    vil_cnt += 1

        rels: List[dict] = []
        gpm_p = csv_dir / f"gp_mapping.{release_tag}.csv"
        if gpm_p.exists():
            with gpm_p.open("r", encoding="utf-8", errors="replace") as f:
                for r in csv.DictReader(f):
                    sc = str(r.get("State Code") or "").strip()
                    if sc not in target_set:
                        continue
                    vcode = str(r.get("Village Code") or "").strip()
                    lbcode = str(r.get("Local Body Code") or "").strip()
                    if not vcode or not lbcode:
                        continue
                    v_aid = f"IN_LGD_VIL_{vcode}"
                    p_aid = f"IN_LGD_PRI_{lbcode}"
                    if v_aid in vil_ids and p_aid in pri_ids:
                        rels.append(
                            {
                                "child_area_id": v_aid,
                                "parent_area_id": p_aid,
                                "relationship_type": "village_to_gram_panchayat",
                                "source_id": src_id,
                                "verification_status": "VERIFIED",
                            }
                        )

        up_res = self.store.upsert_admin_areas_batch(areas, relationships=rels, batch_size=batch_size)
        self.store.record_geo_import_run(
            source_id=src_id,
            country_iso2="IN",
            admin_level=f"VILLAGES_PRI_{len(target_set)}_STATES",
            status="success",
            rows_seen=pri_cnt + vil_cnt,
            rows_inserted=up_res["inserted"],
            rows_updated=up_res["updated"],
        )
        return {
            "states": sorted(target_set),
            "pri_rows": pri_cnt,
            "village_rows": vil_cnt,
            "gp_links": len(rels),
            "admin_import": up_res,
        }

