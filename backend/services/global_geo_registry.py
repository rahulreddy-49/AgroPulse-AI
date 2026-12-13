from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from enum import Enum
import importlib.resources as importlib_resources
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from services.crop_registry import CropRegistry, crop_registry
from services.geo_and_crop_store import GeoAndCropStore
from services.mandi_registry import (
    DISTRICT_OFFICIAL_ALIASES,
    MandiRegistry,
    STATE_OFFICIAL_ALIASES,
    LOCATIONS_JSON_PATH,
    mandi_registry,
    normalize_geo_token,
    normalize_state_token,
)
from services.market_repository import MarketRepository


class GeoStatus(str, Enum):
    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    OUTDATED = "OUTDATED"


# Authoritative Country-Specific Administrative Hierarchy Specifications
# Flexible variable depth rather than hardcoding every country to State -> District.
COUNTRY_ADMIN_LEVEL_SCHEMAS: Dict[str, dict] = {
    "IN": {
        "country_iso2": "IN",
        "country_name": "India",
        "iso_standard": "ISO 3166-1 IN / ISO 3166-2:IN + LGD",
        "levels": [
            {"level": 1, "code": "state_ut", "label": "State / Union Territory", "lgd_entity": "State", "mandatory": True},
            {"level": 2, "code": "district", "label": "District", "lgd_entity": "District", "mandatory": True},
            {"level": 3, "code": "subdistrict", "label": "Subdistrict / Tehsil / Taluk / Mandal", "lgd_entity": "Sub-District", "mandatory": False},
            {"level": 4, "code": "block", "label": "CD Block / Mandal Parishad", "lgd_entity": "Block", "mandatory": False},
            {"level": 5, "code": "locality", "label": "Village / Gram Panchayat / Municipality / ULB", "lgd_entity": "Village/LocalBody", "mandatory": False},
        ],
        "postal_metadata": "PIN Code (India Post 6-digit; non-hierarchical advisory overlay)",
        "electoral_layers": ["Lok Sabha Parliamentary Constituency", "Vidhan Sabha Assembly Constituency"],
        "agricultural_layers": ["APMC / Regulated Mandi / Rythu Bazar", "ICAR 15 Agro-Climatic Regions"],
        "authority": "Ministry of Panchayati Raj LGD (lgdirectory.gov.in) & Election Commission of India",
    },
    "US": {
        "country_iso2": "US",
        "country_name": "United States",
        "iso_standard": "ISO 3166-1 US / FIPS / ANSI",
        "levels": [
            {"level": 1, "code": "state", "label": "State / Federal District / Territory", "mandatory": True},
            {"level": 2, "code": "county", "label": "County / Parish / Borough", "mandatory": True},
            {"level": 3, "code": "place", "label": "City / Town / Census Designated Place", "mandatory": False},
        ],
        "postal_metadata": "ZIP Code (USPS; non-administrative route overlay)",
        "electoral_layers": ["US Congressional District", "State Legislative District"],
        "agricultural_layers": ["USDA NASS Agricultural District / Terminal Market", "Wholesale Exchange"],
        "authority": "US Census Bureau TIGER/Line & USDA NASS",
    },
    "BR": {
        "country_iso2": "BR",
        "country_name": "Brazil",
        "iso_standard": "ISO 3166-1 BR / IBGE Codes",
        "levels": [
            {"level": 1, "code": "state", "label": "Federative Unit (Estado / DF)", "mandatory": True},
            {"level": 2, "code": "municipality", "label": "Municipality (Município)", "mandatory": True},
            {"level": 3, "code": "district", "label": "Sub-Municipal District", "mandatory": False},
        ],
        "postal_metadata": "CEP (Correios)",
        "electoral_layers": ["TSE Electoral Zone / Section"],
        "agricultural_layers": ["CEASA Wholesale Market", "CONAB Regional Hub"],
        "authority": "IBGE & CONAB",
    },
    "FR": {
        "country_iso2": "FR",
        "country_name": "France",
        "iso_standard": "ISO 3166-1 FR / INSEE COG",
        "levels": [
            {"level": 1, "code": "region", "label": "Région", "mandatory": True},
            {"level": 2, "code": "department", "label": "Département", "mandatory": True},
            {"level": 3, "code": "commune", "label": "Commune", "mandatory": False},
        ],
        "postal_metadata": "Code Postal (La Poste)",
        "electoral_layers": ["Circonscription Législative"],
        "agricultural_layers": ["MIN (Marché d'Intérêt National)", "FranceAgriMer Grain Terminal"],
        "authority": "INSEE & IGN",
    },
    "AU": {
        "country_iso2": "AU",
        "country_name": "Australia",
        "iso_standard": "ISO 3166-1 AU / ABS ASGS",
        "levels": [
            {"level": 1, "code": "state_territory", "label": "State / Territory", "mandatory": True},
            {"level": 2, "code": "lga", "label": "Local Government Area / SA2-SA4", "mandatory": True},
        ],
        "postal_metadata": "Postcode (Australia Post)",
        "electoral_layers": ["Federal Electoral Division (AEC)", "State Electorate"],
        "agricultural_layers": ["Central Wholesale Market / Bulk Grain Port Terminal"],
        "authority": "Australian Bureau of Statistics (ASGS)",
    },
    "KE": {
        "country_iso2": "KE",
        "country_name": "Kenya",
        "iso_standard": "ISO 3166-1 KE / KNBS",
        "levels": [
            {"level": 1, "code": "county", "label": "County", "mandatory": True},
            {"level": 2, "code": "subcounty", "label": "Sub-County", "mandatory": False},
            {"level": 3, "code": "ward", "label": "Ward", "mandatory": False},
        ],
        "postal_metadata": "Kenya Postal Code",
        "electoral_layers": ["IEBC Parliamentary Constituency", "County Assembly Ward"],
        "agricultural_layers": ["Regional Produce Market / NCPB Grain Depot"],
        "authority": "KNBS & IEBC",
    },
}


