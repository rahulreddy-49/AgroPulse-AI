from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
from typing import Dict, List, Optional


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
LOCATIONS_JSON_PATH = REPO_ROOT / "frontend" / "src" / "data" / "worldLocations.json"

GENERIC_MARKET_SUFFIXES = (
    "market yard",
    "grain market",
    "anaj mandi",
    "krishi upaj mandi",
    "krishi mandi",
    "wholesale market",
    "produce market",
    "regulated market",
    "apmc",
    "mandi",
    "market",
)

STATE_OFFICIAL_ALIASES: Dict[str, str] = {
    "orissa": "odisha",
    "uttaranchal": "uttarakhand",
    "keralam": "kerala",
    "pondicherry": "puducherry",
    "chattisgarh": "chhattisgarh",
    "nct of delhi": "delhi",
    "andaman and nicobar": "andaman and nicobar islands",
    "jammu & kashmir": "jammu and kashmir",
}

DISTRICT_OFFICIAL_ALIASES: Dict[tuple[str, str], str] = {
    ("haryana", "hissar"): "hisar",
    ("maharashtra", "sholapur"): "solapur",
    ("maharashtra", "ahmednagar"): "ahilyanagar",
    ("west bengal", "burdwan"): "bardhaman",
    ("uttar pradesh", "allahabad"): "prayagraj",
    # Verified historical / transliterated AGMARKNET district spellings -> official LGD district names
    ("maharashtra", "amarawati"): "amravati",
    ("maharashtra", "chattrapati sambhajinagar"): "chhatrapati sambhajinagar",
    ("maharashtra", "vashim"): "washim",
    ("maharashtra", "dharashiv usmanabad"): "dharashiv",
    ("maharashtra", "jalana"): "jalna",
    ("gujarat", "banaskanth"): "banas kantha",
    ("gujarat", "sabarkantha"): "sabar kantha",
    ("uttar pradesh", "bulandshahar"): "bulandshahr",
    ("uttar pradesh", "badaun"): "budaun",
    ("uttar pradesh", "jalaun orai"): "jalaun",
    ("madhya pradesh", "khargone"): "khargone west nimar",
    ("madhya pradesh", "khandwa"): "khandwa east nimar",
    ("madhya pradesh", "hoshangabad"): "narmadapuram",
    ("madhya pradesh", "narsinghpur"): "narsimhapur",
    ("madhya pradesh", "badwani"): "barwani",
    ("punjab", "bhatinda"): "bathinda",
    ("punjab", "muktsar"): "sri muktsar sahib",
    ("tamil nadu", "thiruchirappalli"): "tiruchirappalli",
}

# Strictly verified 1:1 AGMARKNET institutional aliases scoped to (state, district, market_name)
VERIFIED_MARKET_ALIASES: Dict[tuple[str, str, str], str] = {
    # Telangana
    ("telangana", "nizamabad", "nizamabad apmc"): "india_telangana_nizamabad_nizamabad-turmeric-yard",
    # Maharashtra (district HQ / verified town APMCs only; tehsils and Pune sub-yards stay separate)
    ("maharashtra", "pune", "apmc pune"): "india_maharashtra_pune_gultekdi-market-yard",
    ("maharashtra", "pune", "apmc manchar"): "india_maharashtra_pune_manchar-potato-market",
    ("maharashtra", "mumbai", "apmc mumbai"): "india_maharashtra_mumbai_vashi-apmc",
    ("maharashtra", "nagpur", "apmc nagpur"): "india_maharashtra_nagpur_kalamna-market-yard",
    ("maharashtra", "nagpur", "nagpur"): "india_maharashtra_nagpur_kalamna-market-yard",
    ("maharashtra", "nashik", "apmc lasalgaon"): "india_maharashtra_nashik_lasalgaon-onion-market",
    # Madhya Pradesh
    ("madhya pradesh", "indore", "indore apmc"): "india_madhya-pradesh_indore_indore-devi-ahilyabai-mandi",
    ("madhya pradesh", "bhopal", "bhopal apmc"): "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
    ("madhya pradesh", "ujjain", "ujjain apmc"): "india_madhya-pradesh_ujjain_ujjain-soybean-mandi",
    # Karnataka, Gujarat, Rajasthan, Uttar Pradesh
    ("karnataka", "mysuru", "mysuru apmc"): "india_karnataka_mysuru_bandipalya-apmc",
    ("gujarat", "rajkot", "rajkot apmc"): "india_gujarat_rajkot_rajkot-bedi-apmc",
    ("gujarat", "rajkot", "gondal apmc"): "india_gujarat_rajkot_gondal-groundnut-yard",
    ("rajasthan", "kota", "kota apmc"): "india_rajasthan_kota_bhamashah-krishi-upaj-mandi",
    ("uttar pradesh", "agra", "agra apmc"): "india_uttar-pradesh_agra_agra-potato-grain-yard",
}