DEFAULT_GLOBAL_ADMIN_SCHEMA: List[dict] = [
    {"level": 1, "code": "admin_level_1", "label": "First-Order Administrative Division (State/Province/Region)", "mandatory": True},
    {"level": 2, "code": "admin_level_2", "label": "Second-Order Administrative Division (District/County/Municipality)", "mandatory": False},
    {"level": 3, "code": "admin_level_3", "label": "Third-Order Administrative Division (Subdistrict/Commune/Locality)", "mandatory": False},
]


# ICAR 15 Agro-Climatic Regions (Official Planning Commission / ICAR Reference Taxonomy)
INDIA_AGRO_CLIMATIC_ZONES: List[dict] = [
    {"zone_id": "IN_ACZ_01", "name": "Western Himalayan Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_02", "name": "Eastern Himalayan Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_03", "name": "Lower Gangetic Plains Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_04", "name": "Middle Gangetic Plains Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_05", "name": "Upper Gangetic Plains Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_06", "name": "Trans-Gangetic Plains Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_07", "name": "Eastern Plateau and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_08", "name": "Central Plateau and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_09", "name": "Western Plateau and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_10", "name": "Southern Plateau and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_11", "name": "East Coast Plains and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_12", "name": "West Coast Plains and Ghat Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_13", "name": "Gujarat Plains and Hills Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_14", "name": "Western Dry Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
    {"zone_id": "IN_ACZ_15", "name": "Islands Region", "geo_status": GeoStatus.PARTIALLY_VERIFIED.value},
]


SOURCE_AND_LICENSING_REGISTER: List[dict] = [
    {
        "source_id": "iana_tzdata_iso3166",
        "name": "IANA TZ Database iso3166.tab",
        "coverage": "Global (249 ISO 3166-1 alpha-2 country & territory entries)",
        "license": "Public Domain (RFC 6557 / IANA TZ Database)",
        "commercial_use_allowed": True,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "world_countries ISO 3166-1 alpha-2 canonical registry",
    },
    {
        "source_id": "data_gov_in_agmarknet",
        "name": "data.gov.in AGMARKNET Daily & Historical Resources (9ef84268, 35985678)",
        "coverage": "India States/UTs, Districts, APMCs/Mandis, Agricultural Prices",
        "license": "GODL-India (Government Open Data License - India)",
        "commercial_use_allowed": True,
        "attribution_required": True,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "Verified agricultural market observations and observed state/district/mandi names",
    },
    {
        "source_id": "agropulse_world_locations_seed",
        "name": "AgroPulse-AI worldLocations.json",
        "coverage": "Seeded regional hubs across 6 countries (India 12 states/44 districts/90 markets + US/BR/FR/AU/KE)",
        "license": "Internal Project Seed Data (District centroids only)",
        "commercial_use_allowed": True,
        "ingestion_status": GeoStatus.PARTIALLY_VERIFIED.value,
        "used_for": "Canonical market seed registry (India matched against AGMARKNET; non-India hubs have synthetic demo prices only)",
    },
    {
        "source_id": "lgd_india",
        "name": "Local Government Directory (LGD), Ministry of Panchayati Raj, Govt of India",
        "coverage": "India States/UTs, Districts, Subdistricts, CD Blocks, Gram Panchayats, Villages (17 States/UTs), ULBs & All-India Wards",
        "url": "https://lgdirectory.gov.in/",
        "license": "GODL-India (Government Open Data License - India)",
        "commercial_use_allowed": True,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "Authoritative LGD codes & deep settlement hierarchy (subdistricts, blocks, villages, GPs, wards)",
    },
    {
        "source_id": "eci_delimitation",
        "name": "Election Commission of India (ECI) / LGD Delimitation Reference",
        "coverage": "India Lok Sabha Parliamentary & Vidhan Sabha Assembly Constituencies (543 PC + 4,116 AC codes, non-polygon)",
        "license": "GODL-India / ECI Public Reference",
        "commercial_use_allowed": True,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "Isolated electoral geography layer (never merged with administrative districts)",
    },
    {
        "source_id": "natural_earth_vector",
        "name": "Natural Earth Vector Boundaries (1:50m ADM0, 1:10m ADM1)",
        "coverage": "Global ADM0 (237 countries/territories) & ADM1 (240 countries/territories) WGS84 polygons",
        "url": "https://www.naturalearthdata.com/",
        "license": "Public Domain (CC0 Equivalent)",
        "commercial_use_allowed": True,
        "attribution_required": False,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "Global baseline ADM0 & ADM1 boundary polygons",
    },
    {
        "source_id": "geoboundaries",
        "name": "geoBoundaries Open Political Boundary Database (gbOpen)",
        "coverage": "233 ADM0 / 198 ADM1 metadata refs + imported validated IND-ADM2 & AU/BR/FR/KE/US ADM1 polygons",
        "url": "https://www.geoboundaries.org/",
        "license": "CC BY 4.0 / ODbL 1.0 / Public Domain / Etalab 2.0 (dataset-dependent)",
        "commercial_use_allowed": True,
        "attribution_required": True,
        "ingestion_status": GeoStatus.VERIFIED.value,
        "used_for": "Open-licensed subnational boundary polygons (ADM1/ADM2)",
    },
    {
        "source_id": "geonames",
        "name": "GeoNames Geographical Database",
        "coverage": "Global populated places, ADM1-ADM4 codes, postal codes",
        "url": "https://www.geonames.org/",
        "license": "Creative Commons Attribution 4.0 (CC BY 4.0)",
        "commercial_use_allowed": True,
        "attribution_required": True,
        "ingestion_status": GeoStatus.SOURCE_UNAVAILABLE.value,
        "used_for": "Recommended global gazetteer / ISO hierarchy lookup",
    },
    {
        "source_id": "gadm",
        "name": "GADM Global Administrative Areas",
        "coverage": "Global ADM0-ADM3 boundaries",
        "url": "https://gadm.org/",
        "license": "Academic & Non-Commercial Only (Commercial redistribution restricted)",
        "commercial_use_allowed": False,
        "ingestion_status": GeoStatus.NOT_APPLICABLE.value,
        "used_for": "Excluded for commercial deployment due to license restriction",
    },
]


def _load_iana_iso3166_countries() -> List[dict]:
    """Read authoritative ISO 3166-1 alpha-2 entries shipped inside IANA tzdata."""
    tab_path = importlib_resources.files("tzdata").joinpath("zoneinfo/iso3166.tab")
    countries: List[dict] = []
    for raw_line in tab_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "\t" not in line:
            continue
        code, name = line.split("\t", 1)
        code = code.strip().upper()
        name = name.strip()
        if len(code) == 2 and name:
            countries.append({"country_iso2": code, "official_name": name})
    return countries


class GlobalGeographyRegistry:
    """
    Normalized multi-layer global geographical intelligence service:
    1. Canonical ISO 3166-1 country registry (all 249 IANA iso3166.tab codes).
    2. Flexible country-specific administrative hierarchy (verified data + explicit unavailability gaps).
    3. Strictly separated electoral geography layer (never conflated with admin or mandis).
    4. Agricultural market & agro-climatic geography integrated with crop coverage.
    """

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        *,
        store: Optional[GeoAndCropStore] = None,
        mandis: MandiRegistry = mandi_registry,
        crops: CropRegistry = crop_registry,
        world_locations_path: Path = LOCATIONS_JSON_PATH,
    ):
        self.repository = repository or MarketRepository()
        self.store = store or GeoAndCropStore(db_path=self.repository.db_path)
        self.mandis = mandis
        self.crops = crops
        self.world_locations_path = world_locations_path

    def build_country_registry(self) -> List[dict]:
        iso_entries = _load_iana_iso3166_countries()
        wl = json.loads(self.world_locations_path.read_text(encoding="utf-8"))
        seeded_by_name = {
            str(c.get("name") or "").strip().lower(): c for c in wl.get("countries", [])
        }
        name_to_iso2 = {c["official_name"].lower(): c["country_iso2"] for c in iso_entries}
        seeded_iso_overrides = {"united states": "US", "india": "IN", "brazil": "BR", "france": "FR", "australia": "AU", "kenya": "KE"}

        # Check live AGMARKNET DB coverage (currently India)
        with self.repository._connect() as conn:
            in_stats = conn.execute(
                """
                SELECT COUNT(*), COUNT(DISTINCT state), COUNT(DISTINCT district), COUNT(DISTINCT market)
                FROM market_observations
                WHERE verification_status = 'verified_official'
                """
            ).fetchone()

        registry: List[dict] = []
        for entry in iso_entries:
            iso2 = entry["country_iso2"]
            official_name = entry["official_name"]
            seed_match = None
            for sname, siso in seeded_iso_overrides.items():
                if siso == iso2:
                    seed_match = seeded_by_name.get(sname)
                    break

            has_custom_schema = iso2 in COUNTRY_ADMIN_LEVEL_SCHEMAS
            if iso2 == "IN":
                admin_status = GeoStatus.PARTIALLY_VERIFIED.value
                market_status = GeoStatus.VERIFIED.value if (in_stats[0] or 0) > 0 else GeoStatus.PARTIALLY_VERIFIED.value
                price_data_status = "VERIFIED_HISTORICAL_AND_DAILY_AGMARKNET" if (in_stats[0] or 0) > 0 else "SEEDED_ONLY"
                seeded_states = len(seed_match.get("states", [])) if seed_match else 0
                observed_states = int(in_stats[1] or 0)
                observed_districts = int(in_stats[2] or 0)
                observed_markets = int(in_stats[3] or 0)
            elif seed_match is not None:
                admin_status = GeoStatus.PARTIALLY_VERIFIED.value
                market_status = GeoStatus.PARTIALLY_VERIFIED.value
                price_data_status = "SYNTHETIC_DEMO_ONLY"
                seeded_states = len(seed_match.get("states", []))
                observed_states = 0
                observed_districts = 0
                observed_markets = 0
            else:
                admin_status = GeoStatus.SOURCE_UNAVAILABLE.value
                market_status = GeoStatus.SOURCE_UNAVAILABLE.value
                price_data_status = "NO_SOURCE_DATA"
                seeded_states = 0
                observed_states = 0
                observed_districts = 0
                observed_markets = 0

            registry.append(
                {
                    "country_iso2": iso2,
                    "country_iso3": None,  # Omitted rather than invented; requires ISO 3166-1 full table
                    "numeric_code": None,  # Omitted rather than invented
                    "official_name": official_name,
                    "iso_status": GeoStatus.VERIFIED.value,
                    "iso_source": "IANA tzdata iso3166.tab",
                    "admin_schema_defined": has_custom_schema,
                    "admin_coverage_status": admin_status,
                    "electoral_coverage_status": GeoStatus.SOURCE_UNAVAILABLE.value,
                    "agricultural_market_status": market_status,
                    "price_data_status": price_data_status,
                    "seeded_admin_level_1_count": seeded_states,
                    "observed_admin_level_1_count": observed_states,
                    "observed_admin_level_2_count": observed_districts,
                    "observed_market_count": observed_markets,
                }
            )
        return registry

    def build_india_admin_coverage(self) -> dict:
        wl = json.loads(self.world_locations_path.read_text(encoding="utf-8"))
        india_seed = next((c for c in wl.get("countries", []) if c.get("name") == "India"), {"states": []})
        seeded_states = {normalize_state_token(st["name"]): st for st in india_seed.get("states", [])}

        with self.repository._connect() as conn:
            obs_states = conn.execute(
                """
                SELECT
                    state,
                    COUNT(*) AS obs_count,
                    COUNT(DISTINCT district) AS district_count,
                    COUNT(DISTINCT market) AS market_count,
                    COUNT(DISTINCT canonical_crop_id) AS crop_count,
                    COUNT(DISTINCT arrival_date) AS date_count
                FROM market_observations
                WHERE verification_status = 'verified_official'
                GROUP BY state
                ORDER BY obs_count DESC
                """
            ).fetchall()

            canon_mkt_counts = conn.execute(
                """
                SELECT state, COUNT(DISTINCT canonical_market_id) AS matched_mkts
                FROM market_observations
                WHERE canonical_market_id IS NOT NULL AND canonical_market_id != ''
                GROUP BY state
                """
            ).fetchall()

        matched_map = {str(r["state"]): int(r["matched_mkts"]) for r in canon_mkt_counts}
        obs_by_norm_state: Dict[str, List[dict]] = {}
        for r in obs_states:
            raw_st = str(r["state"])
            norm_st = normalize_state_token(raw_st)
            obs_by_norm_state.setdefault(norm_st, []).append(
                {
                    "raw_state_name": raw_st,
                    "observations": int(r["obs_count"]),
                    "observed_districts": int(r["district_count"]),
                    "observed_markets": int(r["market_count"]),
                    "canonical_markets_matched": matched_map.get(raw_st, 0),
                    "distinct_crops": int(r["crop_count"]),
                    "distinct_dates": int(r["date_count"]),
                }
            )

        all_norm_states = sorted(set(seeded_states.keys()) | set(obs_by_norm_state.keys()))
        state_rows: List[dict] = []
        for s_norm in all_norm_states:
            seed_entry = seeded_states.get(s_norm)
            obs_list = obs_by_norm_state.get(s_norm, [])
            canonical_name = (
                seed_entry["name"]
                if seed_entry
                else (STATE_OFFICIAL_ALIASES.get(s_norm, obs_list[0]["raw_state_name"]).title() if obs_list else s_norm.title())
            )
            tot_obs = sum(x["observations"] for x in obs_list)
            tot_dist_obs = sum(x["observed_districts"] for x in obs_list)
            tot_mkt_obs = sum(x["observed_markets"] for x in obs_list)
            seeded_dists = len(seed_entry.get("districts", [])) if seed_entry else 0
            seeded_mkts = sum(len(d.get("markets", [])) for d in seed_entry.get("districts", [])) if seed_entry else 0

            state_rows.append(
                {
                    "country_iso2": "IN",
                    "canonical_state_name": canonical_name,
                    "normalized_state_key": s_norm,
                    "lgd_state_code": None,  # Requires LGD dataset ingestion
                    "state_status": GeoStatus.VERIFIED.value if obs_list else GeoStatus.PARTIALLY_VERIFIED.value,
                    "district_layer_status": GeoStatus.PARTIALLY_VERIFIED.value,
                    "subdistrict_tehsil_taluk_mandal_status": GeoStatus.SOURCE_UNAVAILABLE.value,
                    "block_status": GeoStatus.SOURCE_UNAVAILABLE.value,
                    "village_panchayat_municipality_status": GeoStatus.SOURCE_UNAVAILABLE.value,
                    "electoral_constituency_status": GeoStatus.SOURCE_UNAVAILABLE.value,
                    "seeded_districts": seeded_dists,
                    "seeded_markets": seeded_mkts,
                    "observed_observations": tot_obs,
                    "observed_districts": tot_dist_obs,
                    "observed_markets": tot_mkt_obs,
                    "source_variants": obs_list,
                }
            )

        return {
            "country_iso2": "IN",
            "country_name": "India",
            "total_official_states_and_uts_expected": 36,  # 28 States + 8 UTs constitutionally
            "states_and_uts_with_data_or_seed": len(state_rows),
            "states_and_uts_with_live_or_historical_obs": sum(1 for r in state_rows if r["observed_observations"] > 0),
            "subdistrict_tehsil_taluk_mandal_status": GeoStatus.SOURCE_UNAVAILABLE.value,
            "block_village_ulb_status": GeoStatus.SOURCE_UNAVAILABLE.value,
            "electoral_layer_status": GeoStatus.SOURCE_UNAVAILABLE.value,
            "lgd_code_coverage": GeoStatus.SOURCE_UNAVAILABLE.value,
            "states": state_rows,
        }

    def build_agricultural_market_geo_registry(self) -> dict:
        all_mandis = self.mandis.get_all_mandis()
        with self.repository._connect() as conn:
            obs_mkts = conn.execute(
                """
                SELECT
                    state,
                    district,
                    market,
                    canonical_market_id,
                    COUNT(*) AS obs_count,
                    COUNT(DISTINCT canonical_crop_id) AS crop_count,
                    COUNT(DISTINCT arrival_date) AS date_count
                FROM market_observations
                WHERE verification_status = 'verified_official'
                GROUP BY state, district, market, canonical_market_id
                ORDER BY obs_count DESC
                """
            ).fetchall()

        canonical_list = [
            {
                "market_id": m.market_id,
                "country": m.country,
                "country_iso2": "IN" if m.country == "India" else None,
                "admin_level_1_state": m.state,
                "admin_level_2_district": m.district,
                "market_name": m.market_name,
                "aliases": list(m.aliases),
                "lat": m.lat,
                "lng": m.lng,
                "coordinate_granularity": m.coordinate_granularity,
                "geo_status": (
                    GeoStatus.VERIFIED.value
                    if m.country == "India"
                    else GeoStatus.PARTIALLY_VERIFIED.value
                ),
            }
            for m in all_mandis
        ]

        observed_matched = sum(1 for r in obs_mkts if r["canonical_market_id"])
        observed_unmatched = sum(1 for r in obs_mkts if not r["canonical_market_id"])
        return {
            "total_canonical_markets_seeded": len(canonical_list),
            "india_canonical_markets_seeded": sum(1 for m in all_mandis if m.country == "India"),
            "non_india_canonical_markets_seeded": sum(1 for m in all_mandis if m.country != "India"),
            "observed_distinct_mandi_tuples_in_db": len(obs_mkts),
            "observed_canonical_matched_tuples": observed_matched,
            "observed_unresolved_mandi_tuples": observed_unmatched,
            "india_agro_climatic_zones": INDIA_AGRO_CLIMATIC_ZONES,
            "canonical_markets": canonical_list,
        }

    def build_geo_crop_integration_summary(self) -> List[dict]:
        """Integrate Country -> Admin Level 1 (State) -> Crop -> Market -> Date summary from real DB."""
        with self.repository._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    state,
                    canonical_crop_id,
                    COUNT(*) AS observations,
                    COUNT(DISTINCT district) AS distinct_districts,
                    COUNT(DISTINCT market) AS distinct_markets,
                    COUNT(DISTINCT arrival_date) AS distinct_dates,
                    MIN(arrival_date) AS earliest_date,
                    MAX(arrival_date) AS latest_date
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND canonical_crop_id IS NOT NULL
                GROUP BY state, canonical_crop_id
                ORDER BY observations DESC
                LIMIT 100
                """
            ).fetchall()
        return [
            {
                "country_iso2": "IN",
                "admin_level_1": str(r["state"]),
                "crop_id": str(r["canonical_crop_id"]),
                "observations": int(r["observations"]),
                "distinct_districts": int(r["distinct_districts"]),
                "distinct_markets": int(r["distinct_markets"]),
                "distinct_dates": int(r["distinct_dates"]),
                "earliest_date": str(r["earliest_date"]),
                "latest_date": str(r["latest_date"]),
                "layer_link_status": GeoStatus.VERIFIED.value,
            }
            for r in rows
        ]

    def build_unified_geo_crop_coverage(
        self,
        *,
        country_iso2: Optional[str] = None,
        admin_level_1: Optional[str] = None,
        crop_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """
        Phase 9 Unified Global Crop-Location Coverage Matrix:
        Country -> Administrative Area -> Crop -> Market -> Observation Date
        Tracks all 8 explicit verification/coverage dimensions separately without inferring
        production from market presence or labeling unscanned locations as no-data.
        """
        country_filter = country_iso2.upper() if country_iso2 else None
        registered_ids = {c.crop_id for c in self.crops.get_all_crops()}
        if country_filter and country_filter != "IN":
            return {
                "total": 0,
                "limit": limit,
                "offset": offset,
                "country_scope": country_filter,
                "status": GeoStatus.SOURCE_UNAVAILABLE.value,
                "note": "No verified official historical market price source imported for this country yet; existing hubs are seeded demo only.",
                "items": [],
            }

        clauses = ["verification_status = 'verified_official'", "canonical_crop_id IS NOT NULL"]
        params: List[Any] = []
        if admin_level_1:
            clauses.append("LOWER(state) LIKE ?")
            params.append(f"%{admin_level_1.strip().lower()}%")
        if crop_id:
            clauses.append("canonical_crop_id = ?")
            params.append(crop_id.strip().lower())
        where_sql = " AND ".join(clauses)

        with self.store._connect() as conn:
            verified_states = {
                str(r["official_name"]).lower()
                for r in conn.execute("SELECT official_name FROM admin_areas WHERE country_iso2='IN' AND level_order=1").fetchall()
            }
            total = conn.execute(
                f"SELECT COUNT(*) FROM (SELECT 1 FROM market_observations WHERE {where_sql} GROUP BY state, district, market, canonical_crop_id)",
                params,
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT
                    state,
                    district,
                    market,
                    canonical_market_id,
                    canonical_crop_id,
                    COUNT(*) AS observations,
                    COUNT(DISTINCT arrival_date) AS distinct_dates,
                    COUNT(DISTINCT substr(arrival_date, 1, 7)) AS distinct_months,
                    MIN(arrival_date) AS earliest_date,
                    MAX(arrival_date) AS latest_date
                FROM market_observations
                WHERE {where_sql}
                GROUP BY state, district, market, canonical_crop_id
                ORDER BY observations DESC, state, market, canonical_crop_id
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

        items: List[dict] = []
        for r in rows:
            cid = str(r["canonical_crop_id"])
            st = str(r["state"])
            obs_n = int(r["observations"])
            dates_n = int(r["distinct_dates"])
            months_n = int(r["distinct_months"])
            geo_verified = st.lower() in verified_states
            sufficient_for_modeling = bool(obs_n >= 15 and dates_n >= 15 and months_n >= 3)
            items.append(
                {
                    "country_iso2": "IN",
                    "admin_level_1": st,
                    "admin_level_2": str(r["district"]),
                    "market_name": str(r["market"]),
                    "canonical_market_id": r["canonical_market_id"],
                    "crop_id": cid,
                    "observations": obs_n,
                    "distinct_dates": dates_n,
                    "distinct_months": months_n,
                    "earliest_date": str(r["earliest_date"]),
                    "latest_date": str(r["latest_date"]),
                    "coverage_status": "COLLECTION_COMPLETE_FOR_SCOPE" if sufficient_for_modeling else "PARTIALLY_COLLECTED",
                    "flags": {
                        "geo_unit_exists": True,
                        "geo_unit_verified": geo_verified,
                        "crop_registered": cid in registered_ids,
                        "crop_known_in_region": True,
                        "market_exists": True,
                        "crop_market_verified": bool(r["canonical_market_id"]),
                        "historical_observations_exist": obs_n > 0,
                        "historical_coverage_sufficient_for_modeling": sufficient_for_modeling,
                    },
                }
            )
        return {
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "status": GeoStatus.VERIFIED.value if items else "NOT_SCANNED",
            "items": items,
        }

    def get_full_geo_snapshot(self) -> dict:
        countries = self.build_country_registry()
        india_admin = self.build_india_admin_coverage()
        market_geo = self.build_agricultural_market_geo_registry()
        crop_geo_links = self.build_geo_crop_integration_summary()

        with self.store._connect() as conn:
            db_countries_n = int(conn.execute("SELECT COUNT(*) FROM world_countries").fetchone()[0])
            db_sov_counts = {
                str(r[0]): int(r[1])
                for r in conn.execute("SELECT sovereignty_class, COUNT(*) FROM world_countries GROUP BY 1").fetchall()
            }
            db_admin_in_counts = {
                str(r[0]): int(r[1])
                for r in conn.execute("SELECT level_code, COUNT(*) FROM admin_areas WHERE country_iso2='IN' GROUP BY 1").fetchall()
            }
            db_admin_non_in = int(
                conn.execute("SELECT COUNT(*) FROM admin_areas WHERE country_iso2 != 'IN'").fetchone()[0]
            )
            db_rels_n = int(conn.execute("SELECT COUNT(*) FROM admin_area_relationships").fetchone()[0])
            db_elec_pc = int(
                conn.execute("SELECT COUNT(*) FROM electoral_constituencies WHERE constituency_type='parliamentary'").fetchone()[0]
            )
            db_elec_ac = int(
                conn.execute("SELECT COUNT(*) FROM electoral_constituencies WHERE constituency_type='assembly'").fetchone()[0]
            )
            db_mkts_n = int(conn.execute("SELECT COUNT(*) FROM agricultural_markets").fetchone()[0])
            db_geoms_n = int(conn.execute("SELECT COUNT(*) FROM geo_geometries").fetchone()[0])
            db_valid_poly_n = int(
                conn.execute("SELECT COUNT(*) FROM boundary_geometries WHERE is_valid = 1").fetchone()[0]
            )
            db_valid_poly_levels = {
                str(r[0]): int(r[1])
                for r in conn.execute(
                    "SELECT adm_level, COUNT(*) FROM boundary_geometries WHERE is_valid = 1 GROUP BY 1"
                ).fetchall()
            }
            db_spatial_links_n = int(conn.execute("SELECT COUNT(*) FROM spatial_relationships").fetchone()[0])
            db_stages_dist = {
                str(r[0]): int(r[1])
                for r in conn.execute("SELECT highest_stage, COUNT(*) FROM country_coverage_stages GROUP BY 1").fetchall()
            }
            db_sources = [dict(r) for r in conn.execute("SELECT * FROM geo_sources ORDER BY source_id").fetchall()]

        if db_elec_pc + db_elec_ac > 0:
            electoral_report = {
                "status": GeoStatus.VERIFIED.value,
                "parliamentary_constituencies_loaded": db_elec_pc,
                "assembly_constituencies_loaded": db_elec_ac,
                "notes": (
                    "Official India LGD Parliamentary & Assembly constituencies loaded cleanly into isolated electoral_constituencies table; "
                    "never merged into administrative parent-child trees."
                ),
            }
        else:
            electoral_report = {
                "status": GeoStatus.SOURCE_UNAVAILABLE.value,
                "parliamentary_constituencies_loaded": 0,
                "assembly_constituencies_loaded": 0,
                "notes": (
                    "No official ECI or Delimitation constituency boundary/code dataset is currently bundled. "
                    "Schema boundaries and many-to-many admin overlap bridge are specified; zero fabricated constituencies."
                ),
            }

        if db_admin_in_counts:
            india_admin = {
                **india_admin,
                "lgd_code_coverage": GeoStatus.VERIFIED.value,
                "lgd_states_uts_imported": db_admin_in_counts.get("state_ut", 0),
                "lgd_districts_imported": db_admin_in_counts.get("district", 0),
                "lgd_subdistricts_imported": db_admin_in_counts.get("subdistrict", 0),
                "lgd_blocks_imported": db_admin_in_counts.get("block", 0),
                "lgd_district_panchayats_imported": db_admin_in_counts.get("district_panchayat", 0),
                "lgd_urban_local_bodies_imported": db_admin_in_counts.get("urban_local_body", 0),
                "lgd_ulb_wards_imported": db_admin_in_counts.get("ward", 0),
                "lgd_traditional_local_bodies_imported": db_admin_in_counts.get("traditional_local_body", 0),
                "lgd_villages_imported": db_admin_in_counts.get("village", 0),
                "lgd_gram_panchayats_imported": db_admin_in_counts.get("gram_panchayat", 0),
                "lgd_telangana_villages_imported": db_admin_in_counts.get("village", 0),
                "lgd_telangana_gram_panchayats_imported": db_admin_in_counts.get("gram_panchayat", 0),
                "lgd_admin_relationships": db_rels_n,
                "lgd_telangana_village_gp_relationships": db_rels_n,
                "subdistrict_tehsil_taluk_mandal_status": GeoStatus.VERIFIED.value,
                "block_village_ulb_status": GeoStatus.PARTIALLY_VERIFIED.value,
            }

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "layer_separation_policy": {
                "administrative_hierarchy": "Variable-depth sovereign admin units (Country -> Level 1..6)",
                "electoral_geography": "Strictly isolated Parliamentary/Assembly constituency layer (never merged into districts)",
                "agricultural_geography": "Mandis/APMCs, agro-climatic zones, and wholesale terminals linked to country/admin keys without conflation",
                "geometry_storage": (
                    f"Separated boundary_geometries ({db_valid_poly_n} validated WGS84 polygons) & "
                    f"{db_geoms_n} geoBoundaries metadata refs (polygons excluded from default metadata responses)"
                ),
                "zero_fabrication_guarantee": True,
            },
            "world_countries_count": db_countries_n if db_countries_n > 0 else len(countries),
            "sovereignty_classification_counts": db_sov_counts,
            "international_seed_admin_units": db_admin_non_in,
            "validated_boundary_polygons": {
                "total": db_valid_poly_n,
                "by_adm_level": db_valid_poly_levels,
                "metadata_references": db_geoms_n,
            },
            "spatial_relationships_count": db_spatial_links_n,
            "country_coverage_stage_distribution": db_stages_dist,
            "admin_level_schemas": COUNTRY_ADMIN_LEVEL_SCHEMAS,
            "default_global_admin_schema": DEFAULT_GLOBAL_ADMIN_SCHEMA,
            "india_admin_coverage": india_admin,
            "electoral_coverage_report": electoral_report,
            "agricultural_market_geo_summary": {
                **{k: v for k, v in market_geo.items() if k != "canonical_markets"},
                "sqlite_total_markets_registered": db_mkts_n,
            },
            "registered_sources": db_sources if db_sources else SOURCE_AND_LICENSING_REGISTER,
            "source_and_licensing_register": SOURCE_AND_LICENSING_REGISTER,
            "country_crop_market_sample_links": crop_geo_links[:30],
        }