# Markets inside registered districts with multiple distinct city yards where raw string is genuinely ambiguous
AMBIGUOUS_MARKET_ALIASES: Dict[tuple[str, str, str], tuple[str, ...]] = {
    ("telangana", "warangal", "warangal apmc"): (
        "india_telangana_warangal_enumamula-grain-market",
        "india_telangana_warangal_warangal-cotton-market",
    ),
    ("uttar pradesh", "lucknow", "lucknow apmc"): (
        "india_uttar-pradesh_lucknow_dubagga-mandi",
        "india_uttar-pradesh_lucknow_naveen-galla-mandi",
    ),
}


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")


def normalize_geo_token(value: str) -> str:
    cleaned = re.sub(r"[,/()]+", " ", (value or "").strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_state_token(value: str) -> str:
    norm = normalize_geo_token(value)
    return STATE_OFFICIAL_ALIASES.get(norm, norm)


def normalize_district_token(state_norm: str, district: str) -> str:
    norm = normalize_geo_token(district)
    return DISTRICT_OFFICIAL_ALIASES.get((state_norm, norm), norm)


def _strip_market_suffix(market_name: str) -> str:
    token = normalize_geo_token(market_name)
    for suffix in GENERIC_MARKET_SUFFIXES:
        if token.endswith(f" {suffix}"):
            token = token[: -len(suffix)].strip()
            break
        if token.startswith(f"{suffix} "):
            token = token[len(suffix) :].strip()
            break
    return token


def _token_signature(value: str) -> tuple[str, ...]:
    cleaned = normalize_geo_token(value)
    return tuple(sorted(cleaned.split())) if cleaned else ()


@dataclass(frozen=True)
class CanonicalMandi:
    market_id: str
    country: str
    state: str
    district: str
    market_name: str
    aliases: tuple[str, ...]
    lat: Optional[float]
    lng: Optional[float]
    coordinate_granularity: str

    def to_dict(self) -> dict:
        data = asdict(self)
        data["aliases"] = list(self.aliases)
        return data


@dataclass
class MandiMatchResult:
    status: str  # "matched" | "unmapped" | "ambiguous"
    mandi: Optional[CanonicalMandi] = None
    candidate_ids: tuple[str, ...] = ()
    reason: str = ""
    match_type: str = ""  # "exact" | "alias" | "token_order" | ""


class MandiRegistry:
    """Canonical mandi lookup registry seeded strictly from verified worldLocations.json entries."""

    def __init__(self, locations_json_path: Path = LOCATIONS_JSON_PATH):
        self.locations_json_path = locations_json_path
        self._markets: Dict[str, CanonicalMandi] = {}
        self._unmapped_log: Dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        raw = json.loads(self.locations_json_path.read_text(encoding="utf-8"))
        for country_entry in raw.get("countries", []):
            country = country_entry["name"]
            for state_entry in country_entry.get("states", []):
                state = state_entry["name"]
                for dist_entry in state_entry.get("districts", []):
                    district = dist_entry["name"]
                    lat = dist_entry.get("lat")
                    lng = dist_entry.get("lng")
                    for mkt in dist_entry.get("markets", []):
                        market_id = f"{_slugify(country)}_{_slugify(state)}_{_slugify(district)}_{_slugify(mkt)}"
                        stripped = _strip_market_suffix(mkt)
                        aliases = [mkt]
                        if stripped and stripped != normalize_geo_token(mkt):
                            aliases.append(stripped)
                        record = CanonicalMandi(
                            market_id=market_id,
                            country=country,
                            state=state,
                            district=district,
                            market_name=mkt,
                            aliases=tuple(dict.fromkeys(aliases)),
                            lat=float(lat) if lat is not None else None,
                            lng=float(lng) if lng is not None else None,
                            coordinate_granularity="district_centroid" if lat is not None and lng is not None else "none",
                        )
                        self._markets[market_id] = record

    def get_all_mandis(self, country: Optional[str] = None) -> List[CanonicalMandi]:
        if country is None:
            return list(self._markets.values())
        norm_c = normalize_geo_token(country)
        return [m for m in self._markets.values() if normalize_geo_token(m.country) == norm_c]

    def resolve_mandi(
        self,
        *,
        state: str,
        district: str,
        market: str,
        country: str = "India",
    ) -> MandiMatchResult:
        c_norm = normalize_geo_token(country)
        s_norm = normalize_state_token(state)
        d_norm = normalize_district_token(s_norm, district)
        m_norm = normalize_geo_token(market)
        m_stripped = _strip_market_suffix(market)

        if not s_norm or not m_norm:
            return MandiMatchResult(status="unmapped", reason="State and market name are required.")

        state_candidates = [
            m
            for m in self._markets.values()
            if normalize_geo_token(m.country) == c_norm and normalize_state_token(m.state) == s_norm
        ]
        if not state_candidates:
            self._record_unmapped(country, state, district, market, "state_not_in_registry")
            return MandiMatchResult(status="unmapped", reason=f"State '{state}' has no registered markets.")

        if d_norm:
            dist_candidates = [
                m
                for m in state_candidates
                if normalize_district_token(s_norm, m.district) == d_norm
            ]
            if not dist_candidates:
                self._record_unmapped(country, state, district, market, "district_not_in_registry")
                return MandiMatchResult(
                    status="unmapped",
                    reason=f"District '{district}' in state '{state}' has no registered markets.",
                )

            # 1. Exact full-name match within (state, district)
            exact = [m for m in dist_candidates if normalize_geo_token(m.market_name) == m_norm]
            if len(exact) == 1:
                return MandiMatchResult(status="matched", mandi=exact[0], match_type="exact")

            # 2. Explicit ambiguity guard when multiple city yards exist for a generic APMC label
            ambig_cands = AMBIGUOUS_MARKET_ALIASES.get((s_norm, d_norm, m_norm))
            if ambig_cands:
                valid_cands = tuple(c for c in ambig_cands if c in self._markets)
                if len(valid_cands) > 1:
                    self._record_unmapped(country, state, district, market, "ambiguous_multiple_yards")
                    return MandiMatchResult(
                        status="ambiguous",
                        candidate_ids=valid_cands,
                        reason=f"Ambiguous market '{market}' in '{district}, {state}' corresponds to multiple registered yards.",
                    )

            # 3. Verified institutional alias strictly scoped to (state, district, exact normalized market)
            alias_target_id = VERIFIED_MARKET_ALIASES.get((s_norm, d_norm, m_norm))
            if alias_target_id:
                for cand in dist_candidates:
                    if cand.market_id == alias_target_id:
                        return MandiMatchResult(status="matched", mandi=cand, match_type="alias")

            # 4. Safe stripped-suffix alias match ONLY inside exact district and ONLY if unique
            if m_stripped:
                alias_hits = [
                    m
                    for m in dist_candidates
                    if m_norm in {normalize_geo_token(a) for a in m.aliases}
                    or m_stripped in {normalize_geo_token(a) for a in m.aliases}
                ]
                if len(alias_hits) == 1:
                    return MandiMatchResult(status="matched", mandi=alias_hits[0], match_type="alias")
                if len(alias_hits) > 1:
                    return MandiMatchResult(
                        status="ambiguous",
                        candidate_ids=tuple(m.market_id for m in alias_hits),
                        reason=f"Ambiguous market '{market}' matched multiple mandis in district '{district}'.",
                    )

            # 5. Order-invariant exact word-multiset match ONLY inside exact district and ONLY if unique
            # (e.g. 'RYTHU BAZAR MEHDIPATNAM' <-> 'Mehdipatnam Rythu Bazar', 'APMC Vashi' <-> 'Vashi APMC')
            m_sig = _token_signature(market)
            if len(m_sig) >= 2:
                sig_hits = [m for m in dist_candidates if _token_signature(m.market_name) == m_sig]
                if len(sig_hits) == 1:
                    return MandiMatchResult(status="matched", mandi=sig_hits[0], match_type="token_order")
                if len(sig_hits) > 1:
                    return MandiMatchResult(
                        status="ambiguous",
                        candidate_ids=tuple(m.market_id for m in sig_hits),
                        reason=f"Ambiguous word-order match for '{market}' in district '{district}'.",
                    )

            self._record_unmapped(country, state, district, market, "market_not_in_district_registry")
            return MandiMatchResult(
                status="unmapped",
                reason=f"Market '{market}' is not present among registered mandis for '{district}, {state}'.",
            )

        # 4. Without district supplied, allow exact market-name match ONLY if strictly unique across entire state
        state_exact = [m for m in state_candidates if normalize_geo_token(m.market_name) == m_norm]
        if len(state_exact) == 1:
            return MandiMatchResult(status="matched", mandi=state_exact[0], match_type="exact")
        if len(state_exact) > 1:
            return MandiMatchResult(
                status="ambiguous",
                candidate_ids=tuple(m.market_id for m in state_exact),
                reason=f"Market name '{market}' is ambiguous across districts in state '{state}'.",
            )

        self._record_unmapped(country, state, district, market, "market_not_in_registry")
        return MandiMatchResult(
            status="unmapped",
            reason=f"Market '{market}' in '{district}, {state}' is not present in canonical registry.",
        )

    def _record_unmapped(self, country: str, state: str, district: str, market: str, reason: str) -> None:
        key = f"{normalize_geo_token(country)}|{normalize_state_token(state)}|{normalize_geo_token(district)}|{normalize_geo_token(market)}"
        entry = self._unmapped_log.get(key)
        if entry:
            entry["seen_count"] += 1
        else:
            self._unmapped_log[key] = {
                "country": country,
                "state": state,
                "district": district,
                "market": market,
                "reason": reason,
                "seen_count": 1,
            }

    def get_unmapped_markets(self) -> List[dict]:
        return list(self._unmapped_log.values())

    def get_summary(self) -> dict:
        all_m = list(self._markets.values())
        india_m = [m for m in all_m if m.country == "India"]
        return {
            "total_markets": len(all_m),
            "india_markets": len(india_m),
            "unmapped_observed_count": len(self._unmapped_log),
        }


mandi_registry = MandiRegistry()
